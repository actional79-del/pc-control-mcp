"""Screenshot (GDI BitBlt -> PNG with zlib) and mouse/keyboard input (SendInput).

No third-party modules. Coordinates: the screenshot covers the whole virtual
screen (all monitors). Click coordinates may be given in screenshot pixels
(the default) and are mapped back to real screen pixels.
"""

import ctypes
import ctypes.wintypes as wt
import struct
import threading
import time
import zlib

_u32 = ctypes.WinDLL("user32", use_last_error=True)
_g32 = ctypes.WinDLL("gdi32", use_last_error=True)

for fn, res in (("GetDC", wt.HDC), ("CreateCompatibleDC", wt.HDC), ("CreateCompatibleBitmap", wt.HBITMAP),
                ("SelectObject", wt.HGDIOBJ)):
    lib = _u32 if fn == "GetDC" else _g32
    getattr(lib, fn).restype = res
_g32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
_g32.DeleteObject.argtypes = [wt.HGDIOBJ]
_g32.DeleteDC.argtypes = [wt.HDC]
_g32.StretchBlt.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                            wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.DWORD]
_g32.GetDIBits.argtypes = [wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT, ctypes.c_void_p, ctypes.c_void_p, wt.UINT]
_g32.CreateCompatibleBitmap.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int]
_g32.CreateCompatibleDC.argtypes = [wt.HDC]
_u32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
_u32.GetDC.argtypes = [wt.HWND]
_g32.SetStretchBltMode.argtypes = [wt.HDC, ctypes.c_int]

SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 76, 77, 78, 79
SRCCOPY, CAPTUREBLT, HALFTONE = 0x00CC0020, 0x40000000, 4


def make_dpi_aware():
    try:
        _u32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
    except (AttributeError, OSError):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            pass


def virtual_screen():
    g = _u32.GetSystemMetrics
    return g(SM_XVIRTUALSCREEN), g(SM_YVIRTUALSCREEN), g(SM_CXVIRTUALSCREEN), g(SM_CYVIRTUALSCREEN)


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", ctypes.c_long),
                ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]


# 4 bits per colour channel (4096 colours): text and controls stay readable, the PNG is about half the size.
_REDUCE = bytes((i & 0xF0) | (i >> 4) for i in range(256))


def _png(width, height, rgb_rows, reduce=False, level=6):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + (row.translate(_REDUCE) if reduce else row) for row in rgb_rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, level)) + chunk(b"IEND", b""))


_last_shot = {"x": 0, "y": 0, "scale": 1.0, "w": 0, "h": 0}
_lock = threading.Lock()


