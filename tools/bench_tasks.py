"""Whole tasks, the way an AI app does them, timed from the first request until the result is on screen (or in hand).
Compares builds on the same PC, each in a throw-away configuration over local HTTP.

    python tools/bench_tasks.py --build <old> --build <new> [--runs 5] --out docs/bench/tasks.json

Tasks
  find_file     find one existing file deep in a big folder (32,000 files): search_files, then the cursor until found
  read_2_pages  read two 200-line pages of a 5,000-line file
  calculator    open Calculator and show 2 + 3 = 5, with a picture of the result
  option        open a program window, tick an option, and confirm it visually (pixel colour in the returned picture)

Per task: time to result, number of requests, bytes of pictures received, and whether the result was right.
The AI's "eyes" (finding where to click) are simulated with the window's known layout, the same for every build.
Estimated time through ChatGPT = requests x 2.5 s (field report) + the measured time.
"""

import argparse
import base64
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tests", "acceptance"))
import bench  # noqa: E402
sys.path.insert(0, ROOT)
from app import tools_screen  # noqa: E402
tools_screen.make_dpi_aware()
from test_window_capture import decode_png, near, GREEN  # noqa: E402

TK = os.path.join(ROOT, "tests", "acceptance", "tk_target.py")
CHATGPT_S_PER_REQUEST = 2.5


class Counter:
    def __init__(self, client):
        self.c, self.requests, self.image_bytes = client, 0, 0

    def call(self, name, args):
        self.requests += 1
        res, _n = bench.call(self.c, name, args)
        for c in res.get("content", []):
            if c.get("type") == "image":
                self.image_bytes += len(base64.b64decode(c["data"]))
        return res


def image_of(res):
    img = [c for c in res["content"] if c["type"] == "image"]
    return decode_png(base64.b64decode(img[0]["data"])) if img else None


def meta_of(res):
    t = [c for c in res["content"] if c["type"] == "text"]
    for x in reversed(t):
        if "\n{" in x["text"]:
            return json.loads(x["text"].split("\n", 1)[1])
    return {}


def make_big_folder(base):
    for i in range(20):
        for j in range(40):
            d = os.path.join(base, f"project{i:02d}", f"src{j:02d}", "lib", "deep")
            os.makedirs(d, exist_ok=True)
            for k in range(40):
                open(os.path.join(d, f"m{k:02d}.py"), "w").close()
    open(os.path.join(base, "project13", "src27", "lib", "deep", "quarterly-report-2026.xlsx"), "w").close()
    with open(os.path.join(base, "long.txt"), "w", encoding="utf-8") as f:
        for i in range(5000):
            f.write(f"line {i}: lorem ipsum dolor sit amet\n")


def client_offset(hwnd, left, top):
    """Where the window's client area starts inside the screenshot (physical pixels)."""
    import ctypes
    import ctypes.wintypes as wt
    p = wt.POINT(0, 0)
    ctypes.windll.user32.ClientToScreen(wt.HWND(hwnd), ctypes.byref(p))
    return p.x - left, p.y - top


def wait_window(k, title):
    for _ in range(60):
        w = k.call("list_windows", {"title_filter": title})["structuredContent"]["windows"]
        if w:
            return w[0]["hwnd"]
        time.sleep(0.25)
    return None


def task_find(k, folder):
    r = k.call("search_files", {"path": folder, "name_pattern": "quarterly-report-2026.xlsx", "max_results": 8})
    sc = r["structuredContent"]
    while not sc["results"] and sc.get("has_more"):
        sc = k.call("search_files", {"cursor": sc["cursor"]})["structuredContent"]
    return bool(sc["results"]) and sc["results"][0]["file"].endswith("quarterly-report-2026.xlsx")


def task_read(k, folder):
    p = os.path.join(folder, "long.txt")
    a = k.call("read_file", {"path": p, "max_lines": 200})["structuredContent"]
    b = k.call("read_file", {"path": p, "offset_line": a.get("next_offset_line") or 200, "max_lines": 200})["structuredContent"]
    return b["text"].startswith("line 200:") and b["text"].splitlines()[-1].startswith("line 399:")


