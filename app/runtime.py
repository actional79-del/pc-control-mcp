"""Runtime: start/stop the server and the chosen HTTPS tunnel as one unit.

Used by both the console launcher (`pcctl.py start`) and the status window
(`pcctl.py gui`). Events are delivered through callbacks so a UI can show the
public URL, the approval code, the tunnel state and the latest client activity.
"""

import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.request

from . import VERSION
from .server import PCControlServer

NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

TUNNEL_HELP = {
    "cloudflare-quick": "winget install --id Cloudflare.cloudflared",
    "cloudflare-named": "winget install --id Cloudflare.cloudflared",
    "ngrok": "winget install --id Ngrok.Ngrok",
}


def find_exe(name):
    """Locate cloudflared/ngrok on PATH or in the usual winget/program folders."""
    if os.path.isabs(name) and os.path.exists(name):
        return name
    base = os.path.splitext(os.path.basename(name))[0].lower()
    hit = shutil.which(name)
    store_copy = None
    if hit and "\\windowsapps\\" in hit.lower():
        # The Microsoft Store alias runs a packaged copy that does not read the user's own
        # ngrok/cloudflared config (auth token). Prefer a real install.
        store_copy, hit = hit, None
    if hit:
        return hit
    local = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        os.path.join(os.environ.get("ProgramFiles(x86)", ""), "cloudflared", "cloudflared.exe"),
        os.path.join(os.environ.get("ProgramFiles", ""), "cloudflared", "cloudflared.exe"),
        os.path.join(local, "Microsoft", "WinGet", "Links", base + ".exe"),
    ]
    pkgs = os.path.join(local, "Microsoft", "WinGet", "Packages")
    if os.path.isdir(pkgs):
        for d in os.listdir(pkgs):
            if d.lower().startswith(base) or (base == "cloudflared" and d.lower().startswith("cloudflare.cloudflared")):
                for root, _, files in os.walk(os.path.join(pkgs, d)):
                    if base + ".exe" in (f.lower() for f in files):
                        candidates.append(os.path.join(root, base + ".exe"))
    for c in candidates:
        if c and os.path.basename(c).lower() == base + ".exe" and os.path.exists(c):
            return c
    return store_copy if base != "ngrok" else None


