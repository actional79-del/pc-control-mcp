"""Whole-desktop control: windows, apps and URLs (any browser), clipboard, file operations, system info.

Standard library + ctypes only. Window functions accept either a numeric window handle (`hwnd`) or a
case-insensitive part of the window title (`title`).
"""

import ctypes
import ctypes.wintypes as wt
import datetime
import os
import platform
import shutil
import socket
import time

from .pathpolicy import PathDenied

u32 = ctypes.WinDLL("user32", use_last_error=True)
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwm = ctypes.WinDLL("dwmapi")
sh32 = ctypes.WinDLL("shell32")

u32.GetForegroundWindow.restype = wt.HWND
u32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
u32.GetWindowThreadProcessId.restype = wt.DWORD
u32.IsWindowVisible.argtypes = [wt.HWND]
u32.IsIconic.argtypes = [wt.HWND]
u32.IsZoomed.argtypes = [wt.HWND]
u32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
u32.GetWindowTextLengthW.argtypes = [wt.HWND]
u32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
u32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
u32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
u32.SetForegroundWindow.argtypes = [wt.HWND]
u32.BringWindowToTop.argtypes = [wt.HWND]
u32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
u32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]
u32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
u32.AttachThreadInput.argtypes = [wt.DWORD, wt.DWORD, wt.BOOL]
u32.IsWindow.argtypes = [wt.HWND]
dwm.DwmGetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]

WS_EX_TOOLWINDOW = 0x80
GWL_EXSTYLE = -20
WM_CLOSE = 0x0010
SW = {"minimize": 6, "maximize": 3, "restore": 9, "show": 5, "hide": 0}


class DesktopError(Exception):
    pass


# ------------------------------------------------------------------ windows ----
def _title(hwnd):
    n = u32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    u32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def _class(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    u32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _cloaked(hwnd):
    v = ctypes.c_int(0)
    dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(v), 4)  # DWMWA_CLOAKED (hidden UWP / other desktops)
    return bool(v.value)


def window_rect(hwnd):
    r = wt.RECT()
    if dwm.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)) != 0:  # visible frame
        u32.GetWindowRect(hwnd, ctypes.byref(r))
    return {"x": r.left, "y": r.top, "width": r.right - r.left, "height": r.bottom - r.top}


def _pid(hwnd):
    pid = wt.DWORD()
    u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def list_windows(title_filter="", include_minimized=True, max_results=100):
    from .tools_proc import _snapshot
    names = {p["pid"]: p["name"] for p in _snapshot()}
    fg = u32.GetForegroundWindow()
    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def each(hwnd, _):
        if not u32.IsWindowVisible(hwnd) or _cloaked(hwnd):
            return True
        if u32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW:
            return True
        t = _title(hwnd)
        if not t or (title_filter and title_filter.lower() not in t.lower()):
            return True
        minimized = bool(u32.IsIconic(hwnd))
        if minimized and not include_minimized:
            return True
        pid = _pid(hwnd)
        found.append({"hwnd": int(hwnd), "title": t, "process": names.get(pid, ""), "pid": pid,
                      "class": _class(hwnd), "minimized": minimized, "maximized": bool(u32.IsZoomed(hwnd)),
                      "foreground": hwnd == fg, **window_rect(hwnd)})
        return len(found) < max_results

    u32.EnumWindows(each, 0)
    return {"count": len(found), "windows": found}


def child_windows(parent, max_results=200):
    """Visible child windows (panes, an editor's game view, a document area) with class, title and rectangle."""
    if not u32.IsWindow(wt.HWND(int(parent))):
        raise DesktopError(f"no window with hwnd {parent}")
    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def each(hwnd, _):
        if u32.IsWindowVisible(hwnd):
            r = wt.RECT()
            u32.GetWindowRect(hwnd, ctypes.byref(r))
            if r.right - r.left >= 8 and r.bottom - r.top >= 8:
                found.append({"hwnd": int(hwnd), "class": _class(hwnd), "title": _title(hwnd),
                              "parent": int(u32.GetAncestor(hwnd, 1) or 0),
                              "x": r.left, "y": r.top, "width": r.right - r.left, "height": r.bottom - r.top})
        return len(found) < max_results

    u32.EnumChildWindows(wt.HWND(int(parent)), each, 0)
    return {"parent": int(parent), "count": len(found), "children": found}


def root_of(hwnd):
    return int(u32.GetAncestor(wt.HWND(int(hwnd)), 2) or hwnd)


