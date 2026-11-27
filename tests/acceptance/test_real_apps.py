"""Acceptance tests on REAL windows (condition 3 and 4). They move the real mouse for a few seconds.

Every window is created by the test itself: a WinForms desktop app, Edge with a throw-away profile on a local page,
a canvas with no UI Automation controls, and two windows with the same title. Run:
    cd tests && python -m unittest acceptance.test_real_apps -v
Results go to the temp folder (pcc-acceptance-results.json); with PCC_SAVE_RESULTS=1 they replace
docs/TEST_RESULTS-acceptance.json (used for the compatibility table), so a normal run never changes release files.
"""

import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from helpers import Sandbox, result_json, result_text  # noqa: E402
from app import control, tools_desktop as desk, tools_screen  # noqa: E402
from app.permissions import Session  # noqa: E402

RESULTS = {}
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def record(name, ok, note=""):
    RESULTS[name] = {"ok": ok, "note": note}


def wait_window(title, timeout=20, count=1):
    end = time.time() + timeout
    while time.time() < end:
        wins = [w for w in desk.list_windows(title)["windows"]]
        if len(wins) >= count:
            return wins
        time.sleep(0.25)
    raise AssertionError(f"window '{title}' did not appear")


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


WINFORMS = r"""
Add-Type -AssemblyName System.Windows.Forms
$f = New-Object Windows.Forms.Form; $f.Text = $env:PCC_TITLE; $f.Width = 460; $f.Height = 260; $f.TopMost = $true
$f.StartPosition = 'Manual'; $f.Left = 120; $f.Top = 120
$t = New-Object Windows.Forms.TextBox; $t.Name = 'customerName'; $t.AccessibleName = 'Customer name'; $t.Left = 20; $t.Top = 20; $t.Width = 300
$c = New-Object Windows.Forms.CheckBox; $c.Text = 'Include totals'; $c.Left = 20; $c.Top = 60; $c.Width = 200
$b = New-Object Windows.Forms.Button; $b.Text = 'Create report'; $b.Left = 20; $b.Top = 100; $b.Width = 140
$s = New-Object Windows.Forms.Button; $s.Text = 'Send'; $s.Left = 180; $s.Top = 100; $s.Width = 100
$b.Add_Click({ Set-Content -Path $env:PCC_OUT -Value ("report:" + $t.Text + ":" + $c.Checked) -Encoding UTF8 })
$s.Add_Click({ Add-Content -Path $env:PCC_OUT -Value "sent" -Encoding UTF8 })
$f.Controls.AddRange(@($t, $c, $b, $s))
$timer = New-Object Windows.Forms.Timer; $timer.Interval = 90000; $timer.Add_Tick({ $f.Close() }); $timer.Start()
[void]$f.ShowDialog()
"""

PAGE = """<!doctype html><html><head><title>PCC Browser Test</title></head><body style="font:20px sans-serif;padding:30px">
<label>Your name <input id="n" aria-label="Your name"></label>
<button id="go" onclick="fetch('/clicked?name='+encodeURIComponent(document.getElementById('n').value))">Show result</button>
<p><button id="v" style="margin-top:40px;width:220px;height:60px" onclick="fetch('/visual')">Visual target</button></p>
</body></html>"""


