"""The user comes first: emergency stop, cancellation of pending input, user takeover, secure-desktop checks,
and a red frame around the screen while an AI is using the mouse or keyboard.
"""

import ctypes
import ctypes.wintypes as wt
import threading
import time

u32 = ctypes.WinDLL("user32", use_last_error=True)
g32 = ctypes.WinDLL("gdi32")
k32 = ctypes.WinDLL("kernel32")
k32.GetModuleHandleW.restype = wt.HMODULE
g32.CreateSolidBrush.restype = wt.HBRUSH
g32.CreateRectRgn.restype = wt.HRGN
g32.CombineRgn.argtypes = [wt.HRGN, wt.HRGN, wt.HRGN, ctypes.c_int]
u32.SetWindowRgn.argtypes = [wt.HWND, wt.HRGN, wt.BOOL]
u32.SetLayeredWindowAttributes.argtypes = [wt.HWND, wt.COLORREF, ctypes.c_ubyte, wt.DWORD]
u32.SetWindowDisplayAffinity.argtypes = [wt.HWND, wt.DWORD]
u32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
u32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]
u32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
u32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
u32.CreateWindowExW.restype = wt.HWND


class Cancelled(Exception):
    """Raised when the user stopped the AI (emergency hotkey, Stop, revoke) or took over the mouse."""


# ------------------------------------------------------------- cancellation ----
class Abort:
    """In-process abort flag + cross-process emergency time from the shared session."""

    def __init__(self, session=None):
        self.session = session
        self.event = threading.Event()
        self.at = 0.0

    def trigger(self):
        self.at = time.time()
        self.event.set()

    def reset(self):
        self.event.clear()

    def check(self, started):
        """Raise Cancelled if an emergency stop happened after `started` (any process) or control was revoked."""
        if self.event.is_set() and self.at >= started:
            raise Cancelled("stopped by the user")
        if self.session is not None:
            s = self.session.read()
            if s.get("panic_at", 0) >= started:
                raise Cancelled("emergency stop by the user")
            if s["mode"] == "read":
                raise Cancelled("control was revoked by the user")


# ------------------------------------------------------- release everything ----
def release_all(send):
    """Let go of every mouse button and modifier key the AI might be holding."""
    from .tools_screen import INPUT, INPUT_MOUSE, MOUSEINPUT, _key, KEYEVENTF_KEYUP
    seq = []
    for up in (0x0004, 0x0010, 0x0040):  # LEFTUP, RIGHTUP, MIDDLEUP
        i = INPUT(type=INPUT_MOUSE)
        i.u.mi = MOUSEINPUT(0, 0, 0, up, 0, 0)
        seq.append(i)
    for vk in (0x10, 0x11, 0x12, 0x5B, 0x5C):  # shift, ctrl, alt, lwin, rwin
        seq.append(_key(vk, flags=KEYEVENTF_KEYUP))
    try:
        send(seq)
    except OSError:
        pass


def buttons_down():
    g = u32.GetAsyncKeyState
    return [n for n, vk in (("left", 0x01), ("right", 0x02), ("middle", 0x04)) if g(vk) & 0x8000]


# ---------------------------------------------------------- secure desktop ----
u32.OpenInputDesktop.restype = wt.HANDLE
u32.GetUserObjectInformationW.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD)]
u32.CloseDesktop.argtypes = [wt.HANDLE]


def input_desktop():
    """'Default' normally; 'Winlogon' on the lock screen / Ctrl+Alt+Del; None when access is denied (UAC prompt)."""
    h = u32.OpenInputDesktop(0, False, 0x0100)  # DESKTOP_SWITCHDESKTOP
    if not h:
        return None
    try:
        buf = ctypes.create_unicode_buffer(256)
        n = wt.DWORD()
        if u32.GetUserObjectInformationW(h, 2, buf, ctypes.sizeof(buf), ctypes.byref(n)):  # UOI_NAME
            return buf.value
        return None
    finally:
        u32.CloseDesktop(h)


def needs_user():
    """A reason the AI cannot act right now (and the user must), or None."""
    d = input_desktop()
    if d is None:
        return "an administrator (UAC) prompt or a secure screen is open — only the user can answer it"
    if d.lower() != "default":
        return "the PC is locked or on the sign-in screen — only the user can unlock it"
    return None


# ------------------------------------------------------------ user takeover ----
def cursor():
    p = wt.POINT()
    u32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def user_moved(expected, tolerance=3):
    x, y = cursor()
    return abs(x - expected[0]) > tolerance or abs(y - expected[1]) > tolerance


# ---------------------------------------------------------------- hotkeys ----
MODS = {"ctrl": 0x2, "control": 0x2, "alt": 0x1, "shift": 0x4, "win": 0x8}


