"""Window and pane capture, clicks tied to their screenshot, and the look-act-check sequence, on a real window.
Moves the real mouse for a few seconds. Run:  python -m unittest acceptance.test_window_capture -v   (from tests/)"""

import json
import os
import struct
import subprocess
import sys
import threading
import time
import unittest
import zlib

import base64

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from helpers import Sandbox, result_json, result_text  # noqa: E402
from app import tools_screen  # noqa: E402

tools_screen.make_dpi_aware()
RED, BLUE, GREEN = (0xd0, 0x18, 0x18), (0x18, 0x30, 0xd0), (0x18, 0xc0, 0x18)


def decode_png(data):
    """Our own PNGs: 8-bit RGB, filter 0 on every row."""
    w, h = struct.unpack(">II", data[16:24])
    pos, idat = 8, b""
    while pos < len(data):
        n = struct.unpack(">I", data[pos:pos + 4])[0]
        if data[pos + 4:pos + 8] == b"IDAT":
            idat += data[pos + 8:pos + 8 + n]
        pos += 12 + n
    raw = zlib.decompress(idat)
    return w, h, lambda x, y: tuple(raw[y * (w * 3 + 1) + 1 + x * 3: y * (w * 3 + 1) + 4 + x * 3])


def near(c, ref, tol=40):
    return all(abs(a - b) <= tol for a, b in zip(c, ref))


