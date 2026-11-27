"""Per-request timing, kept on this PC only (logs/timing-YYYY-MM-DD.jsonl).

One line per JSON-RPC request: request id, transport, method, tool, client name, status and how long each part
took (reading the request, waiting for the tool, the tool itself, building the reply, sending it) plus the
request and reply sizes. No arguments, paths, tokens or results are written, so the file can be shared.
"""

import datetime
import json
import os
import secrets
import threading
import time


class TimingLog:
    def __init__(self, log_dir, enabled=True):
        self.log_dir, self.enabled = log_dir, enabled
        self._lock = threading.Lock()

    def path(self):
        return os.path.join(self.log_dir, "timing-" + datetime.date.today().isoformat() + ".jsonl")

    @staticmethod
    def new(transport, received=None, bytes_in=0):
        return {"rid": secrets.token_hex(4), "transport": transport, "t0": received or time.perf_counter(),
                "bytes_in": bytes_in}

    @staticmethod
    def ms(start, end=None):
        return round(((end or time.perf_counter()) - start) * 1000, 1)

    def write(self, rec):
        if not self.enabled or not rec or rec.get("written"):
            return
        rec["written"] = True
        line = {k: v for k, v in rec.items() if k not in ("t0", "written")}
        line["ts"] = datetime.datetime.now().isoformat(timespec="milliseconds")
        line["total_ms"] = self.ms(rec["t0"])
        try:
            with self._lock, open(self.path(), "a", encoding="utf-8") as f:
                f.write(json.dumps(line, ensure_ascii=False) + "\n")
        except OSError:
            pass
