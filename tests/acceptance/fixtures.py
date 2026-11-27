"""Test windows the acceptance suite creates itself (never the user's own programs or files).

  python fixtures.py canvas  <title> <out.json> <x> <y>   — a drawing canvas with no UI Automation controls
  python fixtures.py drag    <title> <out.json> <x> <y>   — records mouse press / motion / release
WinForms (classic desktop controls) and the browser page are started by the tests themselves.
"""

import json
import sys
import time
import tkinter as tk


def main():
    mode, title, out, x, y = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
    events = []

    def save():
        with open(out, "w", encoding="utf-8") as f:
            json.dump(events, f)

    root = tk.Tk()
    root.title(title)
    root.geometry(f"420x300+{x}+{y}")
    root.attributes("-topmost", True)
    c = tk.Canvas(root, width=420, height=300, bg="#203040", highlightthickness=0)
    c.pack(fill="both", expand=True)
    c.create_oval(170, 110, 250, 190, fill="#f5a524", outline="")  # a target drawn on the canvas

    def rec(kind):
        def h(e):
            events.append({"t": time.time(), "kind": kind, "x": e.x, "y": e.y})
            if kind in ("press", "release", "click"):
                save()
        return h

    if mode == "canvas":
        c.bind("<Button-1>", rec("click"))
    else:
        c.bind("<ButtonPress-1>", rec("press"))
        c.bind("<B1-Motion>", rec("motion"))
        c.bind("<ButtonRelease-1>", rec("release"))
    root.after(100, save)
    root.after(120000, root.destroy)
    root.mainloop()
    save()


if __name__ == "__main__":
    main()