class _Page(BaseHTTPRequestHandler):
    hits = []

    def log_message(self, *a):
        pass

    def do_GET(self):
        _Page.hits.append(self.path)
        body = PAGE.encode() if self.path in ("/", "/index.html") else b"ok"
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class RealAppsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tools_screen.make_dpi_aware()
        cls.tmp = tempfile.mkdtemp(prefix="pcc-accept-")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)
        out = (os.path.join(os.path.dirname(os.path.dirname(HERE)), "docs", "TEST_RESULTS-acceptance.json")
               if os.environ.get("PCC_SAVE_RESULTS") == "1"
               else os.path.join(tempfile.gettempdir(), "pcc-acceptance-results.json"))
        with open(out, "w", encoding="utf-8") as f:
            json.dump(RESULTS, f, indent=1)

    def setUp(self):
        self.procs = []
        self.answer = True
        self.sb = Sandbox().start(screen=tools_screen, mode="full", approve=lambda k, d: self.answer)

    def tearDown(self):
        for p in self.procs:
            if p.poll() is None:
                subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True, creationflags=NOWIN)
        self.sb.close()

    def call(self, tool, **args):
        return self.sb.call(tool, args)

    def wait_controls(self, hwnd, name, depth=4, timeout=20):
        end = time.time() + timeout
        while time.time() < end:
            res = self.call("ui_inspect", hwnd=hwnd, max_depth=depth, max_elements=400)
            if not res["isError"]:
                els = result_json(res)["elements"]
                if any(e.get("name") == name for e in els):
                    return els
            time.sleep(0.7)
        raise AssertionError(f"control '{name}' never appeared")

    def fixture(self, mode, title, x, y):
        out = os.path.join(self.tmp, f"{mode}-{len(self.procs)}.json")
        p = subprocess.Popen([sys.executable, os.path.join(HERE, "fixtures.py"), mode, title, out, str(x), str(y)])
        self.procs.append(p)
        return out

    # ------------------------------------------------------------ desktop ----
    def test_1_desktop_app_by_controls(self):
        out = os.path.join(self.tmp, "winforms.txt")
        env = dict(os.environ, PCC_TITLE="PCC Desktop Test", PCC_OUT=out)
        enc = base64.b64encode(WINFORMS.encode("utf-16-le")).decode()
        self.procs.append(subprocess.Popen(["powershell.exe", "-NoProfile", "-STA", "-EncodedCommand", enc], env=env,
                                           creationflags=NOWIN))
        hwnd = wait_window("PCC Desktop Test")[0]["hwnd"]
        els = self.wait_controls(hwnd, "Create report")
        names = {e["name"] for e in els}
        self.assertTrue({"Include totals", "Create report", "Send"} <= names, names)
        # classic Win32 field with no name (as in many real apps): the AI reads its id from ui_inspect
        field = min((e for e in els if e["depth"] > 0 and not e["name"] and e.get("rect")), key=lambda e: e["rect"]["y"])
        r0 = self.call("ui_action", hwnd=hwnd, automation_id=field["id"], action="set_value", text="ACME Ltd")
        self.assertFalse(r0["isError"], r0)
        self.assertFalse(self.call("ui_action", hwnd=hwnd, name="Include totals", action="toggle")["isError"])
        self.assertFalse(self.call("ui_action", hwnd=hwnd, name="Create report", action="click")["isError"])
        time.sleep(0.8)
        self.assertEqual(open(out, encoding="utf-8-sig").read().strip(), "report:ACME Ltd:True")
        # a "Send" button needs the same approval as sending from PowerShell
        self.answer = False
        res = self.call("ui_action", hwnd=hwnd, name="Send", action="click")
        self.assertIn("did not approve", result_text(res))
        time.sleep(0.5)
        self.assertNotIn("sent", open(out, encoding="utf-8-sig").read())
        self.assertEqual(self.sb.approvals[-1]["kind"], "external_send")
        record("desktop_app_controls", True, "WinForms: set text, toggle, click by name; 'Send' blocked until approved")

    # ------------------------------------------------------------ browser ----
    def test_2_browser_controls_and_visual(self):
        _Page.hits = []
        srv = ThreadingHTTPServer(("127.0.0.1", 0), _Page)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        prof = tempfile.mkdtemp(prefix="pcc-edge-accept-")
        from app.webui import find_edge
        edge = find_edge()
        if not edge:
            self.skipTest("Edge not installed")
        p = subprocess.Popen([edge, f"--user-data-dir={prof}", "--no-first-run", "--no-default-browser-check",
                              "--new-window", "--window-size=900,600", "--window-position=80,80",
                              f"http://127.0.0.1:{srv.server_port}/"], creationflags=NOWIN)
        self.procs.append(p)
        try:
            hwnd = wait_window("PCC Browser Test", 30)[0]["hwnd"]
            self.wait_controls(hwnd, "Show result", depth=12)
            self.call("focus_window", hwnd=hwnd)
            self.assertFalse(self.call("ui_action", hwnd=hwnd, name="Your name", action="set_value", text="Mustafa")["isError"])
            res = self.call("ui_action", hwnd=hwnd, name="Show result", action="click")
            self.assertFalse(res["isError"], res)
            for _ in range(30):
                if any(h.startswith("/clicked") for h in _Page.hits):
                    break
                time.sleep(0.1)
            self.assertIn("/clicked?name=Mustafa", _Page.hits)
            # a new Edge profile may dim the page with a first-run panel: close it like a user would
            for _ in range(2):
                self.call("press_keys", keys="esc", hwnd=hwnd)
                time.sleep(0.5)
            # visual control: find the button's rectangle, click it with the mouse (as for apps without controls)
            els = result_json(self.call("ui_inspect", hwnd=hwnd, max_depth=12, max_elements=400, name_filter="Visual target"))
            r = next(e["rect"] for e in els["elements"] if e.get("rect"))
            res = self.call("mouse_click", x=r["x"] + r["w"] // 2, y=r["y"] + r["h"] // 2, coordinate_space="screen", hwnd=hwnd)
            self.assertFalse(res["isError"], res)
            for _ in range(30):
                if "/visual" in _Page.hits:
                    break
                time.sleep(0.1)
            self.assertIn("/visual", _Page.hits, (r, res))
            method = json.loads(res["content"][0]["text"]).get("method")
            record("browser", True, "Edge: field + button by name; click at a position on a page button "
                                    f"(delivered via {method})")
        finally:
            srv.shutdown()
            shutil.rmtree(prof, ignore_errors=True)

    # ------------------------------------------------------------- canvas ----
    def test_3_canvas_without_controls_uses_visual_control(self):
        out = self.fixture("canvas", "PCC Canvas Test", 500, 160)
        win = wait_window("PCC Canvas Test")[0]
        time.sleep(0.8)
        els = result_json(self.call("ui_inspect", hwnd=win["hwnd"], max_depth=6))["elements"]
        self.assertFalse(any(e.get("name") == "target" for e in els))     # nothing to operate by name
        shot = self.call("take_screenshot", hwnd=win["hwnd"])
        self.assertFalse(shot["isError"])
        # the oval is drawn at canvas (210,150); the client area is the bottom 300 px of the window
        x = win["x"] + win["width"] // 2
        y = win["y"] + win["height"] - 150
        res = self.call("mouse_click", x=x, y=y, coordinate_space="screen", hwnd=win["hwnd"])
        self.assertFalse(res["isError"], res)
        time.sleep(0.6)
        clicks = [e for e in read_json(out, []) if e["kind"] == "click"]
        # the fixture is not DPI-aware (Windows scales it), so check the click landed on the canvas, centred
        self.assertTrue(clicks and abs(clicks[0]["x"] - 210) < 30 and 0 < clicks[0]["y"] < 300, clicks)
        record("graphic_window", True, f"canvas exposes {len(els)} automation node(s); screenshot + mouse click works")

    # ------------------------------------------------------- same titles ----
    def test_4_two_windows_with_the_same_title(self):
        out1 = self.fixture("canvas", "PCC Twin", 100, 500)
        out2 = self.fixture("canvas", "PCC Twin", 700, 500)
        wins = wait_window("PCC Twin", count=2)
        time.sleep(0.8)
        res = self.call("focus_window", title="PCC Twin")
        self.assertIn("several windows match", result_text(res))
        a, b = sorted(wins, key=lambda w: w["x"])
        self.assertFalse(self.call("focus_window", hwnd=b["hwnd"])["isError"])
        # click inside A while naming B as the target: refused
        ax, ay = a["x"] + a["width"] // 2, a["y"] + a["height"] - 150
        res = self.call("mouse_click", x=ax, y=ay, coordinate_space="screen", hwnd=b["hwnd"])
        self.assertIn("CANCELLED", result_text(res))
        res = self.call("mouse_click", x=ax, y=ay, coordinate_space="screen", hwnd=a["hwnd"])
        self.assertFalse(res["isError"], res)
        time.sleep(0.6)
        self.assertTrue([e for e in read_json(out1, []) if e["kind"] == "click"])
        self.assertFalse([e for e in read_json(out2, []) if e["kind"] == "click"])
        record("same_title_windows", True, "title is ambiguous -> refused; hwnd targets the right one; wrong hwnd -> cancelled")

    # ------------------------------------------------- window changed ----
    def test_5_click_cancelled_when_window_changes(self):
        out_a = self.fixture("canvas", "PCC Under", 300, 300)
        out_b = self.fixture("canvas", "PCC Cover", 1200, 300)
        a = wait_window("PCC Under")[0]
        b = wait_window("PCC Cover")[0]
        time.sleep(0.8)
        shot = self.call("take_screenshot", max_width=1600)
        meta = json.loads(shot["content"][1]["text"].split("\n", 1)[1])
        scale, ox, oy = meta["scale"], meta["screen_left"], meta["screen_top"]
        cx, cy = a["x"] + a["width"] // 2, a["y"] + a["height"] - 150
        # the window changes after the screenshot: B moves over A
        self.call("window_action", hwnd=b["hwnd"], action="move", x=a["x"], y=a["y"])
        time.sleep(0.5)
        res = self.call("mouse_click", x=round((cx - ox) * scale), y=round((cy - oy) * scale))
        self.assertIn("CANCELLED", result_text(res))
        time.sleep(0.4)
        self.assertFalse([e for e in read_json(out_a, []) if e["kind"] == "click"])
        self.assertFalse([e for e in read_json(out_b, []) if e["kind"] == "click"])
        record("window_changed_before_click", True, "screenshot -> another window moves in -> click cancelled, nothing clicked")

    # --------------------------------------------- user priority (real) ----
    def _drag_window(self):
        out = self.fixture("drag", "PCC Drag Test", 400, 200)
        w = wait_window("PCC Drag Test")[0]
        time.sleep(0.8)
        y = w["y"] + w["height"] - 150
        return out, w, (w["x"] + 40, y), (w["x"] + w["width"] - 40, y)

    def test_6_emergency_key_during_drag(self):
        out, w, p1, p2 = self._drag_window()
        sess = Session(self.sb.cfg.state_dir)
        srv_abort = self.sb.server.abort

        def emergency():
            sess.panic()
            srv_abort.trigger()
            control.release_all(tools_screen.SENDER["send"])

        hk = control.Hotkey("ctrl+alt+shift+f10", emergency)
        self.assertTrue(hk.ok, hk.error)
        res = {}
        th = threading.Thread(target=lambda: res.update(r=self.call("mouse_drag", x1=p1[0], y1=p1[1], x2=p2[0], y2=p2[1],
                                                                     duration_ms=4000, coordinate_space="screen",
                                                                     hwnd=w["hwnd"])))
        th.start()
        time.sleep(0.9)
        t0 = time.time()
        k = tools_screen
        k._send([k._key(0x11), k._key(0x12), k._key(0x10), k._key(0x79), k._key(0x79, flags=2), k._key(0x10, flags=2),
                 k._key(0x12, flags=2), k._key(0x11, flags=2)])      # the user presses the emergency key
        th.join(5)
        took = time.time() - t0
        hk.stop()
        self.assertIn("CANCELLED", result_text(res["r"]))
        self.assertLess(took, 1.0)
        time.sleep(0.4)
        ev = read_json(out, [])
        kinds = [e["kind"] for e in ev]
        self.assertIn("press", kinds)
        self.assertIn("release", kinds)                     # the button was let go
        self.assertEqual(control.buttons_down(), [])
        self.assertIn("READ-ONLY", result_text(self.call("mouse_click", x=p1[0], y=p1[1], coordinate_space="screen")))
        record("emergency_key_during_drag", True, f"stopped in {took*1000:.0f} ms; button released; next request refused")

    def test_7_user_takes_over_the_mouse(self):
        out, w, p1, p2 = self._drag_window()
        res = {}
        th = threading.Thread(target=lambda: res.update(r=self.call("mouse_drag", x1=p1[0], y1=p1[1], x2=p2[0], y2=p2[1],
                                                                     duration_ms=4000, coordinate_space="screen",
                                                                     hwnd=w["hwnd"])))
        th.start()
        time.sleep(0.9)
        control.u32.SetCursorPos(p1[0] + 5, p1[1] + 120)  # the user grabs the mouse
        th.join(5)
        self.assertIn("user moved the mouse", result_text(res["r"]))
        time.sleep(0.4)
        self.assertIn("release", [e["kind"] for e in read_json(out, [])])
        self.assertEqual(control.buttons_down(), [])
        record("user_takeover", True, "moving the mouse during a drag cancels it and releases the button")

    def test_8_secure_desktop_detection(self):
        self.assertEqual(control.input_desktop(), "Default")
        self.assertIsNone(control.needs_user())
        record("secure_desktop_check", True, "normal desktop detected; lock screen / UAC simulated in unit tests")


if __name__ == "__main__":
    unittest.main()
