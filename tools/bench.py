"""Latency benchmark: the same requests over stdio, local HTTP and (optionally) the public tunnel, for one or two
builds on the same PC. Prints and saves median / p95 per request and the time of a whole task
("open Calculator and show 5").

    python tools/bench.py --build <folder> [--build <folder2>] [--samples 30] [--tunnel] [--calc 5] --out docs/bench.json

Each build runs in a throw-away configuration (its own port, token and state folder) with a test folder it creates,
so nothing of the owner's setup is touched. --tunnel measures the owner's RUNNING server through its public URL with
read-only requests only; the URL and the token are read from its config and never printed or saved.
"""

import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
KNOWN = "PC Control MCP.lnk"


# ---------------------------------------------------------------- clients ----
class Http:
    def __init__(self, url, token):
        self.url, self.token, self.sid, self.n = url.rstrip("/") + "/mcp", token, None, 0

    def rpc(self, method, params=None):
        self.n += 1
        body = json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}}).encode()
        h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
             "Authorization": "Bearer " + self.token, "User-Agent": "pcc-bench/1"}
        if self.sid:
            h["Mcp-Session-Id"] = self.sid
        with urllib.request.urlopen(urllib.request.Request(self.url, body, h), timeout=180) as r:
            self.sid = r.headers.get("Mcp-Session-Id") or self.sid
            data = r.read()
        return json.loads(data), len(data)

    def close(self):
        pass


class Stdio:
    def __init__(self, cmd, env=None):
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  env=env)
        self.n = 0

    def rpc(self, method, params=None):
        self.n += 1
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method,
                                       "params": params or {}}).encode() + b"\n")
        self.p.stdin.flush()
        line = self.p.stdout.readline()
        return json.loads(line), len(line)

    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(5)
        except Exception:
            self.p.kill()


def init(c):
    c.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                         "clientInfo": {"name": "pcc-bench", "version": "1"}})


def call(c, name, args):
    d, n = c.rpc("tools/call", {"name": name, "arguments": args})
    res = d.get("result") or {}
    if res.get("isError"):
        raise RuntimeError(f"{name}: " + res["content"][0]["text"][:200])
    return res, n


# ---------------------------------------------------------------- setup ----
def make_folder(base):
    """46 entries at the top (like the field test) and a deep tree below, the known shortcut at the top."""
    os.makedirs(base, exist_ok=True)
    open(os.path.join(base, KNOWN), "wb").close()
    for i in range(30):
        open(os.path.join(base, f"note{i:02d}.txt"), "w").close()
    for i in range(15):
        for j in range(20):
            d = os.path.join(base, f"project{i:02d}", f"src{j:02d}", "lib", "deep")
            os.makedirs(d, exist_ok=True)
            for k in range(15):
                open(os.path.join(d, f"m{k:02d}.py"), "w").close()