def screenshot(max_width=1600, region=None, colors="full"):
    """Capture the virtual screen, or a region (x, y, width, height) in real screen pixels.
    colors="reduced" makes a smaller preview PNG. The reply has timing (ms) of capture, convert and encode."""
    t0 = time.perf_counter()
    vx, vy, vw, vh = region if region else virtual_screen()
    if vw <= 0 or vh <= 0:
        raise OSError("no desktop available (is the server running in your Windows session?)")
    scale = min(1.0, float(max_width) / vw) if max_width else 1.0
    ow, oh = max(1, int(vw * scale)), max(1, int(vh * scale))
    sdc = _u32.GetDC(None)
    if not sdc:
        raise OSError("GetDC failed")
    mdc = _g32.CreateCompatibleDC(sdc)
    bmp = _g32.CreateCompatibleBitmap(sdc, ow, oh)
    old = _g32.SelectObject(mdc, bmp)
    try:
        _g32.SetStretchBltMode(mdc, HALFTONE)
        if not _g32.StretchBlt(mdc, 0, 0, ow, oh, sdc, vx, vy, vw, vh, SRCCOPY | CAPTUREBLT):
            raise OSError(ctypes.get_last_error(), "StretchBlt failed (locked screen or no desktop?)")
        bi = BITMAPINFOHEADER()
        bi.biSize = ctypes.sizeof(bi)
        bi.biWidth, bi.biHeight, bi.biPlanes, bi.biBitCount = ow, -oh, 1, 24
        stride = ((ow * 3 + 3) // 4) * 4
        buf = ctypes.create_string_buffer(stride * oh)
        if not _g32.GetDIBits(mdc, bmp, 0, oh, buf, ctypes.byref(bi), 0):
            raise OSError("GetDIBits failed")
    finally:
        _g32.SelectObject(mdc, old)
        _g32.DeleteObject(bmp)
        _g32.DeleteDC(mdc)
        _u32.ReleaseDC(None, sdc)
    t1 = time.perf_counter()
    raw = buf.raw
    rows = []
    for y in range(oh):
        bgr = bytearray(raw[y * stride: y * stride + ow * 3])
        bgr[0::3], bgr[2::3] = bgr[2::3], bgr[0::3]  # BGR -> RGB
        rows.append(bytes(bgr))
    t2 = time.perf_counter()
    png = _png(ow, oh, rows, reduce=colors == "reduced")
    t3 = time.perf_counter()
    with _lock:
        _last_shot.update(x=vx, y=vy, scale=scale, w=ow, h=oh)
    ms = lambda a, b: round((b - a) * 1000, 1)  # noqa: E731
    return {"png": png, "width": ow, "height": oh, "screen_left": vx, "screen_top": vy,
            "screen_width": vw, "screen_height": vh, "scale": scale,
            "timing": {"capture_ms": ms(t0, t1), "convert_ms": ms(t1, t2), "encode_ms": ms(t2, t3)}}


_u32.PrintWindow.argtypes = [wt.HWND, wt.HDC, wt.UINT]
_u32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
_dwm = ctypes.WinDLL("dwmapi")
PW_RENDERFULLCONTENT = 2


def _frame(hwnd):
    """(window rect incl. invisible borders, visible frame) in physical screen pixels."""
    wr = wt.RECT()
    _u32.GetWindowRect(hwnd, ctypes.byref(wr))
    fr = wt.RECT()
    if _dwm.DwmGetWindowAttribute(wt.HWND(hwnd), 9, ctypes.byref(fr), ctypes.sizeof(fr)) != 0 or fr.right <= fr.left:
        fr = wr  # child windows have no DWM frame
    return (wr.left, wr.top, wr.right, wr.bottom), (fr.left, fr.top, fr.right, fr.bottom)


def capture_window(hwnd, max_width=1600, crop=None, colors="full"):
    """The window's own picture (PrintWindow), even where other windows cover it; works for child windows
    (an editor's game view, a document pane). crop = (x, y, w, h) relative to the visible frame.
    Returns the same shape as screenshot(); 'source' says 'window', or 'screen' when the program drew nothing
    into the window picture (some GPU views) and the visible screen area was used instead."""
    t0 = time.perf_counter()
    (wl, wt_, wr_, wb), (fl, ft, fr_, fb) = _frame(hwnd)
    ww, wh = wr_ - wl, wb - wt_
    if ww <= 0 or wh <= 0:
        raise OSError("the window has no size (minimized?)")
    # area to keep, in window-bitmap coordinates
    ox, oy, cw, ch = fl - wl, ft - wt_, fr_ - fl, fb - ft
    if crop:
        cx, cy, cw2, ch2 = (int(v) for v in crop)
        cx, cy = max(0, cx), max(0, cy)
        cw, ch = max(1, min(cw2, cw - cx)), max(1, min(ch2, ch - cy))
        ox, oy = ox + cx, oy + cy
    sdc = _u32.GetDC(None)
    full_dc = _g32.CreateCompatibleDC(sdc)
    full_bmp = _g32.CreateCompatibleBitmap(sdc, ww, wh)
    old_full = _g32.SelectObject(full_dc, full_bmp)
    try:
        ok = _u32.PrintWindow(wt.HWND(hwnd), full_dc, PW_RENDERFULLCONTENT)
        scale = min(1.0, float(max_width) / cw) if max_width else 1.0
        ow, oh = max(1, int(cw * scale)), max(1, int(ch * scale))
        mdc = _g32.CreateCompatibleDC(sdc)
        bmp = _g32.CreateCompatibleBitmap(sdc, ow, oh)
        old = _g32.SelectObject(mdc, bmp)
        try:
            _g32.SetStretchBltMode(mdc, HALFTONE)
            _g32.StretchBlt(mdc, 0, 0, ow, oh, full_dc, ox, oy, cw, ch, SRCCOPY)
            bi = BITMAPINFOHEADER()
            bi.biSize = ctypes.sizeof(bi)
            bi.biWidth, bi.biHeight, bi.biPlanes, bi.biBitCount = ow, -oh, 1, 24
            stride = ((ow * 3 + 3) // 4) * 4
            buf = ctypes.create_string_buffer(stride * oh)
            if not _g32.GetDIBits(mdc, bmp, 0, oh, buf, ctypes.byref(bi), 0):
                raise OSError("GetDIBits failed")
        finally:
            _g32.SelectObject(mdc, old)
            _g32.DeleteObject(bmp)
            _g32.DeleteDC(mdc)
    finally:
        _g32.SelectObject(full_dc, old_full)
        _g32.DeleteObject(full_bmp)
        _g32.DeleteDC(full_dc)
        _u32.ReleaseDC(None, sdc)
    raw = buf.raw
    left, top = wl + ox, wt_ + oy
    if not ok or max(raw[::97] or b"\0") < 6:   # nothing drawn: fall back to what the screen shows there
        shot = screenshot(max_width, (left, top, cw, ch), colors)
        shot["source"] = "screen (the window picture was empty)"
        return shot
    t1 = time.perf_counter()
    rows = []
    for y in range(oh):
        bgr = bytearray(raw[y * stride: y * stride + ow * 3])
        bgr[0::3], bgr[2::3] = bgr[2::3], bgr[0::3]
        rows.append(bytes(bgr))
    t2 = time.perf_counter()
    png = _png(ow, oh, rows, reduce=colors == "reduced")
    t3 = time.perf_counter()
    ms = lambda a, b: round((b - a) * 1000, 1)  # noqa: E731
    return {"png": png, "width": ow, "height": oh, "screen_left": left, "screen_top": top,
            "screen_width": cw, "screen_height": ch, "scale": scale, "source": "window",
            "timing": {"capture_ms": ms(t0, t1), "convert_ms": ms(t1, t2), "encode_ms": ms(t2, t3)}}


def to_screen(x, y, space):
    if space == "screen":
        return int(x), int(y)
    with _lock:
        s = _last_shot["scale"] or 1.0
        return int(round(_last_shot["x"] + x / s)), int(round(_last_shot["y"] + y / s))


# ---------------------------------------------------------------- input ----
INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x0002, 0x0004
MOUSE = {"left": (0x0002, 0x0004), "right": (0x0008, 0x0010), "middle": (0x0020, 0x0040)}
MOUSEEVENTF_WHEEL = 0x0800


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _U)]


