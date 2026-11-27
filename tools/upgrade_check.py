"""Upgrade check: a connection made with an OLD build keeps working after the update and sees the NEW tools.

    python tools/upgrade_check.py --old <folder of the old build> [--new <folder, default: this one>]

1. The old build runs with a throw-away configuration. An AI app connects the way ChatGPT does: dynamic client
   registration, OAuth with PKCE, the owner's approval code. The token is kept, like ChatGPT keeps it.
2. The old server stops. The new build starts on the SAME configuration (as after an update).
3. With the old token: tools/list, server_info (tool count and list version), input_sequence, and a search page
   continued with its cursor. A second, brand-new connection is made to the new build and compared.
Nothing of the owner's own setup is used. Prints a JSON report.
"""

import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REDIRECT = "https://chatgpt.com/connector_platform_oauth_redirect"

SERVER = r'''
import json, sys, threading, time
sys.path.insert(0, sys.argv[1])
from app import config
from app.server import PCControlServer
cfg = config.load_config(sys.argv[2])
if sys.argv[3] == "grant":
    from app.permissions import Session
    Session(cfg.state_dir).grant("full", 3600, [], [])
from app import tools_screen
s = PCControlServer(cfg, screen=tools_screen, quiet=True, show_code=False)
threading.Thread(target=s.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()
print(json.dumps({"port": s.server_port, "code": s.oauth.approval_code}), flush=True)
sys.stdin.readline()
s.shutdown(); s.server_close()
'''


class Srv:
    def __init__(self, build, cfg_path, grant=False):
        self.p = subprocess.Popen([sys.executable, "-c", SERVER, build, cfg_path, "grant" if grant else "-"],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        info = json.loads(self.p.stdout.readline())
        self.url, self.code = f"http://127.0.0.1:{info['port']}", info["code"]

    def stop(self):
        try:
            self.p.stdin.write(b"\n")
            self.p.stdin.flush()
            self.p.wait(10)
        except Exception:
            self.p.kill()


def http(method, url, body=None, form=None, headers=None):
    h = dict(headers or {})
    data = None
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        h["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    op = urllib.request.build_opener(NoRedirect)
    try:
        with op.open(urllib.request.Request(url, data, h, method=method), timeout=30) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def connect(srv):
    """Like ChatGPT: register, authorize with PKCE, the owner types the approval code, exchange the code."""
    st, _, raw = http("POST", srv.url + "/register", body={"client_name": "ChatGPT (upgrade check)",
                                                          "redirect_uris": [REDIRECT],
                                                          "token_endpoint_auth_method": "none"})
    assert st in (200, 201), raw
    client_id = json.loads(raw)["client_id"]
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    q = {"response_type": "code", "client_id": client_id, "redirect_uri": REDIRECT, "code_challenge": challenge,
         "code_challenge_method": "S256", "state": "s1", "scope": "pc"}
    st, _, page = http("GET", srv.url + "/authorize?" + urllib.parse.urlencode(q))
    req_id = re.search(r'name="req_id" value="([^"]+)"', page.decode()).group(1)
    st, hd, _ = http("POST", srv.url + "/authorize", form={"req_id": req_id, "approval_code": srv.code,
                                                           "decision": "approve"})
    loc = hd.get("Location") or hd.get("location")
    code = urllib.parse.parse_qs(urllib.parse.urlsplit(loc).query)["code"][0]
    st, _, raw = http("POST", srv.url + "/token", form={"grant_type": "authorization_code", "code": code,
                                                        "redirect_uri": REDIRECT, "code_verifier": verifier,
                                                        "client_id": client_id})
    assert st == 200, raw
    return json.loads(raw)["access_token"]


def rpc(srv, token, method, params=None, mid=1):
    st, _, raw = http("POST", srv.url + "/mcp", body={"jsonrpc": "2.0", "id": mid, "method": method,
                                                     "params": params or {}},
                      headers={"Authorization": "Bearer " + token, "Accept": "application/json, text/event-stream"})
    assert st == 200, (st, raw[:200])
    return json.loads(raw)


def call(srv, token, name, args):
    return rpc(srv, token, "tools/call", {"name": name, "arguments": args})["result"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--old", required=True)
    ap.add_argument("--new", default=os.path.dirname(HERE))
    a = ap.parse_args()
    work = tempfile.mkdtemp(prefix="pcc-upgrade-", dir="C:\\PCC-E2E" if os.path.isdir("C:\\PCC-E2E") else None)
    folder = os.path.join(work, "Desk")
    os.makedirs(os.path.join(folder, "deep", "deeper"))
    for i in range(30):
        open(os.path.join(folder, "deep", "deeper", f"r{i:02d}.txt"), "w").close()
    cfg_path = os.path.join(work, "home", "config", "config.json")
    subprocess.check_call([sys.executable, "-c",
                           "import sys; sys.path.insert(0, sys.argv[1]); from app import config;"
                           "config.init_config(sys.argv[2], overrides={'port': 0, 'allowed_roots': [sys.argv[3]],"
                           "'tunnel': 'none'})", a.old, cfg_path, folder])
    rep = {}
    old = Srv(a.old, cfg_path)
    try:
        token = connect(old)
        init = rpc(old, token, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                              "clientInfo": {"name": "upgrade-check", "version": "1"}})
        tools = [t["name"] for t in rpc(old, token, "tools/list")["result"]["tools"]]
        rep["old"] = {"version": init["result"]["serverInfo"]["version"], "tools": len(tools)}
    finally:
        old.stop()
    new = Srv(a.new, cfg_path, grant=True)
    try:
        init = rpc(new, token, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                              "clientInfo": {"name": "upgrade-check", "version": "1"}})
        tools = [t["name"] for t in rpc(new, token, "tools/list")["result"]["tools"]]
        info = call(new, token, "server_info", {})["structuredContent"]
        seq = call(new, token, "input_sequence", {"steps": [{"action": "wait", "ms": 10}]})
        p1 = call(new, token, "search_files", {"path": folder, "name_pattern": "*.txt", "max_results": 10})["structuredContent"]
        p2 = call(new, token, "search_files", {"cursor": p1.get("cursor", "")})["structuredContent"] if p1.get("cursor") else {}
        fresh = connect(new)
        fresh_tools = [t["name"] for t in rpc(new, fresh, "tools/list")["result"]["tools"]]
        rep["after_update_same_token"] = {
            "version": init["result"]["serverInfo"]["version"], "tools": len(tools),
            "has_input_sequence": "input_sequence" in tools,
            "server_info_tools": info.get("tools", {}).get("count"), "list_version": info.get("tools", {}).get("list_version"),
            "input_sequence_ok": not seq.get("isError"),
            "search_page1": len(p1.get("results", [])), "search_page2": len(p2.get("results", [])),
            "search_cursor_continued": bool(p2) and p2.get("page") == 2,
            "no_duplicates": len({r["file"] for r in p1.get("results", []) + p2.get("results", [])})
                             == len(p1.get("results", [])) + len(p2.get("results", []))}
        rep["new_connection"] = {"tools": len(fresh_tools), "same_list": fresh_tools == tools}
    finally:
        new.stop()
        shutil.rmtree(work, ignore_errors=True)
    rep["conclusion"] = ("the server sends the full new list to old and new connections; a shorter list in an AI app "
                         "is that app's own saved copy") if rep["after_update_same_token"]["tools"] == rep[
                             "new_connection"]["tools"] else "MISMATCH"
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
