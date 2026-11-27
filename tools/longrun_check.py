"""Long-use checks on a fresh copy taken from the release ZIP, started the way a user starts it (pythonw pcctl.py gui).

    python tools/longrun_check.py lifecycle <zip>        ~3 minutes
    python tools/longrun_check.py soak <zip> [idle_min] [shots_min]   default 10 + 10 minutes

lifecycle  1. a grant that ends after a restart of the app: still on after the restart, read-only at its end, a change
              is refused, and Windows' "keep awake" request is released
           2. Revoke now while input_sequence runs: it stops, reports last_completed_step, nothing after the revoke
           3. keep-awake is held while control is on and released at read-only (read from Windows itself:
              CallNtPowerInformation SystemExecutionState)
soak       CPU, memory, handles of the app (python + its status window) and log growth, while idle and while taking a
           screenshot every second. The copy uses its own port, folder and token; the owner's setup is not used.
"""

import ctypes
import ctypes.wintypes as wt
import json
import os
import shutil
import statistics
import subprocess
import sys
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bench  # noqa: E402

PORT = 18777
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
psapi = ctypes.WinDLL("psapi")


class PMC(ctypes.Structure):
    _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t)]


def exec_state():
    v = ctypes.c_ulong(0)
    ctypes.WinDLL("powrprof").CallNtPowerInformation(16, None, 0, ctypes.byref(v), ctypes.sizeof(v))
    return v.value


def proc_stats(pid):
    h = k32.OpenProcess(0x1000 | 0x0010, False, pid)  # QUERY_LIMITED_INFORMATION | VM_READ
    if not h:
        return None
    try:
        c, e, kt, ut = wt.FILETIME(), wt.FILETIME(), wt.FILETIME(), wt.FILETIME()
        k32.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e), ctypes.byref(kt), ctypes.byref(ut))
        cpu = ((kt.dwHighDateTime << 32 | kt.dwLowDateTime) + (ut.dwHighDateTime << 32 | ut.dwLowDateTime)) / 1e7
        m = PMC()
        m.cb = ctypes.sizeof(m)
        psapi.GetProcessMemoryInfo(h, ctypes.byref(m), m.cb)
        hc = wt.DWORD()
        k32.GetProcessHandleCount(h, ctypes.byref(hc))
        return {"cpu_s": cpu, "ws": m.WorkingSetSize, "private": m.PagefileUsage, "handles": hc.value}
    finally:
        k32.CloseHandle(h)


def tree(root_pid, snapshot):
    kids, todo = {root_pid}, [root_pid]
    while todo:
        p = todo.pop()
        for x in snapshot:
            if x["ppid"] == p and x["pid"] not in kids:
                kids.add(x["pid"])
                todo.append(x["pid"])
    return {p: next((x["name"] for x in snapshot if x["pid"] == p), "?") for p in kids}


class Copy:
    """A fresh copy of the ZIP with its own configuration, run like the desktop shortcut."""

    def __init__(self, zpath):
        self.base = os.path.join("C:\\PCC-E2E", "longrun-" + time.strftime("%H%M%S"))
        os.makedirs(self.base)
        with zipfile.ZipFile(zpath) as z:
            z.extractall(self.base)
        self.home = os.path.join(self.base, os.listdir(self.base)[0])
        self.folder = os.path.join(self.base, "work")
        os.makedirs(self.folder)
        sys.path.insert(0, self.home)
        from app import config
        self.cfg_path = os.path.join(self.home, "config", "config.json")
        config.init_config(self.cfg_path, overrides={"port": PORT, "allowed_roots": [self.folder], "tunnel": "none"})
        self.cfg = config.load_config(self.cfg_path)
        from app.permissions import Session
        self.session = Session(self.cfg.state_dir)
        self.p = None

    def start(self, *extra):
        pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        self.p = subprocess.Popen([pyw, os.path.join(self.home, "pcctl.py"), "gui", *extra], cwd=self.home)
        for _ in range(80):
            try:
                self.http = bench.Http(f"http://127.0.0.1:{PORT}", self.cfg["local_api_token"])
                bench.init(self.http)
                return self
            except Exception:
                time.sleep(0.25)
        raise RuntimeError("the app did not start")

    def stop(self):
        subprocess.run([sys.executable, os.path.join(self.home, "pcctl.py"), "stop"], capture_output=True)
        if self.p:
            try:
                self.p.wait(10)
            except Exception:
                self.p.kill()
        time.sleep(1.5)

    def call(self, name, args=None):
        d, n = self.http.rpc("tools/call", {"name": name, "arguments": args or {}})
        return d["result"], n

    def pid(self):
        return int(open(os.path.join(self.cfg.state_dir, "server.pid")).read().strip())

    def logs_bytes(self):
        return sum(os.path.getsize(os.path.join(self.cfg.log_dir, f)) for f in os.listdir(self.cfg.log_dir))


