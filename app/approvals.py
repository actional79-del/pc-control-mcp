"""Approvals: the PC owner says yes or no on THIS PC before a sensitive action runs.

Works across processes: a request is a file in state/approvals/; the status window shows it as a dialog and
writes the decision. When the status window is not running (for example a stdio session started by a desktop
app), a native Windows dialog is shown instead. No answer within the timeout means NO.
"""

import ctypes
import json
import os
import secrets
import threading
import time

KIND_TEXT = {
    "batch": "Apply these file changes?",
    "delete_recycle": "Move to the Recycle Bin?",
    "delete_permanent": "PERMANENTLY delete (cannot be undone)?",
    "external_send": "Send something OUT of this PC?",
    "install": "Install or uninstall software?",
    "process_stop": "Stop a program?",
    "clipboard_read": "Let the AI read your clipboard?",
}


class Broker:
    def __init__(self, state_dir, audit=None, timeout=90, ui_alive_sec=6):
        self.dir = os.path.join(state_dir, "approvals")
        self.alive_file = os.path.join(state_dir, "ui.alive")
        self.audit = audit
        self.timeout = timeout
        self.ui_alive_sec = ui_alive_sec
        os.makedirs(self.dir, exist_ok=True)

    # --------------------------------------------------------- requester ----
    def ui_running(self):
        try:
            return time.time() - os.path.getmtime(self.alive_file) < self.ui_alive_sec
        except OSError:
            return False

    def request(self, kind, client, details, extra=None, cancel=None):
        """Block until the owner decides. Returns True only for an explicit approval."""
        rid = secrets.token_hex(8)
        req = {"id": rid, "kind": kind, "client": client or "?", "details": [str(d) for d in details][:200],
               "count": len(details), "created": time.time(), "timeout": self.timeout, **(extra or {})}
        if self.audit:
            self.audit.write("approval.requested", id=rid, kind=kind, client_name=client, count=len(details))
        if self.ui_running():
            decision = self._via_window(req, cancel)
        else:
            decision = self._via_dialog(req)
        if self.audit:
            self.audit.write("approval." + ("allowed" if decision else "denied"), id=rid, kind=kind, client_name=client)
        return decision

    def _via_window(self, req, cancel):
        path = os.path.join(self.dir, req["id"] + ".req.json")
        dec = os.path.join(self.dir, req["id"] + ".dec.json")
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(req, f, ensure_ascii=False)
        os.replace(tmp, path)
        try:
            end = time.time() + self.timeout
            while time.time() < end:
                if cancel is not None and cancel():
                    return False
                if os.path.exists(dec):
                    try:
                        with open(dec, encoding="utf-8") as f:
                            return bool(json.load(f).get("allow"))
                    except (OSError, ValueError):
                        return False
                time.sleep(0.2)
            return False
        finally:
            for p in (path, dec):
                try:
                    os.remove(p)
                except OSError:
                    pass

    def _via_dialog(self, req):
        lines = req["details"][:15]
        more = req["count"] - len(lines)
        text = (f"{req['client']} wants to:\n{KIND_TEXT.get(req['kind'], req['kind'])}\n\n" + "\n".join("• " + l for l in lines)
                + (f"\n… and {more} more" if more > 0 else "") + "\n\nAllow? (No answer = No)")
        u32 = ctypes.windll.user32
        flags = 0x4 | 0x30 | 0x40000 | 0x10000 | 0x100  # YESNO | WARNING | TOPMOST | SETFOREGROUND | DEFBUTTON2
        try:
            fn = u32.MessageBoxTimeoutW
            fn.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_ushort, ctypes.c_uint]
            r = fn(None, text, "PC Control MCP — approval needed", flags, 0, int(self.timeout * 1000))
        except AttributeError:
            r = u32.MessageBoxW(None, text, "PC Control MCP — approval needed", flags)
        return r == 6  # IDYES

    # ---------------------------------------------------------- the window ----
    def pending(self):
        out = []
        for fn in sorted(os.listdir(self.dir)) if os.path.isdir(self.dir) else []:
            if fn.endswith(".req.json"):
                try:
                    with open(os.path.join(self.dir, fn), encoding="utf-8") as f:
                        req = json.load(f)
                except (OSError, ValueError):
                    continue
                if time.time() - req.get("created", 0) < req.get("timeout", self.timeout):
                    out.append(req)
        return out

    def decide(self, rid, allow):
        if not rid or not all(c in "0123456789abcdef" for c in rid):
            raise ValueError("bad id")
        if not os.path.exists(os.path.join(self.dir, rid + ".req.json")):
            raise ValueError("no such request (it may have timed out)")
        with open(os.path.join(self.dir, rid + ".dec.json"), "w", encoding="utf-8") as f:
            json.dump({"allow": bool(allow), "at": time.time()}, f)

    def deny_all(self):
        for req in self.pending():
            try:
                self.decide(req["id"], False)
            except ValueError:
                pass


def heartbeat(state_dir, stop_event, every=1.0, alive=None):
    """The status window marks itself alive so requests go to it rather than to a native dialog.
    alive(): False while the app runs without its window (approvals then use a Windows dialog)."""
    path = os.path.join(state_dir, "ui.alive")

    def loop():
        while not stop_event.is_set():
            try:
                if alive is None or alive():
                    with open(path, "w") as f:
                        f.write(str(time.time()))
                elif os.path.exists(path):
                    os.remove(path)
            except OSError:
                pass
            stop_event.wait(every)
        try:
            os.remove(path)
        except OSError:
            pass

    threading.Thread(target=loop, daemon=True, name="pcc-alive").start()
