"""Developer tool: capture README screenshots of the real status window and approval page.

Uses a throw-away config and demo values (never your real URL, code or secrets).
  python tools/screenshots.py            -> docs/screenshots/*.png
Approval-page shots need Microsoft Edge (headless). Window shots need Pillow:  pip install pillow
"""

import io
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "docs", "screenshots")

from app import config as config_mod, connect, gui, tools_screen  # noqa: E402

# Generic paths in screenshots: never the real Windows user name.
connect.PCCTL = r"C:\Users\you\pc-control-mcp\pcctl.py"
connect.python_exe = lambda: r"C:\Python312\python.exe"

DEMO_URL = "https://your-name.ngrok-free.app"


class DemoRuntime:
    """Stands in for Runtime: emits demo events, starts nothing."""

    def __init__(self, cfg, screen, on_url, on_code, on_event, on_tunnel):
        self.cfg, self.on_url, self.on_code, self.on_event, self.on_tunnel = cfg, on_url, on_code, on_event, on_tunnel
        self.server = None
        self.local_url = "http://127.0.0.1:8765"

    def start(self):
        self.on_code("K7QX-M4PD-9WTR")
        self.on_tunnel("connected", DEMO_URL + "/mcp")
        self.on_url(DEMO_URL)
        self.on_event({"event": "auth.approved", "remote": "chatgpt.com", "client_name": "ChatGPT"})
        demo = r"C:\Users\you"
        for tool, status, args in (("server_info", "ok", {}),
                                   ("list_directory", "ok", {"path": demo + r"\Desktop"}),
                                   ("read_file", "ok", {"path": demo + r"\Documents\notes\plan.md"}),
                                   ("run_powershell", "ok", {"command": "Get-ChildItem -Recurse *.py | Measure-Object"}),
                                   ("read_file", "denied", {"path": demo + r"\Documents\app\.env"}),
                                   ("take_screenshot", "ok", {}),
                                   ("search_files", "ok", {"path": demo + r"\Documents"})):
            who = {"server_info": "Claude", "list_directory": "ChatGPT", "read_file": "Cursor",
                   "run_powershell": "Claude Desktop", "take_screenshot": "ChatGPT", "search_files": "Gemini CLI"}[tool]
            self.on_event({"event": "tool.call", "tool": tool, "status": status, "args": args, "client_name": who,
                           "remote": "stdio" if who in ("Claude Desktop", "Cursor", "Gemini CLI") else "203.0.113.7"})
        return self

    def stop(self):
        pass

    def restart_tunnel(self, kind=None, options=None):
        pass

    def revoke_all(self):
        pass


def sandbox(**over):
    base = tempfile.mkdtemp(prefix="pcc-shots-")
    allowed = os.path.join(base, "allowed")
    os.makedirs(allowed)
    path = os.path.join(base, "home", "config", "config.json")
    o = {"port": 0, "allowed_roots": [allowed], "tunnel": "ngrok", "public_url": ""}
    o.update(over)
    config_mod.init_config(path, overrides=o)
    return base, config_mod.load_config(path)


def capture_window(root, name):
    import ctypes
    import ctypes.wintypes as wt
    from PIL import Image
    root.update()
    hwnd = int(root.wm_frame(), 16)
    ctypes.windll.user32.SetForegroundWindow(hwnd)
    for _ in range(12):
        root.update()
        time.sleep(0.05)
    r = wt.RECT()
    # DWMWA_EXTENDED_FRAME_BOUNDS (9): the visible frame without the invisible resize border
    ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r))
    shot = tools_screen.screenshot(0)
    im = Image.open(io.BytesIO(shot["png"]))
    vx, vy = shot["screen_left"], shot["screen_top"]
    im.crop((r.left - vx, r.top - vy, r.right - vx, r.bottom - vy)).save(os.path.join(OUT, name))
    print("saved", name)


