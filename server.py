"""Local static + API server for Maa by Rigel.

Serves static files from the workspace root and implements:
- Story submission & moderation endpoints (/api/*)
- Server-side admin authentication with HttpOnly session cookies & rate limiting
- Server-side failed Q&A query logging (replacing client localStorage)
- Contact / Seminar / Research Internship submission logging
"""

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
import urllib.parse
from datetime import datetime, timezone
from http import cookies
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
STORIES_FILE = os.path.join(ROOT_DIR, "data", "stories.json")
QUERIES_FILE = os.path.join(ROOT_DIR, "data", "failed_queries.json")
SUBMISSIONS_FILE = os.path.join(ROOT_DIR, "data", "form_submissions.json")
FILE_LOCK = threading.Lock()

# Admin password hash (server-side only, never exposed to client JS)
_DEFAULT_SALT = "maa-rigel-admin-2026"
_ADMIN_PW = os.environ.get("MAA_ADMIN_PASSWORD", "Rigel@365")
_ADMIN_PW_HASH = hashlib.pbkdf2_hmac(
    "sha256", _ADMIN_PW.encode("utf-8"), _DEFAULT_SALT.encode("utf-8"), 100_000
).hex()

# In-memory session store and IP-based login rate limiter
ADMIN_SESSIONS = {}  # token -> expiry_ts
LOGIN_ATTEMPTS = {}  # ip -> [timestamps]
SESSION_TTL_SECONDS = 3600
MAX_LOGIN_ATTEMPTS = 5
RATE_WINDOW_SECONDS = 300


def _load_json(path, default):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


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


def _utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _verify_password(candidate):
    cand_hash = hashlib.pbkdf2_hmac(
        "sha256",
        str(candidate).encode("utf-8"),
        _DEFAULT_SALT.encode("utf-8"),
        100_000,
    ).hex()
    return hmac.compare_digest(cand_hash, _ADMIN_PW_HASH)


class MaaRequestHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT_DIR, **kwargs)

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

    def _read_json_body(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw)

    def _get_session_token(self):
        cookie_hdr = self.headers.get("Cookie", "")
        if not cookie_hdr:
            return None
        c = cookies.SimpleCookie()
        c.load(cookie_hdr)
        morsel = c.get("maa_admin_session")
        return morsel.value if morsel else None

    def _is_authenticated(self):
        token = self._get_session_token()
        if not token:
            return False
        now = time.time()
        exp = ADMIN_SESSIONS.get(token)
        if not exp or exp < now:
            ADMIN_SESSIONS.pop(token, None)
            return False
        return True

    def _require_auth(self):
        if not self._is_authenticated():
            self._send_json(401, {"error": "Unauthorized"})
            return False
        return True

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)

        if parsed.path == "/api/get_stories.php":
            with FILE_LOCK:
                stories = [_public_story(s) for s in _load_stories() if s.get("status") == "approved"]
            return self._send_json(200, stories)

        if parsed.path == "/api/admin_session.php":
            return self._send_json(200, {"authenticated": self._is_authenticated()})

        if parsed.path == "/api/admin_get_stories.php":
            if not self._require_auth():
                return
            qs = urllib.parse.parse_qs(parsed.query)
            status = qs.get("status", ["pending"])[0]
            with FILE_LOCK:
                stories = [_public_story(s) for s in _load_stories() if s.get("status") == status]
            return self._send_json(200, stories)

        if parsed.path == "/api/admin_get_queries.php":
            if not self._require_auth():
                return
            with FILE_LOCK:
                queries = _load_json(QUERIES_FILE, [])
            return self._send_json(200, queries)

        return super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        try:
            body = self._read_json_body()
        except Exception:
            return self._send_json(400, {"error": "Invalid JSON body"})

        if parsed.path == "/api/admin_login.php":
            client_ip = self.client_address[0]
            now = time.time()
            attempts = [t for t in LOGIN_ATTEMPTS.get(client_ip, []) if now - t < RATE_WINDOW_SECONDS]
            if len(attempts) >= MAX_LOGIN_ATTEMPTS:
                LOGIN_ATTEMPTS[client_ip] = attempts
                return self._send_json(
                    429,
                    {"error": "Too many failed login attempts. Please try again in 5 minutes."},
                    {"Retry-After": str(RATE_WINDOW_SECONDS)},
                )

            pwd = body.get("password", "")
            if _verify_password(pwd):
                LOGIN_ATTEMPTS.pop(client_ip, None)
                token = secrets.token_urlsafe(32)
                ADMIN_SESSIONS[token] = now + SESSION_TTL_SECONDS
                cookie_val = f"maa_admin_session={token}; HttpOnly; Path=/; SameSite=Lax; Max-Age={SESSION_TTL_SECONDS}"
                return self._send_json(200, {"authenticated": True}, {"Set-Cookie": cookie_val})

            attempts.append(now)
            LOGIN_ATTEMPTS[client_ip] = attempts
            remaining = max(0, MAX_LOGIN_ATTEMPTS - len(attempts))
            return self._send_json(401, {"error": f"Incorrect password. {remaining} attempts remaining."})

        if parsed.path == "/api/admin_logout.php":
            token = self._get_session_token()
            if token:
                ADMIN_SESSIONS.pop(token, None)
            cookie_val = "maa_admin_session=; HttpOnly; Path=/; SameSite=Lax; Max-Age=0"
            return self._send_json(200, {"authenticated": False}, {"Set-Cookie": cookie_val})

        if parsed.path == "/api/log_query.php":
            text = str(body.get("text", "")).strip()
            reason = str(body.get("reason", "fallback")).strip()
            if not text:
                return self._send_json(400, {"error": "Query text required"})
            with FILE_LOCK:
                queries = _load_json(QUERIES_FILE, [])
                if not any(q.get("text") == text and q.get("reason") == reason for q in queries):
                    queries.insert(0, {"text": text, "reason": reason, "timestamp": _utc_now()})
                    _save_json(QUERIES_FILE, queries[:200])
            return self._send_json(200, {"success": True})

        if parsed.path == "/api/admin_clear_queries.php":
            if not self._require_auth():
                return
            with FILE_LOCK:
                _save_json(QUERIES_FILE, [])
            return self._send_json(200, {"success": True})

        if parsed.path == "/api/submit_form.php":
            form_type = str(body.get("type", "general")).strip()
            name = str(body.get("name", "")).strip()
            email = str(body.get("email", "")).strip()
            details = str(body.get("details", "")).strip()
            if not name or not email:
                return self._send_json(400, {"error": "Name and email are required"})
            with FILE_LOCK:
                subs = _load_json(SUBMISSIONS_FILE, [])
                subs.insert(0, {
                    "id": len(subs) + 1,
                    "type": form_type,
                    "name": name,
                    "email": email,
                    "details": details,
                    "timestamp": _utc_now(),
                })
                _save_json(SUBMISSIONS_FILE, subs)
            return self._send_json(200, {"success": True})

        if parsed.path in ("/api/add_story.php", "/api/admin_add_approved.php"):
            if parsed.path == "/api/admin_add_approved.php" and not self._require_auth():
                return
            name = str(body.get("name", "")).strip()
            text = str(body.get("text", "")).strip()
            if not name or not text:
                return self._send_json(400, {"error": "Name and text are required"})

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
                _save_json(STORIES_FILE, stories)
            return self._send_json(200, {"success": True, "story": _public_story(story)})

        if parsed.path == "/api/admin_action.php":
            if not self._require_auth():
                return
            story_id = body.get("id")
            action = body.get("action")
            if story_id is None or action not in ("approve", "reject", "delete"):
                return self._send_json(400, {"error": "Invalid id or action"})

            with FILE_LOCK:
                stories = _load_stories()
                if action == "approve":
                    for s in stories:
                        if str(s.get("id")) == str(story_id):
                            s["status"] = "approved"
                            break
                else:
                    stories = [s for s in stories if str(s.get("id")) != str(story_id)]
                _save_json(STORIES_FILE, stories)
            return self._send_json(200, {"success": True})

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