class Runtime:
    def __init__(self, cfg, screen=None, on_url=None, on_code=None, on_event=None, on_tunnel=None):
        self.cfg = cfg
        self.screen = screen
        self.on_url = on_url or (lambda url: None)
        self.on_code = on_code or (lambda code: None)
        self.on_event = on_event or (lambda rec: None)
        self.on_tunnel = on_tunnel or (lambda state, detail: None)
        self.server = None
        self.thread = None
        self.tunnel = None
        self.public_url = ""
        self.approval_code = ""
        self.tunnel_state = "off"
        self._stopping = False

    # ------------------------------------------------------------ state ----
    def _state(self, name):
        return os.path.join(self.cfg.state_dir, name)

    def _write_state(self, name, value):
        with open(self._state(name), "w", encoding="utf-8") as f:
            f.write(value)

    def _remove_state(self, *names):
        for n in names:
            try:
                os.remove(self._state(n))
            except OSError:
                pass

    def _set_url(self, url):
        self.public_url = url.rstrip("/")
        self._write_state("public_url.txt", self.public_url)
        self._tunnel("connected", self.public_url + "/mcp")
        self.on_url(self.public_url)

    def _tunnel(self, state, detail=""):
        self.tunnel_state = state
        self.on_tunnel(state, detail)

    def _code(self, code):
        self.approval_code = code
        self.on_code(code)

    # ------------------------------------------------------------ start ----
    def start(self):
        self._remove_state("public_url.txt")
        self.server = PCControlServer(self.cfg, screen=self.screen, quiet=True, show_code=False)
        self.server.oauth.on_new_code = self._code
        self._code(self.server.oauth.approval_code)
        self.server.audit.listeners.append(self.on_event)
        self._write_state("server.pid", str(os.getpid()))
        self.server.audit.write("server.start", version=VERSION, port=self.server.server_port,
                                read_only=self.cfg.read_only, tunnel=self.cfg["tunnel"])
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.3},
                                       daemon=True, name="pcc-http")
        self.thread.start()
        if self.cfg.get("keep_awake_while_control", True):
            from .server import keep_awake
            self._awake_stop = threading.Event()
            threading.Thread(target=keep_awake, args=(self.server.session, self._awake_stop), daemon=True,
                             name="pcc-awake").start()
        self.start_tunnel()
        return self

    @property
    def local_url(self):
        return f"http://127.0.0.1:{self.server.server_port}"

    def start_tunnel(self):
        kind = self.cfg["tunnel"]
        to = self.cfg["tunnel_options"]
        port = self.server.server_port
        if kind == "none":
            self._tunnel("off", "local only (127.0.0.1)")
            return
        exe_name = to["cloudflared_path"] if kind.startswith("cloudflare") else to["ngrok_path"]
        exe = find_exe(exe_name)
        if not exe:
            self._tunnel("missing", f"{os.path.basename(exe_name)} not installed. Install: {TUNNEL_HELP[kind]}")
            return
        if kind == "cloudflare-quick":
            args = [exe, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"]
        elif kind == "cloudflare-named":
            name = to.get("cloudflare_tunnel_name")
            if not name or not self.cfg.get("public_url"):
                self._tunnel("error", "cloudflare-named needs a tunnel name and public_url (see README-AR.md)")
                return
            args = [exe, "tunnel", "--no-autoupdate", "run", name]
        else:
            args = [exe, "http", f"127.0.0.1:{port}", "--log", "stdout", "--log-format", "logfmt"]
            if to.get("ngrok_domain"):
                args += ["--url", to["ngrok_domain"]]
        self._tunnel("starting", " ".join(os.path.basename(a) if i == 0 else a for i, a in enumerate(args)))
        try:
            self.tunnel = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                           stdin=subprocess.DEVNULL, creationflags=NOWIN)
        except OSError as e:
            self._tunnel("error", f"cannot start tunnel: {e}")
            return
        self._write_state("tunnel.pid", str(self.tunnel.pid))
        threading.Thread(target=self._pump, args=(kind,), daemon=True, name="pcc-tunnel").start()
        if kind == "ngrok":
            threading.Thread(target=self._poll_ngrok, daemon=True).start()
        if kind == "cloudflare-named":
            threading.Thread(target=self._confirm_named, daemon=True).start()

    def _pump(self, kind):
        proc = self.tunnel
        last_err = ""
        for raw in iter(proc.stdout.readline, b""):
            line = raw.decode("utf-8", "replace").rstrip()
            if not self.public_url:
                m = re.search(r"https://[a-z0-9\-]+\.trycloudflare\.com", line) if kind == "cloudflare-quick" \
                    else re.search(r"url=(https://\S+)", line) if kind == "ngrok" else None
                if m:
                    self._set_url(m.group(1) if m.lastindex else m.group(0))
            if re.search(r"\b(ERR|error|failed|lvl=eror)\b", line, re.I):
                last_err = line[-240:]
                if not self.public_url:
                    self._tunnel("starting", last_err)
        if not self._stopping:
            self.public_url = ""
            self._remove_state("public_url.txt")
            self._tunnel("error", "tunnel exited. " + (last_err or "check your tunnel login/config"))

    def _poll_ngrok(self):
        for _ in range(40):
            if self.public_url or self._stopping:
                return
            time.sleep(1)
            try:
                with urllib.request.urlopen("http://127.0.0.1:4040/api/tunnels", timeout=2) as r:
                    d = json.load(r)
                for t in d.get("tunnels", []):
                    if t.get("public_url", "").startswith("https://"):
                        self._set_url(t["public_url"])
                        return
            except (OSError, ValueError):
                pass

    def _confirm_named(self):
        # cloudflared prints "Registered tunnel connection" once it is connected.
        url = self.cfg["public_url"].rstrip("/")
        for _ in range(30):
            if self._stopping or self.tunnel.poll() is not None:
                return
            try:
                with urllib.request.urlopen(url + "/healthz", timeout=4) as r:
                    if r.status == 200:
                        self._set_url(url)
                        return
            except OSError:
                pass
            time.sleep(1)

    # ------------------------------------------------------------- stop ----
    def _kill_tunnel(self):
        p = self.tunnel
        if not p:
            return
        if p.poll() is None:
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True, creationflags=NOWIN)
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass

    def stop(self):
        if getattr(self, "_awake_stop", None):
            self._awake_stop.set()
        if self._stopping:
            return
        self._stopping = True
        self._kill_tunnel()
        if self.server:
            self.server.audit.write("server.stop")
            self.server.shutdown()
            self.server.server_close()
        self._remove_state("server.pid", "tunnel.pid", "public_url.txt")
        self._tunnel("off", "stopped")

    def restart_tunnel(self, kind=None, options=None):
        """Stop the current tunnel and start the chosen one, without stopping the server."""
        if kind:
            self.cfg.data["tunnel"] = kind
        if options:
            self.cfg.data["tunnel_options"].update(options)
        self._stopping = True
        self._kill_tunnel()
        self.tunnel = None
        self.public_url = ""
        self._remove_state("tunnel.pid", "public_url.txt")
        self._stopping = False
        self.start_tunnel()

    def revoke_all(self):
        if self.server:
            self.server.oauth.revoke_all()