def window_shots():
    tools_screen.make_dpi_aware()
    for lang in ("en", "ar"):
        for theme in ("dark", "light"):
            base, cfg = sandbox(ui={"language": lang, "theme": theme})
            try:
                w = gui.StatusWindow(cfg, tools_screen, runtime_factory=DemoRuntime)
                for _ in range(20):
                    w.root.update()
                    time.sleep(0.03)
                w._drain()
                w.root.attributes("-topmost", True)
                capture_window(w.root, f"window-{lang}-{theme}.png")
                w.close_ui()
            finally:
                shutil.rmtree(base, ignore_errors=True)


def find_edge():
    for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"):
        if os.path.exists(p):
            return p
    return shutil.which("msedge")


def page_shots():
    from app.server import PCControlServer
    edge = find_edge()
    if not edge:
        print("Edge not found; skipping approval-page shots")
        return
    base, cfg = sandbox()
    srv = PCControlServer(cfg, quiet=True, show_code=False)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        for lang in ("en", "ar"):
            for theme in ("dark", "light"):
                q = {"response_type": "code", "client_id": cfg["oauth"]["client_id"],
                     "redirect_uri": "https://chatgpt.com/connector_platform_oauth_redirect",
                     "code_challenge": "x" * 43, "code_challenge_method": "S256", "state": "demo",
                     "lang": lang}
                url = f"http://127.0.0.1:{srv.server_port}/authorize?" + urllib.parse.urlencode(q)
                out = os.path.join(OUT, f"approval-{lang}-{theme}.png")
                prof = tempfile.mkdtemp(prefix="pcc-edge-")
                args = [edge, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={prof}",
                        "--window-size=760,1040", "--force-device-scale-factor=1",
                        f"--screenshot={out}", url]
                if theme == "dark":
                    args.insert(2, "--force-dark-mode")
                    args.insert(2, "--blink-settings=preferredColorScheme=0")
                else:
                    args.insert(2, "--blink-settings=preferredColorScheme=1")
                subprocess.run(args, capture_output=True, timeout=60)
                shutil.rmtree(prof, ignore_errors=True)
                print("saved", os.path.basename(out), os.path.exists(out))
    finally:
        srv.shutdown()
        srv.server_close()
        shutil.rmtree(base, ignore_errors=True)


def web_shots(size=(1080, 820)):
    """Real web status app (app/ui) served by the real UI server, demo runtime, headless Edge."""
    from app import webui
    edge = find_edge()
    if not edge:
        print("Edge not found; skipping web shots")
        return
    for lang in ("en", "ar"):
        for theme in ("dark", "light"):
            base, cfg = sandbox(ui={"language": lang, "theme": theme})
            app = webui.WebApp(cfg, None, runtime_factory=DemoRuntime).start()
            try:
                out = os.path.join(OUT, f"app-{lang}-{theme}.png")
                prof = tempfile.mkdtemp(prefix="pcc-edge-")
                subprocess.run([edge, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={prof}",
                                f"--window-size={size[0]},{size[1]}", "--force-device-scale-factor=1",
                                "--virtual-time-budget=4000", f"--screenshot={out}", app.ui.launch_url],
                               capture_output=True, timeout=90)
                shutil.rmtree(prof, ignore_errors=True)
                print("saved", os.path.basename(out), os.path.exists(out))
            finally:
                app.ui.shutdown()
                app.ui.server_close()
                shutil.rmtree(base, ignore_errors=True)


def _find_app_window(title="PC Control MCP", cls="Chrome_WidgetWin_1"):
    import ctypes
    return ctypes.windll.user32.FindWindowW(cls, title)


