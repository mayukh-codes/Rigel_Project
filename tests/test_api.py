"""Automated API contract, security, and static link checks for Maa by Rigel."""

import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT_DIR)

import server  # noqa: E402


def main():
    # 1. Verify admin files are removed
    assert not os.path.exists(os.path.join(ROOT_DIR, "admin.html")), "admin.html should be removed"
    for fn in os.listdir(os.path.join(ROOT_DIR, "api")):
        assert not fn.startswith("admin_"), f"Admin endpoint should be removed: {fn}"

    # 2. Verify every fetch('api/...') in frontend has a matching PHP file
    api_refs = set()
    for fname in ("index.html", "blog.html", "tech-team.html", "script.js"):
        with open(os.path.join(ROOT_DIR, fname), "r", encoding="utf-8") as f:
            txt = f.read()
        for m in re.findall(r"['\"](api/[a-zA-Z0-9_]+\.php)", txt):
            api_refs.add(m)
    for ref in sorted(api_refs):
        assert os.path.isfile(os.path.join(ROOT_DIR, ref)), f"Missing PHP endpoint: {ref}"
    print(f"API contract check passed ({len(api_refs)} endpoints)")

    # 3. Spin up server and test security + endpoints
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.MaaRequestHandler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def req(path, method="GET", data=None, headers=None):
        hdrs = dict(headers or {})
        body = None
        if data is not None:
            body = json.dumps(data).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=body, headers=hdrs, method=method)
        try:
            with opener.open(r) as resp:
                return resp.status, dict(resp.headers), resp.read().decode("utf-8", "ignore")
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read().decode("utf-8", "ignore")

    try:
        for p in ("/", "/privacy.html", "/robots.txt", "/sitemap.xml", "/media/favicon.png", "/media/og-cover.png"):
            s, hdrs, body = req(p)
            assert s == 200, f"Expected 200 for {p}, got {s}"
            assert hdrs.get("X-Content-Type-Options") == "nosniff"
            if p == "/":
                assert "Radha Saha" in body, "Hardcoded story missing from index.html"

        for private_p in ("/server.py", "/data/stories.json", "/.env", "/admin.html"):
            s, _, _ = req(private_p)
            assert s == 404, f"Private/removed path {private_p} should return 404, got {s}"

        # Wrong HTTP method -> 405 with Allow
        s, hdrs, _ = req("/api/submit_form.php", method="GET")
        assert s == 405 and "POST" in hdrs.get("Allow", "")

        # Honeypot check -> 400
        s, _, _ = req(
            "/api/submit_form.php",
            method="POST",
            data={"name": "Bot", "email": "b@example.com", "details": "Spam", "website": "http://spam.example"},
        )
        assert s == 400

        # Valid form submission -> 200
        s, _, _ = req(
            "/api/submit_form.php",
            method="POST",
            data={"type": "Volunteer", "name": "Test", "email": "test@example.com", "details": "Hello", "_form_ts": int(time.time() * 1000) - 5000},
        )
        assert s == 200

        # Valid query log -> 200
        s, _, _ = req("/api/log_query.php", method="POST", data={"text": "test question", "reason": "fallback"})
        assert s == 200

        print("All security & API contract tests passed!")
    finally:
        httpd.shutdown()
        httpd.server_close()


if __name__ == "__main__":
    main()
