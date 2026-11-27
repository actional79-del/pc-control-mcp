"""Multi-client support: stdio, legacy SSE, named local clients, Claude redirects, setup snippets."""

import hashlib
import http.client
import io
import json
import os
import threading
import time
import unittest

from helpers import Sandbox, pkce
from app import connect
from app.stdio import serve_stdio


def run_stdio(sb, messages, **kw):
    src = io.BytesIO(b"".join(json.dumps(m).encode() + b"\n" if not isinstance(m, bytes) else m for m in messages))
    out = io.BytesIO()
    serve_stdio(sb.cfg, None, stdin=src, stdout=out, **kw)
    return [json.loads(l) for l in out.getvalue().splitlines() if l.strip()]


INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}


class StdioTests(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox()
        self.sb.grant("full")

    def tearDown(self):
        self.sb.close()

    def test_full_session(self):
        out = run_stdio(self.sb, [
            INIT,
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "run_powershell",
                                                                          "arguments": {"command": "'hi from stdio'"}}},
            b"this is not json\n",
        ], name="Claude Desktop")
        self.assertEqual([o.get("id") for o in out], [1, 2, 3, None])
        self.assertEqual(out[0]["result"]["serverInfo"]["name"], "pc-control-mcp")
        self.assertIn("run_powershell", [t["name"] for t in out[1]["result"]["tools"]])
        self.assertIn("hi from stdio", out[2]["result"]["structuredContent"]["stdout"])
        self.assertEqual(out[3]["error"]["code"], -32700)
        log = open(os.path.join(self.sb.cfg.log_dir, os.listdir(self.sb.cfg.log_dir)[0]), encoding="utf-8").read()
        self.assertIn('"client_name": "Claude Desktop"', log)
        self.assertIn('"remote": "stdio"', log)
        self.assertEqual([f for f in os.listdir(self.sb.cfg.state_dir) if f.startswith("stdio-")], [])

    def test_read_only_client(self):
        out = run_stdio(self.sb, [
            INIT,
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "write_file", "arguments": {
                "path": os.path.join(self.sb.allowed, "x.txt"), "content": "x"}}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "server_info", "arguments": {}}},
        ], name="Gemini CLI", read_only=True)
        names = [t["name"] for t in out[1]["result"]["tools"]]
        self.assertNotIn("run_powershell", names)
        self.assertNotIn("write_file", names)
        self.assertTrue(out[2]["result"]["isError"])
        self.assertTrue(out[3]["result"]["structuredContent"]["read_only"])
        self.assertFalse(os.path.exists(os.path.join(self.sb.allowed, "x.txt")))

    def test_protected_paths_still_enforced(self):
        out = run_stdio(self.sb, [INIT, {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {
            "name": "read_file", "arguments": {"path": os.path.join(self.sb.allowed, ".ssh", "id_rsa")}}}])
        self.assertIn("DENIED", out[1]["result"]["content"][0]["text"])


