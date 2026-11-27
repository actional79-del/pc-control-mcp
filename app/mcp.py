"""MCP JSON-RPC handling and the tool registry."""

import base64
import collections
import json
import threading
import os
import time
import traceback

from . import VERSION
from . import guard, tools_desktop as desk, tools_fs, tools_proc, tools_shell, uia
from .control import Abort, Cancelled, cursor
from .mcp_desktop import DesktopMixin, desktop_tools
from .pathpolicy import PathDenied
from .timing import TimingLog

CHROMIUM_BROWSERS = {"msedge.exe", "chrome.exe", "brave.exe", "opera.exe", "vivaldi.exe", "chromium.exe"}
SUPPORTED_PROTOCOLS = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"]

RO = {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}
WR = {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": False}


def _tool(name, title, desc, props, required=(), ann=RO, writes=False, feature=None):
    return {"name": name, "title": title, "description": desc,
            "inputSchema": {"type": "object", "properties": props, "required": list(required),
                            "additionalProperties": False},
            "annotations": dict(ann, title=title), "_writes": writes, "_feature": feature}


PATH = {"type": "string", "description": "Absolute Windows path, e.g. C:\\Users\\you\\Documents\\file.txt"}

TOOLS = [
    _tool("server_info", "Server info",
          "Show the allowed folders, read-only status and enabled features of this PC control server.", {}),
    _tool("run_powershell", "Run PowerShell",
          "Run a PowerShell command on this Windows PC and return stdout/stderr. Has a timeout and an output cap.",
          {"command": {"type": "string", "description": "PowerShell code to run"},
           "cwd": dict(PATH, description="Working folder (must be inside the allowed folders). Default: first allowed folder."),
           "timeout_sec": {"type": "integer", "minimum": 1, "maximum": 600, "description": "Default 60"},
           "max_output_chars": {"type": "integer", "minimum": 100, "maximum": 200000}},
          ["command"], WR, writes=True, feature="enable_shell"),
    _tool("read_file", "Read file",
          "Read a text file, or one page of its lines. offset_line is 0-based (0 = first line). The reply says "
          "has_more and next_offset_line when more lines follow; pages can go past the size limit.",
          {"path": PATH, "offset_line": {"type": "integer", "minimum": 0, "description": "0-based first line"},
           "max_lines": {"type": "integer", "minimum": 0, "description": "lines per page (0 = whole file)"}},
          ["path"]),
    _tool("write_file", "Write file", "Write text (UTF-8) to a file: overwrite, append, or create only if new.",
          {"path": PATH, "content": {"type": "string"},
           "mode": {"type": "string", "enum": ["overwrite", "append", "create"]},
           "create_dirs": {"type": "boolean"}}, ["path", "content"], WR, writes=True),
    _tool("list_directory", "List folder", "List the files and folders in a folder.",
          {"path": PATH, "recursive": {"type": "boolean"},
           "max_entries": {"type": "integer", "minimum": 1, "maximum": 5000}}, ["path"]),
    _tool("search_files", "Search files",
          "Find files by name pattern (glob like *.py or an exact name) and optionally by text inside them. "
          "Searches this folder first, then each deeper level. Answers about 2 s after it finds something, and "
          "always within time_budget_sec (default 8), with what it found so far; if has_more is true, call again "
          "with the returned cursor to continue "
          "(nothing is lost or repeated). max_results is an upper limit: fewer results are normal.",
          {"path": PATH, "name_pattern": {"type": "string", "description": "Glob, default *"},
           "content_query": {"type": "string", "description": "Text (or regex) to find inside files"},
           "regex": {"type": "boolean"}, "case_sensitive": {"type": "boolean"},
           "max_results": {"type": "integer", "minimum": 1, "maximum": 1000, "description": "up to this many"},
           "recursive": {"type": "boolean", "description": "false = only this folder (default true)"},
           "max_depth": {"type": "integer", "minimum": 0, "maximum": 64,
                         "description": "levels below the folder (0 = only this folder)"},
           "time_budget_sec": {"type": "number", "minimum": 1, "maximum": 60,
                               "description": "answer after at most this long (default 8)"},
           "cursor": {"type": "string", "description": "continue a search that returned has_more"}}),
    _tool("get_file_info", "File info", "Size and dates of a file or folder.", {"path": PATH}, ["path"]),
    _tool("list_processes", "List processes", "List running processes with PID and memory.",
          {"name_filter": {"type": "string"}, "sort_by": {"type": "string", "enum": ["memory", "name", "pid"]},
           "max_results": {"type": "integer", "minimum": 1, "maximum": 2000}}),
    _tool("kill_process", "Stop process", "Stop a process by PID. System processes are refused.",
          {"pid": {"type": "integer"}, "tree": {"type": "boolean", "description": "Also stop its child processes"}},
          ["pid"], WR, writes=True),
    _tool("take_screenshot", "Screenshot",
          "Capture the whole screen, ONE window (hwnd: only that window, its own picture if others cover it; also a child window "
          "such as an editor's game view, see list_windows children_of), or a region (with hwnd: relative to the "
          "window). detail=preview is about 4 times smaller than the default and fast (good to find things); "
          "detail=full keeps every pixel to read small text. Clicks use this image's pixels with its shot_id; if the "
          "window moved or resized since, the click is refused and a new screenshot is needed.",
          {"max_width": {"type": "integer", "minimum": 200, "maximum": 3840, "description": "Default 1600"},
           "detail": {"type": "string", "enum": ["preview", "normal", "full"],
                      "description": "preview: up to 1024 px wide, fewer colours; normal (default); full: real size"},
           "hwnd": {"type": "integer", "description": "only this window (or child window)"},
           "region": {"type": "object", "description": "screen pixels; with hwnd: pixels inside that window",
                      "properties": {"x": {"type": "integer"}, "y": {"type": "integer"},
                                     "width": {"type": "integer"}, "height": {"type": "integer"}}},
           "source": {"type": "string", "enum": ["auto", "window", "screen"],
                      "description": "with hwnd: auto (default) = what is on screen if nothing covers the "
                                     "window, else the window's own picture; window = always its own picture; "
                                     "screen = what is visible there now"}},
          feature="enable_screenshot"),
    _tool("mouse_click", "Mouse click",
          "Click at a position. By default x,y are pixels of the LAST screenshot; use coordinate_space=screen for real screen pixels.",
          {"x": {"type": "integer"}, "y": {"type": "integer"},
           "button": {"type": "string", "enum": ["left", "right", "middle"]},
           "clicks": {"type": "integer", "minimum": 1, "maximum": 3},
           "coordinate_space": {"type": "string", "enum": ["screenshot", "screen"]},
           "shot_id": {"type": "integer", "description": "the screenshot these x,y belong to (default: your last one)"},
           "hwnd": {"type": "integer", "description": "expected window; the click is cancelled if another window is there"}},
          ["x", "y"], WR, writes=True, feature="enable_input"),
    _tool("mouse_move", "Mouse move", "Move the mouse pointer (same coordinates as mouse_click).",
          {"x": {"type": "integer"}, "y": {"type": "integer"},
           "coordinate_space": {"type": "string", "enum": ["screenshot", "screen"]},
           "shot_id": {"type": "integer"}},
          ["x", "y"], WR, writes=True, feature="enable_input"),
    _tool("mouse_scroll", "Mouse scroll", "Scroll the mouse wheel. Positive = up, negative = down.",
          {"amount": {"type": "integer", "minimum": -50, "maximum": 50}}, ["amount"], WR, writes=True,
          feature="enable_input"),
    _tool("type_text", "Type text", "Type text with the keyboard into the focused window (Arabic supported).",
          {"text": {"type": "string"}, "hwnd": {"type": "integer", "description": "focus this window first"}},
          ["text"], WR, writes=True, feature="enable_input"),
    _tool("press_keys", "Press keys",
          "Press ONE key or shortcut: enter, tab, esc, f5, ctrl+s, alt+tab, win+r, ctrl+shift+esc. Symbols work as "
          "keys too: '+', 'plus', '-', '*', '/', '=', 'ctrl++' (zoom in), 'numpad+'. To write text or a sum such as "
          "2+3, use type_text instead.",
          {"keys": {"type": "string"}, "hwnd": {"type": "integer", "description": "focus this window first"}},
          ["keys"], WR, writes=True, feature="enable_input"),
]
TOOLS.append(_tool(
    "input_sequence", "Input sequence",
    "Do up to 20 short input steps in ONE call instead of one call each (much faster for the user): click, "
    "double_click, right_click, type, keys, wait. Every step follows the same rules as mouse_click, type_text and "
    "press_keys (allowed apps, approvals). Before each step the target window is checked again; the sequence stops "
    "at the first step that fails, if the window changed, or if the owner revoked control or pressed the emergency "
    "key, and returns last_completed_step so no step is done twice. screenshot_after returns a picture of the "
    "target window after the last step in the same reply (look, act and check in one request).",
    {"steps": {"type": "array", "minItems": 1, "maxItems": 20, "items": {
        "type": "object", "additionalProperties": False, "required": ["action"],
        "properties": {"action": {"type": "string", "enum": ["click", "double_click", "right_click", "type", "keys",
                                                             "wait"]},
                       "x": {"type": "integer"}, "y": {"type": "integer"},
                       "coordinate_space": {"type": "string", "enum": ["screenshot", "screen"]},
                       "text": {"type": "string", "description": "for type"},
                       "keys": {"type": "string", "description": "for keys, e.g. enter or ctrl+a"},
                       "ms": {"type": "integer", "minimum": 0, "maximum": 3000, "description": "for wait"}}}},
     "hwnd": {"type": "integer", "description": "the window all steps are for: keys go to it, clicks must land on it"},
     "shot_id": {"type": "integer", "description": "the screenshot the x,y belong to (default: your last one)"},
     "screenshot_after": {"type": "boolean", "description": "picture of the hwnd window (or the screen) after "
                                                            "the steps, also when the sequence stopped early"},
     "detail": {"type": "string", "enum": ["preview", "normal", "full"], "description": "for screenshot_after"}},
    ["steps"], WR, writes=True, feature="enable_input"))
TOOLS += desktop_tools(_tool, RO, WR, PATH)
TOOL_BY_NAME = {t["name"]: t for t in TOOLS}


class ToolError(Exception):
    pass


class McpApp(DesktopMixin):
    def __init__(self, cfg, policy, audit, screen=None, profile=None, session=None, broker=None, abort=None):
        self.cfg, self._base_policy, self.audit = cfg, policy, audit
        self.session, self.broker = session, broker
        self.abort = abort or Abort(session)
        self.screen = screen  # module tools_screen (None = not available)
        # profile(client_id) -> {"name": str, "read_only": bool}; lets one client be read-only while another is not
        self.profile = profile or (lambda cid: {"name": str(cid), "read_only": False})
        self._local = threading.local()
        self.timing = TimingLog(cfg.log_dir, bool(cfg.get("timing_log", True)))
        self.search_cursors = tools_fs.SearchCursors()
        self._inflight, self._inflight_lock = {}, threading.Lock()
        self._shots, self._shot_seq, self._last_shot, self._shots_lock = collections.OrderedDict(), 0, {}, threading.Lock()
        self._shot_windows = None

    @property
    def policy(self):
        return getattr(self._local, "policy", None) or self._base_policy

    def read_only_for(self, client_id):
        return bool(self.cfg.read_only or self.profile(client_id).get("read_only"))

    # --------------------------------------------------------------- list ----
    def visible_tools(self, read_only=None):
        read_only = self.cfg.read_only if read_only is None else read_only
        out = []
        for t in TOOLS:
            if read_only and t["_writes"]:
                continue
            if t["_feature"] and not self.cfg.get(t["_feature"], True):
                continue
            if t["_feature"] in ("enable_screenshot", "enable_input") and self.screen is None:
                continue
            out.append({k: v for k, v in t.items() if not k.startswith("_")})
        return out

    # ----------------------------------------------------------- jsonrpc ----
    def handle(self, msg, client_id, remote, rec=None):
        """Handle one JSON-RPC message. Returns a response dict or None (notification).
        rec: a timing record from TimingLog.new() made by the transport when the request arrived."""
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or "method" not in msg:
            return _err(msg.get("id") if isinstance(msg, dict) else None, -32600, "Invalid Request")
        mid, method, params = msg.get("id"), msg["method"], msg.get("params") or {}
        if "id" not in msg:
            if method == "notifications/cancelled" and isinstance(params, dict):
                with self._inflight_lock:
                    ev = self._inflight.get((client_id, params.get("requestId")))
                if ev:
                    ev.set()
            return None  # notification (notifications/initialized, ...)
        rec = rec if rec is not None else TimingLog.new(str(remote) if remote == "stdio" else "http")
        rec.update(method=method, client_name=self.profile(client_id)["name"])
        self._local.rec = rec
        rec["queue_ms"] = TimingLog.ms(rec["t0"])
        try:
            if method == "initialize":
                want = params.get("protocolVersion")
                ver = want if want in SUPPORTED_PROTOCOLS else SUPPORTED_PROTOCOLS[0]
                self.audit.write("mcp.initialize", client=client_id, client_name=self.profile(client_id)["name"],
                                 remote=remote, client_info=params.get("clientInfo"), protocol=ver)
                return _ok(mid, {
                    "protocolVersion": ver,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "pc-control-mcp", "title": "PC Control MCP", "version": VERSION},
                    "instructions": ("Controls the owner's Windows PC. Use absolute Windows paths inside the allowed "
                                     "folders (see server_info). Protected folders (keys, passwords) are refused. "
                                     f"Version {VERSION} has {len(self.visible_tools(self.read_only_for(client_id)))} "
                                     "tools; if you see fewer, your copy of the tool list is old: server_info says "
                                     "how the user refreshes it. Use input_sequence for several inputs in one call. "
                                     + ("READ-ONLY mode is on." if self.read_only_for(client_id) else "")),
                })
            if method == "ping":
                return _ok(mid, {})
            if method == "tools/list":
                return _ok(mid, {"tools": self.visible_tools(self.read_only_for(client_id))})
            if method == "tools/call":
                ev = threading.Event()
                with self._inflight_lock:
                    self._inflight[(client_id, mid)] = ev
                self._local.cancel_event = ev
                try:
                    res = self.call_tool(params.get("name"), params.get("arguments") or {}, client_id, remote)
                finally:
                    with self._inflight_lock:
                        self._inflight.pop((client_id, mid), None)
                    self._local.cancel_event = None
                return _ok(mid, res)
            if method in ("resources/list", "prompts/list"):
                return _ok(mid, {method.split("/")[0]: []})
            return _err(mid, -32601, f"Method not found: {method}")
        except Exception as e:  # pragma: no cover - defensive
            return _err(mid, -32603, f"Internal error: {e}")

    # -------------------------------------------------------------- calls ----
    def call_tool(self, name, args, client_id, remote):
        t0 = time.time()
        p0 = time.perf_counter()
        rec = getattr(self._local, "rec", None) or TimingLog.new("direct")
        self._local.client_id = client_id
        safe_args = self.audit.summarize_args(name, args)
        tool = TOOL_BY_NAME.get(name)
        status, detail, result = "ok", "", None
        prof = self.profile(client_id)
        ro = self.read_only_for(client_id)
        self._local.read_only = ro
        self._local.client_name = prof["name"]
        self._local.policy = None
        try:
            if not tool or tool not in TOOLS:
                raise ToolError(f"unknown tool: {name}")
            if not isinstance(args, dict):
                raise ToolError("arguments must be an object")
            if ro and tool["_writes"]:
                raise PermissionError("read-only mode is on for this client; this tool is disabled")
            if tool["_feature"] and not self.cfg.get(tool["_feature"], True):
                raise PermissionError(f"this tool is disabled in the config ({tool['_feature']})")
            if tool["_feature"] in ("enable_screenshot", "enable_input") and self.screen is None:
                raise ToolError("screen tools are not available in this session")
            self._gate(name, prof, ro)
            allowed = set(tool["inputSchema"]["properties"])
            extra = set(args) - allowed
            if extra:
                raise ToolError(f"unknown argument(s): {', '.join(sorted(extra))}")
            for r in tool["inputSchema"]["required"]:
                if r not in args:
                    raise ToolError(f"missing argument: {r}")
            result = getattr(self, "t_" + name)(**args)
        except (PathDenied, PermissionError) as e:
            status, detail = "denied", str(e)
        except Cancelled as e:
            status, detail = "cancelled", str(e)
        except (ToolError, ValueError, TypeError, FileNotFoundError, FileExistsError, IsADirectoryError,
                NotADirectoryError, ProcessLookupError, OSError) as e:
            status, detail = "error", f"{type(e).__name__}: {e}"
        except Exception as e:  # pragma: no cover
            status, detail = "error", f"{type(e).__name__}: {e}"
            traceback.print_exc()
        p1 = time.perf_counter()
        rec.update(tool=name, status=status, tool_ms=TimingLog.ms(p0, p1))
        if isinstance(result, dict) and "_timing" in result:
            rec["tool_parts_ms"] = result.pop("_timing")
        self.audit.write("tool.call", tool=name, args=safe_args, client=client_id, client_name=prof["name"], remote=remote,
                         status=status, detail=detail, ms=int((time.time() - t0) * 1000))
        if status != "ok":
            prefix = {"denied": "DENIED: ", "cancelled": "CANCELLED: "}.get(status, "ERROR: ")
            out = {"content": [{"type": "text", "text": prefix + detail}], "isError": True}
        elif isinstance(result, dict) and "_content" in result:
            out = {"content": result["_content"], "isError": False}
        else:
            text = json.dumps(result, ensure_ascii=False, indent=1)
            out = {"content": [{"type": "text", "text": text}], "structuredContent": result
                   if isinstance(result, dict) else {"result": result}, "isError": False}
        rec["build_ms"] = TimingLog.ms(p1)
        out["_meta"] = {"pcc/timing": {"request_id": rec["rid"], "tool_ms": rec["tool_ms"],
                                       "server_ms": TimingLog.ms(rec["t0"])}}
        return out

    def finish_timing(self, bytes_out=0, send_started=None, rec=None):
        """Called by the transport once the reply is sent."""
        rec = rec or getattr(self._local, "rec", None)
        if not rec:
            return
        rec["bytes_out"] = bytes_out
        if send_started:
            rec["send_ms"] = TimingLog.ms(send_started)
        self.timing.write(rec)
        self._local.rec = None

    def _cancel_fn(self):
        """For long READ work (search): True once the client cancelled this request or the owner pressed the
        emergency key. A revoke or an expiry does not cancel reading; it narrows the allowed folders instead."""
        ev, started, last = getattr(self._local, "cancel_event", None), time.time(), {"at": 0.0, "panic": False}

        def cancelled():
            if ev and ev.is_set():
                return True
            if self.abort.event.is_set() and self.abort.at >= started:
                return True
            if self.session and time.monotonic() - last["at"] > 0.25:  # other processes' emergency stop
                last["at"] = time.monotonic()
                last["panic"] = self.session.read().get("panic_at", 0) >= started
            return last["panic"]
        return cancelled

    # -------------------------------------------------------------- tools ----
    def t_server_info(self):
        ro = getattr(self._local, "read_only", self.cfg.read_only)
        sess = getattr(self._local, "sess", None) or {}
        return {"version": VERSION, "read_only": ro or sess.get("mode") == "read",
                "permission": {"mode": "read" if ro else sess.get("mode", "full"),
                               "seconds_left": sess.get("remaining_sec", 0), "scope": sess.get("scope"),
                               "until_revoked": bool(sess.get("until_revoked")) and not ro,
                               "clipboard": bool(sess.get("clipboard")),
                               "how_to_get_more": "the PC owner grants it in the PC Control MCP window"},
                "allowed_roots": self.policy.allowed_roots,
                "shell_enabled": bool(self.cfg.get("enable_shell")) and not ro,
                "input_enabled": bool(self.cfg.get("enable_input")) and not ro and self.screen is not None,
                "screenshot_enabled": bool(self.cfg.get("enable_screenshot")) and self.screen is not None,
                "protected": "keys/passwords folders and files (.ssh, .codex, .claude, .env, keystores, ...) are refused",
                "tools": self._tool_list_info(ro)}

    def _tool_list_info(self, ro):
        import hashlib
        names = [t["name"] for t in self.visible_tools(ro)]
        return {"count": len(names), "list_version": hashlib.sha256(",".join(names).encode()).hexdigest()[:8],
                "names": names,
                "if_you_see_fewer": ("Your app is using an old copy of this tool list. Tell the user to refresh it: "
                                     "ChatGPT: Settings > Apps & Connectors > PC Control > Refresh (workspace: "
                                     "Workspace settings > Apps > ... > Action control > Refresh), or remove the "
                                     "connector and add it again. Other apps: reconnect or restart them.")}

    def t_run_powershell(self, command, cwd=None, timeout_sec=None, max_output_chars=None):
        sh = self.cfg["shell"]
        if not isinstance(command, str) or not command.strip():
            raise ToolError("command is empty")
        tools_shell.check_command_text(command, sh.get("block_protected_names_in_command", True),
                                       self.policy.denied_paths)
        self._approve_sensitive(guard.classify_command(command), "PowerShell")
        if cwd:
            cwd = self.policy.resolve(cwd, must_exist=True)
            if not os.path.isdir(cwd):
                raise NotADirectoryError("cwd is not a folder")
        else:
            cwd = next((r for r in self.policy.allowed_roots if os.path.isdir(r)), None)
            if not cwd:
                raise ToolError("no allowed folder exists to run in")
        timeout = int(timeout_sec or sh["default_timeout_sec"])
        timeout = max(1, min(timeout, int(sh["max_timeout_sec"])))
        cap = int(max_output_chars or sh["max_output_chars"])
        cap = max(100, min(cap, 200000))
        return tools_shell.run_powershell(command, cwd, timeout, cap, sh["scrub_env_patterns"],
                                          sh.get("block_protected_names_in_command", True),
                                          self.policy.denied_paths)

    def t_read_file(self, path, offset_line=0, max_lines=0):
        return tools_fs.read_file(self.policy, path, self.cfg["files"]["max_read_bytes"],
                                  int(offset_line or 0), int(max_lines or 0))

    def t_write_file(self, path, content, mode="overwrite", create_dirs=False):
        if not isinstance(content, str):
            raise ToolError("content must be text")
        self._need_path(self.policy.resolve(path))
        return tools_fs.write_file(self.policy, path, content, self.cfg["files"]["max_write_bytes"],
                                   mode, bool(create_dirs))

    def t_list_directory(self, path, recursive=False, max_entries=500):
        return tools_fs.list_directory(self.policy, path, bool(recursive), int(max_entries))

    def t_search_files(self, path=None, name_pattern="*", content_query="", regex=False, case_sensitive=False,
                       max_results=100, recursive=True, max_depth=None, time_budget_sec=None, cursor=None):
        if not path and not cursor:
            raise ToolError("missing argument: path")
        fcfg = self.cfg["files"]
        budget = float(time_budget_sec or fcfg.get("search_time_budget_sec", 8))
        sess_mode = getattr(self._local, "mode", "full")
        cached = {"at": 0.0, "policy": self.policy}

        def policy_now():  # access is re-checked while the search runs (at most every 0.5 s)
            if time.monotonic() - cached["at"] > 0.5:
                cached["at"] = time.monotonic()
                if self.session:
                    sess = self.session.read()
                    mode = "read" if sess_mode == "read" else sess["mode"]
                    cached["policy"] = self._policy_for(dict(sess, mode=mode))
            return cached["policy"]

        return tools_fs.search_files(self.policy, path, name_pattern or "*", content_query or "", bool(regex),
                                     bool(case_sensitive), int(max_results), int(fcfg["max_search_files"]),
                                     recursive=bool(recursive), max_depth=max_depth,
                                     time_budget_sec=max(1.0, min(budget, 60.0)), cursor=cursor,
                                     cursors=self.search_cursors, owner=str(self._local.client_id),
                                     policy_fn=policy_now, cancel=self._cancel_fn(),
                                     max_entries=int(fcfg.get("max_search_entries", 500000)))

    def t_get_file_info(self, path):
        return tools_fs.file_info(self.policy, path)

    def t_list_processes(self, name_filter="", sort_by="memory", max_results=300):
        return tools_proc.list_processes(name_filter or "", int(max_results), sort_by)

    def t_kill_process(self, pid, tree=False):
        proc = next((p for p in tools_proc._snapshot() if p["pid"] == int(pid)), None)
        if not proc:
            raise ProcessLookupError(f"no process with pid {pid}")
        self._need_app(proc["name"])
        self._approve("process_stop", [f"{proc['name']} (PID {pid})" + (" and its child processes" if tree else "")])
        return tools_proc.kill_process(int(pid), self.cfg["protected_process_names"], bool(tree))

    def t_take_screenshot(self, max_width=None, hwnd=None, region=None, detail="normal", source="auto"):
        t0 = time.perf_counter()
        detail = detail or "normal"
        if detail not in ("preview", "normal", "full"):
            raise ToolError("detail must be preview, normal or full")
        if source not in (None, "auto", "window", "screen"):
            raise ToolError("source must be auto, window or screen")
        width = int(max_width or {"preview": 1024, "normal": 1600, "full": 3840}[detail])
        if detail == "preview":
            width = min(width, 1024)
        colors = "reduced" if detail == "preview" else "full"
        crop = None
        if region:
            crop = (int(region["x"]), int(region["y"]), int(region["width"]), int(region["height"]))
        windows = desk.zorder()
        t1 = time.perf_counter()
        target = None
        if hwnd:
            target = desk.resolve_window(hwnd=hwnd)
            if desk.u32.IsIconic(target):
                raise ToolError(f"window {hwnd} is minimized: restore it first (window_action restore)")
            src = source or "auto"
            if src == "auto":
                # what is on screen when nothing covers the window: it does not disturb the program. The window's
                # own picture (PrintWindow) makes the program redraw itself, and some programs then pause ~1 s.
                src = "window" if desk.covered(target, windows) else "screen"
            if src == "screen" or not hasattr(self.screen, "capture_window"):
                r = desk.window_rect(target)
                reg = (r["x"] + (crop[0] if crop else 0), r["y"] + (crop[1] if crop else 0),
                       crop[2] if crop else r["width"], crop[3] if crop else r["height"])
                shot = self.screen.screenshot(width, reg, colors=colors)
                shot["source"] = "screen"
            else:
                shot = self.screen.capture_window(target, width, crop, colors)
        else:
            shot = self.screen.screenshot(width, crop, colors=colors)
            shot["source"] = "screen"
        t2 = time.perf_counter()
        b64 = base64.b64encode(shot["png"]).decode("ascii")
        shot_id = self._remember_shot(shot, windows, target)
        meta = {k: v for k, v in shot.items() if k not in ("png", "timing")}
        meta.update(shot_id=shot_id, detail=detail, png_bytes=len(shot["png"]))
        if target:
            meta["hwnd"] = target
        parts = dict(shot.get("timing", {}), windows_ms=TimingLog.ms(t0, t1), base64_ms=TimingLog.ms(t2))
        meta["server_ms"] = parts
        what = f"window {target}" if target else "screen"
        note = (f"Screenshot of the {what}: {shot['width']}x{shot['height']} (scale {shot['scale']:.3f} of "
                f"{shot['screen_width']}x{shot['screen_height']} real pixels), shot_id {shot_id}. "
                "mouse_click / input_sequence x,y use these image pixels; pass shot_id. If the window moves or "
                "resizes, take a new screenshot first.")
        return {"_content": [{"type": "image", "data": b64, "mimeType": "image/png"},
                             {"type": "text", "text": note + "\n" + json.dumps(meta)}], "_timing": parts,
                "_shot_id": shot_id}

    def _remember_shot(self, shot, windows, hwnd=None):
        with self._shots_lock:
            self._shot_seq += 1
            sid = self._shot_seq
            self._shots[sid] = {"x": shot["screen_left"], "y": shot["screen_top"], "scale": shot["scale"] or 1.0,
                                "w": shot["width"], "h": shot["height"], "windows": windows, "id": sid,
                                "hwnd": hwnd, "rect": desk.current_rect(hwnd) if hwnd else None,
                                "client": getattr(self._local, "client_id", None)}
            while len(self._shots) > 32:
                self._shots.popitem(last=False)
            self._last_shot[getattr(self._local, "client_id", None)] = sid
            self._shot_windows = windows
        return sid

    def _shot(self, shot_id=None):
        """The screenshot that x,y belong to: the one named, else this client's last one."""
        cid = getattr(self._local, "client_id", None)
        with self._shots_lock:
            sid = shot_id if shot_id is not None else self._last_shot.get(cid)
            s = self._shots.get(sid) if sid is not None else None
        if shot_id is not None and (s is None or s["client"] != cid):
            raise ToolError(f"unknown shot_id {shot_id}: take a new screenshot")
        return s

    def _check_fresh(self, s):
        """A window screenshot is only valid while its window stays where it was."""
        if s and s.get("hwnd"):
            h = s["hwnd"]
            if not desk.u32.IsWindow(h):
                raise Cancelled(f"STALE SCREENSHOT: window {h} of shot_id {s['id']} was closed. Nothing was clicked.")
            if desk.current_rect(h) != s["rect"]:
                raise Cancelled(f"STALE SCREENSHOT: window {h} moved or changed size since shot_id {s['id']}. "
                                "Take a new screenshot before clicking. Nothing was clicked.")

    def _to_screen(self, x, y, space, shot_id=None):
        if (space or "screenshot") == "screen":
            return int(x), int(y), None
        s = self._shot(shot_id)
        if s is None:
            if shot_id is None and getattr(self.screen, "to_screen", None):
                sx, sy = self.screen.to_screen(x, y, "screenshot")
                return sx, sy, None
            raise ToolError("take a screenshot first (or use coordinate_space=screen)")
        if not (0 <= int(x) < s["w"] + 1 and 0 <= int(y) < s["h"] + 1):
            raise ToolError(f"x,y ({x},{y}) are outside screenshot {s['id']} of {s['w']}x{s['h']} pixels")
        self._check_fresh(s)
        return int(round(s["x"] + int(x) / s["scale"])), int(round(s["y"] + int(y) / s["scale"])), s

    def t_mouse_click(self, x, y, button="left", clicks=1, coordinate_space="screenshot", hwnd=None, shot_id=None):
        sx, sy, shot = self._to_screen(x, y, coordinate_space, shot_id)
        self._input_begin()
        target = self._verify_target(sx, sy, coordinate_space, hwnd, shot)
        proc = desk.process_of(target)[0] if target else ""
        self._need_app(proc)
        if self.cfg.get("classify_clicks", True) and button == "left":
            el = uia.element_at(sx, sy)
            found = guard.classify_ui(el.get("name", ""), el.get("type", ""), el.get("process") or proc)
            if found:
                self._approve_sensitive(found, f"click in {proc}")
                self._verify_target(sx, sy, "screen", target)   # the window must still be the same after approval
        self._check_abort()
        if button == "left" and clicks == 1 and proc.lower() in CHROMIUM_BROWSERS:
            # Chromium pages may ignore synthetic mouse clicks: activate the element under the point instead
            el = uia.element_at(sx, sy, invoke=True)
            if el.get("invoked"):
                self._input_end()
                return {"x": sx, "y": sy, "button": "left", "clicks": 1, "method": "ui-automation",
                        "element": el.get("name", ""), "window": target, "process": proc}
        res = self.screen.click(sx, sy, button, clicks)
        self._input_end()
        return {**res, "method": "mouse", "window": target, "process": proc}

    def t_mouse_move(self, x, y, coordinate_space="screenshot", shot_id=None):
        sx, sy, _ = self._to_screen(x, y, coordinate_space, shot_id)
        self._input_begin()
        self._need_app(desk.process_of(desk.window_at(sx, sy))[0])
        return self.screen.move_mouse(sx, sy)

    def t_mouse_scroll(self, amount):
        self._input_begin()
        self._need_app(desk.process_of(desk.window_at(*cursor()))[0])
        return self.screen.scroll(int(amount))

    def _keyboard_target(self, hwnd):
        top = desk.root_of(hwnd) if hwnd else None
        if hwnd and int(desk.u32.GetForegroundWindow() or 0) != top:
            self.t_focus_window(hwnd=top)
        fg = int(desk.u32.GetForegroundWindow() or 0)
        if hwnd and fg != top:
            raise Cancelled(f"cancelled: window {hwnd} could not be brought to the front (another window has the "
                            "keyboard). Nothing was typed.")
        return fg, (desk.process_of(fg)[0] if fg else "")

    def t_input_sequence(self, steps, hwnd=None, shot_id=None, screenshot_after=False, detail="preview"):
        if not isinstance(steps, list) or not 1 <= len(steps) <= 20:
            raise ToolError("steps must be a list of 1 to 20 steps")
        for i, st in enumerate(steps):
            if not isinstance(st, dict) or st.get("action") not in ("click", "double_click", "right_click", "type",
                                                                     "keys", "wait"):
                raise ToolError(f"step {i + 1}: unknown action")
            need = {"click": ("x", "y"), "double_click": ("x", "y"), "right_click": ("x", "y"), "type": ("text",),
                    "keys": ("keys",), "wait": ()}[st["action"]]
            missing = [k for k in need if k not in st]
            if missing:
                raise ToolError(f"step {i + 1} ({st['action']}) needs {', '.join(missing)}")
        started, done, stop = time.time(), [], None
        rect0 = None
        if hwnd:
            desk.resolve_window(hwnd=hwnd)  # the window must exist before anything is sent
            rect0 = desk.current_rect(int(hwnd))
        for i, st in enumerate(steps):
            a = st["action"]
            t = time.perf_counter()
            try:
                self.abort.check(started)  # emergency key, revoke or expiry since the sequence began
                if self.session:  # the owner may have narrowed or blocked access between two steps
                    self._gate("input_sequence", self.profile(getattr(self._local, "client_id", None)),
                               getattr(self._local, "read_only", False))
                if hwnd:
                    if not desk.u32.IsWindow(int(hwnd)):
                        raise Cancelled(f"cancelled: window {hwnd} was closed")
                    if desk.current_rect(int(hwnd)) != rect0:
                        raise Cancelled(f"cancelled: window {hwnd} moved or changed size during the sequence")
                if a in ("click", "double_click", "right_click"):
                    r = self.t_mouse_click(st["x"], st["y"], "right" if a == "right_click" else "left",
                                           2 if a == "double_click" else 1, st.get("coordinate_space", "screenshot"),
                                           hwnd, shot_id)
                    info = {"x": r.get("x"), "y": r.get("y"), "method": r.get("method")}
                elif a == "type":
                    r = self.t_type_text(st["text"], hwnd)
                    info = {"typed_chars": r.get("typed_chars")}
                elif a == "keys":
                    r = self.t_press_keys(st["keys"], hwnd)
                    info = {"pressed": r.get("pressed")}
                else:
                    end = time.time() + min(int(st.get("ms", 0)), 3000) / 1000
                    while time.time() < end:
                        self.abort.check(started)
                        time.sleep(min(0.05, max(0.0, end - time.time())))
                    info = {"waited_ms": int(st.get("ms", 0))}
            except (PermissionError, PathDenied) as e:
                stop = {"step": i + 1, "action": a, "status": "denied", "reason": str(e)}
            except Cancelled as e:
                stop = {"step": i + 1, "action": a, "status": "cancelled", "reason": str(e)}
            except (ToolError, ValueError, TypeError, OSError) as e:
                stop = {"step": i + 1, "action": a, "status": "error", "reason": f"{type(e).__name__}: {e}"}
            if stop:
                break
            done.append(dict(step=i + 1, action=a, ms=TimingLog.ms(t), **info))
        last = len(done)
        out = {"completed": last, "of": len(steps), "ok": stop is None, "last_completed_step": last,
               "steps": done}
        if stop:
            out["stopped"] = stop
            out["next_step"] = last + 1
            out["note"] = (f"steps 1 to {last} were done; step {stop['step']} and later were NOT done. "
                           f"Do not repeat steps 1 to {last}. "
                           + ("Take a new screenshot before trying again." if stop["status"] == "cancelled" else ""))
        allowed_to_look = not (stop and (stop["status"] == "denied" or "revoked" in stop["reason"]
                                         or "emergency" in stop["reason"] or "stopped by the user" in stop["reason"]))
        if screenshot_after and allowed_to_look and (not hwnd or desk.u32.IsWindow(int(hwnd))):
            time.sleep(0.15)  # let the window paint the result
            try:
                shot = self.t_take_screenshot(hwnd=hwnd, detail=detail or "preview")
            except (ToolError, OSError, desk.DesktopError) as e:
                out["screenshot_error"] = str(e)
            else:
                out["screenshot_shot_id"] = shot["_shot_id"]
                shot["_content"].insert(0, {"type": "text", "text": json.dumps(out, ensure_ascii=False)})
                shot["_timing"] = {"steps": last}
                return shot
        if stop and stop["status"] != "error" and not done:
            # nothing happened at all: report it like the single tools do
            raise (Cancelled if stop["status"] == "cancelled" else PermissionError)(stop["reason"])
        return out

    def t_type_text(self, text, hwnd=None):
        self._input_begin()
        fg, proc = self._keyboard_target(hwnd)
        self._need_app(proc)
        if guard.enter_sends(proc, str(text)):
            self._approve("external_send", [f"type and send in {proc}: {str(text)[:120]}"])
        self._check_abort()
        res = self.screen.type_text(str(text))
        self._input_end()
        return {**res, "window": fg, "process": proc}

    def t_press_keys(self, keys, hwnd=None):
        self._input_begin()
        fg, proc = self._keyboard_target(hwnd)
        self._need_app(proc)
        k = str(keys).lower().replace(" ", "")
        if guard.enter_sends(proc, k):
            self._approve("external_send", [f"press {keys} in {proc} (this usually sends a message)"])
        if k in ("shift+delete", "shift+del", "delete+shift"):
            self._approve("delete_permanent", [f"Shift+Delete in {proc} (deletes without the Recycle Bin)"])
        self._check_abort()
        res = self.screen.press_keys(str(keys))
        self._input_end()
        return {**res, "window": fg, "process": proc}

def _ok(mid, result):
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def _err(mid, code, message):
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}
