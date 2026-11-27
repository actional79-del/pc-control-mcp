"""Two-screen check (for example 100 % and 150 % scaling): window screenshot + click on every screen, and a move
between screens that must make the old screenshot stale.

    python tools/monitor_check.py            (moves the real mouse for a few seconds; prints a JSON report)

For each screen: the test window moves there, a window screenshot is taken, its button is clicked through the
screenshot's pixels and the window confirms the click. Then the window moves to the next screen and a click with the
old shot_id must be refused (STALE SCREENSHOT) with nothing clicked. Runs in a throw-away configuration.
"""

import ctypes
import ctypes.wintypes as wt
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "tests", "acceptance"))
from helpers import Sandbox, result_text  # noqa: E402
from app import tools_screen  # noqa: E402
from test_window_capture import Target  # noqa: E402

tools_screen.make_dpi_aware()


def monitors():
    out = []
    shcore = ctypes.windll.shcore

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HMONITOR, wt.HDC, ctypes.POINTER(wt.RECT), wt.LPARAM)
    def each(h, _dc, r, _):
        dx, dy = wt.UINT(), wt.UINT()
        shcore.GetDpiForMonitor(h, 0, ctypes.byref(dx), ctypes.byref(dy))
        rc = r.contents
        out.append({"x": rc.left, "y": rc.top, "width": rc.right - rc.left, "height": rc.bottom - rc.top,
                    "scaling_percent": round(dx.value * 100 / 96)})
        return True
    ctypes.windll.user32.EnumDisplayMonitors(None, None, each, 0)
    return out


def main():
    mons = monitors()
    sb = Sandbox().start(screen=tools_screen, mode="full")
    t = Target(mons[0]["x"] + 100, mons[0]["y"] + 100)
    rep = {"screens": mons, "results": []}
    try:
        prev = None
        for m in mons:
            t.send(f"move {m['x'] + m['width'] // 3} {m['y'] + m['height'] // 3}", 1.0)
            t.send("info", 0.5)
            row = {"screen": f"{m['width']}x{m['height']} at {m['scaling_percent']}%"}
            if prev:   # the screenshot from the previous screen must now be refused
                n = len(t.clicks)
                r = sb.call("mouse_click", {"x": prev[1], "y": prev[2], "shot_id": prev[0]})
                time.sleep(0.4)
                row["old_shot_refused"] = "STALE SCREENSHOT" in result_text(r) and len(t.clicks) == n
            res = sb.call("take_screenshot", {"hwnd": t.info["top"]})
            meta = json.loads(res["content"][1]["text"].split("\n", 1)[1])
            bx, by, bw, bh = t.info["button"]
            x, y = int((bx + bw / 2) * meta["scale"]), int((by + bh / 2) * meta["scale"])
            n = len(t.clicks)
            r = sb.call("mouse_click", {"x": x, "y": y, "shot_id": meta["shot_id"], "hwnd": t.info["top"]})
            time.sleep(0.5)
            row.update(window_px=f"{meta['screen_width']}x{meta['screen_height']}", click_ok=len(t.clicks) == n + 1,
                       click_error=result_text(r) if r["isError"] else "")
            rep["results"].append(row)
            prev = (meta["shot_id"], x, y)
        if len(mons) < 2:
            rep["note"] = "only one screen is connected: connect a second screen (e.g. 150 %) and run again"
    finally:
        t.close()
        sb.close()
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