def parse_hotkey(spec):
    from .tools_screen import VK
    parts = [p.strip().lower() for p in (spec or "").split("+") if p.strip()]
    mods, key = 0, None
    for p in parts:
        if p in MODS:
            mods |= MODS[p]
        elif p in VK:
            key = VK[p]
        elif len(p) == 1 and p.isalnum():
            key = ord(p.upper())
        else:
            raise ValueError(f"unknown key '{p}'")
    if not key or not mods:
        raise ValueError("a hotkey needs at least one modifier (ctrl/alt/shift/win) and one key")
    return mods, key


class Hotkey:
    """Global hotkey on its own thread (RegisterHotKey works even when another app has the focus)."""

    def __init__(self, spec, callback):
        self.spec, self.callback = spec, callback
        self.ok = False
        self.error = ""
        self._tid = None
        self._ready = threading.Event()
        threading.Thread(target=self._run, daemon=True, name="pcc-hotkey").start()
        self._ready.wait(3)

    def _run(self):
        self._tid = k32.GetCurrentThreadId()
        try:
            mods, key = parse_hotkey(self.spec)
        except ValueError as e:
            self.error = str(e)
            self._ready.set()
            return
        self.ok = bool(u32.RegisterHotKey(None, 0xBEEF, mods | 0x4000, key))  # MOD_NOREPEAT
        if not self.ok:
            self.error = "this key combination is already used by another program"
        self._ready.set()
        if not self.ok:
            return
        msg = wt.MSG()
        while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x0312:  # WM_HOTKEY
                try:
                    self.callback()
                except Exception:
                    pass
        u32.UnregisterHotKey(None, 0xBEEF)

    def stop(self):
        if self._tid:
            u32.PostThreadMessageW(self._tid, 0x0012, 0, 0)  # WM_QUIT


# ------------------------------------------------------------- red frame ----
WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
u32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
u32.DefWindowProcW.restype = ctypes.c_ssize_t


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON), ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
                ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR)]


class Border:
    """A red frame around all screens, click-through and excluded from screen captures."""

    def __init__(self, thickness=6, color=(239, 68, 68)):
        self.thickness, self.color = thickness, color
        self.until = 0.0
        self.hwnd = None
        self.visible = False
        self._lock = threading.Lock()
        self._proc = WNDPROC(lambda h, m, w, l: u32.DefWindowProcW(h, m, w, l))
        threading.Thread(target=self._run, daemon=True, name="pcc-border").start()

    def show(self, seconds=2.5):
        with self._lock:
            self.until = max(self.until, time.time() + seconds)

    def hide(self):
        with self._lock:
            self.until = 0

    def _run(self):
        hinst = k32.GetModuleHandleW(None)
        r, g, b = self.color
        wc = WNDCLASSW(0, self._proc, 0, 0, hinst, None, None, g32.CreateSolidBrush(r | (g << 8) | (b << 16)),
                       None, "PCControlMCPBorder")
        u32.RegisterClassW(ctypes.byref(wc))
        gm = u32.GetSystemMetrics
        x, y, w, h = gm(76), gm(77), gm(78), gm(79)
        ex = 0x80000 | 0x20 | 0x8 | 0x80 | 0x08000000  # LAYERED|TRANSPARENT|TOPMOST|TOOLWINDOW|NOACTIVATE
        u32.CreateWindowExW.restype = wt.HWND
        self.hwnd = u32.CreateWindowExW(ex, "PCControlMCPBorder", "PC Control MCP border", 0x80000000, x, y, w, h,
                                        None, None, hinst, None)
        if not self.hwnd:
            return
        u32.SetLayeredWindowAttributes(self.hwnd, 0, 235, 0x2)  # LWA_ALPHA
        t = self.thickness
        outer = g32.CreateRectRgn(0, 0, w, h)
        inner = g32.CreateRectRgn(t, t, w - t, h - t)
        g32.CombineRgn(outer, outer, inner, 4)  # RGN_DIFF -> a frame
        u32.SetWindowRgn(self.hwnd, outer, True)
        try:
            u32.SetWindowDisplayAffinity(self.hwnd, 0x11)  # WDA_EXCLUDEFROMCAPTURE: not in the AI's screenshots
        except AttributeError:
            pass
        msg = wt.MSG()
        while True:
            while u32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                u32.TranslateMessage(ctypes.byref(msg))
                u32.DispatchMessageW(ctypes.byref(msg))
            want = time.time() < self.until
            if want != self.visible:
                u32.ShowWindow(self.hwnd, 4 if want else 0)  # SW_SHOWNOACTIVATE / SW_HIDE
                if want:
                    u32.SetWindowPos(self.hwnd, wt.HWND(-1), 0, 0, 0, 0, 0x1 | 0x2 | 0x10)
                self.visible = want
            time.sleep(0.05)


_border = None


def border():
    global _border
    if _border is None:
        _border = Border()
    return _border
