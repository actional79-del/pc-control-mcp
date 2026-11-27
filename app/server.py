"""HTTP server: MCP Streamable HTTP endpoint (/mcp) plus OAuth endpoints.

Listens on 127.0.0.1 only. Web AI apps reach it through an HTTPS tunnel.
"""

import base64
import datetime
import json
import os
import queue
import sys
import threading
import urllib.parse
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import VERSION, pages
from .timing import TimingLog
from .audit import AuditLog
from .approvals import Broker
from .control import Abort
from .mcp import McpApp
from .permissions import Session
from .oauth import OAuthError, OAuthStore
from .pathpolicy import PathPolicy


def _banner_code(code):
    line = "=" * 60
    print(f"\n{line}\n  رمز الموافقة / APPROVAL CODE:   {code}\n"
          f"  (اكتبه في صفحة الموافقة عند ربط تطبيق ذكاء اصطناعي — لا تشاركه)\n{line}\n", flush=True)


class PCControlServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, cfg, screen=None, quiet=False, show_code=True):
        self.cfg = cfg
        self.quiet = quiet
        self.audit = AuditLog(cfg.log_dir, cfg["audit"].get("max_arg_chars", 2000))
        self.policy = PathPolicy.from_config(cfg)
        self.oauth = OAuthStore(cfg, self.audit, on_new_code=_banner_code if show_code else None)
        self.session = Session(cfg.state_dir)
        self.broker = Broker(cfg.state_dir, self.audit, int(cfg.get("approval_timeout_sec", 90)))
        self.abort = Abort(self.session)
        self.app = McpApp(cfg, self.policy, self.audit, screen, profile=self.oauth.profile,
                          session=self.session, broker=self.broker, abort=self.abort)
        self.sessions = set()
        self.sse_sessions = {}
        self.sse_lock = threading.Lock()
        self.closing = threading.Event()
        self.public_url_file = os.path.join(cfg.state_dir, "public_url.txt")
        super().__init__((cfg["host"], int(cfg["port"])), Handler)

    def handle_error(self, request, client_address):
        import sys as _sys
        if isinstance(_sys.exc_info()[1], (ConnectionError, TimeoutError)):
            return  # clients dropping keep-alive / SSE connections is normal
        super().handle_error(request, client_address)

    def server_close(self):
        self.closing.set()
        with self.sse_lock:
            for sess in self.sse_sessions.values():
                sess["queue"].put(None)
        super().server_close()

    def shutdown(self):
        self.closing.set()
        with self.sse_lock:
            for sess in self.sse_sessions.values():
                sess["queue"].put(None)
        super().shutdown()

    def public_base(self, headers):
        url = (self.cfg.get("public_url") or "").strip()
        if not url and os.path.exists(self.public_url_file):
            try:
                with open(self.public_url_file, "r", encoding="utf-8") as f:
                    url = f.read().strip()
            except OSError:
                url = ""
        if url:
            return url.rstrip("/")
        host = headers.get("X-Forwarded-Host") or headers.get("Host") or f"127.0.0.1:{self.server_port}"
        host = host.split(",")[0].strip()
        proto = (headers.get("X-Forwarded-Proto") or "").split(",")[0].strip()
        if not proto:
            proto = "http" if host.startswith(("127.0.0.1", "localhost", "[::1]")) else "https"
        return f"{proto}://{host}"