class HttpClientsTests(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox().start()

    def tearDown(self):
        self.sb.close()

    def add_local_client(self, name, read_only):
        token = "tok-" + name.replace(" ", "") + "-" + "x" * 40
        d = json.load(open(self.sb.cfg_path, encoding="utf-8"))
        d.setdefault("local_clients", []).append({"name": name, "read_only": read_only,
                                                 "token_sha256": hashlib.sha256(token.encode()).hexdigest()})
        json.dump(d, open(self.sb.cfg_path, "w", encoding="utf-8"))
        time.sleep(0.05)
        os.utime(self.sb.cfg_path, None)
        return token

    def test_named_local_clients_and_read_only(self):
        full = self.add_local_client("Cursor", False)
        ro = self.add_local_client("Viewer", True)
        st, _, d = self.sb.rpc("tools/list", token=full)
        self.assertEqual(st, 200)
        self.assertIn("write_file", [t["name"] for t in d["result"]["tools"]])
        st, _, d = self.sb.rpc("tools/list", token=ro)
        self.assertNotIn("write_file", [t["name"] for t in d["result"]["tools"]])
        res = self.sb.call("write_file", {"path": os.path.join(self.sb.allowed, "y.txt"), "content": "y"}, token=ro)
        self.assertTrue(res["isError"])
        self.assertIn("read-only", res["content"][0]["text"])
        log = open(self.sb.server.audit.path_for_today(), encoding="utf-8").read()
        self.assertIn('"client_name": "Viewer"', log)
        self.assertNotIn(ro, log)

    def test_removed_client_loses_access(self):
        tok = self.add_local_client("Temp", False)
        self.assertEqual(self.sb.rpc("tools/list", token=tok)[0], 200)
        d = json.load(open(self.sb.cfg_path, encoding="utf-8"))
        d["local_clients"] = []
        json.dump(d, open(self.sb.cfg_path, "w", encoding="utf-8"))
        time.sleep(0.05)
        os.utime(self.sb.cfg_path, (time.time() + 5, time.time() + 5))
        self.assertEqual(self.sb.rpc("tools/list", token=tok)[0], 401)

    def test_claude_redirects_allowed(self):
        for uri in ("https://claude.ai/api/mcp/auth_callback", "http://localhost:3118/callback",
                    "http://127.0.0.1:50211/callback"):
            st, _, raw = self.sb.request("POST", "/register", body={"client_name": "Claude", "redirect_uris": [uri]})
            self.assertEqual(st, 201, (uri, raw))
        st, _, _ = self.sb.request("POST", "/register", body={"redirect_uris": ["https://claude.ai.evil.example/cb"]})
        self.assertEqual(st, 400)

    def test_dcr_client_name_shown_in_audit(self):
        st, _, raw = self.sb.request("POST", "/register", body={
            "client_name": "Claude", "redirect_uris": ["https://claude.ai/api/mcp/auth_callback"]})
        cid = json.loads(raw)["client_id"]
        self.assertEqual(self.sb.server.oauth.profile(cid)["name"], "Claude")

    # ------------------------------------------------------------------ SSE ----
    def sse_open(self, token):
        c = http.client.HTTPConnection("127.0.0.1", self.sb.server.server_port, timeout=10)
        c.request("GET", "/sse", headers={"Authorization": "Bearer " + token, "Accept": "text/event-stream"})
        r = c.getresponse()
        return c, r

    @staticmethod
    def read_event(r):
        ev, data = None, None
        while True:
            line = r.fp.readline().decode().rstrip("\r\n")
            if line.startswith(":"):
                continue
            if line.startswith("event:"):
                ev = line[6:].strip()
            elif line.startswith("data:"):
                data = line[5:].strip()
            elif line == "" and ev:
                return ev, data

    def test_sse_round_trip(self):
        c, r = self.sse_open(self.sb.token)
        self.assertEqual(r.status, 200)
        self.assertIn("text/event-stream", r.getheader("Content-Type"))
        ev, endpoint = self.read_event(r)
        self.assertEqual(ev, "endpoint")
        self.assertTrue(endpoint.startswith("/messages?session_id="))
        st, _, _ = self.sb.request("POST", endpoint, body=INIT, headers={"Authorization": "Bearer " + self.sb.token})
        self.assertEqual(st, 202)
        ev, data = self.read_event(r)
        self.assertEqual(ev, "message")
        self.assertEqual(json.loads(data)["result"]["serverInfo"]["name"], "pc-control-mcp")
        # another client cannot post into this session
        other = self.add_local_client("Other", False)
        st, _, _ = self.sb.request("POST", endpoint, body=INIT, headers={"Authorization": "Bearer " + other})
        self.assertEqual(st, 404)
        c.close()

    def test_sse_requires_auth(self):
        c, r = self.sse_open("wrong-token")
        self.assertEqual(r.status, 401)
        self.assertIn("resource_metadata", r.getheader("WWW-Authenticate"))
        c.close()
        st, _, _ = self.sb.request("POST", "/messages?session_id=nope", body=INIT,
                                   headers={"Authorization": "Bearer " + self.sb.token})
        self.assertEqual(st, 404)


class ConnectSnippetTests(unittest.TestCase):
    def test_every_app_has_valid_setup(self):
        import re
        for lang in ("en", "ar"):
            for ro in (False, True):
                items = connect.build(lang, ro, "https://demo.example")
                self.assertEqual(len(items), len(connect.APPS))
                for it in items:
                    self.assertTrue(it["steps"], it["id"])
                    sn = it["snippet"]
                    if it["language"] == "json":
                        data = json.loads(sn)
                        entry = (data.get("mcpServers") or data.get("servers"))["pc-control"]
                        self.assertTrue(entry["command"].lower().endswith("python.exe"))
                        self.assertEqual(entry["args"][1], "stdio")
                        self.assertEqual("--read-only" in entry["args"], ro)
                    elif it["language"] == "toml":
                        self.assertIn("[mcp_servers.pc-control]", sn)
                        self.assertEqual("'--read-only'" in sn, ro)
                    elif it["language"] == "url":
                        self.assertEqual(sn, "https://demo.example/mcp")
                    else:
                        self.assertIn("stdio", sn)
                if lang == "ar":
                    for it in items:
                        for step in it["steps"]:
                            self.assertTrue(re.search(r"[؀-ۿ]", step), step)

    def test_remote_without_tunnel_has_no_url(self):
        item = next(i for i in connect.build("en") if i["id"] == "chatgpt")
        self.assertEqual(item["snippet"], "")

    def test_python_exe_never_pythonw(self):
        self.assertFalse(connect.python_exe().lower().endswith("pythonw.exe"))


if __name__ == "__main__":
    unittest.main()
