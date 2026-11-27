"""Append-only audit log (JSON Lines, one file per day).

Each tool call and each security event is written BEFORE the result is
returned. File contents written by `write_file` are never logged; only their
length and SHA-256. Anything that looks like a token is masked.
"""

import datetime
import hashlib
import json
import os
import re
import threading

_SECRET_KEYS = re.compile(r"(secret|token|password|passwd|authorization|code_verifier|approval_code|refresh)", re.I)
_LONG_TOKEN = re.compile(r"[A-Za-z0-9_\-]{40,}")


def _mask(value, max_chars):
    if isinstance(value, str):
        v = _LONG_TOKEN.sub(lambda m: m.group(0)[:4] + "…[masked]", value)
        if len(v) > max_chars:
            v = v[:max_chars] + f"…[+{len(v) - max_chars} chars]"
        return v
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if _SECRET_KEYS.search(str(k)):
                out[k] = "[redacted]"
            else:
                out[k] = _mask(v, max_chars)
        return out
    if isinstance(value, list):
        return [_mask(v, max_chars) for v in value[:50]]
    return value


class AuditLog:
    def __init__(self, log_dir, max_arg_chars=2000):
        self.log_dir = log_dir
        self.max_arg_chars = max_arg_chars
        self._lock = threading.Lock()
        self.listeners = []  # callables(rec) — e.g. the status window
        os.makedirs(log_dir, exist_ok=True)

    def path_for_today(self):
        day = datetime.date.today().isoformat()
        return os.path.join(self.log_dir, f"audit-{day}.jsonl")

    def write(self, event, **fields):
        rec = {"ts": datetime.datetime.now().astimezone().isoformat(timespec="milliseconds"), "event": event}
        for k, v in fields.items():
            rec[k] = _mask(v, self.max_arg_chars)
        line = json.dumps(rec, ensure_ascii=False)
        with self._lock:
            with open(self.path_for_today(), "a", encoding="utf-8") as f:
                f.write(line + "\n")
                f.flush()
                os.fsync(f.fileno())
        for cb in list(self.listeners):
            try:
                cb(rec)
            except Exception:
                pass
        return rec

    @staticmethod
    def summarize_args(tool, args):
        """Copy of the arguments safe for the log (file bodies replaced by a digest)."""
        a = dict(args or {})
        if tool == "write_file" and isinstance(a.get("content"), str):
            data = a["content"].encode("utf-8", "surrogatepass")
            a["content"] = f"[{len(data)} bytes sha256={hashlib.sha256(data).hexdigest()[:16]}]"
        if tool == "type_text" and isinstance(a.get("text"), str):
            a["text"] = f"[{len(a['text'])} chars]"
        return a
