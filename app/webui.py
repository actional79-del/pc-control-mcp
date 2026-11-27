"""Desktop status app as a local web page in an Edge app window.

Security of the control page (it can stop the server and reveal the client secret):
* its own HTTP server on 127.0.0.1 and a random port, separate from the MCP port
  (the tunnel only forwards the MCP port, so this page is never public);
* a one-time session token in the launch URL, exchanged for an HttpOnly,
  SameSite=Strict cookie and then removed from the address bar;
* the Host header must be exactly 127.0.0.1:<port> (blocks DNS rebinding);
* state-changing requests are POST with a matching Origin and a JSON body;
* strict Content-Security-Policy: same-origin scripts and styles only.
If Microsoft Edge is not available, the Tk status window is used instead.
"""

import collections
import hmac
import json
import mimetypes
import os
import sys
import secrets
import shutil
import subprocess
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import AUTHOR, AUTHOR_URL, COPYRIGHT, LICENSE_NAME, VERSION, config as config_mod, i18n
from .approvals import Broker, heartbeat
from .control import Hotkey, release_all
from .permissions import DURATIONS, Session
from .runtime import Runtime

HERE = os.path.dirname(os.path.abspath(__file__))
UI_DIR = os.path.join(HERE, "ui")
ASSETS = os.path.join(os.path.dirname(HERE), "assets")
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
       "font-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
STATIC = {
    "/": ("app.html", UI_DIR), "/app.css": ("app.css", UI_DIR), "/app.js": ("app.js", UI_DIR),
    "/icon.png": ("icon.png", ASSETS), "/favicon.ico": ("icon.ico", ASSETS),
}
TUNNELS = ["none", "cloudflare-quick", "cloudflare-named", "ngrok"]


def _short(rec):
    """One short, non-secret detail for the activity feed."""
    a = rec.get("args") or {}
    for k in ("path", "command", "keys", "name_filter", "pid"):
        if k in a and a[k] not in (None, ""):
            v = str(a[k])
            if k == "path":
                v = os.path.basename(v.rstrip("\\/")) or v
            return v[:60]
    if "text" in a:
        return str(a["text"])[:40]
    return ""



STARTUP_LNK = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs", "Startup",
                           "PC Control MCP.lnk")


def autostart_on():
    return os.path.exists(STARTUP_LNK)


def set_autostart(on, home):
    """A shortcut in the user's Startup folder (no admin rights, no registry): the app starts when you sign in."""
    if not on:
        if os.path.exists(STARTUP_LNK):
            os.remove(STARTUP_LNK)
        return False
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(pyw):
        pyw = sys.executable
    ps = ("$s = New-Object -ComObject WScript.Shell; $l = $s.CreateShortcut($env:PCC_LNK); "
          "$l.TargetPath = $env:PCC_TARGET; $l.Arguments = $env:PCC_ARGS; $l.WorkingDirectory = $env:PCC_HOME; "
          "$l.Description = 'PC Control MCP'; $l.Save()")
    env = dict(os.environ, PCC_LNK=STARTUP_LNK, PCC_TARGET=pyw,
               PCC_ARGS='"' + os.path.join(home, "pcctl.py") + '" gui --background',
               PCC_HOME=home)
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], env=env,
                       capture_output=True, timeout=30, creationflags=0x08000000)
    if r.returncode != 0 or not os.path.exists(STARTUP_LNK):
        raise OSError("could not create the Startup shortcut")
    return True