def resolve_window(hwnd=None, title=None):
    if hwnd:
        h = wt.HWND(int(hwnd))
        if not u32.IsWindow(h):
            raise DesktopError(f"no window with hwnd {hwnd}")
        return int(hwnd)
    if title:
        wins = list_windows(title)["windows"]
        if not wins:
            raise DesktopError(f"no visible window whose title contains '{title}'")
        wins.sort(key=lambda w: (not w["foreground"], w["minimized"]))
        return wins[0]["hwnd"]
    raise DesktopError("give hwnd or title")


def focus_window(hwnd=None, title=None, sender=None):
    h = resolve_window(hwnd, title)
    if u32.IsIconic(h):
        u32.ShowWindow(h, SW["restore"])
    fg = u32.GetForegroundWindow()
    cur = k32.GetCurrentThreadId()
    fg_thread = u32.GetWindowThreadProcessId(fg, None) if fg else 0
    attached = bool(fg_thread and fg_thread != cur and u32.AttachThreadInput(fg_thread, cur, True))
    try:
        if sender:  # a synthetic ALT tap lifts Windows' foreground lock
            sender()
        u32.BringWindowToTop(h)
        ok = bool(u32.SetForegroundWindow(h))
    finally:
        if attached:
            u32.AttachThreadInput(fg_thread, cur, False)
    time.sleep(0.15)
    return {"hwnd": h, "title": _title(h), "focused": ok and u32.GetForegroundWindow() == h}


def window_action(action, hwnd=None, title=None, x=None, y=None, width=None, height=None):
    h = resolve_window(hwnd, title)
    t = _title(h)
    if action in SW:
        u32.ShowWindow(h, SW[action])
    elif action == "close":
        u32.PostMessageW(h, WM_CLOSE, 0, 0)  # polite close: the app may ask to save
    elif action == "move":
        r = window_rect(h)
        nx, ny = (r["x"] if x is None else int(x)), (r["y"] if y is None else int(y))
        nw, nh = (r["width"] if width is None else int(width)), (r["height"] if height is None else int(height))
        if u32.IsZoomed(h) or u32.IsIconic(h):
            u32.ShowWindow(h, SW["restore"])
        u32.SetWindowPos(h, None, nx, ny, max(50, nw), max(50, nh), 0x0004 | 0x0010)  # NOZORDER|NOACTIVATE
    else:
        raise DesktopError("action must be minimize, maximize, restore, close, move, show or hide")
    time.sleep(0.1)
    return {"hwnd": h, "title": t, "action": action,
            **(window_rect(h) if u32.IsWindow(wt.HWND(h)) else {"closed": True})}


# ------------------------------------------------------------- apps & URLs ----
BROWSERS = {"default": None, "edge": "msedge", "msedge": "msedge", "chrome": "chrome", "firefox": "firefox",
            "brave": "brave", "opera": "opera", "vivaldi": "vivaldi"}


def launch_app(target, arguments="", cwd=None, policy=None):
    """Start any program, document, folder, shell: URI or store app. `target` can be a name in the App Paths
    registry (chrome, winword, notepad, code ...), a full path, or a URL."""
    if not isinstance(target, str) or not target.strip():
        raise DesktopError("target is empty")
    target = target.strip()
    if policy is not None:
        if any(policy.name_is_protected(part) for part in target.replace("/", "\\").split("\\") if part):
            raise PathDenied("target names a protected file or folder")
        if arguments and any(policy.name_is_protected(p.strip("\"' ")) for p in arguments.replace("/", "\\").split("\\")):
            raise PathDenied("arguments name a protected file or folder")
    try:
        if cwd:
            os.startfile(target, "open", arguments or None, cwd)
        elif arguments:
            os.startfile(target, "open", arguments)
        else:
            os.startfile(target)
    except OSError as e:
        raise DesktopError(f"could not start '{target}': {e.strerror or e}")
    return {"started": target, "arguments": arguments}


def open_url(url, browser="default"):
    if not isinstance(url, str) or not url.lower().startswith(("http://", "https://", "mailto:")):
        raise DesktopError("url must start with http://, https:// or mailto:")
    exe = BROWSERS.get((browser or "default").lower(), browser)
    if exe:
        return {**launch_app(exe, f'"{url}"'), "browser": browser}
    os.startfile(url)
    return {"opened": url, "browser": "default"}


# ---------------------------------------------------------------- clipboard ----
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002
u32.OpenClipboard.argtypes = [wt.HWND]
u32.GetClipboardData.restype = wt.HANDLE
u32.GetClipboardData.argtypes = [wt.UINT]
u32.SetClipboardData.argtypes = [wt.UINT, wt.HANDLE]
u32.SetClipboardData.restype = wt.HANDLE
k32.GlobalLock.argtypes = [wt.HGLOBAL]
k32.GlobalLock.restype = ctypes.c_void_p
k32.GlobalUnlock.argtypes = [wt.HGLOBAL]
k32.GlobalAlloc.argtypes = [wt.UINT, ctypes.c_size_t]
k32.GlobalAlloc.restype = wt.HGLOBAL


