"""Status web app: the control page's own server must be private, session-bound and strict."""

import http.client
import json
import os
import time
import unittest
from unittest import mock

from helpers import Sandbox
from app import AUTHOR, AUTHOR_URL, pages, webui


class FakeRuntime:
    def __init__(self, cfg, screen, on_url, on_code, on_event, on_tunnel):
        self.on_url, self.on_code, self.on_event, self.on_tunnel = on_url, on_code, on_event, on_tunnel
        self.server, self.local_url = None, "http://127.0.0.1:1"
        self.stopped = self.revoked = False
        self.kind = None

    def start(self):
        self.on_code("ABCD-EFGH-JKLM")
        self.on_tunnel("connected", "demo")
        self.on_url("https://demo.example")
        self.on_event({"event": "tool.call", "tool": "read_file", "status": "denied",
                       "args": {"path": r"C:\Users\x\Documents\app\.env"}})
        self.on_event({"event": "tool.call", "tool": "run_powershell", "status": "ok",
                       "args": {"command": "Get-Date"}})
        self.on_event({"event": "auth.approved", "remote": "1.2.3.4"})
        return self

    def stop(self):
        self.stopped = True

    def restart_tunnel(self, kind=None, options=None):
        self.kind = kind

    def revoke_all(self):
        self.revoked = True


