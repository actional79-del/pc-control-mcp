"""Status window: the link, the approval code, live activity and the STOP button.

Standard library only (tkinter) so users install nothing. Dark and light
themes, English and Arabic (right-to-left layout). Each widget holds either
Arabic or Latin text, never both, because Tk does not reorder mixed text.
"""

import ctypes
import datetime
import json
import os
import queue
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox, ttk

from . import AUTHOR, AUTHOR_URL, VERSION, config as config_mod, i18n
from .runtime import Runtime
from .theme import THEMES, colorref
from .widgets import Card, Chip, PillButton, StatusDot

TUNNELS = [("none", "None — local only"), ("cloudflare-quick", "Cloudflare Quick Tunnel"),
           ("cloudflare-named", "Cloudflare Named Tunnel"), ("ngrok", "ngrok")]

# tunnel state -> (string key, colour key, pulse)
STATES = {
    "connected": ("status_connected", "success", False),
    "starting": ("status_starting", "warning", True),
    "off": ("status_off", "warning", False),
    "missing": ("status_missing", "error", False),
    "error": ("status_error", "error", False),
    "stopped": ("status_stopped", "faint", False),
}

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")


def set_app_id():
    """Own taskbar identity, so Windows shows our icon instead of pythonw's."""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PCControlMCP.StatusWindow")
    except (AttributeError, OSError):
        pass


def style_title_bar(win, th, dark):
    """Dark/light native title bar and caption colour (Windows 10 20H1+ / 11)."""
    try:
        win.update_idletasks()
        hwnd = int(win.wm_frame(), 16)
        dwm = ctypes.windll.dwmapi
        val = ctypes.c_int(1 if dark else 0)
        dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), 4)  # DWMWA_USE_IMMERSIVE_DARK_MODE
        for attr, color in ((35, th["bg"]), (34, th["bg"])):        # caption colour, border colour (Win 11)
            c = ctypes.c_int(colorref(color))
            dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(c), 4)
    except (AttributeError, OSError, ValueError, tk.TclError):
        pass