def _open_clipboard():
    for _ in range(20):
        if u32.OpenClipboard(None):
            return
        time.sleep(0.05)
    raise DesktopError("clipboard is busy")


def clipboard_get(max_chars=100000):
    _open_clipboard()
    try:
        h = u32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return {"text": "", "has_text": False}
        p = k32.GlobalLock(h)
        try:
            text = ctypes.wstring_at(p) if p else ""
        finally:
            k32.GlobalUnlock(h)
    finally:
        u32.CloseClipboard()
    return {"text": text[:max_chars], "has_text": True, "truncated": len(text) > max_chars}


def clipboard_set(text):
    data = ctypes.create_unicode_buffer(str(text))
    size = ctypes.sizeof(data)
    h = k32.GlobalAlloc(GMEM_MOVEABLE, size)
    p = k32.GlobalLock(h)
    ctypes.memmove(p, data, size)
    k32.GlobalUnlock(h)
    _open_clipboard()
    try:
        u32.EmptyClipboard()
        if not u32.SetClipboardData(CF_UNICODETEXT, h):
            raise DesktopError("could not set clipboard")
    finally:
        u32.CloseClipboard()
    return {"chars": len(str(text))}


# ------------------------------------------------------------ file operations ----
class SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [("hwnd", wt.HWND), ("wFunc", wt.UINT), ("pFrom", wt.LPCWSTR), ("pTo", wt.LPCWSTR),
                ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wt.BOOL),
                ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wt.LPCWSTR)]


def _not_a_root(policy, real):
    if os.path.splitdrive(real)[1] in ("\\", "") or policy.is_root(real):
        raise PathDenied("refusing to change a drive or an allowed root folder itself")


def delete_path(policy, path):
    """Send a file or folder to the Recycle Bin (recoverable), never a permanent delete."""
    real = policy.resolve(path, must_exist=True)
    _not_a_root(policy, real)
    op = SHFILEOPSTRUCTW(None, 3, real + "\0\0", None, 0x0040 | 0x0010 | 0x0004 | 0x0400, False, None, None)
    # FO_DELETE with FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI
    rc = sh32.SHFileOperationW(ctypes.byref(op))
    if rc != 0 or op.fAnyOperationsAborted or os.path.exists(real):
        raise DesktopError(f"could not move to the Recycle Bin (code {rc})")
    return {"recycled": real}


def copy_path(policy, source, destination, overwrite=False):
    src = policy.resolve(source, must_exist=True)
    dst = policy.resolve(destination)
    if os.path.isdir(dst):
        dst = policy.resolve(os.path.join(dst, os.path.basename(src)))
    if os.path.exists(dst) and not overwrite:
        raise FileExistsError(f"{dst} exists (set overwrite=true)")
    if os.path.isdir(src):
        shutil.copytree(src, dst, dirs_exist_ok=overwrite,
                        ignore=lambda d, names: [n for n in names if policy.entry_hidden(os.path.join(d, n))])
    else:
        shutil.copy2(src, dst)
    return {"copied": src, "to": dst}


def move_path(policy, source, destination, overwrite=False):
    src = policy.resolve(source, must_exist=True)
    _not_a_root(policy, src)
    dst = policy.resolve(destination)
    if os.path.isdir(dst):
        dst = policy.resolve(os.path.join(dst, os.path.basename(src)))
    if os.path.exists(dst):
        if not overwrite:
            raise FileExistsError(f"{dst} exists (set overwrite=true)")
        if os.path.isdir(dst):
            raise FileExistsError("will not overwrite a folder")
        os.remove(dst)
    shutil.move(src, dst)
    return {"moved": src, "to": dst}


def make_directory(policy, path):
    real = policy.resolve(path)
    os.makedirs(real, exist_ok=True)
    return {"created": real}


# --------------------------------------------------------------- system info ----
class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [("dwLength", wt.DWORD), ("dwMemoryLoad", wt.DWORD), ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


class SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte), ("BatteryLifePercent", ctypes.c_ubyte),
                ("SystemStatusFlag", ctypes.c_ubyte), ("BatteryLifeTime", wt.DWORD), ("BatteryFullLifeTime", wt.DWORD)]


