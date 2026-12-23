"""Local development server for Maa by Rigel.

Serves public static files and implements the public form/query endpoints
(submit_form.php, log_query.php) for local testing.
"""

import json
import os
import secrets
import threading
import time
import urllib.parse
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT_DIR, "data")
SUBMISSIONS_FILE = os.path.join(DATA_DIR, "form_submissions.json")
QUERIES_FILE = os.path.join(DATA_DIR, "failed_queries.json")
FILE_LOCK = threading.Lock()

MAX_BODY_BYTES = 16384
PUBLIC_RATE_LIMITS = {}

PUBLIC_ROOT_FILES = {
    "index.html",
    "blog.html",
    "tech-team.html",
    "privacy.html",
    "styles.css",
    "script.js",
    "manifest.json",
    "sw.js",
    "robots.txt",
    "sitemap.xml",
}
PUBLIC_PREFIXES = ("media/", "vendor/", "insights-details/")
PRIVATE_DATA_FILES = {
    "stories.json",
    "failed_queries.json",
    "form_submissions.json",
    "rate_limits.json",
    "login_attempts.json",
}


def _utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _load_json(path, default):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        raw = f.read().strip()
        return json.loads(raw) if raw else default


def _save_json_atomic(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp.{secrets.token_hex(4)}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def _is_public_path(rel_path):
    clean = urllib.parse.unquote(rel_path).lstrip("/")
    if clean == "" or clean == "index.html":
        return True
    if ".." in clean.split("/"):
        return False
    if clean in PUBLIC_ROOT_FILES:
        return True
    if any(clean.startswith(p) for p in PUBLIC_PREFIXES):
        return True
    if clean.startswith("data/") and clean.endswith(".json"):
        fname = clean[len("data/"):]
        return "/" not in fname and fname not in PRIVATE_DATA_FILES
    return False


class MaaRequestHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT_DIR, **kwargs)

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header(
            "Content-Security-Policy-Report-Only",
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; frame-ancestors 'none'; base-uri 'self'; form-action 'self' https://rzp.io",
        )
        super().end_headers()

    def _send_json(self, status_code, payload, extra_headers=None):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self, max_bytes=MAX_BODY_BYTES):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None, (400, {"error": "Invalid Content-Length"})
        if length > max_bytes:
            return None, (413, {"error": "Payload too large"})
        if length <= 0:
            return {}, None
        raw = self.rfile.read(length)
        if len(raw) > max_bytes:
            return None, (413, {"error": "Payload too large"})
        try:
            return json.loads(raw.decode("utf-8")), None
        except Exception:
            return None, (400, {"error": "Invalid JSON body"})

    def _check_public_rate(self, bucket, max_hits, window_sec):
        ip = self.client_address[0]
        key = f"{bucket}:{ip}"
        now = time.time()
        hits = [t for t in PUBLIC_RATE_LIMITS.get(key, []) if now - t < window_sec]
        if len(hits) >= max_hits:
            PUBLIC_RATE_LIMITS[key] = hits
            self._send_json(429, {"error": "Too many requests. Please try again later."}, {"Retry-After": str(window_sec)})
            return False
        hits.append(now)
        PUBLIC_RATE_LIMITS[key] = hits
        return True

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path in ("/api/submit_form.php", "/api/log_query.php"):
            return self._send_json(405, {"error": "Method not allowed"}, {"Allow": "POST"})
        if not _is_public_path(parsed.path):
            return self.send_error(404, "File not found")
        return super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        body, err = self._read_json_body(4096 if parsed.path == "/api/log_query.php" else MAX_BODY_BYTES)
        if err:
            return self._send_json(err[0], err[1])

        if parsed.path == "/api/log_query.php":
            text = str(body.get("text", "")).strip()
            reason = str(body.get("reason", "fallback")).strip()
            if not text or len(text) > 500:
                return self._send_json(400, {"error": "Valid query text required"})
            if reason not in ("fallback", "downvote"):
                reason = "fallback"
            if not self._check_public_rate("log_query", 30, 3600):
                return
            with FILE_LOCK:
                queries = _load_json(QUERIES_FILE, [])
                if not any(q.get("text") == text and q.get("reason") == reason for q in queries):
                    queries.insert(0, {"text": text, "reason": reason, "timestamp": _utc_now()})
                    _save_json_atomic(QUERIES_FILE, queries[:200])
            return self._send_json(200, {"success": True})

        if parsed.path == "/api/submit_form.php":
            if str(body.get("website", "")).strip():
                return self._send_json(400, {"error": "Invalid submission"})
            form_ts = int(body.get("_form_ts", 0) or 0)
            if form_ts > 0 and (int(time.time() * 1000) - form_ts) < 2000:
                return self._send_json(429, {"error": "Please take a moment before submitting."})
            if not self._check_public_rate("submit_form", 5, 3600):
                return
            form_type = str(body.get("type", "general")).strip()
            name = str(body.get("name", "")).strip()
            email = str(body.get("email", "")).strip()
            details = str(body.get("details", "")).strip()
            if not name or not email or "@" not in email:
                return self._send_json(400, {"error": "Valid name and email are required"})
            if len(name) > 80 or len(details) > 3000 or len(form_type) > 80:
                return self._send_json(413, {"error": "Input exceeds allowed character limits"})
            with FILE_LOCK:
                subs = _load_json(SUBMISSIONS_FILE, [])
                next_id = max((int(s.get("id", 0)) for s in subs), default=0) + 1
                sub = {
                    "id": next_id,
                    "type": form_type,
                    "name": name,
                    "email": email,
                    "details": details,
                    "timestamp": _utc_now(),
                }
                subs.insert(0, sub)
                _save_json_atomic(SUBMISSIONS_FILE, subs)
            return self._send_json(200, {"success": True, "submission": sub})

        return self._send_json(404, {"error": "Not found"})


def main():
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("127.0.0.1", port), MaaRequestHandler)
    print(f"Serving Maa by Rigel at http://127.0.0.1:{port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
