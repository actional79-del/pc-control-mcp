"""Permission session: what AI clients may do right now. Set ONLY locally (status window or CLI), never by a client.

Modes
* read    — default on first run and after every expiry/revoke: look, list, read, screenshots. No changes, no input.
* scoped  — changes only inside chosen folders, mouse/keyboard only inside chosen apps (by process name).
* full    — device control: everything, still with approvals for sensitive actions.
Every grant has an end: a duration (15 minutes to 7 days) or "until I revoke" (chosen on this PC, with a warning).
A grant survives a restart of the app or of Windows; Revoke now, the emergency key and the CLI end it.

The session lives in state/session.json so every process (HTTP server, stdio sessions started by desktop apps)
obeys the same switch: revoking in the window applies to all of them on their next call.
"""

import json
import os
import threading
import time

MODES = ("read", "scoped", "full")
DURATIONS = {"15m": 900, "1h": 3600, "4h": 14400, "8h": 28800, "24h": 86400, "3d": 3 * 86400, "7d": 7 * 86400,
             "forever": 0}
MAX_SECONDS = 7 * 86400
DEFAULT = {"mode": "read", "expires_at": 0, "scope": {"folders": [], "apps": []}, "clipboard_until": 0,
           "blocked_clients": [], "granted_at": 0, "panic_at": 0, "version": 1}


class Session:
    def __init__(self, state_dir):
        self.path = os.path.join(state_dir, "session.json")
        self._lock = threading.Lock()
        self._cache, self._mtime = None, None

    # ------------------------------------------------------------ storage ----
    def read(self):
        with self._lock:
            try:
                m = os.path.getmtime(self.path)
            except OSError:
                self._cache, self._mtime = dict(DEFAULT), None
                return self._normalise(dict(DEFAULT))
            if m != self._mtime or self._cache is None:
                try:
                    with open(self.path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                except (OSError, ValueError):
                    data = {}
                self._cache, self._mtime = {**DEFAULT, **data}, m
            return self._normalise(dict(self._cache))

    def _normalise(self, s):
        now = time.time()
        if s["mode"] not in MODES:
            s["mode"] = "read"
        if s["mode"] != "read" and s.get("expires_at") and now >= s["expires_at"]:
            s["mode"], s["expired"] = "read", True
        if s["mode"] != "read" and not s.get("expires_at") and not s.get("until_revoked"):
            s["mode"] = "read"  # a grant with no end that was not chosen as "until I revoke": not valid
        s["until_revoked"] = bool(s["mode"] != "read" and s.get("until_revoked") and not s.get("expires_at"))
        s["clipboard"] = bool(s.get("clipboard_until") and now < s["clipboard_until"])
        s["remaining_sec"] = max(0, int(s["expires_at"] - now)) if s["mode"] != "read" and s.get("expires_at") else 0
        return s

    def _write(self, data):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)
        with self._lock:
            self._cache, self._mtime = None, None

    def _raw(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                return {**DEFAULT, **json.load(f)}
        except (OSError, ValueError):
            return dict(DEFAULT)

    # ------------------------------------------------------------ changes ----
    def grant(self, mode, seconds, folders=None, apps=None, until_revoked=False):
        if mode not in MODES:
            raise ValueError("mode must be read, scoped or full")
        if mode != "read" and not until_revoked and (not seconds or seconds <= 0 or seconds > MAX_SECONDS):
            raise ValueError("a session needs a duration between 1 second and 7 days, or 'until I revoke'")
        d = self._raw()
        now = time.time()
        forever = bool(until_revoked and mode != "read")
        d.update(mode=mode, granted_at=now, until_revoked=forever,
                 expires_at=0 if (mode == "read" or forever) else now + seconds)
        if mode == "scoped":
            folders = [os.path.normpath(f) for f in (folders or []) if f]
            apps = [a.strip().lower() for a in (apps or []) if a and a.strip()]
            if not folders and not apps:
                raise ValueError("choose at least one folder or app for a scoped session")
            d["scope"] = {"folders": folders, "apps": apps}
        self._write(d)
        return self.read()

    def revoke(self, reason="revoked"):
        d = self._raw()
        d.update(mode="read", expires_at=0, until_revoked=False, clipboard_until=0, revoked_at=time.time(),
                 revoke_reason=reason)
        self._write(d)
        return self.read()

    def panic(self):
        d = self._raw()
        d.update(mode="read", expires_at=0, until_revoked=False, clipboard_until=0, panic_at=time.time(),
                 revoke_reason="emergency")
        self._write(d)
        return self.read()

    def allow_clipboard(self, seconds):
        d = self._raw()
        d["clipboard_until"] = (time.time() + seconds) if seconds > 0 else 0
        self._write(d)
        return self.read()

    def block_client(self, name, blocked=True):
        d = self._raw()
        names = [n for n in d.get("blocked_clients", []) if n != name]
        if blocked:
            names.append(name)
        d["blocked_clients"] = names
        self._write(d)
        return self.read()