VK = {"ctrl": 0x11, "control": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B, "enter": 0x0D,
      "return": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B, "space": 0x20, "backspace": 0x08,
      "delete": 0x2E, "del": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23, "pageup": 0x21,
      "pagedown": 0x22, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27, "printscreen": 0x2C,
      "capslock": 0x14}
VK.update({f"f{i}": 0x6F + i for i in range(1, 13)})
EXTENDED = {0x2E, 0x2D, 0x24, 0x23, 0x21, 0x22, 0x26, 0x28, 0x25, 0x27, 0x5B}


def _send(inputs):
    arr = (INPUT * len(inputs))(*inputs)
    n = _u32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
    if n != len(inputs):
        raise OSError(ctypes.get_last_error(), "SendInput was blocked (UAC prompt or locked screen?)")
    return n


# The sender can be replaced in tests so no real input reaches the desktop.
SENDER = {"send": _send, "set_cursor": lambda x, y: _u32.SetCursorPos(x, y)}


def cursor_pos():
    p = wt.POINT()
    _u32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def _mouse(flags, data=0):
    i = INPUT(type=INPUT_MOUSE)
    i.u.mi = MOUSEINPUT(0, 0, data, flags, 0, 0)
    return i


def _key(vk=0, scan=0, flags=0):
    i = INPUT(type=INPUT_KEYBOARD)
    if vk in EXTENDED:
        flags |= 0x0001
    i.u.ki = KEYBDINPUT(vk, scan, flags, 0, 0)
    return i


def move_mouse(x, y):
    if not SENDER["set_cursor"](int(x), int(y)):
        raise OSError("SetCursorPos failed")
    return {"x": int(x), "y": int(y)}


def click(x, y, button="left", clicks=1):
    if button not in MOUSE:
        raise ValueError("button must be left, right or middle")
    clicks = max(1, min(int(clicks), 3))
    move_mouse(x, y)
    # Like a hand: a real move event first (browsers, Electron and games ignore a click from nowhere),
    # then press and release with short pauses.
    SENDER["send"]([_mouse(0x0001)])  # MOUSEEVENTF_MOVE by 0,0 -> WM_MOUSEMOVE at the new position
    time.sleep(0.04)
    down, up = MOUSE[button]
    for i in range(clicks):
        SENDER["send"]([_mouse(down)])
        time.sleep(0.03)
        SENDER["send"]([_mouse(up)])
        if i + 1 < clicks:
            time.sleep(0.05)
    return {"x": int(x), "y": int(y), "button": button, "clicks": clicks}


def scroll(amount):
    SENDER["send"]([_mouse(MOUSEEVENTF_WHEEL, ctypes.c_uint32(int(amount) * 120).value)])
    return {"scrolled": int(amount)}


