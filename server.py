"""Local development server for Maa by Rigel.

NOTE: Intended for local development and testing only. Production hosting
uses PHP endpoints in api/*.php behind Apache/Hostinger (.htaccess).

Security & API contract parity:
- Refuses to start without MAA_ADMIN_PASSWORD_HASH or MAA_ADMIN_PASSWORD
- Serves only an explicit allowlist of public static files (blocks server.py,
  .env, api/*.php, logs/*, and private data/*.json files)
- Enforces HttpOnly + SameSite=Strict session cookies, CSRF tokens, login
  rate limiting, request size limits (413), honeypot/timing/rate-limits on
  public forms, atomic file writes, and consistent 404/405 JSON responses.
"""

import hashlib
import hmac
import json
import os
import secrets
import sys
import threading
import time
import urllib.parse
from datetime import datetime, timezone
from http import cookies
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT_DIR, "data")
LOGS_DIR = os.path.join(ROOT_DIR, "logs")
STORIES_FILE = os.path.join(DATA_DIR, "stories.json")
QUERIES_FILE = os.path.join(DATA_DIR, "failed_queries.json")
SUBMISSIONS_FILE = os.path.join(DATA_DIR, "form_submissions.json")
FILE_LOCK = threading.Lock()

MAX_BODY_BYTES = 16384
SESSION_TTL_SECONDS = 3600
MAX_LOGIN_ATTEMPTS = 5
RATE_WINDOW_SECONDS = 300

