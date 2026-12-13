"""Automated API contract, security, and static link checks for Maa by Rigel."""

import http.cookiejar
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

os.environ["MAA_ADMIN_PASSWORD"] = "test-strong-password-999"

import server  # noqa: E402


def main():
    # 1. Verify every fetch('api/...') in frontend has a matching PHP file
    api_refs = set()
    for fname in ("index.html", "admin.html", "blog.html", "tech-team.html", "script.js"):
        with open(os.path.join(ROOT_DIR, fname), "r", encoding="utf-8") as f:
            txt = f.read()
        for m in re.findall(r"['\"](api/[a-zA-Z0-9_]+\.php)", txt):
            api_refs.add(m)
    for ref in sorted(api_refs):
        assert os.path.isfile(os.path.join(ROOT_DIR, ref)), f"Missing PHP endpoint: {ref}"
    print(f"API contract check passed ({len(api_refs)} endpoints)")

    # 2. Spin up server and test security + endpoints
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.MaaRequestHandler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()

    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(cj)
    )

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
        # Static allowlist & missing files (H4, M6)
        for p in ("/", "/privacy.html", "/robots.txt", "/sitemap.xml", "/media/favicon.png", "/media/og-cover.png"):
            s, hdrs, _ = req(p)
            assert s == 200, f"Expected 200 for {p}, got {s}"
            assert hdrs.get("X-Content-Type-Options") == "nosniff"
        for private_p in ("/server.py", "/data/stories.json", "/.env", "/api/admin_login.php"):
            s, _, _ = req(private_p)
            assert s in (404, 405), f"Private path {private_p} should not be served, got {s}"

        # Unauthenticated admin endpoints -> 401 (C1)
        for p in ("/api/admin_get_stories.php?status=pending", "/api/admin_get_queries.php"):
            s, _, _ = req(p)
            assert s == 401

        # Wrong HTTP method -> 405 with Allow (L4)
        s, hdrs, _ = req("/api/get_stories.php", method="POST", data={})
        assert s == 405 and "GET" in hdrs.get("Allow", "")

        # Login & CSRF (M2)
        s, _, b = req("/api/admin_login.php", method="POST", data={"password": "test-strong-password-999"})
        assert s == 200
        csrf = json.loads(b)["csrfToken"]
        assert csrf

        # Missing CSRF -> 403
        s, _, _ = req("/api/admin_action.php", method="POST", data={"id": 999999, "action": "approve"})
        assert s == 403

        # Unknown story ID -> 404 (L4)
        s, _, _ = req(
            "/api/admin_action.php",
            method="POST",
            data={"id": 999999, "action": "approve"},
            headers={"X-CSRF-Token": csrf},
        )
        assert s == 404

        # Honeypot & consent checks (H3, M3)
        s, _, _ = req(
            "/api/add_story.php",
            method="POST",
            data={"name": "Bot", "text": "Spam", "website": "http://spam.example", "consent": True, "ageConsent": True},
        )
        assert s == 400
        s, _, _ = req(
            "/api/add_story.php",
            method="POST",
            data={"name": "User", "text": "Story", "consent": False, "ageConsent": True, "_form_ts": int(time.time() * 1000) - 5000},
        )
        assert s == 400

        print("All security & API contract tests passed!")
    finally:
        httpd.shutdown()
        httpd.server_close()


if __name__ == "__main__":
    main()