def task_calc(k, _folder, new):
    subprocess.run(["taskkill", "/IM", "CalculatorApp.exe", "/F"], capture_output=True)
    time.sleep(0.8)
    t0 = time.perf_counter()
    k.call("launch_app", {"target": "calc"})
    hwnd = wait_window(k, "Calculator")
    if not hwnd:
        return False, 0
    time.sleep(0.6)
    res = k.call("input_sequence", {"hwnd": hwnd, "screenshot_after": True, "detail": "preview",
                                    "steps": [{"action": "keys", "keys": "esc"}, {"action": "type", "text": "2+3"},
                                              {"action": "keys", "keys": "enter"}]})
    took = time.perf_counter() - t0
    ok = image_of(res) is not None and _calc_shows_5(hwnd)
    k.c.rpc("tools/call", {"name": "window_action", "arguments": {"action": "close", "hwnd": hwnd}})
    return ok, took


def _calc_shows_5(hwnd):
    # checked outside the timed requests, through UI Automation, to be sure the picture shows the right thing
    sys.path.insert(0, ROOT)
    from app import uia
    for _ in range(10):
        try:
            if "Display is 5" in json.dumps(uia.inspect(hwnd, 8, 300, "Display"), ensure_ascii=False):
                return True
        except Exception:
            pass
        time.sleep(0.2)
    return False


def task_option(k, _folder, new):
    title = f"PCC option test {time.time_ns() % 100000}"
    t0 = time.perf_counter()
    k.call("launch_app", {"target": sys.executable.replace("python.exe", "pythonw.exe"),
                          "arguments": f'"{TK}" 300 200 "{title}"'})
    hwnd = wait_window(k, title)
    if not hwnd:
        return False, 0
    time.sleep(0.5)
    shot = k.call("take_screenshot", {"hwnd": hwnd, "detail": "preview"})   # the AI looks at the window
    m = meta_of(shot)
    s, left, top = m["scale"], m["screen_left"], m["screen_top"]
    # the AI "sees" the checkbox: its place in this window (same layout every run)
    ox, oy = client_offset(hwnd, left, top)
    cx, cy = (ox + 240 + 10) * s, (oy + 140 + 12) * s
    if new:
        res = k.call("input_sequence", {"hwnd": hwnd, "shot_id": m["shot_id"], "screenshot_after": True,
                                        "detail": "preview", "steps": [{"action": "click", "x": int(cx), "y": int(cy)}]})
    else:
        k.call("mouse_click", {"x": int(cx), "y": int(cy), "hwnd": hwnd})
        time.sleep(0.15)
        res = k.call("take_screenshot", {"hwnd": hwnd, "detail": "preview"})   # look again to confirm
    took = time.perf_counter() - t0
    img = image_of(res)
    m2 = meta_of(res) if not new else {}
    ok = False
    if img:
        w, h, px = img
        sc = (m2.get("scale") or s)
        ok = near(px(int((ox + 120) * sc), int((oy + 70) * sc)), GREEN, 60)
    subprocess.run(["taskkill", "/FI", f"WINDOWTITLE eq {title}", "/F"], capture_output=True)
    return ok, took