class AppState:
    """Thread-safe snapshot of everything the page shows."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.lock = threading.Lock()
        self.url = ""
        self.code = ""
        self.tunnel = "starting"
        self.detail = ""
        self.calls = self.blocked = 0
        self.activity = collections.deque(maxlen=200)
        self.seq = 0
        self.stopped = False
        self.last_poll = 0.0
        self.clients = {}      # name -> {transport, last_seen, calls, denied}
        self.flash = None      # one-shot notice for the page (e.g. emergency stop)

    def on_url(self, u):
        with self.lock:
            self.url = u + "/mcp"

    def on_code(self, c):
        with self.lock:
            self.code = c

    def on_tunnel(self, s, d):
        with self.lock:
            self.tunnel, self.detail = s, d
            if s != "connected":
                self.url = ""

    def _track(self, rec):
        name = rec.get("client_name")
        if not name:
            return
        with self.lock:
            c = self.clients.setdefault(name, {"name": name, "calls": 0, "denied": 0, "transport": "", "last_seen": 0})
            c["last_seen"] = time.time()
            c["transport"] = "local (stdio)" if rec.get("remote") == "stdio" else ("this PC" if rec.get("remote") in (
                "127.0.0.1", "::1") else "remote (tunnel)")
            if rec.get("event") == "tool.call":
                c["calls"] += 1
                if rec.get("status") == "denied":
                    c["denied"] += 1
            if rec.get("event") == "stdio.stop":
                c["ended"] = True
            elif rec.get("event") in ("tool.call", "stdio.start", "mcp.initialize"):
                c.pop("ended", None)

    def on_event(self, rec):
        self._track(rec)
        ev = rec.get("event", "")
        item = None
        if ev == "tool.call":
            status = rec.get("status")
            with self.lock:
                self.calls += 1
                if status == "denied":
                    self.blocked += 1
            item = {"kind": "tool", "name": rec.get("tool"), "status": status, "detail": _short(rec),
                    "client": rec.get("client_name") or ""}
        elif ev in ("auth.approved", "auth.approval_code_wrong", "auth.rejected", "auth.revoke_all",
                    "mcp.initialize", "auth.token_issued", "auth.denied_by_user"):
            bad = ev in ("auth.approval_code_wrong", "auth.rejected", "auth.denied_by_user")
            item = {"kind": "auth", "name": ev, "status": "denied" if bad else "ok", "detail": rec.get("remote", ""),
                    "client": rec.get("client_name") or ""}
        if item:
            with self.lock:
                self.seq += 1
                item.update(id=self.seq, t=time.strftime("%H:%M:%S"))
                self.activity.appendleft(item)

    def snapshot(self, local_url="", session=None, approvals=None, hotkey=None):
        c = self.cfg
        ui = c.get("ui") or {}
        lang, theme = i18n.resolve(ui.get("language", "auto"), ui.get("theme", "auto"))
        with self.lock:
            return {
                "version": VERSION, "author": AUTHOR, "author_url": AUTHOR_URL, "copyright": COPYRIGHT,
                "license": LICENSE_NAME, "state": "stopped" if self.stopped else self.tunnel,
                "detail": self.detail, "url": self.url, "local_url": (local_url + "/mcp") if local_url else "",
                "code": self.code, "read_only": c.read_only, "calls": self.calls, "blocked": self.blocked,
                "activity": list(self.activity)[:60], "tunnel_kind": c["tunnel"], "tunnels": TUNNELS,
                "lang": lang, "theme": theme, "ui_pref": {"language": ui.get("language", "auto"),
                                                         "theme": ui.get("theme", "auto")},
                "permission": {k: session[k] for k in ("mode", "remaining_sec", "scope", "clipboard", "blocked_clients",
                                                       "expires_at", "until_revoked") if session and k in session} if session else None,
                "approvals": approvals or [], "hotkey": hotkey or {},
                "clients": sorted(self.clients.values(), key=lambda c: -c["last_seen"])[:20],
                "flash": self.flash, "durations": list(DURATIONS), "autostart": autostart_on(),
                "features": {"shell": bool(c.get("enable_shell")) and not c.read_only,
                             "input": bool(c.get("enable_input")) and not c.read_only,
                             "screenshot": bool(c.get("enable_screenshot"))},
            }


class UIServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, app):
        self.app = app
        self.token = secrets.token_urlsafe(32)
        super().__init__(("127.0.0.1", 0), UIHandler)
        self.host_ok = {f"127.0.0.1:{self.server_port}"}

    def handle_error(self, request, client_address):
        pass  # the browser closing keep-alive sockets is normal; never print tracebacks

    @property
    def launch_url(self):
        return f"http://127.0.0.1:{self.server_port}/?k={self.token}"


class UIHandler(BaseHTTPRequestHandler):
    server_version = "PCC-UI"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    # ---------------------------------------------------------- helpers ----
    def _send(self, status, body=b"", ctype="application/json", headers=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CSP)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _host_ok(self):
        return (self.headers.get("Host") or "") in self.server.host_ok

    def _cookie_ok(self):
        raw = self.headers.get("Cookie") or ""
        for part in raw.split(";"):
            k, _, v = part.strip().partition("=")
            if k == "pcc_ui" and hmac.compare_digest(v.encode(), self.server.token.encode()):
                return True
        return False

    def _deny(self, why="forbidden"):
        self._send(403, {"error": why})

    # ------------------------------------------------------------ routes ----
    def do_GET(self):
        if not self._host_ok():
            return self._deny("bad host")
        url = urllib.parse.urlsplit(self.path)
        q = urllib.parse.parse_qs(url.query)
        if url.path == "/" and "k" in q:
            if hmac.compare_digest(q["k"][0].encode(), self.server.token.encode()):
                return self._send(303, b"", headers={
                    "Location": "/",
                    "Set-Cookie": f"pcc_ui={self.server.token}; HttpOnly; SameSite=Strict; Path=/"})
            return self._deny("bad token")
        if not self._cookie_ok():
            if url.path == "/":
                return self._send(403, "<h3>Open PC Control MCP from its desktop shortcut.</h3>",
                                  "text/html; charset=utf-8")
            return self._deny("no session")
        if url.path in STATIC:
            name, folder = STATIC[url.path]
            with open(os.path.join(folder, name), "rb") as f:
                data = f.read()
            ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype.endswith("javascript"):
                ctype += "; charset=utf-8"
            return self._send(200, data, ctype)
        app = self.server.app
        if url.path == "/api/state":
            app.state.last_poll = time.time()
            return self._send(200, app.state.snapshot(app.local_url(), app.session.read(), app.broker.pending(),
                                                      app.hotkey_info()))
        if url.path == "/api/apps":
            from . import tools_desktop as desk
            names = sorted({w["process"].lower() for w in desk.list_windows()["windows"] if w["process"]})
            return self._send(200, {"apps": names})
        if url.path == "/api/connect":
            from . import connect
            lang = q.get("lang", ["en"])[0]
            ro = q.get("ro", ["0"])[0] == "1"
            pub = app.state.url[:-4] if app.state.url.endswith("/mcp") else ""
            return self._send(200, {"apps": connect.build(lang if lang in ("en", "ar") else "en", ro, pub,
                                                          app.local_url() or f"http://127.0.0.1:{app.cfg['port']}")})
        if url.path == "/api/credentials":
            o = app.cfg["oauth"]
            app.audit("ui.credentials_viewed")
            return self._send(200, {"client_id": o["client_id"], "client_secret": o["client_secret"],
                                    "url": app.state.url})
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self._host_ok():
            return self._deny("bad host")
        origin = self.headers.get("Origin", "")
        if origin != f"http://127.0.0.1:{self.server.server_port}" or not self._cookie_ok():
            return self._deny("bad origin or session")
        if "application/json" not in (self.headers.get("Content-Type") or ""):
            return self._deny("json required")
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(min(n, 65536)).decode("utf-8") or "{}") if n else {}
        except (ValueError, UnicodeDecodeError):
            return self._send(400, {"error": "bad json"})
        app = self.server.app
        path = urllib.parse.urlsplit(self.path).path
        if path == "/api/stop":
            self._send(200, {"ok": True})
            threading.Thread(target=app.shutdown, daemon=True).start()
            return
        if path == "/api/revoke":
            app.runtime.revoke_all()
            return self._send(200, {"ok": True})
        if path == "/api/tunnel":
            kind = body.get("kind")
            if kind not in TUNNELS:
                return self._send(400, {"error": "unknown tunnel"})
            app.save_cfg(tunnel=kind)
            threading.Thread(target=app.runtime.restart_tunnel, args=(kind,), daemon=True).start()
            return self._send(200, {"ok": True})
        if path == "/api/prefs":
            lang, theme = body.get("language"), body.get("theme")
            if lang not in ("auto", "en", "ar") or theme not in ("auto", "dark", "light"):
                return self._send(400, {"error": "bad prefs"})
            app.save_cfg(ui={"language": lang, "theme": theme})
            threading.Thread(target=app.style_window, daemon=True).start()
            return self._send(200, {"ok": True})
        if path == "/api/permission":
            mode = body.get("mode")
            try:
                if mode == "read":
                    sess = app.revoke("owner chose read-only")
                else:
                    dur = body.get("duration")
                    if dur not in DURATIONS:
                        raise ValueError("unknown duration")
                    if dur == "forever" and body.get("confirm") is not True:
                        raise ValueError("'until I revoke' must be confirmed")
                    sess = app.session.grant(mode, DURATIONS[dur], body.get("folders") or [], body.get("apps") or [],
                                             until_revoked=dur == "forever")
                    app.audit("permission.granted", mode=mode, duration=body.get("duration"),
                              scope=sess.get("scope") if mode == "scoped" else None)
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            return self._send(200, {"ok": True, "mode": sess["mode"]})
        if path == "/api/background":
            self._send(200, {"ok": True})
            threading.Thread(target=app.go_background, daemon=True).start()
            return
        if path == "/api/autostart":
            try:
                on = app.set_autostart(bool(body.get("on")))
            except OSError as e:
                return self._send(400, {"error": str(e)})
            app.audit("settings.autostart", on=on)
            return self._send(200, {"ok": True, "on": on})
        if path == "/api/revoke_control":
            app.revoke("owner pressed Revoke")
            return self._send(200, {"ok": True})
        if path == "/api/clipboard":
            minutes = int(body.get("minutes") or 0)
            if minutes not in (0, 5, 15, 60):
                return self._send(400, {"error": "minutes must be 0, 5, 15 or 60"})
            app.session.allow_clipboard(minutes * 60)
            app.audit("permission.clipboard", minutes=minutes)
            return self._send(200, {"ok": True})
        if path == "/api/approve":
            try:
                app.broker.decide(str(body.get("id", "")), bool(body.get("allow")))
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            return self._send(200, {"ok": True})
        if path == "/api/block":
            name = str(body.get("name", ""))[:80]
            if not name:
                return self._send(400, {"error": "name required"})
            app.session.block_client(name, bool(body.get("blocked", True)))
            app.audit("permission.client_" + ("blocked" if body.get("blocked", True) else "unblocked"), client_name=name)
            return self._send(200, {"ok": True})
        if path == "/api/hotkey":
            ok, err = app.set_hotkey(str(body.get("spec", "")))
            return self._send(200 if ok else 400, {"ok": ok, "error": err})
        if path == "/api/open":
            what = body.get("what")
            if what not in ("audit", "guide", "guide_ar", "website", "license"):
                return self._send(400, {"error": "unknown"})
            app.open(what)
            return self._send(200, {"ok": True})
        return self._send(404, {"error": "not found"})


CAPTION = {"dark": ("#090C15", "#E9EDF5"), "light": ("#F2F4F9", "#0E1526")}


APP_TITLE = "PC Control MCP"


def find_app_window(title=APP_TITLE):
    try:
        import ctypes
        return ctypes.windll.user32.FindWindowW("Chrome_WidgetWin_1", title)
    except (AttributeError, OSError):
        return 0


def set_caption(hwnd, theme):
    import ctypes
    from .theme import colorref
    bg, fg = CAPTION.get(theme, CAPTION["dark"])
    dwm = ctypes.windll.dwmapi
    for attr, val in ((20, 1 if theme == "dark" else 0), (35, colorref(bg)), (36, colorref(fg)), (34, colorref(bg))):
        v = ctypes.c_int(val)
        dwm.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), attr, ctypes.byref(v), 4)


def find_edge():
    for p in (os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
              os.path.join(os.environ.get("ProgramFiles", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
              os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Edge", "Application", "msedge.exe")):
        if p and os.path.exists(p):
            return p
    return shutil.which("msedge")


class WebApp:
    def __init__(self, cfg, screen, runtime_factory=Runtime):
        self.cfg = cfg
        self.state = AppState(cfg)
        self.runtime = runtime_factory(cfg, screen, on_url=self.state.on_url, on_code=self.state.on_code,
                                       on_event=self.state.on_event, on_tunnel=self.state.on_tunnel)
        self.ui = UIServer(self)
        self.window = None
        self.background, self.edge = False, None
        self.done = threading.Event()
        self.session = Session(cfg.state_dir)
        self.broker = Broker(cfg.state_dir)
        self.hotkey = None

    def local_url(self):
        try:
            return self.runtime.local_url if getattr(self.runtime, "server", None) else ""
        except AttributeError:
            return ""

    # ------------------------------------------------------- user priority ----
    def _server_abort(self):
        srv = getattr(self.runtime, "server", None)
        return getattr(srv, "abort", None)

    def set_autostart(self, on):
        return set_autostart(on, self.cfg.home)

    def revoke(self, reason):
        """Back to read-only for every client and process, cancel what is pending, let go of the mouse."""
        sess = self.session.revoke(reason)
        ab = self._server_abort()
        if ab:
            ab.trigger()
        self.broker.deny_all()
        try:
            from .tools_screen import SENDER
            release_all(SENDER["send"])
        except Exception:
            pass
        self.audit("permission.revoked", reason=reason)
        return sess

    def panic(self, source="hotkey"):
        self.session.panic()
        self.revoke("emergency stop (" + source + ")")
        with self.state.lock:
            self.state.flash = {"kind": "panic", "at": time.time()}
        self.audit("control.emergency_stop", source=source)

    def hotkey_info(self):
        h = self.hotkey
        return {"spec": self.cfg.get("panic_hotkey", "ctrl+alt+shift+f12"), "active": bool(h and h.ok),
                "error": (h.error if h else "")}

    def set_hotkey(self, spec):
        from .control import parse_hotkey
        try:
            parse_hotkey(spec)
        except ValueError as e:
            return False, str(e)
        old = self.hotkey
        new = Hotkey(spec, lambda: self.panic("hotkey"))
        if not new.ok:
            return False, new.error
        if old:
            old.stop()
        self.hotkey = new
        self.save_cfg(panic_hotkey=spec)
        self.audit("control.hotkey_changed", spec=spec)
        return True, ""

    def audit(self, event, **kw):
        srv = getattr(self.runtime, "server", None)
        if srv:
            srv.audit.write(event, **kw)

    def theme_now(self):
        ui = self.cfg.get("ui") or {}
        return i18n.resolve(ui.get("language", "auto"), ui.get("theme", "auto"))[1]

    def style_window(self, theme=None, wait=0.0):
        """Colour the native title bar of the app window to match the page (Windows 11; harmless elsewhere)."""
        theme = theme or self.theme_now()
        hwnd, t_end = 0, time.time() + wait
        while True:
            hwnd = find_app_window()
            if hwnd or time.time() >= t_end:
                break
            time.sleep(0.2)
        if hwnd:
            set_caption(hwnd, theme)
        return hwnd

    def save_cfg(self, **changes):
        if self.cfg.path:
            with open(self.cfg.path, "r", encoding="utf-8-sig") as f:
                raw = json.load(f)
            raw.update(changes)
            config_mod.save_config(raw, self.cfg.path)
        self.cfg.data.update(changes)

    def open(self, what):
        home = self.cfg.home
        if what == "audit":
            os.startfile(self.cfg.log_dir)
        elif what in ("guide", "guide_ar"):
            os.startfile(os.path.join(home, "docs", "GUIDE-AR.md" if what == "guide_ar" else "GUIDE.md"))
        elif what == "license":
            os.startfile(os.path.join(home, "LICENSE"))
        else:
            webbrowser.open(AUTHOR_URL)

    def tail_stdio(self, poll=1.0):
        """Show calls from stdio sessions (separate processes started by desktop AI apps) by following the audit log."""
        path, pos = None, 0
        while not self.done.is_set():
            today = os.path.join(self.cfg.log_dir, time.strftime("audit-%Y-%m-%d.jsonl"))
            if today != path:
                path = today
                pos = os.path.getsize(path) if os.path.exists(path) else 0  # only new lines
            try:
                if os.path.exists(path) and os.path.getsize(path) > pos:
                    with open(path, "rb") as f:
                        f.seek(pos)
                        chunk = f.read()
                    end = chunk.rfind(b"\n") + 1
                    pos += end
                    for line in chunk[:end].splitlines():
                        try:
                            rec = json.loads(line.decode("utf-8"))
                        except (ValueError, UnicodeDecodeError):
                            continue
                        if rec.get("remote") == "stdio" or rec.get("transport") == "stdio":
                            self.state.on_event(rec)
            except OSError:
                pass
            self.done.wait(poll)

    def start(self):
        heartbeat(self.cfg.state_dir, self.done, alive=lambda: not self.background)
        if self.cfg.get("panic_hotkey"):
            self.hotkey = Hotkey(self.cfg["panic_hotkey"], lambda: self.panic("hotkey"))
        threading.Thread(target=self.tail_stdio, daemon=True, name="pcc-tail").start()
        threading.Thread(target=self.ui.serve_forever, kwargs={"poll_interval": 0.3}, daemon=True,
                         name="pcc-ui").start()
        self.runtime.start()
        return self

    OPEN_REQUEST = "ui.open.request"

    def go_background(self):
        """Close the status window but keep everything running (frees the window's memory, ~0.5 GB).
        The emergency key, the red frame and approvals (as a Windows dialog) keep working; the desktop shortcut
        brings the window back."""
        self.background = True
        self.audit("ui.background")
        w, self.window = self.window, None
        if w and w.poll() is None:
            threading.Timer(0.4, lambda: subprocess.run(["taskkill", "/PID", str(w.pid), "/T", "/F"],
                                                        capture_output=True, creationflags=NOWIN)).start()

    def show_window(self):
        self.background = False
        self.state.last_poll = None
        self._shown_at = time.time()
        if self.edge:
            self.open_window(self.edge)
        self.audit("ui.shown")

    def open_window(self, edge):
        self.edge = edge
        profile = os.path.join(self.cfg.state_dir, "ui-profile")
        args = [edge, f"--app={self.ui.launch_url}{getattr(self, 'ui_hash', '')}", f"--user-data-dir={profile}",
                "--window-size=1120,1000", "--no-first-run", "--no-default-browser-check", "--disable-sync",
                "--disable-extensions", "--disable-background-mode",
                # keep the page's 1-second heartbeat alive while the window is minimised or covered
                "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
                "--disable-backgrounding-occluded-windows",
                "--disable-features=Translate,msEdgeSidebarV2,msHubApps,CalculateNativeWinOcclusion,"
                "IntensiveWakeUpThrottling", "--new-window"]
        self.window = subprocess.Popen(args, creationflags=NOWIN)
        threading.Thread(target=self.style_window, kwargs={"wait": 15}, daemon=True).start()
        return self.window

    def shutdown(self):
        if getattr(self, "_stopping", False):
            return
        self._stopping = True
        self.state.stopped = True
        if self.hotkey:
            self.hotkey.stop()
        try:
            self.broker.deny_all()
            self.session.revoke("server stopped")
        except OSError:
            pass
        try:
            self.runtime.stop()
        finally:
            time.sleep(0.6)  # let the page show "stopped"
            if self.window and self.window.poll() is None:
                subprocess.run(["taskkill", "/PID", str(self.window.pid), "/T", "/F"], capture_output=True,
                               creationflags=NOWIN)
            self.ui.shutdown()
            self.ui.server_close()
            self.done.set()

    HEARTBEAT_TIMEOUT = 20   # seconds without a poll from the page = window closed
    STARTUP_TIMEOUT = 60     # the page must poll at least once within this time

    def wait(self):
        """Run until Stop is pressed or the window is gone.

        The page polls /api/state every second; that poll is the heartbeat. Closing the window stops
        it even if Edge keeps a background process alive, so the server never keeps running unseen.
        """
        self._shown_at = time.time()
        req = os.path.join(self.cfg.state_dir, self.OPEN_REQUEST)
        while not self.done.is_set():
            if os.path.exists(req):          # the desktop shortcut was opened again: show the window
                try:
                    os.remove(req)
                except OSError:
                    pass
                if self.background or not self.window or self.window.poll() is not None:
                    self.show_window()
            if not self.background:
                now, last = time.time(), self.state.last_poll
                if last and now - last > self.HEARTBEAT_TIMEOUT:
                    break
                if not last and now - self._shown_at > self.STARTUP_TIMEOUT:
                    break
            self.done.wait(1.0)
        self.shutdown()


def main(cfg, screen, background=False):
    edge = find_edge()
    if not edge:
        from . import gui
        return gui.main(cfg, screen)
    app = WebApp(cfg, screen).start()
    app.edge = edge
    if background:
        app.background = True     # started by Windows at sign-in: no window until the shortcut is opened
    else:
        app.open_window(edge)
    app.wait()
