"""Process tools: list and stop processes (ctypes Toolhelp snapshot, no extra modules)."""

import ctypes
import ctypes.wintypes as wt
import os
import subprocess

TH32CS_SNAPPROCESS = 0x2
PROCESS_TERMINATE = 0x0001
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wt.DWORD),
                ("cntThreads", wt.DWORD), ("th32ParentProcessID", wt.DWORD),
                ("pcPriClassBase", ctypes.c_long), ("dwFlags", wt.DWORD),
                ("szExeFile", ctypes.c_wchar * 260)]


class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]


_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
_k32.OpenProcess.restype = wt.HANDLE
try:
    _psapi = ctypes.WinDLL("psapi", use_last_error=True)
except OSError:
    _psapi = None


def _snapshot():
    snap = _k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == wt.HANDLE(-1).value:
        raise OSError(ctypes.get_last_error(), "CreateToolhelp32Snapshot failed")
    procs = []
    try:
        e = PROCESSENTRY32W()
        e.dwSize = ctypes.sizeof(e)
        ok = _k32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            procs.append({"pid": e.th32ProcessID, "ppid": e.th32ParentProcessID,
                          "name": e.szExeFile, "threads": e.cntThreads})
            ok = _k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        _k32.CloseHandle(snap)
    return procs


def _memory_mb(pid):
    if not _psapi:
        return None
    h = _k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return None
    try:
        c = PROCESS_MEMORY_COUNTERS()
        c.cb = ctypes.sizeof(c)
        if _psapi.GetProcessMemoryInfo(h, ctypes.byref(c), c.cb):
            return round(c.WorkingSetSize / 1048576, 1)
    finally:
        _k32.CloseHandle(h)
    return None


def list_processes(name_filter="", max_results=300, sort_by="memory"):
    procs = _snapshot()
    if name_filter:
        nf = name_filter.lower()
        procs = [p for p in procs if nf in p["name"].lower()]
    for p in procs:
        p["memory_mb"] = _memory_mb(p["pid"])
    if sort_by == "memory":
        procs.sort(key=lambda p: -(p["memory_mb"] or 0))
    elif sort_by == "name":
        procs.sort(key=lambda p: p["name"].lower())
    else:
        procs.sort(key=lambda p: p["pid"])
    return {"count": len(procs), "processes": procs[:max_results], "truncated": len(procs) > max_results}


def _ancestors(pid, table):
    by_pid = {p["pid"]: p for p in table}
    chain, cur, seen = [], by_pid.get(pid), set()
    while cur and cur["pid"] not in seen:
        seen.add(cur["pid"])
        chain.append(cur["pid"])
        cur = by_pid.get(cur["ppid"])
    return chain


def kill_process(pid, protected_names, tree=False, own_pid=None):
    own_pid = own_pid or os.getpid()
    table = _snapshot()
    target = next((p for p in table if p["pid"] == pid), None)
    if not target:
        raise ProcessLookupError(f"no process with pid {pid}")
    if pid in (0, 4):
        raise PermissionError("system process; refused")
    if target["name"].lower() in {n.lower() for n in protected_names}:
        raise PermissionError(f"'{target['name']}' is a protected process; refused")
    if pid in _ancestors(own_pid, table):
        raise PermissionError("that would stop this server (or its launcher); use the Stop shortcut instead")
    if tree:
        r = subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, text=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0:
            raise OSError(r.stderr.strip() or r.stdout.strip() or "taskkill failed")
    else:
        h = _k32.OpenProcess(PROCESS_TERMINATE, False, pid)
        if not h:
            raise PermissionError(f"cannot open process (error {ctypes.get_last_error()}); it may need admin rights")
        try:
            if not _k32.TerminateProcess(h, 1):
                raise OSError(ctypes.get_last_error(), "TerminateProcess failed")
        finally:
            _k32.CloseHandle(h)
    return {"stopped": True, "pid": pid, "name": target["name"], "tree": tree}