def fixed_drives():
    mask, out = k32.GetLogicalDrives(), []
    for i in range(26):
        if mask & (1 << i):
            root = f"{chr(65 + i)}:\\"
            if k32.GetDriveTypeW(root) == 3:  # DRIVE_FIXED
                out.append(root)
    return out


def system_info():
    m = MEMORYSTATUSEX()
    m.dwLength = ctypes.sizeof(m)
    k32.GlobalMemoryStatusEx(ctypes.byref(m))
    disks = []
    for root in fixed_drives():
        free, total = ctypes.c_ulonglong(), ctypes.c_ulonglong()
        if k32.GetDiskFreeSpaceExW(root, None, ctypes.byref(total), ctypes.byref(free)):
            disks.append({"drive": root, "total_gb": round(total.value / 2**30, 1), "free_gb": round(free.value / 2**30, 1)})
    p = SYSTEM_POWER_STATUS()
    k32.GetSystemPowerStatus(ctypes.byref(p))
    cpu = platform.processor()
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
            cpu = winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()
    except OSError:
        pass
    k32.GetTickCount64.restype = ctypes.c_ulonglong
    g = u32.GetSystemMetrics
    return {
        "computer": socket.gethostname(), "user": os.environ.get("USERNAME", ""),
        "os": f"{platform.system()} {platform.release()} (build {platform.version()})",
        "cpu": cpu, "cores": os.cpu_count(),
        "ram_gb": round(m.ullTotalPhys / 2**30, 1), "ram_free_gb": round(m.ullAvailPhys / 2**30, 1),
        "disks": disks, "screens": g(80), "virtual_screen": {"width": g(78), "height": g(79)},
        "uptime_hours": round(k32.GetTickCount64() / 3.6e6, 1),
        "battery_percent": None if p.BatteryLifePercent == 255 else p.BatteryLifePercent,
        "on_ac_power": p.ACLineStatus == 1,
        "local_time": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
    }


# -------------------------------------------------- window under a point ----
u32.WindowFromPoint.argtypes = [wt.POINT]
u32.WindowFromPoint.restype = wt.HWND
u32.GetAncestor.argtypes = [wt.HWND, wt.UINT]
u32.GetAncestor.restype = wt.HWND
u32.GetWindow.argtypes = [wt.HWND, wt.UINT]
u32.GetWindow.restype = wt.HWND
u32.GetTopWindow.argtypes = [wt.HWND]
u32.GetTopWindow.restype = wt.HWND
SKIP_CLASSES = {"PCControlMCPBorder"}


def window_at(x, y):
    h = u32.WindowFromPoint(wt.POINT(int(x), int(y)))
    if not h:
        return 0
    root = u32.GetAncestor(h, 2)  # GA_ROOT
    return int(root or h)


def zorder():
    """Visible top-level windows, topmost first, with their rectangles (taken with every screenshot)."""
    out, h = [], u32.GetTopWindow(None)
    while h:
        if u32.IsWindowVisible(h) and not u32.IsIconic(h) and not _cloaked(h) and _class(h) not in SKIP_CLASSES                 and not (u32.GetWindowLongW(h, GWL_EXSTYLE) & 0x20):  # WS_EX_TRANSPARENT
            r = wt.RECT()
            u32.GetWindowRect(h, ctypes.byref(r))
            if r.right > r.left and r.bottom > r.top:
                out.append({"hwnd": int(h), "rect": (r.left, r.top, r.right, r.bottom)})
        h = u32.GetWindow(h, 2)  # GW_HWNDNEXT
    return out


def covered(hwnd, snapshot):
    """True if another visible window lies over any part of hwnd (or its top-level window) in the z-order snapshot."""
    top = root_of(hwnd)
    l, t, r, b = current_rect(hwnd)
    for w in snapshot or []:
        if w["hwnd"] == top:
            return False
        wl, wt_, wr, wb = w["rect"]
        if wl < r and l < wr and wt_ < b and t < wb:
            return True
    return True  # not found among the visible windows (cloaked, other desktop): use the window's own picture


def expected_at(snapshot, x, y):
    for w in snapshot or []:
        l, t, r, b = w["rect"]
        if l <= x < r and t <= y < b:
            return w
    return None


def current_rect(hwnd):
    r = wt.RECT()
    u32.GetWindowRect(wt.HWND(hwnd), ctypes.byref(r))
    return (r.left, r.top, r.right, r.bottom)


def process_of(hwnd):
    from .tools_proc import _snapshot
    pid = _pid(wt.HWND(hwnd))
    return next((p["name"] for p in _snapshot() if p["pid"] == pid), ""), pid


def windows_titled(title):
    """All visible windows whose title contains `title` (to refuse ambiguous targets)."""
    return list_windows(title)["windows"]