def wait_state(want_bit, timeout=30):
    t = time.time()
    while time.time() - t < timeout:
        if bool(exec_state() & 1) == want_bit:
            return round(time.time() - t, 1)
        time.sleep(0.5)
    return None


def lifecycle(zpath):
    rep = {"baseline_execution_state": hex(exec_state())}
    c = Copy(zpath).start()
    try:
        # 1. a grant that ends after the app restarts
        c.session.grant("full", 75)
        rep["awake_held_after_grant_s"] = wait_state(True)
        c.stop()
        c.start()
        info, _ = c.call("server_info")
        rep["mode_after_restart"] = info["structuredContent"]["permission"]["mode"]
        rep["awake_held_after_restart_s"] = wait_state(True)
        left = c.session.read()["remaining_sec"]
        time.sleep(left + 2)
        info, _ = c.call("server_info")
        rep["mode_after_end"] = info["structuredContent"]["permission"]["mode"]
        r, _ = c.call("make_directory", {"path": os.path.join(c.folder, "after-end")})
        rep["change_after_end_refused"] = r["isError"] and "READ-ONLY" in r["content"][0]["text"]
        rep["nothing_created"] = not os.path.exists(os.path.join(c.folder, "after-end"))
        rep["awake_released_after_end_s"] = wait_state(False)
        # 2. Revoke now during input_sequence
        c.session.grant("full", 600)
        rep["awake_held_before_sequence_s"] = wait_state(True)
        import threading
        threading.Timer(1.0, lambda: c.session.revoke("owner pressed Revoke now (test)")).start()
        r, _ = c.call("input_sequence", {"steps": [{"action": "wait", "ms": 600}, {"action": "wait", "ms": 1500},
                                                   {"action": "keys", "keys": "shift"},
                                                   {"action": "wait", "ms": 500}]})
        out = json.loads(r["content"][0]["text"]) if not r["isError"] else {"error": r["content"][0]["text"]}
        rep["revoke_mid_sequence"] = {"last_completed_step": out.get("last_completed_step"),
                                      "stopped": (out.get("stopped") or {}).get("reason") or out.get("error"),
                                      "keys_step_not_done": all(s["action"] != "keys" for s in out.get("steps", []))}
        rep["awake_released_after_revoke_s"] = wait_state(False)
    finally:
        c.stop()
    rep["ok"] = (rep["mode_after_restart"] == "full" and rep["mode_after_end"] == "read"
                 and rep["change_after_end_refused"] and rep["nothing_created"]
                 and rep["awake_held_after_grant_s"] is not None and rep["awake_released_after_end_s"] is not None
                 and rep["revoke_mid_sequence"]["last_completed_step"] == 1
                 and rep["revoke_mid_sequence"]["keys_step_not_done"]
                 and rep["awake_held_before_sequence_s"] is not None
                 and rep["awake_released_after_revoke_s"] is not None)
    print(json.dumps(rep, indent=1))
    shutil.rmtree(c.base, ignore_errors=True)
    return rep["ok"]