# Public static allowlist (H4: never expose server.py, .env, api/, logs/, or private JSON)
PUBLIC_ROOT_FILES = {
    "index.html",
    "blog.html",
    "tech-team.html",
    "admin.html",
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

ADMIN_SESSIONS = {}  # token -> {"exp": float, "csrf": str}
LOGIN_ATTEMPTS = {}  # ip -> [timestamps]
PUBLIC_RATE_LIMITS = {}  # bucket:ip -> [timestamps]


def _load_dotenv():
    env_path = os.path.join(ROOT_DIR, ".env")
    if not os.path.isfile(env_path):
        return
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip("\"'")
            if k and k not in os.environ:
                os.environ[k] = v


def _load_admin_credentials():
    _load_dotenv()
    pw_hash = os.environ.get("MAA_ADMIN_PASSWORD_HASH", "").strip()
    plain = os.environ.get("MAA_ADMIN_PASSWORD", "").strip()
    if not pw_hash and not plain:
        return None, None
    if pw_hash:
        return "hash", pw_hash
    salt = secrets.token_hex(16)
    derived = hashlib.pbkdf2_hmac("sha256", plain.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return "pbkdf2", f"{salt}${derived}"


_CRED_KIND, _CRED_VAL = _load_admin_credentials()


def _log_error(msg):
    os.makedirs(LOGS_DIR, exist_ok=True)
    with open(os.path.join(LOGS_DIR, "app.log"), "a", encoding="utf-8") as f:
        f.write(f"[{_utc_now()}] {msg}\n")


def _utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _verify_password(candidate):
    if not _CRED_KIND or not _CRED_VAL:
        return False
    if _CRED_KIND == "pbkdf2":
        salt, expected = _CRED_VAL.split("$", 1)
        got = hashlib.pbkdf2_hmac("sha256", str(candidate).encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
        return hmac.compare_digest(got, expected)
    # Optional bcrypt/hash check if passlib/bcrypt installed
    if _CRED_VAL.startswith("$2"):
        try:
            import bcrypt
            return bcrypt.checkpw(str(candidate).encode("utf-8"), _CRED_VAL.encode("utf-8"))
        except ImportError:
            return False
    return False


def _load_json(path, default):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        raw = f.read().strip()
        if not raw:
            return default
        return json.loads(raw)


def _save_json_atomic(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp.{secrets.token_hex(4)}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def _load_stories():
    data = _load_json(STORIES_FILE, [])
    for item in data:
        item.setdefault("status", "approved")
    return data


def _public_story(story):
    return {
        "id": story["id"],
        "name": story["name"],
        "text": story["text"],
        "timestamp": story["timestamp"],
    }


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

    def _get_session(self):
        cookie_hdr = self.headers.get("Cookie", "")
        if not cookie_hdr:
            return None
        c = cookies.SimpleCookie()
        c.load(cookie_hdr)
        morsel = c.get("maa_admin_session")
        if not morsel:
            return None
        sess = ADMIN_SESSIONS.get(morsel.value)
        if not sess or sess["exp"] < time.time():
            ADMIN_SESSIONS.pop(morsel.value, None)
            return None
        return sess

    def _require_auth(self):
        sess = self._get_session()
        if not sess:
            self._send_json(401, {"error": "Unauthorized"})
            return None
        return sess

    def _verify_csrf(self, sess):
        sent = self.headers.get("X-CSRF-Token", "")
        if not sent or not hmac.compare_digest(sent, sess["csrf"]):
            self._send_json(403, {"error": "Invalid CSRF token"})
            return False
        return True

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

        if parsed.path in ("/api/add_story.php", "/api/submit_form.php", "/api/log_query.php", "/api/admin_login.php", "/api/admin_logout.php", "/api/admin_action.php", "/api/admin_add_approved.php", "/api/admin_clear_queries.php"):
            return self._send_json(405, {"error": "Method not allowed"}, {"Allow": "POST"})

        if parsed.path == "/api/get_stories.php":
            with FILE_LOCK:
                stories = [_public_story(s) for s in _load_stories() if s.get("status") == "approved"]
            return self._send_json(200, stories)

        if parsed.path == "/api/admin_session.php":
            sess = self._get_session()
            return self._send_json(200, {"authenticated": bool(sess), "csrfToken": sess["csrf"] if sess else None})

        if parsed.path == "/api/admin_get_stories.php":
            if not self._require_auth():
                return
            qs = urllib.parse.parse_qs(parsed.query)
            status = qs.get("status", ["pending"])[0]
            if status not in ("pending", "approved"):
                return self._send_json(400, {"error": "Invalid status filter"})
            with FILE_LOCK:
                stories = [_public_story(s) for s in _load_stories() if s.get("status") == status]
            return self._send_json(200, stories)

        if parsed.path == "/api/admin_get_queries.php":
            if not self._require_auth():
                return
            with FILE_LOCK:
                queries = _load_json(QUERIES_FILE, [])
            return self._send_json(200, queries)

        if not _is_public_path(parsed.path):
            return self.send_error(404, "File not found")

        return super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)

        if parsed.path in ("/api/get_stories.php", "/api/admin_session.php", "/api/admin_get_stories.php", "/api/admin_get_queries.php"):
            return self._send_json(405, {"error": "Method not allowed"}, {"Allow": "GET"})

        body, err = self._read_json_body(4096 if parsed.path in ("/api/log_query.php", "/api/admin_action.php") else MAX_BODY_BYTES)
        if err:
            return self._send_json(err[0], err[1])

        if parsed.path == "/api/admin_login.php":
            client_ip = self.client_address[0]
            now = time.time()
            attempts = [t for t in LOGIN_ATTEMPTS.get(client_ip, []) if now - t < RATE_WINDOW_SECONDS]
            if len(attempts) >= MAX_LOGIN_ATTEMPTS:
                LOGIN_ATTEMPTS[client_ip] = attempts
                _log_error(f"Admin login rate-limited for IP {client_ip}")
                return self._send_json(
                    429,
                    {"error": "Too many failed login attempts. Please try again in 5 minutes."},
                    {"Retry-After": str(RATE_WINDOW_SECONDS)},
                )

            if _verify_password(body.get("password", "")):
                LOGIN_ATTEMPTS.pop(client_ip, None)
                token = secrets.token_urlsafe(32)
                csrf = secrets.token_urlsafe(32)
                ADMIN_SESSIONS[token] = {"exp": now + SESSION_TTL_SECONDS, "csrf": csrf}
                cookie_val = f"maa_admin_session={token}; HttpOnly; Path=/; SameSite=Strict; Max-Age={SESSION_TTL_SECONDS}"
                return self._send_json(200, {"authenticated": True, "csrfToken": csrf}, {"Set-Cookie": cookie_val})

            attempts.append(now)
            LOGIN_ATTEMPTS[client_ip] = attempts
            remaining = max(0, MAX_LOGIN_ATTEMPTS - len(attempts))
            return self._send_json(401, {"error": f"Incorrect password. {remaining} attempts remaining."})

        if parsed.path == "/api/admin_logout.php":
            cookie_hdr = self.headers.get("Cookie", "")
            if cookie_hdr:
                c = cookies.SimpleCookie()
                c.load(cookie_hdr)
                morsel = c.get("maa_admin_session")
                if morsel:
                    ADMIN_SESSIONS.pop(morsel.value, None)
            cookie_val = "maa_admin_session=; HttpOnly; Path=/; SameSite=Strict; Max-Age=0"
            return self._send_json(200, {"authenticated": False}, {"Set-Cookie": cookie_val})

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

        if parsed.path == "/api/admin_clear_queries.php":
            sess = self._require_auth()
            if not sess or not self._verify_csrf(sess):
                return
            with FILE_LOCK:
                _save_json_atomic(QUERIES_FILE, [])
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

        if parsed.path in ("/api/add_story.php", "/api/admin_add_approved.php"):
            if parsed.path == "/api/admin_add_approved.php":
                sess = self._require_auth()
                if not sess or not self._verify_csrf(sess):
                    return
            else:
                if str(body.get("website", "")).strip():
                    return self._send_json(400, {"error": "Invalid submission"})
                form_ts = int(body.get("_form_ts", 0) or 0)
                if form_ts > 0 and (int(time.time() * 1000) - form_ts) < 2000:
                    return self._send_json(429, {"error": "Please take a moment before submitting."})
                if not body.get("consent") or not body.get("ageConsent"):
                    return self._send_json(400, {"error": "Privacy consent and age/guardian confirmation are required"})
                if not self._check_public_rate("add_story", 3, 3600):
                    return

            name = str(body.get("name", "")).strip() or ("Anonymous" if parsed.path == "/api/add_story.php" else "")
            text = str(body.get("text", "")).strip()
            if not name or not text:
                return self._send_json(400, {"error": "Name and text are required"})
            if len(name) > 80 or len(text) > 3000:
                return self._send_json(413, {"error": "Name (max 80) or story (max 3000) exceeds length limits"})

            status = "approved" if parsed.path == "/api/admin_add_approved.php" else "pending"
            with FILE_LOCK:
                stories = _load_stories()
                next_id = max((int(s.get("id", 0)) for s in stories), default=0) + 1
                story = {
                    "id": next_id,
                    "name": name,
                    "text": text,
                    "timestamp": _utc_now(),
                    "status": status,
                }
                stories.insert(0, story)
                _save_json_atomic(STORIES_FILE, stories)
            return self._send_json(200, {"success": True, "story": _public_story(story)})

        if parsed.path == "/api/admin_action.php":
            sess = self._require_auth()
            if not sess or not self._verify_csrf(sess):
                return
            story_id = body.get("id")
            action = body.get("action")
            if story_id is None or action not in ("approve", "reject", "delete"):
                return self._send_json(400, {"error": "Invalid id or action"})

            with FILE_LOCK:
                stories = _load_stories()
                found = False
                if action == "approve":
                    for s in stories:
                        if str(s.get("id")) == str(story_id):
                            s["status"] = "approved"
                            found = True
                            break
                else:
                    filtered = [s for s in stories if str(s.get("id")) != str(story_id)]
                    found = len(filtered) != len(stories)
                    stories = filtered
                if found:
                    _save_json_atomic(STORIES_FILE, stories)
            if not found:
                return self._send_json(404, {"error": "Story not found"})
            return self._send_json(200, {"success": True})

        return self._send_json(404, {"error": "Not found"})


def main():
    if not _CRED_KIND:
        print(
            "ERROR: MAA_ADMIN_PASSWORD_HASH or MAA_ADMIN_PASSWORD must be set in environment or .env before starting.",
            file=sys.stderr,
        )
        sys.exit(1)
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