def run_build(build, runs):
    work = tempfile.mkdtemp(prefix="pcc-tasks-", dir="C:\\PCC-E2E" if os.path.isdir("C:\\PCC-E2E") else None)
    home, folder, token = bench.prepare(build, work, 18950 + hash(build) % 40)
    make_big_folder(folder)
    srv = bench.start_http(home)
    version = open(os.path.join(home, "app", "__init__.py"), encoding="utf-8").read().split('VERSION = "')[1].split('"')[0]
    new = version >= "1.3.2"
    out = {"version": version, "tasks": {}}
    try:
        h = bench.Http(f"http://127.0.0.1:{home and bench_port(home)}", token)
        bench.init(h)
        for name, fn in (("find_file", task_find), ("read_2_pages", task_read), ("calculator", task_calc),
                         ("option", task_option)):
            rows = []
            for _ in range(runs):
                k = Counter(h)
                if name in ("calculator", "option"):
                    ok, took = fn(k, folder, new)
                else:
                    t0 = time.perf_counter()
                    ok = fn(k, folder)
                    took = time.perf_counter() - t0
                rows.append({"ms": round(took * 1000), "requests": k.requests, "image_kib": round(k.image_bytes / 1024, 1),
                             "ok": ok})
            good = [r for r in rows if r["ok"]]
            med = lambda key: statistics.median(r[key] for r in good) if good else None  # noqa: E731
            out["tasks"][name] = {"runs": rows, "n": len(rows), "ok": f"{len(good)}/{runs}", "median_ms": med("ms"),
                                  "p95_ms": p95([r["ms"] for r in good]), "requests": med("requests"),
                                  "requests_max": max((r["requests"] for r in good), default=None),
                                  "image_kib": med("image_kib"),
                                  "estimated_chatgpt_s": round(med("requests") * CHATGPT_S_PER_REQUEST
                                                               + med("ms") / 1000, 1) if good else None}
    finally:
        srv.kill()
        shutil.rmtree(work, ignore_errors=True)
    return out


def p95(xs):
    """Nearest-rank 95th percentile."""
    xs = sorted(xs)
    if not xs:
        return None
    import math
    return xs[max(0, math.ceil(0.95 * len(xs)) - 1)]


def tunnel_tasks(runs):
    """Through the owner's running app and its public tunnel, read-only requests only (URL/token never printed)."""
    cfg = json.load(open(os.path.join(ROOT, "config", "config.json"), encoding="utf-8-sig"))
    url = (cfg.get("public_url") or "").strip() or open(os.path.join(ROOT, "state", "public_url.txt")).read().strip()
    h = bench.Http(url, cfg["local_api_token"])
    bench.init(h)
    desk = os.path.join(os.path.expanduser("~"), "Desktop")
    out = {}
    for name, tool, args in (("one request (server_info)", "server_info", {}),
                             ("find the app shortcut on the real Desktop (search_files)", "search_files",
                              {"path": desk, "name_pattern": "PC Control MCP.lnk", "max_results": 8}),
                             ("window picture, preview (take_screenshot)", "take_screenshot", {"detail": "preview"})):
        times, kib = [], []
        for _ in range(runs):
            time.sleep(0.7)  # the free ngrok plan drops connections that come too fast
            t = time.perf_counter()
            res, n = bench.call(h, tool, args)
            times.append((time.perf_counter() - t) * 1000)
            kib.append(n / 1024)
        out[name] = {"n": runs, "median_ms": round(statistics.median(times)), "p95_ms": round(p95(times)),
                     "reply_kib": round(statistics.median(kib), 1)}
    info, _ = bench.call(h, "server_info", {})
    out["_server"] = {"version": info["structuredContent"]["version"], "mode": info["structuredContent"]["permission"]["mode"]}
    return out


def bench_port(home):
    cfg = json.load(open(os.path.join(home, "config", "config.json"), encoding="utf-8-sig"))
    return cfg["port"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="append", required=True)
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--out")
    ap.add_argument("--tunnel", action="store_true")
    a = ap.parse_args()
    rep = {"date": time.strftime("%Y-%m-%d %H:%M"), "runs": a.runs,
           "chatgpt_seconds_per_request_assumed": CHATGPT_S_PER_REQUEST, "builds": []}
    for b in a.build:
        print("tasks on", os.path.basename(os.path.normpath(b)), flush=True)
        rep["builds"].append(run_build(os.path.abspath(b), a.runs))
    if a.tunnel:
        print("tunnel", flush=True)
        rep["tunnel"] = tunnel_tasks(a.runs)
    text = json.dumps(rep, indent=1, ensure_ascii=False)
    print(text)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(text)


if __name__ == "__main__":
    main()