class WebUITests(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox(ui={"language": "en", "theme": "dark"})
        self.app = webui.WebApp(self.sb.cfg, None, runtime_factory=FakeRuntime).start()
        self.port = self.app.ui.server_port
        self.token = self.app.ui.token
        self.cookie = None

    def tearDown(self):
        if not self.app.done.is_set():
            self.app.ui.shutdown()
            self.app.ui.server_close()
        self.sb.close()

    def req(self, method, path, body=None, headers=None, host=None, cookie=True, origin=True):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Host": host or f"127.0.0.1:{self.port}"}
        if cookie and self.cookie:
            h["Cookie"] = self.cookie
        if method == "POST":
            h["Content-Type"] = "application/json"
            if origin:
                h["Origin"] = f"http://127.0.0.1:{self.port}"
        h.update(headers or {})
        data = json.dumps(body).encode() if body is not None else None
        c.request(method, path, body=data, headers=h)
        r = c.getresponse()
        out = (r.status, dict(r.getheaders()), r.read())
        c.close()
        return out

    def login(self):
        st, hd, _ = self.req("GET", f"/?k={self.token}", cookie=False)
        self.assertEqual(st, 303)
        sc = hd["Set-Cookie"]
        self.assertIn("HttpOnly", sc)
        self.assertIn("SameSite=Strict", sc)
        self.assertEqual(hd["Location"], "/")  # the token leaves the address bar
        self.cookie = sc.split(";")[0]

    # ------------------------------------------------------------ access ----
    def test_private_port_and_loopback(self):
        self.assertEqual(self.app.ui.server_address[0], "127.0.0.1")
        self.assertNotEqual(self.port, self.sb.cfg["port"])

    def test_no_session_is_refused(self):
        for path in ("/", "/api/state", "/api/credentials", "/app.js"):
            st, _, _ = self.req("GET", path, cookie=False)
            self.assertEqual(st, 403, path)

    def test_wrong_token_and_wrong_cookie(self):
        st, _, _ = self.req("GET", "/?k=wrong-token", cookie=False)
        self.assertEqual(st, 403)
        st, _, _ = self.req("GET", "/api/state", headers={"Cookie": "pcc_ui=" + "x" * 43}, cookie=False)
        self.assertEqual(st, 403)

    def test_dns_rebinding_host_refused(self):
        self.login()
        for host in ("evil.example", f"localhost:{self.port}", "127.0.0.1"):
            st, _, _ = self.req("GET", "/api/state", host=host)
            self.assertEqual(st, 403, host)

    def test_page_and_static_with_csp(self):
        self.login()
        st, hd, body = self.req("GET", "/")
        self.assertEqual(st, 200)
        self.assertIn("script-src 'self'", hd["Content-Security-Policy"])
        self.assertIn("frame-ancestors 'none'", hd["Content-Security-Policy"])
        self.assertNotIn(b"<script>", body)  # no inline scripts
        for path, ctype in (("/app.js", "javascript"), ("/app.css", "text/css"), ("/icon.png", "image/png")):
            st, hd, _ = self.req("GET", path)
            self.assertEqual(st, 200, path)
            self.assertIn(ctype, hd["Content-Type"])
        st, _, _ = self.req("GET", "/../config/config.json")
        self.assertIn(st, (403, 404))

    # ------------------------------------------------------------- state ----
    def test_state_snapshot(self):
        self.login()
        st, _, raw = self.req("GET", "/api/state")
        s = json.loads(raw)
        self.assertEqual(s["state"], "connected")
        self.assertEqual(s["url"], "https://demo.example/mcp")
        self.assertEqual(s["code"], "ABCD-EFGH-JKLM")
        self.assertEqual((s["calls"], s["blocked"]), (2, 1))
        self.assertEqual(s["author"], AUTHOR)
        self.assertEqual(s["license"], "MIT")
        names = [a["name"] for a in s["activity"]]
        self.assertEqual(names[0], "auth.approved")  # newest first
        env = next(a for a in s["activity"] if a["name"] == "read_file")
        self.assertEqual(env["detail"], ".env")       # basename only, never the full path
        self.assertEqual(env["status"], "denied")
        self.assertNotIn("client_secret", raw.decode())

    def test_connect_setup_endpoint(self):
        self.assertEqual(self.req("GET", "/api/connect?lang=en", cookie=False)[0], 403)
        self.login()
        st, _, raw = self.req("GET", "/api/connect?lang=ar&ro=1")
        apps = json.loads(raw)["apps"]
        ids = [a["id"] for a in apps]
        for want in ("chatgpt", "claude", "claude-code", "claude-desktop", "gemini-cli", "cursor", "vscode", "codex"):
            self.assertIn(want, ids)
        claude = next(a for a in apps if a["id"] == "claude")
        self.assertEqual(claude["snippet"], "https://demo.example/mcp")
        cursor = next(a for a in apps if a["id"] == "cursor")
        self.assertIn("--read-only", cursor["snippet"])
        self.assertNotIn(self.sb.cfg["oauth"]["client_secret"], raw.decode())

    def test_activity_shows_client_name(self):
        self.app.state.on_event({"event": "tool.call", "tool": "server_info", "status": "ok", "client_name": "Claude"})
        self.login()
        s = json.loads(self.req("GET", "/api/state")[2])
        self.assertEqual(s["activity"][0]["client"], "Claude")

    def test_stdio_calls_from_other_processes_appear(self):
        from app.audit import AuditLog
        AuditLog(self.sb.cfg.log_dir).write("tool.call", tool="list_directory", status="ok", client="stdio:Cursor",
                                             client_name="Cursor", remote="stdio", args={"path": "C:\\x\\Desktop"})
        deadline = time.time() + 5
        while time.time() < deadline and not any(a.get("client") == "Cursor" for a in self.app.state.activity):
            time.sleep(0.2)
        self.assertTrue(any(a.get("client") == "Cursor" for a in self.app.state.activity))

    def test_credentials_only_with_session(self):
        self.login()
        st, _, raw = self.req("GET", "/api/credentials")
        self.assertEqual(json.loads(raw)["client_secret"], self.sb.cfg["oauth"]["client_secret"])

    # ----------------------------------------------------------- actions ----
    def test_post_needs_origin_cookie_and_json(self):
        self.login()
        st, _, _ = self.req("POST", "/api/revoke", {}, origin=False)
        self.assertEqual(st, 403)
        st, _, _ = self.req("POST", "/api/revoke", {}, headers={"Origin": "https://evil.example"})
        self.assertEqual(st, 403)
        st, _, _ = self.req("POST", "/api/revoke", {}, cookie=False)
        self.assertEqual(st, 403)
        st, _, _ = self.req("POST", "/api/revoke", None, headers={"Content-Type": "text/plain"})
        self.assertEqual(st, 403)
        self.assertFalse(self.app.runtime.revoked)
        st, _, _ = self.req("POST", "/api/revoke", {})
        self.assertEqual(st, 200)
        self.assertTrue(self.app.runtime.revoked)

    def test_prefs_and_tunnel_validated_and_saved(self):
        self.login()
        self.assertEqual(self.req("POST", "/api/prefs", {"language": "xx", "theme": "dark"})[0], 400)
        self.assertEqual(self.req("POST", "/api/prefs", {"language": "ar", "theme": "light"})[0], 200)
        saved = json.load(open(self.sb.cfg_path, encoding="utf-8"))
        self.assertEqual(saved["ui"], {"language": "ar", "theme": "light"})
        self.assertEqual(saved["oauth"]["client_secret"], self.sb.cfg["oauth"]["client_secret"])
        self.assertEqual(self.req("POST", "/api/tunnel", {"kind": "evil"})[0], 400)
        self.assertEqual(self.req("POST", "/api/tunnel", {"kind": "cloudflare-quick"})[0], 200)
        time.sleep(0.2)
        self.assertEqual(self.app.runtime.kind, "cloudflare-quick")
        self.assertEqual(self.req("POST", "/api/open", {"what": "C:\\Windows\\notepad.exe"})[0], 400)

    def test_closed_window_stops_server(self):
        self.app.HEARTBEAT_TIMEOUT = 1
        self.login()
        self.req("GET", "/api/state")       # one heartbeat, then silence (window closed)
        t0 = time.time()
        self.app.wait()
        self.assertLess(time.time() - t0, 6)
        self.assertTrue(self.app.runtime.stopped)

    def test_window_that_never_loads_stops_server(self):
        self.app.STARTUP_TIMEOUT = 1
        self.app.wait()
        self.assertTrue(self.app.runtime.stopped)

    def test_stop_shuts_everything(self):
        self.login()
        st, _, _ = self.req("POST", "/api/stop", {})
        self.assertEqual(st, 200)
        self.assertTrue(self.app.done.wait(5))
        self.assertTrue(self.app.runtime.stopped)
        self.assertTrue(self.app.state.stopped)


class LaunchTests(unittest.TestCase):
    def test_falls_back_to_tk_without_edge(self):
        sb = Sandbox()
        try:
            with mock.patch.object(webui, "find_edge", return_value=None), \
                    mock.patch("app.gui.main") as tk_main:
                webui.main(sb.cfg, None)
                tk_main.assert_called_once()
        finally:
            sb.close()

    def test_window_args_are_isolated(self):
        sb = Sandbox()
        app = webui.WebApp(sb.cfg, None, runtime_factory=FakeRuntime)
        try:
            with mock.patch.object(webui.subprocess, "Popen") as pop, \
                    mock.patch.object(webui.WebApp, "style_window"):
                app.open_window("msedge.exe")
                args = pop.call_args[0][0]
            self.assertTrue(any(a.startswith("--app=http://127.0.0.1:") for a in args))
            self.assertTrue(any(a.startswith("--user-data-dir=") and sb.cfg.state_dir in a for a in args))
            self.assertIn("--disable-extensions", args)
        finally:
            app.ui.server_close()
            sb.close()


class CreditTests(unittest.TestCase):
    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def test_credit_everywhere(self):
        lic = open(os.path.join(self.ROOT, "LICENSE"), encoding="utf-8").read()
        self.assertIn("MIT License", lic)
        self.assertIn(AUTHOR, lic)
        for name in ("README.md", "README-AR.md", os.path.join("docs", "GUIDE.md"), os.path.join("docs", "GUIDE-AR.md"),
                     os.path.join("app", "ui", "app.html")):
            self.assertIn(AUTHOR, open(os.path.join(self.ROOT, name), encoding="utf-8").read(), name)
        html_ = pages.error("en", "x")
        self.assertIn(AUTHOR, html_)
        self.assertIn(AUTHOR_URL, html_)

    def test_guides_link_each_other(self):
        en = open(os.path.join(self.ROOT, "docs", "GUIDE.md"), encoding="utf-8").read()
        ar = open(os.path.join(self.ROOT, "docs", "GUIDE-AR.md"), encoding="utf-8").read()
        self.assertIn('href="GUIDE-AR.md"', en[:600])
        self.assertIn('href="GUIDE.md"', ar[:600])
        # same 13 numbered sections in both
        import re
        self.assertEqual(len(re.findall(r"^## \d+\.", en, re.M)), len(re.findall(r"^## \d+\.", ar, re.M)))


if __name__ == "__main__":
    unittest.main()