class Handler(BaseHTTPRequestHandler):
    server_version = "PC-Control-MCP/" + VERSION
    sys_version = ""
    protocol_version = "HTTP/1.1"

    # ---------------------------------------------------------- helpers ----
    def log_message(self, fmt, *args):
        if not self.server.quiet:
            sys.stderr.write("%s %s\n" % (datetime.datetime.now().strftime("%H:%M:%S"), fmt % args))

    @property
    def remote(self):
        return (self.headers.get("CF-Connecting-IP") or self.headers.get("X-Forwarded-For", "").split(",")[0].strip()
                or self.client_address[0])

    def _send(self, status, body=b"", ctype="application/json", headers=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith(("text/", "application/json")) else ""))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)
        return len(body)

    def _read_body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n < 0 or n > int(self.server.cfg.get("max_request_bytes", 12 * 1024 * 1024)):
            self._send(413, {"error": "request too large"})
            return None
        return self.rfile.read(n) if n else b""

    def _form(self, raw):
        ctype = (self.headers.get("Content-Type") or "").lower()
        if "application/json" in ctype:
            try:
                d = json.loads(raw.decode("utf-8") or "{}")
                return {k: str(v) for k, v in d.items()} if isinstance(d, dict) else {}
            except ValueError:
                return {}
        return {k: v[0] for k, v in urllib.parse.parse_qs(raw.decode("utf-8", "replace")).items()}

    def _basic_auth(self):
        h = self.headers.get("Authorization") or ""
        if h.lower().startswith("basic "):
            try:
                cid, _, sec = base64.b64decode(h[6:]).decode("utf-8").partition(":")
                return urllib.parse.unquote(cid), urllib.parse.unquote(sec)
            except (ValueError, UnicodeDecodeError):
                return None
        return None

    def _html(self, status, page):
        self._send(status, page, "text/html", headers={"Content-Security-Policy": pages.CSP})

    def _html_error(self, e, lang=""):
        lang = pages.pick_lang(lang, self.headers.get("Accept-Language", ""))
        self._html(e.status, pages.error(lang, e.description or e.error))

    def _oauth_error(self, e):
        self._send(e.status, {"error": e.error, "error_description": e.description})

    def _unauthorized(self, why):
        base = self.server.public_base(self.headers)
        self.server.audit.write("auth.rejected", remote=self.remote, path=self.path, reason=why)
        self._send(401, {"error": "invalid_token", "error_description": why}, headers={
            "WWW-Authenticate": f'Bearer realm="pc-control", error="invalid_token", '
                                f'resource_metadata="{base}/.well-known/oauth-protected-resource"'})

    def _bearer_client(self):
        h = self.headers.get("Authorization") or ""
        if not h.lower().startswith("bearer "):
            return None, "missing bearer token"
        cid = self.server.oauth.check_bearer(h[7:].strip())
        return (cid, None) if cid else (None, "token invalid or expired")

    # ------------------------------------------------------------ routes ----
    def do_HEAD(self):
        self.do_GET()

    def do_OPTIONS(self):
        self._send(204, b"", headers={"Allow": "GET, POST, DELETE, OPTIONS"})

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        path = url.path.rstrip("/") or "/"
        base = self.server.public_base(self.headers)
        if path.startswith("/.well-known/oauth-protected-resource"):
            return self._send(200, self.server.oauth.resource_metadata(base))
        if path in ("/.well-known/oauth-authorization-server", "/.well-known/openid-configuration") or \
                path.startswith("/.well-known/oauth-authorization-server/"):
            return self._send(200, self.server.oauth.as_metadata(base))
        if path == "/authorize":
            q = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
            oauth = self.server.oauth
            try:
                if "req" in q:
                    req_id, pending = q["req"], oauth.get_pending(q["req"], q.get("lang", ""))
                else:
                    req_id, pending = oauth.start_authorize(q, self.headers.get("Accept-Language", ""))
            except OAuthError as e:
                return self._html_error(e, q.get("lang", ""))
            return self._html(200, oauth.consent_page(req_id, pending))
        if path == "/healthz":
            return self._send(200, {"ok": True, "version": VERSION})
        if path == "/mcp":
            cid, why = self._bearer_client()
            if not cid:
                return self._unauthorized(why)
            # No server-initiated stream is offered.
            return self._send(405, {"error": "use POST"}, headers={"Allow": "POST, DELETE"})
        if path == "/sse":
            return self._sse_stream()
        if path == "/":
            return self._send(200, "PC Control MCP. Endpoints: /mcp (Streamable HTTP), /sse (legacy SSE)", "text/plain")
        return self._send(404, {"error": "not found"})

    # ---------------------------------------------------- legacy SSE transport (2024-11-05) ----
    def _sse_stream(self):
        """GET /sse: event stream; the first event names the URL for POSTing messages."""
        cid, why = self._bearer_client()
        if not cid:
            return self._unauthorized(why)
        srv = self.server
        with srv.sse_lock:
            if len(srv.sse_sessions) >= 20:
                return self._send(429, {"error": "too many SSE sessions"})
            sid = uuid.uuid4().hex
            q = queue.Queue()
            srv.sse_sessions[sid] = {"client": cid, "queue": q}
        srv.audit.write("mcp.sse_open", client=cid, remote=self.remote)
        self.close_connection = True
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Accel-Buffering", "no")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(f"event: endpoint\ndata: /messages?session_id={sid}\n\n".encode())
            self.wfile.flush()
            while not srv.closing.is_set():
                try:
                    msg = q.get(timeout=10)
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                    continue
                if msg is None:
                    break
                data = json.dumps(msg, ensure_ascii=False)
                self.wfile.write(f"event: message\ndata: {data}\n\n".encode("utf-8"))
                self.wfile.flush()
        except (OSError, ValueError):
            pass
        finally:
            with srv.sse_lock:
                srv.sse_sessions.pop(sid, None)

    def _sse_message(self, raw):
        """POST /messages?session_id=...: handle one message, answer on that session's stream."""
        cid, why = self._bearer_client()
        if not cid:
            return self._unauthorized(why)
        sid = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("session_id", [""])[0]
        with self.server.sse_lock:
            sess = self.server.sse_sessions.get(sid)
        if not sess or sess["client"] != cid:  # a session belongs to the client that opened it
            return self._send(404, {"error": "unknown session"})
        try:
            msg = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return self._send(400, {"error": "parse error"})
        msgs = msg if isinstance(msg, list) else [msg]
        for m in msgs[:50]:
            rec = TimingLog.new("sse", getattr(self, "_t_req", None), len(raw))
            resp = self.server.app.handle(m, cid, self.remote, rec=rec)
            if resp is not None:
                sess["queue"].put(resp)
                self.server.app.finish_timing(0, None, rec)
        return self._send(202, b"Accepted", "text/plain")

    def do_DELETE(self):
        path = urllib.parse.urlsplit(self.path).path.rstrip("/")
        if path == "/mcp":
            cid, why = self._bearer_client()
            if not cid:
                return self._unauthorized(why)
            self.server.sessions.discard(self.headers.get("Mcp-Session-Id"))
            return self._send(204, b"")
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        self._t_req = time.perf_counter()
        path = urllib.parse.urlsplit(self.path).path.rstrip("/")
        raw = self._read_body()
        if raw is None:
            return
        oauth = self.server.oauth
        try:
            if path == "/register":
                try:
                    body = json.loads(raw.decode("utf-8") or "{}")
                except ValueError:
                    raise OAuthError("invalid_client_metadata", "JSON body required")
                return self._send(201, oauth.register(body if isinstance(body, dict) else {}))
            if path == "/authorize":
                form = self._form(raw)
                try:
                    redirect, again = oauth.finish_authorize(form)
                except OAuthError as e:
                    return self._html_error(e, form.get("lang", ""))
                if redirect:
                    return self._send(302, b"", headers={"Location": redirect})
                return self._html(200, oauth.consent_page(*again))
            if path == "/token":
                return self._send(200, oauth.token(self._form(raw), self._basic_auth()))
            if path == "/revoke":
                oauth.revoke(self._form(raw).get("token", ""))
                return self._send(200, {})
        except OAuthError as e:
            return self._oauth_error(e)
        if path == "/mcp":
            return self._mcp(raw)
        if path == "/messages":
            return self._sse_message(raw)
        return self._send(404, {"error": "not found"})

    def _mcp(self, raw):
        cid, why = self._bearer_client()
        if not cid:
            return self._unauthorized(why)
        origin = self.headers.get("Origin")
        if origin and not origin.startswith(("https://chatgpt.com", "https://chat.openai.com",
                                             "http://127.0.0.1", "http://localhost")):
            self.server.audit.write("mcp.origin_refused", origin=origin, remote=self.remote)
            return self._send(403, {"error": "origin not allowed"})
        try:
            msg = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return self._send(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
        app = self.server.app
        headers = {}
        if isinstance(msg, list):
            out = [r for r in (app.handle(m, cid, self.remote) for m in msg[:50]) if r is not None]
            if not out:
                return self._send(202, b"")
            return self._send(200, out)
        if isinstance(msg, dict) and msg.get("method") == "initialize":
            sid = uuid.uuid4().hex
            self.server.sessions.add(sid)
            headers["Mcp-Session-Id"] = sid
        rec = TimingLog.new("http", getattr(self, "_t_req", None), len(raw))
        resp = app.handle(msg, cid, self.remote, rec=rec)
        if resp is None:
            return self._send(202, b"")
        started = time.perf_counter()
        n = self._send(200, resp, headers=headers)
        app.finish_timing(n, started, rec)
        return n


def keep_awake(session, stop, interval=5):
    """While control is granted, ask Windows not to sleep (the screen may still turn off). Released at read-only."""
    import ctypes
    ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
    k32 = ctypes.windll.kernel32
    on = False
    while not stop.is_set():
        want = session.read()["mode"] != "read"
        if want != on:
            k32.SetThreadExecutionState(ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if want else 0))
            on = want
        stop.wait(interval)
    k32.SetThreadExecutionState(ES_CONTINUOUS)


def serve(cfg, screen=None, quiet=False, show_code=True):
    srv = PCControlServer(cfg, screen=screen, quiet=quiet, show_code=show_code)
    return srv


def write_pid(cfg):
    with open(os.path.join(cfg.state_dir, "server.pid"), "w") as f:
        f.write(str(os.getpid()))


def run_forever(cfg, screen):
    srv = serve(cfg, screen)
    write_pid(cfg)
    srv.audit.write("server.start", version=VERSION, port=cfg["port"], read_only=cfg.read_only)
    mode = "قراءة فقط / READ-ONLY" if cfg.read_only else "كامل / FULL"
    print(f"PC Control MCP {VERSION} — http://{cfg['host']}:{srv.server_port}/mcp — الوضع: {mode}", flush=True)
    print("الإيقاف: أغلق هذه النافذة أو Ctrl+C أو اختصار STOP على سطح المكتب.", flush=True)
    stop = threading.Event()
    if cfg.get("keep_awake_while_control", True):
        threading.Thread(target=keep_awake, args=(srv.session, stop), daemon=True).start()
    try:
        srv.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        srv.audit.write("server.stop")
        srv.server_close()