def type_text(text):
    if len(text) > 5000:
        raise ValueError("text too long (max 5000 chars)")
    seq = []
    for ch in text:
        if ch == "\n":
            seq += [_key(VK["enter"]), _key(VK["enter"], flags=KEYEVENTF_KEYUP)]
            continue
        units = ch.encode("utf-16-le")
        for k in range(0, len(units), 2):
            code = int.from_bytes(units[k:k + 2], "little")
            seq += [_key(0, code, KEYEVENTF_UNICODE), _key(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)]
    for k in range(0, len(seq), 200):
        SENDER["send"](seq[k:k + 200])
        time.sleep(0.01)
    return {"typed_chars": len(text)}


_u32.VkKeyScanW.restype = ctypes.c_short
_u32.VkKeyScanW.argtypes = [wt.WCHAR]
NAMED_CHARS = {"plus": "+", "minus": "-", "equals": "=", "equal": "=", "comma": ",", "period": ".", "dot": ".",
               "slash": "/", "backslash": "\\", "semicolon": ";", "quote": "'", "backquote": "`", "asterisk": "*",
               "star": "*", "lbracket": "[", "rbracket": "]"}
NUMPAD = {"numpad+": 0x6B, "add": 0x6B, "numpad-": 0x6D, "subtract": 0x6D, "numpad*": 0x6A, "multiply": 0x6A,
          "numpad/": 0x6F, "divide": 0x6F, "numpad.": 0x6E, "decimal": 0x6E}
NUMPAD.update({f"numpad{i}": 0x60 + i for i in range(10)})
MODIFIERS = {"ctrl", "control", "alt", "shift", "win"}
KEY_HELP = ("Use one key or shortcut, e.g. enter, ctrl+s, alt+tab, '+', 'plus', 'ctrl++', 'numpad+'. "
            "To write text such as 2+3, use type_text.")


def _split_combo(combo):
    """'ctrl+s' -> ['ctrl','s'];  '+' -> ['+'];  'ctrl++' -> ['ctrl','+'];  'shift+=' -> ['shift','=']"""
    c = combo.replace(" ", "").lower().replace("numpad+", "add")
    if not c:
        raise ValueError("empty key combination. " + KEY_HELP)
    if c == "+":
        return ["+"]
    parts, out = c.split("+"), []
    k = 0
    while k < len(parts):
        tok = parts[k]
        if tok == "" and k + 1 < len(parts) and parts[k + 1] == "":
            out.append("+")      # '++' at the end or in the middle stands for the plus key
            k += 2
            continue
        if tok == "":
            raise ValueError(f"'{combo}' has an empty key. " + KEY_HELP)
        out.append(tok)
        k += 1
    return out


def parse_combo(combo):
    """Returns a list of steps: ('vk', code) for keys, or ('char', ch) for one symbol with no modifier."""
    parts = _split_combo(combo)
    if len(parts) == 1 and (parts[0] in NAMED_CHARS or (len(parts[0]) == 1 and not parts[0].isalnum())):
        return [("char", NAMED_CHARS.get(parts[0], parts[0]))]
    vks = []
    for p in parts:
        ch = NAMED_CHARS.get(p, p)
        if p in VK:
            vks.append(VK[p])
        elif p in NUMPAD:
            vks.append(NUMPAD[p])
        elif len(ch) == 1 and ch.isalnum() and ch.isascii():
            vks.append(ord(ch.upper()))
        elif len(ch) == 1:
            code = _u32.VkKeyScanW(ch)
            if code == -1:
                raise ValueError(f"the key '{ch}' is not on this keyboard layout. " + KEY_HELP)
            if code & 0x100 and 0x10 not in vks:
                vks.append(0x10)  # the symbol needs Shift on this layout (e.g. '+' is Shift+'=')
            vks.append(code & 0xFF)
        else:
            raise ValueError(f"unknown key '{p}'. " + KEY_HELP)
    return [("vk", v) for v in vks]


def press_keys(combo):
    steps = parse_combo(combo)
    if steps[0][0] == "char":
        code = ord(steps[0][1])
        SENDER["send"]([_key(0, code, KEYEVENTF_UNICODE), _key(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)])
        return {"pressed": combo, "sent_as": "character " + steps[0][1]}
    vks = [v for _, v in steps]
    if set(vks) >= {0x11, 0x12, 0x2E}:
        raise PermissionError("Ctrl+Alt+Delete cannot be sent")
    seq = [_key(v) for v in vks] + [_key(v, flags=KEYEVENTF_KEYUP) for v in reversed(vks)]
    SENDER["send"](seq)
    return {"pressed": combo}
