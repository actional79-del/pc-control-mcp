"""Test helpers: a throw-away tool home, config and a running server on a free port."""

import base64
import hashlib
import json
import os
import secrets
import shutil
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from app import config as config_mod  # noqa: E402
from app.server import PCControlServer  # noqa: E402


class Sandbox:
    """Temporary layout:  base/home (tool home, protected)  base/allowed  base/outside  base/secret"""

    def __init__(self, **overrides):
        self.base = os.path.realpath(tempfile.mkdtemp(prefix="pcc-test-"))
        self.home = os.path.join(self.base, "home")
        self.allowed = os.path.join(self.base, "allowed")
        self.outside = os.path.join(self.base, "outside")
        self.secret = os.path.join(self.base, "secret")
        for d in (self.home, self.allowed, self.outside, self.secret):
            os.makedirs(d)
        self.cfg_path = os.path.join(self.home, "config", "config.json")
        o = {"port": 0, "allowed_roots": [self.allowed], "denied_paths": [self.secret]}
        for k, v in overrides.items():
            if isinstance(v, dict) and isinstance(o.get(k), dict):
                o[k].update(v)
            else:
                o[k] = v
        config_mod.init_config(self.cfg_path, overrides=o)
        self.cfg = config_mod.load_config(self.cfg_path)
        self.server = None

    def grant(self, mode="full", seconds=3600, **scope):
        from app.permissions import Session
        return Session(self.cfg.state_dir).grant(mode, seconds, scope.get("folders"), scope.get("apps"))

    def start(self, screen=None, mode="full", approve=True):
        """mode: the permission session the test starts in. approve: answer of the fake owner (True/False/callable)."""
        if mode != "read":
            self.grant(mode)
        self.server = PCControlServer(self.cfg, screen=screen, quiet=True, show_code=False)
        self.approvals = []
        self.server.app.broker = FakeBroker(self.approvals, approve)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        return self

    def close(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        shutil.rmtree(self.base, ignore_errors=True)

    @property
    def token(self):
        return self.cfg["local_api_token"]

    # ------------------------------------------------------------ http ----
    def request(self, method, path, body=None, headers=None, form=None):
        data, h = None, dict(headers or {})
        if form is not None:
            data = urllib.parse.urlencode(form).encode()
            h.setdefault("Content-Type", "application/x-www-form-urlencoded")
        elif body is not None:
            data = json.dumps(body).encode()
            h.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(self.url + path, data=data, headers=h, method=method)
        opener = urllib.request.build_opener(_NoRedirect)
        try:
            with opener.open(req, timeout=60) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()

    def rpc(self, method, params=None, token=None, mid=1):
        msg = {"jsonrpc": "2.0", "id": mid, "method": method}
        if params is not None:
            msg["params"] = params
        tok = self.token if token is None else token
        h = {"Accept": "application/json, text/event-stream"}
        if tok:
            h["Authorization"] = "Bearer " + tok
        st, hd, raw = self.request("POST", "/mcp", body=msg, headers=h)
        return st, hd, (json.loads(raw) if raw else None)

    def call(self, name, args=None, token=None):
        st, _, d = self.rpc("tools/call", {"name": name, "arguments": args or {}}, token=token)
        assert st == 200, (st, d)
        return d["result"]


class FakeBroker:
    """Stands in for the PC owner: records each approval request and answers it."""

    def __init__(self, log, answer=True):
        self.log, self.answer = log, answer

    def request(self, kind, client, details, extra=None, cancel=None):
        self.log.append({"kind": kind, "client": client, "details": list(details)})
        return self.answer(kind, details) if callable(self.answer) else bool(self.answer)

    def ui_running(self):
        return False


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def pkce():
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def result_json(res):
    assert not res.get("isError"), res
    return res["structuredContent"]


def result_text(res):
    return "".join(c.get("text", "") for c in res["content"] if c["type"] == "text")