class Target:
    def __init__(self, x=300, y=200):
        self.p = subprocess.Popen([sys.executable, os.path.join(HERE, "tk_target.py"), str(x), str(y)],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.info = json.loads(self.p.stdout.readline())
        self.clicks, self.moves = [], []
        threading.Thread(target=self._read, daemon=True).start()
        time.sleep(0.5)

    def _read(self):
        for line in self.p.stdout:
            line = line.strip()
            if line == "clicked":
                self.clicks.append(time.time())
            elif line == "moved":
                self.moves.append(time.time())
            elif line.startswith("{"):
                self.info = json.loads(line)

    def send(self, cmd, wait=0.6):
        self.p.stdin.write(cmd + "\n")
        self.p.stdin.flush()
        time.sleep(wait)

    def close(self):
        try:
            self.send("quit", 0.3)
            self.p.wait(5)
        except Exception:
            self.p.kill()


class WindowCaptureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sb = Sandbox().start(screen=tools_screen, mode="full")
        cls.t = Target()

    @classmethod
    def tearDownClass(cls):
        cls.t.close()
        cls.sb.close()

    def shot(self, **a):
        res = self.sb.call("take_screenshot", a)
        self.assertFalse(res["isError"], res)
        img = [c for c in res["content"] if c["type"] == "image"][0]
        meta = json.loads([c for c in res["content"] if c["type"] == "text"][-1]["text"].split("\n", 1)[1])
        return decode_png(base64.b64decode(img["data"])), meta

    def test_1_window_capture_shows_only_that_window_even_when_covered(self):
        top = self.t.info["top"]
        self.t.send("cover")
        try:
            (w, h, px), meta = self.shot(hwnd=top)
            self.assertEqual(meta["source"], "window")
            self.assertTrue(near(px(w - 30, h - 20), RED), px(w - 30, h - 20))   # the window, not the cover
            (w2, h2, px2), meta2 = self.shot(hwnd=top, source="screen")
            self.assertTrue(near(px2(w2 - 30, h2 - 20), GREEN), "screen source shows what covers it")
        finally:
            self.t.send("uncover")

    def test_2_child_pane_capture(self):
        kids = result_json(self.sb.call("list_windows", {"children_of": self.t.info["top"]}))["children"]
        pane = next(k for k in kids if k["hwnd"] == self.t.info["child"])
        (w, h, px), meta = self.shot(hwnd=pane["hwnd"], detail="full")
        self.assertEqual((w, h), (pane["width"], pane["height"]))
        self.assertTrue(near(px(w // 2, h // 2), BLUE), px(w // 2, h // 2))

    def test_3_region_inside_window_and_preview(self):
        bx, by, bw, bh = self.t.info["button"]
        (w, h, px), meta = self.shot(hwnd=self.t.info["top"], region={"x": 0, "y": 0, "width": 150, "height": 90},
                                     detail="full")
        self.assertEqual((w, h), (150, 90))
        (_, _, _), prev = self.shot(hwnd=self.t.info["top"], detail="preview")
        (_, _, _), full = self.shot(hwnd=self.t.info["top"], detail="full")
        self.assertLessEqual(prev["png_bytes"], full["png_bytes"])

    def test_4_click_uses_the_window_shot(self):
        bx, by, bw, bh = self.t.info["button"]
        (w, h, px), meta = self.shot(hwnd=self.t.info["top"], detail="preview")
        s = meta["scale"]
        n = len(self.t.clicks)
        r = self.sb.call("mouse_click", {"x": int((bx + bw / 2) * s), "y": int((by + bh / 2) * s),
                                         "shot_id": meta["shot_id"], "hwnd": self.t.info["top"]})
        self.assertFalse(r["isError"], r)
        time.sleep(0.4)
        self.assertEqual(len(self.t.clicks), n + 1, "the button received exactly one click")

    def test_5_stale_shot_after_the_window_moved(self):
        bx, by, bw, bh = self.t.info["button"]
        (w, h, px), meta = self.shot(hwnd=self.t.info["top"])
        self.t.send("move 360 240")
        n = len(self.t.clicks)
        r = self.sb.call("mouse_click", {"x": int((bx + bw / 2) * meta["scale"]), "y": int((by + bh / 2) * meta["scale"]),
                                         "shot_id": meta["shot_id"]})
        self.assertIn("STALE SCREENSHOT", result_text(r))
        time.sleep(0.3)
        self.assertEqual(len(self.t.clicks), n, "nothing clicked")
        self.t.send("move 300 200")

    def test_6_sequence_returns_the_window_picture(self):
        bx, by, bw, bh = self.t.info["button"]
        (w, h, px), meta = self.shot(hwnd=self.t.info["top"])
        s = meta["scale"]
        n = len(self.t.clicks)
        res = self.sb.call("input_sequence", {"hwnd": self.t.info["top"], "shot_id": meta["shot_id"],
                                              "screenshot_after": True, "detail": "preview",
                                              "steps": [{"action": "click", "x": int((bx + bw / 2) * s),
                                                         "y": int((by + bh / 2) * s)}]})
        self.assertFalse(res["isError"], res)
        out = json.loads(res["content"][0]["text"])
        self.assertEqual(out["last_completed_step"], 1)
        self.assertTrue(any(c["type"] == "image" for c in res["content"]))
        time.sleep(0.3)
        self.assertEqual(len(self.t.clicks), n + 1)

    def test_7_sequence_stops_when_the_window_moves(self):
        bx, by, bw, bh = self.t.info["button"]
        (w, h, px), meta = self.shot(hwnd=self.t.info["top"])
        s = meta["scale"]
        n = len(self.t.clicks)
        t0 = time.time()
        threading.Timer(0.3, lambda: self.t.send("move 340 230", 0)).start()
        res = self.sb.call("input_sequence", {"hwnd": self.t.info["top"], "shot_id": meta["shot_id"],
                                              "screenshot_after": True,
                                              "steps": [{"action": "wait", "ms": 3000},
                                                        {"action": "click", "x": int((bx + bw / 2) * s),
                                                         "y": int((by + bh / 2) * s)}]})
        out = json.loads(res["content"][0]["text"]) if not res["isError"] else {}
        self.assertTrue(self.t.moves and self.t.moves[-1] - t0 < 3.0,
                        "the test window must really have moved before the click step")
        self.assertEqual(out.get("last_completed_step"), 1, res)
        self.assertEqual(out["stopped"]["step"], 2)
        self.assertIn("moved", out["stopped"]["reason"])
        time.sleep(0.3)
        self.assertEqual(len(self.t.clicks), n, "the click after the move was not sent")
        self.t.send("move 300 200")

    def test_8_uncovered_window_is_captured_without_disturbing_the_program(self):
        """Nothing covers the window: it is captured from the screen, and the program keeps reacting at once."""
        delays = []
        for _ in range(4):
            (_, _, _), meta = self.shot(hwnd=self.t.info["top"])
            self.assertEqual(meta["source"], "screen")
            n, t0 = len(self.t.moves), time.time()
            self.t.send("move 320 210", 0)
            while len(self.t.moves) == n and time.time() - t0 < 5:
                time.sleep(0.02)
            delays.append(time.time() - t0)
            self.t.send("move 300 200", 0.4)
        self.assertLess(max(delays), 0.5, delays)


if __name__ == "__main__":
    unittest.main()