def prepare(build, work, port):
    """Copy the build's app/ and pcctl.py into a scratch home with its own config and a granted session."""
    home = os.path.join(work, "home")
    shutil.copytree(os.path.join(build, "app"), os.path.join(home, "app"),
                    ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(os.path.join(build, "pcctl.py"), home)
    folder = os.path.join(work, "Desk")
    make_folder(folder)
    code = (
        "import sys, json; sys.path.insert(0, sys.argv[1]);"
        "from app import config;"
        "p = sys.argv[1] + '/config/config.json';"
        "config.init_config(p, overrides={'port': int(sys.argv[3]), 'allowed_roots': [sys.argv[2]], 'tunnel': 'none'});"
        "cfg = config.load_config(p);"
        "from app.permissions import Session; Session(cfg.state_dir).grant('full', 3600, [], []);"
        "print(json.dumps({'token': cfg['local_api_token']}))")
    out = subprocess.check_output([sys.executable, "-c", code, home, folder, str(port)])
    return home, folder, json.loads(out)["token"]


SERVE = ("import sys; sys.path.insert(0, sys.argv[1]);"
         "from app import config, tools_screen; tools_screen.make_dpi_aware();"
         "from app.server import PCControlServer;"
         "cfg = config.load_config(sys.argv[1] + '/config/config.json');"
         "s = PCControlServer(cfg, screen=tools_screen, quiet=True, show_code=False);"
         "print('READY', flush=True); s.serve_forever(poll_interval=0.2)")


def start_http(home):
    p = subprocess.Popen([sys.executable, "-c", SERVE, home], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    assert p.stdout.readline().strip() == b"READY"
    return p


# ---------------------------------------------------------------- measure ----
def stats(xs):
    xs = sorted(xs)
    p95 = xs[min(len(xs) - 1, int(round(0.95 * len(xs) + 0.5)) - 1)]
    return {"n": len(xs), "median_ms": round(statistics.median(xs), 1), "p95_ms": round(p95, 1),
            "min_ms": round(xs[0], 1)}


def cases(folder, preview):
    c = [("server_info", {}),
         ("list_directory (46 entries)", "list_directory", {"path": folder}),
         ("search_files known name, max 1", "search_files", {"path": folder, "name_pattern": KNOWN, "max_results": 1}),
         ("search_files known name, max 8", "search_files", {"path": folder, "name_pattern": KNOWN, "max_results": 8}),
         ("run_powershell [int](2+3)", "run_powershell", {"command": "[int](2+3)"}),
         ("screenshot 800", "take_screenshot", {"max_width": 800}),
         ("screenshot 1600", "take_screenshot", {"max_width": 1600})]
    if preview:
        c.append(("screenshot preview", "take_screenshot", {"detail": "preview"}))
    return [(x[0], x[0], x[1]) if len(x) == 2 else x for x in c]


def run_cases(client, folder, samples, preview, read_only=False, pause=0.0):
    out = {}
    for label, tool, args in cases(folder, preview):
        if read_only and tool == "run_powershell":
            continue
        times, sizes, server = [], [], []
        for _ in range(samples):
            time.sleep(pause)
            t = time.perf_counter()
            try:
                res, n = call(client, tool, args)
            except Exception as e:  # noqa: BLE001
                out[label] = {"error": str(e)[:200]}
                break
            times.append((time.perf_counter() - t) * 1000)
            sizes.append(n)
            m = (res.get("_meta") or {}).get("pcc/timing")
            if m:
                server.append(m["server_ms"])
        else:
            out[label] = dict(stats(times), reply_kib=round(statistics.median(sizes) / 1024, 1))
            if server:
                out[label]["server_median_ms"] = round(statistics.median(server), 1)
    return out


def calc_task(client, runs, new):
    """Open Calculator, make it show 5, read the display. Time from the first request to the answer."""
    res = []
    for _ in range(runs):
        subprocess.run(["taskkill", "/IM", "CalculatorApp.exe", "/F"], capture_output=True)
        time.sleep(0.8)
        t, calls = time.perf_counter(), 0
        call(client, "launch_app", {"target": "calc"}); calls += 1
        hwnd = None
        for _ in range(40):
            w, _n = call(client, "list_windows", {"title_filter": "Calculator"}); calls += 1
            wins = w["structuredContent"].get("windows", [])
            if wins:
                hwnd = wins[0]["hwnd"]
                break
            time.sleep(0.25)
        if not hwnd:
            res.append({"error": "Calculator window did not appear"})
            continue
        time.sleep(0.6)  # first paint
        if new:
            call(client, "input_sequence", {"hwnd": hwnd, "steps": [{"action": "keys", "keys": "esc"},
                                                                     {"action": "type", "text": "2+3"},
                                                                     {"action": "keys", "keys": "enter"}]}); calls += 1
        else:
            call(client, "press_keys", {"keys": "esc", "hwnd": hwnd}); calls += 1
            call(client, "type_text", {"text": "2", "hwnd": hwnd}); calls += 1
            call(client, "type_text", {"text": "+", "hwnd": hwnd}); calls += 1
            call(client, "type_text", {"text": "3", "hwnd": hwnd}); calls += 1
            call(client, "press_keys", {"keys": "enter", "hwnd": hwnd}); calls += 1
        shown = ""
        for _ in range(10):
            r, _n = call(client, "ui_inspect", {"hwnd": hwnd, "name_filter": "Display", "max_depth": 8}); calls += 1
            txt = json.dumps(r.get("structuredContent", {}), ensure_ascii=False)
            if "Display is 5" in txt:
                shown = "5"
                break
            time.sleep(0.2)
        res.append({"ms": round((time.perf_counter() - t) * 1000), "calls": calls, "shows": shown or "?"})
        call(client, "window_action", {"action": "close", "hwnd": hwnd})
    ok = [r["ms"] for r in res if r.get("shows") == "5"]
    return {"runs": res, "median_ms": round(statistics.median(ok)) if ok else None,
            "calls": res[0].get("calls") if res else None}


def tool_names(client):
    d, _ = client.rpc("tools/list")
    return sorted(t["name"] for t in d["result"]["tools"])


def bench_build(build, samples, calc_runs):
    name = "unknown"
    vf = os.path.join(build, "app", "__init__.py")
    for line in open(vf, encoding="utf-8"):
        if line.startswith("VERSION"):
            name = line.split("=")[1].strip().strip('"')
    work = tempfile.mkdtemp(prefix="pcc-bench-", dir="C:\\PCC-E2E" if os.path.isdir("C:\\PCC-E2E") else None)
    port = 18800 + (hash(build) % 400)
    home, folder, token = prepare(build, work, port)
    out = {"version": name}
    preview = name >= "1.3.1"
    srv = start_http(home)
    try:
        h = Http(f"http://127.0.0.1:{port}", token)
        init(h)
        out["tools_http_full"] = tool_names(h)
        out["http_local"] = run_cases(h, folder, samples, preview)
        if calc_runs:
            out["calculator_task"] = calc_task(h, calc_runs, preview)
    finally:
        srv.kill()
    s = Stdio([sys.executable, os.path.join(home, "pcctl.py"), "stdio", "--name", "bench"])
    try:
        init(s)
        out["tools_stdio_full"] = tool_names(s)
        out["stdio"] = run_cases(s, folder, samples, preview)
    finally:
        s.close()
    s = Stdio([sys.executable, os.path.join(home, "pcctl.py"), "stdio", "--name", "bench-ro", "--read-only"])
    try:
        init(s)
        out["tools_stdio_read_only"] = tool_names(s)
    finally:
        s.close()
    shutil.rmtree(work, ignore_errors=True)
    return out


def bench_tunnel(samples):
    cfg = json.load(open(os.path.join(ROOT, "config", "config.json"), encoding="utf-8-sig"))
    url = (cfg.get("public_url") or "").strip()
    if not url:
        p = os.path.join(ROOT, "state", "public_url.txt")
        url = open(p, encoding="utf-8").read().strip() if os.path.exists(p) else ""
    if not url:
        return {"error": "no public URL (is the tunnel running?)"}
    h = Http(url, cfg["local_api_token"])
    init(h)
    d, _ = h.rpc("tools/call", {"name": "server_info", "arguments": {}})
    info = d["result"]["structuredContent"]
    desk = os.path.join(os.path.expanduser("~"), "Desktop")
    out = {"version": info.get("version"), "mode": info["permission"]["mode"], "tools": tool_names(h)}
    preview = (info.get("version") or "") >= "1.3.1"
    # paced: the free ngrok plan closes connections when requests come too fast
    out["tunnel"] = run_cases(h, desk, samples, preview, read_only=True, pause=0.7)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="append", default=[])
    ap.add_argument("--samples", type=int, default=30)
    ap.add_argument("--calc", type=int, default=0)
    ap.add_argument("--tunnel", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args()
    report = {"date": time.strftime("%Y-%m-%d %H:%M"), "samples": a.samples, "builds": []}
    for b in a.build:
        print("benchmarking", os.path.basename(os.path.normpath(b)), flush=True)
        report["builds"].append(bench_build(os.path.abspath(b), a.samples, a.calc))
    if a.tunnel:
        print("benchmarking the running server through its public URL", flush=True)
        report["tunnel"] = bench_tunnel(a.samples)
    text = json.dumps(report, indent=1, ensure_ascii=False)
    home = os.path.expanduser("~")
    text = text.replace(home.replace("\\", "\\\\"), "%USERPROFILE%")
    print(text)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text)


if __name__ == "__main__":
    main()