def _find_window_of(root_pid, title="PC Control MCP"):
    """The rendered app window that belongs to OUR Edge process tree — never another instance's window."""
    import ctypes
    import ctypes.wintypes as wt
    from app import tools_proc
    table = tools_proc._snapshot()
    family, grew = {root_pid}, True
    while grew:
        grew = False
        for p in table:
            if p["ppid"] in family and p["pid"] not in family:
                family.add(p["pid"])
                grew = True
    u = ctypes.windll.user32
    found = []
    buf = ctypes.create_unicode_buffer(256)

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def each(hwnd, _):
        if u.IsWindowVisible(hwnd):
            u.GetWindowTextW(hwnd, buf, 256)
            if buf.value == title:
                pid = wt.DWORD()
                u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value in family:
                    found.append(hwnd)
        return True

    u.EnumWindows(each, 0)
    return found[0] if found else 0


def _real_instance_running():
    """Refuse to capture while the user's real app runs: its window must never end up in a screenshot."""
    try:
        pid = int(open(os.path.join(ROOT, "state", "server.pid")).read().strip())
    except (OSError, ValueError):
        return False
    from app import tools_proc
    return any(p["pid"] == pid for p in tools_proc._snapshot())


def _grab_hwnd(hwnd, out):
    """Render ONLY this window (PrintWindow), never a screen region: other windows cannot leak in."""
    import ctypes
    import ctypes.wintypes as wt
    from PIL import Image
    if not hwnd:
        raise RuntimeError("app window not found; nothing captured")
    u, g = ctypes.windll.user32, ctypes.windll.gdi32
    u.GetDC.restype = g.CreateCompatibleDC.restype = g.CreateCompatibleBitmap.restype = wt.HANDLE
    g.SelectObject.restype = wt.HANDLE
    for f, at in ((g.CreateCompatibleDC, [wt.HANDLE]), (g.CreateCompatibleBitmap, [wt.HANDLE, ctypes.c_int, ctypes.c_int]),
                  (g.SelectObject, [wt.HANDLE, wt.HANDLE]), (g.DeleteObject, [wt.HANDLE]), (g.DeleteDC, [wt.HANDLE]),
                  (u.ReleaseDC, [wt.HWND, wt.HANDLE]), (u.PrintWindow, [wt.HWND, wt.HANDLE, wt.UINT]),
                  (g.GetDIBits, [wt.HANDLE, wt.HANDLE, wt.UINT, wt.UINT, ctypes.c_void_p, ctypes.c_void_p, wt.UINT])):
        f.argtypes = at
    r = wt.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    sdc = u.GetDC(None)
    mdc = g.CreateCompatibleDC(sdc)
    bmp = g.CreateCompatibleBitmap(sdc, w, h)
    old = g.SelectObject(mdc, bmp)
    try:
        if not u.PrintWindow(hwnd, mdc, 2):  # PW_RENDERFULLCONTENT
            raise RuntimeError("PrintWindow failed")
        bi = tools_screen.BITMAPINFOHEADER()
        bi.biSize, bi.biWidth, bi.biHeight, bi.biPlanes, bi.biBitCount = ctypes.sizeof(bi), w, -h, 1, 32
        buf = ctypes.create_string_buffer(w * h * 4)
        g.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bi), 0)
    finally:
        g.SelectObject(mdc, old)
        g.DeleteObject(bmp)
        g.DeleteDC(mdc)
        u.ReleaseDC(None, sdc)
    im = Image.frombuffer("RGBA", (w, h), buf.raw, "raw", "BGRA", 0, 1).convert("RGB")
    # trim the invisible resize border: crop to the DWM visible frame
    f = wt.RECT()
    ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(f), ctypes.sizeof(f))
    im = im.crop((f.left - r.left, f.top - r.top, f.right - r.left, f.bottom - r.top))
    if out:
        im.save(out)
    return im