class StatusWindow:
    def __init__(self, cfg, screen, runtime_factory=Runtime, autostart=True):
        set_app_id()
        self.cfg = cfg
        ui = cfg.get("ui") or {}
        self.lang, self.theme_name = i18n.resolve(ui.get("language", "auto"), ui.get("theme", "auto"))
        self.q = queue.Queue()
        self.state = {"url": "", "code": "", "tunnel": "starting", "detail": "", "calls": 0, "blocked": 0,
                      "last": "", "last_bad": False}
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("PC Control MCP")
        self.root.protocol("WM_DELETE_WINDOW", self.stop_and_close)
        self._icons()
        self.rt = runtime_factory(cfg, screen,
                                  on_url=lambda u: self.q.put(("url", u)),
                                  on_code=lambda c: self.q.put(("code", c)),
                                  on_event=lambda r: self.q.put(("event", r)),
                                  on_tunnel=lambda s, d: self.q.put(("tunnel", (s, d))))
        self._build(first=True)
        if autostart:
            self.rt.start()
        self.root.deiconify()
        self._after = self.root.after(120, self._drain)

    # ------------------------------------------------------------- helpers --
    def T(self, key):
        return i18n.t(self.lang, key)

    def _icons(self):
        try:
            self.root.iconbitmap(default=os.path.join(ASSETS, "icon.ico"))
            self._icon_big = tk.PhotoImage(file=os.path.join(ASSETS, "icon.png"))
            self.root.iconphoto(True, self._icon_big)
            self._icon_small = tk.PhotoImage(file=os.path.join(ASSETS, "icon-64.png")).subsample(1, 1)
        except tk.TclError:
            self._icon_small = None

    def _fonts(self):
        fams = set(tkfont.families(self.root))
        ar = self.lang == "ar"
        ui = "Segoe UI" if ar or "Segoe UI Variable Text" not in fams else "Segoe UI Variable Text"
        disp = "Segoe UI" if ar or "Segoe UI Variable Display" not in fams else "Segoe UI Variable Display"
        mono = "Cascadia Mono" if "Cascadia Mono" in fams else "Consolas"
        F = tkfont.Font
        self.f = {
            "title": F(self.root, family=disp, size=17, weight="bold"),
            "sub": F(self.root, family=ui, size=10),
            "status": F(self.root, family=disp, size=15, weight="bold"),
            "caption": F(self.root, family=ui, size=9, weight="bold"),
            "body": F(self.root, family=ui, size=10),
            "small": F(self.root, family=ui, size=9),
            "btn": F(self.root, family=ui, size=10, weight="bold"),
            "chip": F(self.root, family=ui, size=9, weight="bold"),
            "mono": F(self.root, family=mono, size=11),
            "mono_s": F(self.root, family=mono, size=9),
            "code": F(self.root, family=mono, size=24, weight="bold"),
            "stat": F(self.root, family=disp, size=22, weight="bold"),
            "icon": F(self.root, family="Segoe UI Symbol", size=11),
        }

    def L(self, parent, text="", font="body", fg="text", bg=None, **kw):
        th = self.th
        return tk.Label(parent, text=text, font=self.f[font], fg=th.get(fg, fg), bg=bg or parent["bg"], **kw)

    # -------------------------------------------------------------- layout --
    def _build(self, first=False):
        self.th = th = THEMES[self.theme_name]
        rtl = self.lang == "ar"
        S, E = ("right", "left") if rtl else ("left", "right")   # start side, end side
        A = "e" if rtl else "w"                                   # start anchor
        J = "right" if rtl else "left"
        self.S, self.E, self.A = S, E, A
        for w in self.root.winfo_children():
            w.destroy()
        self._fonts()
        self.root.configure(bg=th["bg"])
        self._ttk_style()

        outer = tk.Frame(self.root, bg=th["bg"], padx=26, pady=22)
        outer.pack(fill="both", expand=True)

        # header -------------------------------------------------------------
        head = tk.Frame(outer, bg=th["bg"])
        head.pack(fill="x", pady=(0, 16))
        if self._icon_small:
            tk.Label(head, image=self._icon_small, bg=th["bg"]).pack(side=S, padx=(0, 12) if not rtl else (12, 0))
        tbox = tk.Frame(head, bg=th["bg"])
        tbox.pack(side=S)
        trow = tk.Frame(tbox, bg=th["bg"])
        trow.pack(anchor=A)
        self.L(trow, "PC Control MCP", "title").pack(side="left")
        self.L(trow, "  v" + VERSION, "small", "faint").pack(side="left", pady=(7, 0))
        self.L(tbox, self.T("subtitle"), "sub", "muted").pack(anchor=A)
        tog = tk.Frame(head, bg=th["bg"])
        tog.pack(side=E)
        other_theme = "light" if self.theme_name == "dark" else "dark"
        PillButton(tog, th, ("☀  " if other_theme == "light" else "☾  ") + self.T("theme_" + other_theme),
                   self.toggle_theme, "ghost", self.f["small"], padx=12, pady=5, radius=8).pack(side=E)
        PillButton(tog, th, self.T("lang_toggle"), self.toggle_lang, "ghost", self.f["small"], padx=12, pady=5,
                   radius=8).pack(side=E, padx=8)

        # hero: status -------------------------------------------------------
        hero = Card(outer, th)
        hero.pack(fill="x")
        b = hero.body
        row = tk.Frame(b, bg=b["bg"])
        row.pack(fill="x")
        self.dot = StatusDot(row, th)
        self.dot.pack(side=S)
        self.status = self.L(row, "", "status")
        self.status.pack(side=S, padx=8)
        mode_ro = self.cfg.read_only
        Chip(row, self.T("mode_ro" if mode_ro else "mode_full"), th["success"] if mode_ro else th["warning"],
             th["chip_ok_bg"] if mode_ro else th["chip_ro_bg"], self.f["chip"]).pack(side=E)
        self.detail = self.L(b, "", "mono_s", "muted", anchor="w", justify="left", wraplength=640)
        self.detail.pack(fill="x", pady=(8, 0))

        # link ---------------------------------------------------------------
        link = Card(outer, th)
        link.pack(fill="x", pady=(14, 0))
        b = link.body
        self.L(b, self.T("card_link"), "caption", "muted").pack(anchor=A)
        row = tk.Frame(b, bg=b["bg"])
        row.pack(fill="x", pady=(8, 6))
        self.copy_url = PillButton(row, th, self.T("copy"), lambda: self._copy(self.state["url"], self.copy_url),
                                   "subtle", self.f["btn"], min_width=96)
        self.copy_url.pack(side=E)
        box = tk.Frame(row, bg=th["surface2"], padx=12, pady=8)
        box.pack(side=S, fill="x", expand=True, padx=(0, 10) if not rtl else (10, 0))
        self.url_lbl = tk.Label(box, text="—", font=self.f["mono"], fg=th["text"], bg=th["surface2"], anchor="w")
        self.url_lbl.pack(fill="x")
        self.L(b, self.T("link_hint"), "small", "muted").pack(anchor=A)

        # code + activity ----------------------------------------------------
        mid = tk.Frame(outer, bg=th["bg"])
        mid.pack(fill="x", pady=(14, 0))
        mid.columnconfigure(0, weight=1, uniform="m")
        mid.columnconfigure(1, weight=1, uniform="m")
        code = Card(mid, th)
        act = Card(mid, th)
        code.grid(row=0, column=1 if rtl else 0, sticky="nsew", padx=(7, 0) if rtl else (0, 7))
        act.grid(row=0, column=0 if rtl else 1, sticky="nsew", padx=(0, 7) if rtl else (7, 0))

        b = code.body
        self.L(b, self.T("card_code"), "caption", "muted").pack(anchor=A)
        self.code_lbl = self.L(b, "—", "code", "code")
        self.code_lbl.pack(anchor=A, pady=(6, 4))
        row = tk.Frame(b, bg=b["bg"])
        row.pack(fill="x")
        self.copy_code = PillButton(row, th, self.T("copy"), lambda: self._copy(self.state["code"], self.copy_code),
                                    "subtle", self.f["btn"], min_width=96)
        self.copy_code.pack(side=S)
        self.L(b, self.T("code_hint"), "small", "muted", wraplength=290, justify=J).pack(anchor=A, pady=(10, 0))

        b = act.body
        self.L(b, self.T("card_activity"), "caption", "muted").pack(anchor=A)
        stats = tk.Frame(b, bg=b["bg"])
        stats.pack(fill="x", pady=(6, 6))
        for key, attr, color in (("stat_requests", "n_calls", "text"), ("stat_blocked", "n_blocked", "error")):
            col = tk.Frame(stats, bg=b["bg"])
            col.pack(side=S, padx=(0, 28) if not rtl else (28, 0))
            lbl = self.L(col, "0", "stat", color)
            lbl.pack(anchor=A)
            setattr(self, attr, lbl)
            self.L(col, self.T(key), "small", "muted").pack(anchor=A)
        self.last_lbl = self.L(b, "", "mono_s", "muted", anchor="w")
        self.last_lbl.pack(fill="x", pady=(6, 0))

        # tunnel -------------------------------------------------------------
        tun = Card(outer, th)
        tun.pack(fill="x", pady=(14, 0))
        b = tun.body
        self.L(b, self.T("card_tunnel"), "caption", "muted").pack(anchor=A)
        row = tk.Frame(b, bg=b["bg"])
        row.pack(fill="x", pady=(8, 6))
        self.tunnel_var = tk.StringVar(value=dict(TUNNELS)[self.cfg["tunnel"]])
        cb = ttk.Combobox(row, textvariable=self.tunnel_var, values=[x[1] for x in TUNNELS], state="readonly",
                          width=32, style="PCC.TCombobox", font=self.f["body"])
        cb.pack(side=S)
        cb.bind("<<ComboboxSelected>>", lambda e: self._tunnel_hint())
        PillButton(row, th, self.T("apply"), self.apply_tunnel, "subtle", self.f["btn"], min_width=96).pack(
            side=S, padx=10)
        self.tunnel_hint = self.L(b, "", "small", "muted")
        self.tunnel_hint.pack(anchor=A)
        self._tunnel_hint()

        # footer buttons -----------------------------------------------------
        foot = tk.Frame(outer, bg=th["bg"])
        foot.pack(fill="x", pady=(18, 0))
        PillButton(foot, th, self.T("btn_stop"), self.stop_and_close, "danger", self.f["btn"]).pack(side=E)
        PillButton(foot, th, self.T("btn_details"), self.show_credentials, "primary", self.f["btn"]).pack(
            side=E, padx=10)
        PillButton(foot, th, self.T("btn_revoke"), self.revoke, "ghost", self.f["btn"]).pack(side=E)
        PillButton(foot, th, self.T("btn_audit"), self.open_audit, "ghost", self.f["btn"]).pack(side=S)
        PillButton(foot, th, self.T("btn_guide"), self.open_readme, "ghost", self.f["btn"]).pack(side=S, padx=10)
        self.L(outer, self.T("footer"), "small", "faint").pack(pady=(16, 0))
        # Latin-only widget (Tk has no bidi): the developer credit in both languages
        self.L(outer, f"Designed & developed by {AUTHOR}  ·  {AUTHOR_URL.split('//')[-1]}  ·  MIT", "small",
               "muted").pack()

        self._render()
        style_title_bar(self.root, th, self.theme_name == "dark")
        self.root.update_idletasks()
        for card in (hero, link, code, act, tun):
            card.fit()
        self.root.update_idletasks()
        w, h = max(780, self.root.winfo_reqwidth()), self.root.winfo_reqheight()
        self.root.minsize(w, h)
        if first:
            sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            self.root.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 3)}")
        else:
            self.root.geometry(f"{w}x{h}")

    def _ttk_style(self):
        th = self.th
        st = ttk.Style(self.root)
        st.theme_use("clam")
        st.configure("PCC.TCombobox", fieldbackground=th["surface2"], background=th["surface2"],
                     foreground=th["text"], arrowcolor=th["muted"], bordercolor=th["border"],
                     lightcolor=th["surface2"], darkcolor=th["surface2"], padding=7, arrowsize=14)
        st.map("PCC.TCombobox", fieldbackground=[("readonly", th["surface2"])],
               foreground=[("readonly", th["text"])], selectbackground=[("readonly", th["surface2"])],
               selectforeground=[("readonly", th["text"])], bordercolor=[("focus", th["primary"])])
        for k, v in (("background", th["surface2"]), ("foreground", th["text"]),
                     ("selectBackground", th["primary"]), ("selectForeground", th["on_primary"])):
            self.root.option_add("*TCombobox*Listbox." + k, v)

    def _tunnel_hint(self):
        kind = next((k for k, v in TUNNELS if v == self.tunnel_var.get()), "none")
        self.tunnel_hint.configure(text=self.T("tunnel_hint_" + kind))

    # -------------------------------------------------------------- state --
    def _render(self):
        s, th = self.state, self.th
        key, ckey, pulse = STATES.get(s["tunnel"], STATES["error"])
        self.status.configure(text=self.T(key))
        self.dot.set(th[ckey], pulse)
        detail = s["detail"] or ""
        if s["tunnel"] == "connected" and self.rt.local_url:
            detail = (f"{dict(TUNNELS).get(self.cfg['tunnel'], self.cfg['tunnel'])}  ·  "
                      f"{self.rt.local_url.split('://')[-1]} (local only)  ·  HTTPS + OAuth")
        self.detail.configure(text=detail)
        url = s["url"] or (self.rt.local_url + "/mcp" if s["tunnel"] == "off" and self.rt.server else "")
        self.url_lbl.configure(text=url or "—", fg=th["text"] if s["url"] else th["muted"])
        self.code_lbl.configure(text=s["code"] or "—")
        self.n_calls.configure(text=str(s["calls"]))
        self.n_blocked.configure(text=str(s["blocked"]), fg=th["error"] if s["blocked"] else th["faint"])
        self.last_lbl.configure(text=s["last"] or "—", fg=th["error"] if s["last_bad"] else th["muted"])

    def _drain(self):
        changed = False
        try:
            while True:
                kind, val = self.q.get_nowait()
                getattr(self, "_on_" + kind)(val)
                changed = True
        except queue.Empty:
            pass
        if changed:
            self._render()
        self._after = self.root.after(150, self._drain)

    def _on_url(self, url):
        self.state["url"] = url + "/mcp"

    def _on_code(self, code):
        self.state["code"] = code

    def _on_tunnel(self, val):
        state, detail = val
        self.state["tunnel"], self.state["detail"] = state, detail
        if state != "connected":
            self.state["url"] = ""

    def _on_event(self, rec):
        ev = rec.get("event", "")
        t = datetime.datetime.now().strftime("%H:%M:%S")
        s = self.state
        if ev == "tool.call":
            s["calls"] += 1
            bad = rec.get("status") != "ok"
            if rec.get("status") == "denied":
                s["blocked"] += 1
            s["last"] = f"{t}  {rec.get('tool')}  ·  {rec.get('status')}"
            s["last_bad"] = bad
        elif ev in ("auth.approved", "auth.token_issued", "mcp.initialize", "auth.approval_code_wrong",
                    "auth.rejected", "auth.revoke_all"):
            s["last"] = f"{t}  {ev}"
            s["last_bad"] = ev in ("auth.approval_code_wrong", "auth.rejected")

    # ------------------------------------------------------------ actions --
    def _copy(self, text, btn=None):
        if not text or text == "—":
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        if btn:
            btn.set_text(self.T("copied"))
            self.root.after(1400, lambda: btn.winfo_exists() and btn.set_text(self.T("copy")))

    def _save_ui(self):
        if not self.cfg.path:
            return
        raw = _read_raw(self.cfg.path)
        raw["ui"] = {"language": self.lang, "theme": self.theme_name}
        config_mod.save_config(raw, self.cfg.path)
        self.cfg.data["ui"] = dict(raw["ui"])

    def toggle_lang(self):
        self.lang = "en" if self.lang == "ar" else "ar"
        self._save_ui()
        self._build()

    def toggle_theme(self):
        self.theme_name = "light" if self.theme_name == "dark" else "dark"
        self._save_ui()
        self._build()

    def apply_tunnel(self):
        kind = next(k for k, v in TUNNELS if v == self.tunnel_var.get())
        if self.cfg.path:
            raw = _read_raw(self.cfg.path)
            raw["tunnel"] = kind
            config_mod.save_config(raw, self.cfg.path)
        self.rt.restart_tunnel(kind)

    def revoke(self):
        if messagebox.askyesno(self.T("revoke_title"), self.T("revoke_body"), parent=self.root):
            self.rt.revoke_all()

    def show_credentials(self):
        th, o = self.th, self.cfg["oauth"]
        rtl = self.lang == "ar"
        w = tk.Toplevel(self.root, bg=th["bg"], padx=22, pady=20)
        w.title(self.T("details_title"))
        w.transient(self.root)
        w.resizable(False, False)
        self.L(w, self.T("details_title"), "status").pack(anchor=self.A)
        self.L(w, self.T("details_warn"), "small", "warning").pack(anchor=self.A, pady=(4, 12))
        card = Card(w, th)
        card.pack(fill="x")
        rows = (("MCP Server URL", self.state["url"] or "—", False), ("Client ID", o["client_id"], False),
                ("Client Secret", o["client_secret"], True), ("Authentication", "OAuth", False))
        for cap, val, secret in rows:
            r = tk.Frame(card.body, bg=th["surface"])
            r.pack(fill="x", pady=5)
            tk.Label(r, text=cap, font=self.f["caption"], fg=th["muted"], bg=th["surface"], width=16,
                     anchor="w").pack(side="left")
            box = tk.Frame(r, bg=th["surface2"], padx=10, pady=6)
            box.pack(side="left", fill="x", expand=True)
            lbl = tk.Label(box, text=("•" * 24) if secret else val, font=self.f["mono_s"], fg=th["text"],
                           bg=th["surface2"], anchor="w", width=56)
            lbl.pack(fill="x")
            if val != "—" and cap != "Authentication":
                cp = PillButton(r, th, self.T("copy"), None, "subtle", self.f["small"], padx=12, pady=5,
                                min_width=70)
                cp.command = lambda v=val, b=cp: self._copy(v, b)
                cp.pack(side="left", padx=(8, 0))
            if secret:
                def flip(l=lbl, v=val, holder={}):
                    shown = holder.get("shown", False)
                    l.configure(text=("•" * 24) if shown else v)
                    holder["shown"] = not shown
                    rv.set_text(self.T("hide" if not shown else "reveal"))
                rv = PillButton(r, th, self.T("reveal"), flip, "ghost", self.f["small"], padx=12, pady=5)
                rv.pack(side="left", padx=(6, 0))
        PillButton(w, th, self.T("close"), w.destroy, "primary", self.f["btn"]).pack(
            side="left" if rtl else "right", pady=(16, 0))
        style_title_bar(w, th, self.theme_name == "dark")
        w.grab_set()

    def open_audit(self):
        os.startfile(self.cfg.log_dir)

    def open_readme(self):
        name = "README-AR.md" if self.lang == "ar" else "README.md"
        os.startfile(os.path.join(self.cfg.home, "docs", "GUIDE-AR.md" if self.lang == "ar" else "GUIDE.md"))

    def close_ui(self):
        try:
            self.root.after_cancel(self._after)
        except (tk.TclError, AttributeError):
            pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def stop_and_close(self):
        try:
            self.rt.stop()
        finally:
            self.close_ui()

    def run(self):
        self.root.mainloop()


def _read_raw(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def main(cfg, screen):
    StatusWindow(cfg, screen).run()
