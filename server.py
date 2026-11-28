"""Local static + API server for the Maa by Rigel mirror.

Serves static files from the workspace root and implements the story
moderation/submission endpoints expected by index.html and admin.html.
"""

import json
import os
import threading
import urllib.parse
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
STORIES_FILE = os.path.join(ROOT_DIR, "data", "stories.json")
STORIES_LOCK = threading.Lock()


def _load_stories():
    if not os.path.exists(STORIES_FILE):
        return []
    with open(STORIES_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    for item in data:
        item.setdefault("status", "approved")
    return data


def _save_stories(stories):
    os.makedirs(os.path.dirname(STORIES_FILE), exist_ok=True)
    with open(STORIES_FILE, "w", encoding="utf-8") as f:
        json.dump(stories, f, indent=2, ensure_ascii=False)


def _public_story(story):
    return {
        "id": story["id"],
        "name": story["name"],
        "text": story["text"],
        "timestamp": story["timestamp"],
    }


def _utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class MaaRequestHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT_DIR, **kwargs)

    def _send_json(self, status_code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/get_stories.php":
            with STORIES_LOCK:
                stories = [_public_story(s) for s in _load_stories() if s.get("status") == "approved"]
            return self._send_json(200, stories)

        if parsed.path == "/api/admin_get_stories.php":
            qs = urllib.parse.parse_qs(parsed.query)
            status = qs.get("status", ["pending"])[0]
            with STORIES_LOCK:
                stories = [_public_story(s) for s in _load_stories() if s.get("status") == status]
            return self._send_json(200, stories)

        return super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        try:
            body = self._read_json_body()
        except Exception:
            return self._send_json(400, {"error": "Invalid JSON body"})

        if parsed.path in ("/api/add_story.php", "/api/admin_add_approved.php"):
            name = str(body.get("name", "")).strip()
            text = str(body.get("text", "")).strip()
            if not name or not text:
                return self._send_json(400, {"error": "Name and text are required"})

            status = "approved" if parsed.path == "/api/admin_add_approved.php" else "pending"
            with STORIES_LOCK:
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
                _save_stories(stories)
            return self._send_json(200, {"success": True, "story": story})

        if parsed.path == "/api/admin_action.php":
            story_id = body.get("id")
            action = body.get("action")
            if story_id is None or action not in ("approve", "reject", "delete"):
                return self._send_json(400, {"error": "Invalid id or action"})

            with STORIES_LOCK:
                stories = _load_stories()
                if action == "approve":
                    for s in stories:
                        if str(s.get("id")) == str(story_id):
                            s["status"] = "approved"
                            break
                else:
                    stories = [s for s in stories if str(s.get("id")) != str(story_id)]
                _save_stories(stories)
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