def _grab_painted(hwnd, out, tries=10):
    """Bring the window up, then capture until the page has really painted (not a blank frame)."""
    import ctypes
    from PIL import ImageStat
    u = ctypes.windll.user32
    u.ShowWindow(hwnd, 9)
    u.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002)  # HWND_TOPMOST, no move/size
    from PIL import ImageChops
    prev = None
    try:
        for _ in range(tries * 2):
            time.sleep(0.8)
            im = _grab_hwnd(hwnd, None)
            body = im.crop((0, 60, im.width, im.height))
            painted = max(ImageStat.Stat(body).stddev) > 12          # real UI, not a flat blank frame
            stable = prev is not None and max(ImageStat.Stat(ImageChops.difference(im, prev)).mean) < 1.5
            if painted and stable:                                    # two matching frames: fully composited
                im.save(out)
                return True
            prev = im
        raise RuntimeError("window never settled; nothing saved")
    finally:
        u.SetWindowPos(hwnd, -2, 0, 0, 0, 0, 0x0001 | 0x0002)  # HWND_NOTOPMOST


def _demo_approval(state_dir):
    import json as _j
    d = r"C:\Users\you"
    os.makedirs(os.path.join(state_dir, "approvals"), exist_ok=True)
    req = {"id": "a1b2c3d4e5f60718", "kind": "batch", "client": "Claude Desktop", "count": 4,
           "created": time.time(), "timeout": 900, "details": [
               rf"move: {d}\Downloads\invoice-0425.pdf  →  {d}\Documents\Invoices",
               rf"move: {d}\Downloads\invoice-0426.pdf  →  {d}\Documents\Invoices",
               rf"move: {d}\Downloads\holiday.jpg  →  {d}\Pictures\2026",
               rf"recycle: {d}\Downloads\setup-old.tmp"]}
    with open(os.path.join(state_dir, "approvals", req["id"] + ".req.json"), "w", encoding="utf-8") as f:
        _j.dump(req, f)


def app_shots(only=None, hash_="", prefix="app"):
    """The real status app in a real Edge app window (demo data), captured from the screen."""
    from app import webui
    tools_screen.make_dpi_aware()
    if _real_instance_running():
        sys.exit("Stop the running PC Control MCP first (its window must not appear in screenshots).")
    edge = find_edge()
    for lang in ("en", "ar"):
        for theme in ("dark", "light"):
            if only and f"{lang}-{theme}" not in only:
                continue
            base, cfg = sandbox(ui={"language": lang, "theme": theme})
            from app.permissions import Session
            Session(cfg.state_dir).grant("full", 3600)
            if prefix == "approve":
                _demo_approval(cfg.state_dir)
            app = webui.WebApp(cfg, None, runtime_factory=DemoRuntime).start()
            try:
                for _ in range(80):  # the previous window must be gone, or we might find it instead
                    if not _find_app_window():
                        break
                    time.sleep(0.25)
                time.sleep(1.0)
                if hash_:
                    app.ui_hash = hash_
                app.open_window(edge)
                hwnd = 0
                for _ in range(120):
                    hwnd = _find_window_of(app.window.pid)
                    if hwnd:
                        break
                    time.sleep(0.25)
                if not hwnd:
                    raise RuntimeError("demo window not found; nothing captured")
                t0 = time.time()
                while not app.state.last_poll and time.time() - t0 < 30:  # page loaded and polling
                    time.sleep(0.2)
                time.sleep(3.5)  # entrance animations finish
                app.style_window(theme)
                time.sleep(0.4)
                out = os.path.join(OUT, f"{prefix}-{lang}-{theme}.png")
                _grab_painted(hwnd, out)
                print("saved", os.path.basename(out), bool(hwnd))
            finally:
                app.shutdown()
                shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which in ("all", "window"):
        window_shots()
    if which in ("all", "page"):
        page_shots()
    if which == "web":
        web_shots()
    if which in ("all", "app"):
        app_shots(sys.argv[2:] or None)
    if which == "about":
        app_shots(["en-dark", "ar-light"], "#about", "about")
    if which == "approve":
        app_shots(["en-dark"], "", "approve")
        app_shots(["ar-light"], "", "approve")
    if which == "connect":
        app_shots(["en-dark"], "#connect=cursor", "connect")
        app_shots(["ar-light"], "#connect=claude", "connect")
