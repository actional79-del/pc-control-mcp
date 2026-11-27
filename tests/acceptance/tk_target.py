"""A small real window for the capture and click tests (red window, blue child pane, one button).

Run:  python tk_target.py X Y   -> prints one JSON line {"top": hwnd, "child": hwnd, "button": [x, y, w, h]}
(physical pixels, relative to the window frame), then 'clicked' each time the button is pressed.
Reads commands on stdin: 'move X Y' moves the window, 'cover' opens a green window over it, 'uncover', 'quit'.
"""

import ctypes
import ctypes.wintypes as wt
import json
import queue
import sys
import threading
import tkinter as tk

try:
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except Exception:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)

x, y = int(sys.argv[1]), int(sys.argv[2])
root = tk.Tk()
root.title(sys.argv[3] if len(sys.argv) > 3 else "PCC capture target")
root.geometry(f"420x300+{x}+{y}")
root.configure(bg="#d01818")
root.attributes("-topmost", True)
pane = tk.Frame(root, width=200, height=100, bg="#1830d0")
pane.place(x=20, y=20)
btn = tk.Button(root, text="Press", width=10, command=lambda: print("clicked", flush=True))
btn.place(x=240, y=200)
green = tk.IntVar(value=0)
chk = tk.Checkbutton(root, text="Green pane", variable=green,
                     command=lambda: (pane.configure(bg="#18c018" if green.get() else "#1830d0"),
                                      print("option", green.get(), flush=True)))
chk.place(x=240, y=140)
cover = {}


def info():
    root.update_idletasks()
    top = int(root.wm_frame(), 16)
    fr = wt.RECT()
    ctypes.windll.dwmapi.DwmGetWindowAttribute(wt.HWND(top), 9, ctypes.byref(fr), ctypes.sizeof(fr))
    bx, by = btn.winfo_rootx() - fr.left, btn.winfo_rooty() - fr.top
    print(json.dumps({"top": top, "child": pane.winfo_id(), "button": [bx, by, btn.winfo_width(), btn.winfo_height()],
                      "check": [chk.winfo_rootx() - fr.left, chk.winfo_rooty() - fr.top, chk.winfo_width(),
                                chk.winfo_height()],
                      "pane": [pane.winfo_rootx() - fr.left, pane.winfo_rooty() - fr.top, 200, 100]}),
          flush=True)


def reader(q):
    # stdin is read on its own thread, but Tk is only touched on Tk's own thread (pump below)
    for line in sys.stdin:
        q.put(line.split())
    q.put(["quit"])


def run(parts):
    if parts[0] == "move":
        root.geometry(f"+{parts[1]}+{parts[2]}")
        root.update_idletasks()
        print("moved", flush=True)
    elif parts[0] == "cover":
        w = tk.Toplevel(root)
        w.geometry(f"600x400+{root.winfo_rootx() - 40}+{root.winfo_rooty() - 40}")
        w.configure(bg="#18c018")
        w.attributes("-topmost", True)
        w.lift()
        cover["w"] = w
    elif parts[0] == "uncover":
        if "w" in cover:
            cover.pop("w").destroy()
    elif parts[0] == "info":
        info()
    elif parts[0] == "quit":
        root.destroy()
        return False
    return True


def pump():
    while True:
        try:
            parts = commands.get_nowait()
        except queue.Empty:
            break
        if parts and not run(parts):
            return
    root.after(30, pump)


commands = queue.Queue()
root.after(400, info)
threading.Thread(target=reader, args=(commands,), daemon=True).start()
root.after(30, pump)
root.mainloop()