def soak(zpath, idle_min=10.0, shots_min=10.0, every=5.0, background=False):
    c = Copy(zpath).start(*(["--background"] if background else []))
    from app import tools_proc  # noqa: E402  (from the copy)
    c.session.grant("full", 7200)
    time.sleep(3)
    root = c.pid()
    ncpu = os.cpu_count() or 1
    rep = {"cpus": ncpu, "sample_every_s": every, "window": "closed (background mode)" if background else "open",
           "zip_sha256": __import__("hashlib").sha256(open(zpath, "rb").read()).hexdigest(), "phases": []}
    try:
        for phase, minutes in (("idle", idle_min), ("screenshot every second", shots_min)):
            samples, t_end = [], time.time() + minutes * 60
            log0, prev, calls, times, sizes = c.logs_bytes(), None, 0, [], []
            next_sample = time.time()
            while time.time() < t_end:
                if phase != "idle":
                    t = time.perf_counter()
                    args = [{"max_width": 1600}, {"detail": "preview"}][calls % 2]
                    r, n = c.call("take_screenshot", args)
                    times.append((time.perf_counter() - t) * 1000)
                    sizes.append(n)
                    calls += 1
                if c.p.poll() is not None:   # the app stopped by itself: keep its log for the report
                    rep["app_exited"] = {"phase": phase, "after_s": round(minutes * 60 - (t_end - time.time())),
                                         "code": c.p.returncode, "kept_folder": c.base}
                    c.keep = True
                    raise RuntimeError("the app stopped during the soak")
                if time.time() >= next_sample:
                    procs = tree(root, tools_proc._snapshot())
                    st = {p: proc_stats(p) for p in procs}
                    st = {p: s for p, s in st.items() if s}
                    now = time.time()
                    tot = {"t": now, "cpu_s": sum(s["cpu_s"] for s in st.values()),
                           "ws": sum(s["ws"] for s in st.values()), "private": sum(s["private"] for s in st.values()),
                           "handles": sum(s["handles"] for s in st.values()), "procs": len(st),
                           "python_ws": st.get(root, {}).get("ws", 0),
                           "python_private": st.get(root, {}).get("private", 0)}
                    if prev:
                        tot["cpu_pct"] = 100 * (tot["cpu_s"] - prev["cpu_s"]) / ((now - prev["t"]) * ncpu)
                    samples.append(tot)
                    prev = tot
                    next_sample = now + every
                if phase == "idle":
                    time.sleep(0.5)
                else:
                    time.sleep(max(0.0, 1.0 - (time.perf_counter() - t)))
            cpu = [s["cpu_pct"] for s in samples if "cpu_pct" in s]
            mb = lambda b: round(b / 1048576, 1)  # noqa: E731
            row = {"phase": phase, "minutes": minutes, "samples": len(samples),
                   "cpu_pct_of_all_cores": {"median": round(statistics.median(cpu), 2), "max": round(max(cpu), 2)},
                   "memory_mb_all_processes": {"start": mb(samples[0]["ws"]), "end": mb(samples[-1]["ws"]),
                                               "max": mb(max(s["ws"] for s in samples))},
                   "python_memory_mb": {"start": mb(samples[0]["python_ws"]), "end": mb(samples[-1]["python_ws"])},
                   "private_mb": {"start": mb(samples[0]["private"]), "end": mb(samples[-1]["private"]),
                                  "max": mb(max(s["private"] for s in samples))},
                   "python_private_mb": {"start": mb(samples[0]["python_private"]), "end": mb(samples[-1]["python_private"]),
                                         "max": mb(max(s["python_private"] for s in samples))},
                   "handles": {"start": samples[0]["handles"], "end": samples[-1]["handles"]},
                   "processes": samples[-1]["procs"], "log_growth_kib": round((c.logs_bytes() - log0) / 1024, 1)}
            if calls:
                st_t = sorted(times)
                row["screenshots"] = {"n": calls, "median_ms": round(statistics.median(st_t), 1),
                                      "p95_ms": round(st_t[int(0.95 * len(st_t)) - 1], 1),
                                      "first_10_median_ms": round(statistics.median(times[:10]), 1),
                                      "last_10_median_ms": round(statistics.median(times[-10:]), 1),
                                      "reply_kib_median": round(statistics.median(sizes) / 1024, 1),
                                      "log_bytes_per_request": round((c.logs_bytes() - log0) / calls)}
            rep["phases"].append(row)
            print(json.dumps(row), file=sys.stderr, flush=True)  # progress; the result file stays one JSON
    except RuntimeError:
        pass
    finally:
        c.session.revoke("soak done")
        c.stop()
        if not getattr(c, "keep", False):
            shutil.rmtree(c.base, ignore_errors=True)
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    if sys.argv[1] == "lifecycle":
        sys.exit(0 if lifecycle(sys.argv[2]) else 1)
    soak(sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 10, float(sys.argv[4]) if len(sys.argv) > 4 else 10,
         background="--background" in sys.argv)
