"""MCP over stdio, for desktop AI apps that start the server themselves
(Claude Desktop, Claude Code, Gemini CLI, Cursor, VS Code, Codex CLI, Windsurf, LM Studio, ...).

* No network at all: the client app starts `pcctl.py stdio` as its own child process and talks over
  stdin/stdout (one JSON-RPC message per line). No tunnel, no token.
* Same tools, path rules, protected folders and audit log as the HTTP server. Each app can be given a
  name (shown in the activity feed and the log) and its own read-only mode: `--name Cursor --read-only`.
* stdout carries protocol messages only; anything else goes to stderr.
* Kill switch: every stdio server writes state/stdio-<pid>.pid; `pcctl.py stop` (and the STOP shortcut)
  ends them too.
"""

import io
import json
import os
import sys
import time

from .audit import AuditLog
from .approvals import Broker
from .control import Abort, Hotkey, release_all
from .mcp import McpApp
from .permissions import Session
from .pathpolicy import PathPolicy
from .timing import TimingLog


def serve_stdio(cfg, screen=None, name="stdio", read_only=False, stdin=None, stdout=None):
    name = (name or "stdio").strip()[:60] or "stdio"
    if read_only:
        cfg.data["read_only"] = True
    real_out = stdout or sys.stdout.buffer
    src = stdin or sys.stdin.buffer
    # Nothing but protocol messages may reach stdout: route stray prints to stderr.
    saved_stdout, sys.stdout = sys.stdout, sys.stderr
    audit = AuditLog(cfg.log_dir, cfg["audit"].get("max_arg_chars", 2000))
    policy = PathPolicy.from_config(cfg)
    client_id = "stdio:" + name
    session = Session(cfg.state_dir)
    broker = Broker(cfg.state_dir, audit, int(cfg.get("approval_timeout_sec", 90)))
    abort = Abort(session)
    app = McpApp(cfg, policy, audit, screen, profile=lambda cid: {"name": name, "read_only": cfg.read_only},
                 session=session, broker=broker, abort=abort)
    hotkey = None
    if not broker.ui_running() and screen is not None:   # no status window: this session owns the emergency key
        def emergency():
            session.panic()
            abort.trigger()
            from .tools_screen import SENDER
            release_all(SENDER["send"])
            broker.deny_all()
            audit.write("control.emergency_stop", source="hotkey", transport="stdio")
        hotkey = Hotkey(cfg.get("panic_hotkey", "ctrl+alt+shift+f12"), emergency)
    pid_file = os.path.join(cfg.state_dir, f"stdio-{os.getpid()}.pid")
    with open(pid_file, "w") as f:
        f.write(f"{os.getpid()} {name}")
    audit.write("stdio.start", client=client_id, client_name=name, read_only=cfg.read_only, transport="stdio")

    def send(obj):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8") + b"\n"
        real_out.write(data)
        real_out.flush()
        return len(data)

    try:
        for raw in src:
            t_in = time.perf_counter()
            line = raw.strip()
            if not line:
                continue
            try:
                msg = json.loads(line.decode("utf-8-sig"))
            except (ValueError, UnicodeDecodeError):
                send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
                continue
            if isinstance(msg, list):
                out = [r for r in (app.handle(m, client_id, "stdio") for m in msg[:50]) if r is not None]
                if out:
                    send(out)
                continue
            rec = TimingLog.new("stdio", t_in, len(line))
            resp = app.handle(msg, client_id, "stdio", rec=rec)
            if resp is not None:
                started = time.perf_counter()
                app.finish_timing(send(resp), started, rec)
    except (KeyboardInterrupt, BrokenPipeError, OSError):
        pass
    finally:
        sys.stdout = saved_stdout
        if hotkey:
            hotkey.stop()
        audit.write("stdio.stop", client=client_id, client_name=name, transport="stdio")
        try:
            os.remove(pid_file)
        except OSError:
            pass


def main(cfg, screen, name, read_only):
    try:
        sys.stdin.reconfigure(encoding="utf-8")
    except (AttributeError, io.UnsupportedOperation):
        pass
    serve_stdio(cfg, screen, name=name, read_only=read_only)
