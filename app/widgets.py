"""Small Canvas-drawn widgets for a modern look with the standard library only."""

import tkinter as tk
import tkinter.font as tkfont

from .theme import mix


def rounded_points(x1, y1, x2, y2, r):
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    return [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]


class Card(tk.Canvas):
    """Rounded card with a border. Put children in `.body`."""

    def __init__(self, parent, th, radius=14, pad=18, fill=None, outline=None):
        super().__init__(parent, highlightthickness=0, bd=0, bg=parent["bg"], height=10)
        self.th, self.radius, self.pad = th, radius, pad
        self.fill = fill or th["surface"]
        self.outline = outline or th["border"]
        self.body = tk.Frame(self, bg=self.fill)
        self._win = self.create_window(pad, pad, window=self.body, anchor="nw")
        self.bind("<Configure>", self._redraw)
        self.body.bind("<Configure>", self.fit)

    def fit(self, _e=None):
        self.body.update_idletasks()
        h = self.body.winfo_reqheight() + 2 * self.pad
        if int(self["height"]) != h:
            self.configure(height=h)

    def _redraw(self, e):
        self.delete("shape")
        w, h = e.width, e.height
        self.create_polygon(rounded_points(1, 1, w - 2, h - 2, self.radius), smooth=True, fill=self.fill,
                            outline=self.outline, width=1, tags="shape")
        self.tag_lower("shape")
        self.itemconfigure(self._win, width=max(10, w - 2 * self.pad))


class PillButton(tk.Canvas):
    """Rounded button. kind: primary | danger | ghost | subtle."""

    def __init__(self, parent, th, text, command=None, kind="ghost", font=None, padx=18, pady=9, radius=10,
                 min_width=0):
        super().__init__(parent, highlightthickness=0, bd=0, bg=parent["bg"], cursor="hand2", takefocus=1)
        self.th, self.kind, self.command = th, kind, command
        self.font = font or tkfont.Font(family="Segoe UI", size=10, weight="bold")
        self.padx, self.pady, self.radius, self.min_width = padx, pady, radius, min_width
        self.hover = False
        self.text = text
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<ButtonRelease-1>", self._click)
        self.bind("<Return>", self._click)
        self.bind("<space>", self._click)
        self.bind("<FocusIn>", lambda e: self._draw())
        self.bind("<FocusOut>", lambda e: self._draw())
        self._draw()

    def colors(self):
        th = self.th
        if self.kind == "primary":
            return (th["primary_hover"] if self.hover else th["primary"]), th["on_primary"], None
        if self.kind == "danger":
            return (th["danger_hover"] if self.hover else th["danger"]), th["on_danger"], None
        if self.kind == "subtle":
            return (th["ghost_hover"] if self.hover else th["surface2"]), th["text"], None
        return (th["ghost_hover"] if self.hover else self["bg"]), th["text"], th["border"]

    def set_text(self, text):
        self.text = text
        self._draw()

    def _draw(self):
        self.delete("all")
        tw = self.font.measure(self.text)
        th_ = self.font.metrics("linespace")
        w = max(self.min_width, tw + 2 * self.padx)
        h = th_ + 2 * self.pady
        self.configure(width=w, height=h)
        fill, fg, outline = self.colors()
        self.create_polygon(rounded_points(1, 1, w - 1, h - 1, self.radius), smooth=True, fill=fill,
                            outline=outline or fill, width=1)
        if self.focus_displayof() is self:
            self.create_polygon(rounded_points(1, 1, w - 1, h - 1, self.radius), smooth=True, fill="",
                                outline=self.th["primary"], width=2)
        self.create_text(w / 2, h / 2, text=self.text, fill=fg, font=self.font)

    def _set_hover(self, v):
        self.hover = v
        self._draw()

    def _click(self, _e=None):
        if self.command:
            self.command()


class StatusDot(tk.Canvas):
    """Coloured dot with a soft halo; pulses while `pulse` is True."""

    def __init__(self, parent, th, size=16):
        super().__init__(parent, width=size + 10, height=size + 10, highlightthickness=0, bd=0, bg=parent["bg"])
        self.th, self.size, self.color, self.pulse, self.phase = th, size, th["warning"], False, 0.0
        self._job = None
        self._draw()

    def set(self, color, pulse=False):
        self.color, self.pulse = color, pulse
        self._draw()
        if pulse and not self._job:
            self._tick()

    def _tick(self):
        if not self.pulse or not self.winfo_exists():
            self._job = None
            return
        self.phase = (self.phase + 0.08) % 2
        self._draw()
        self._job = self.after(50, self._tick)

    def _draw(self):
        self.delete("all")
        s, o = self.size, 5
        k = abs(1 - self.phase) if self.pulse else 0.6
        halo = mix(self["bg"], self.color, 0.18 + 0.22 * k)
        self.create_oval(o - 4, o - 4, o + s + 4, o + s + 4, fill=halo, outline="")
        self.create_oval(o, o, o + s, o + s, fill=self.color, outline="")


class Chip(tk.Canvas):
    """Small rounded label (mode badge)."""

    def __init__(self, parent, text, fg, bg, font):
        super().__init__(parent, highlightthickness=0, bd=0, bg=parent["bg"])
        tw, h = font.measure(text), font.metrics("linespace")
        w, hh = tw + 22, h + 10
        self.configure(width=w, height=hh)
        self.create_polygon(rounded_points(1, 1, w - 1, hh - 1, hh / 2), smooth=True, fill=bg, outline=bg)
        self.create_text(w / 2, hh / 2, text=text, fill=fg, font=font)
