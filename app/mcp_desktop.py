"""Whole-PC tools and the permission gate that every tool call passes through.

Gate order for each call:
 1. the client is not blocked; the launcher's hard read-only and the client's own read-only are respected;
 2. the local permission session (read / scoped / full, time-limited) allows this category of action;
 3. in scoped mode the target folder or program is inside the chosen scope;
 4. sensitive actions (permanent delete, sending out, installing, stopping a program, clipboard reading, batches)
    get the owner's approval on this PC — the same decision whether the action comes from a file tool, PowerShell
    or a click inside a program;
 5. input actions check the secure desktop, show the red frame, verify the window did not change, and stop at once
    when the user presses the emergency hotkey, revokes control or moves the mouse.
"""

import os
import shutil
import time

from . import guard, tools_desktop as desk, uia
from .control import Cancelled, needs_user, release_all, border, user_moved, cursor
from .pathpolicy import PathDenied, PathPolicy

HW = {"hwnd": {"type": "integer", "description": "Window handle from list_windows (exact window)"},
      "title": {"type": "string", "description": "Part of the window title; refused if several windows match"}}
XY = {"x": {"type": "integer"}, "y": {"type": "integer"},
      "coordinate_space": {"type": "string", "enum": ["screenshot", "screen"],
                           "description": "screenshot = pixels of the LAST screenshot (default); screen = real pixels"}}


def desktop_tools(_tool, RO, WR, PATH):
    return [
        _tool("list_windows", "List windows", "List open windows (title, program, handle, position). Use the hwnd to "
              "target one exact window, even when two windows have the same title.",
              {"title_filter": {"type": "string"}, "include_minimized": {"type": "boolean"},
               "children_of": {"type": "integer", "description": "list the visible child windows (panes, game "
                               "view, document area) of this hwnd instead, to capture or click one of them"}}),
        _tool("focus_window", "Focus window", "Bring a window to the front (by hwnd or title).", dict(HW), (), WR, True,
              "enable_input"),
        _tool("window_action", "Window action", "Minimize, maximize, restore, move/resize or close a window.",
              {**HW, "action": {"type": "string", "enum": ["minimize", "maximize", "restore", "move", "close"]},
               "x": {"type": "integer"}, "y": {"type": "integer"}, "width": {"type": "integer"},
               "height": {"type": "integer"}}, ["action"], WR, True, "enable_input"),
        _tool("ui_inspect", "Inspect app controls", "List the buttons, fields, menus and other controls of a window "
              "(UI Automation). Works in most desktop apps and browsers; games and canvas apps may expose nothing — "
              "then use take_screenshot + mouse_click.",
              {**HW, "max_depth": {"type": "integer", "minimum": 0, "maximum": 12},
               "max_elements": {"type": "integer", "minimum": 1, "maximum": 600},
               "name_filter": {"type": "string"}}),
        _tool("ui_action", "Operate a control", "Click/invoke, set the text of, focus, toggle, select or expand a control "
              "by its name or automation id (from ui_inspect).",
              {**HW, "name": {"type": "string"}, "automation_id": {"type": "string"}, "control_type": {"type": "string"},
               "index": {"type": "integer", "minimum": 0, "description": "which match (0 = first); with control_type "
                         "alone it picks e.g. the first Edit field when fields have no names"},
               "action": {"type": "string", "enum": ["click", "set_value", "focus", "toggle", "select", "expand", "collapse"]},
               "text": {"type": "string", "description": "for set_value"}}, (), WR, True, "enable_input"),
        _tool("what_is_at", "What is at a point", "Name the control and program under a point (before clicking).",
              dict(XY), ["x", "y"]),
        _tool("mouse_drag", "Mouse drag", "Press, move and release (drag and drop). Stops at once if the user moves "
              "the mouse or presses the emergency key; the button is always released.",
              {"x1": {"type": "integer"}, "y1": {"type": "integer"}, "x2": {"type": "integer"}, "y2": {"type": "integer"},
               "duration_ms": {"type": "integer", "minimum": 100, "maximum": 10000},
               "button": {"type": "string", "enum": ["left", "right"]}, "hwnd": HW["hwnd"],
               "coordinate_space": XY["coordinate_space"]}, ["x1", "y1", "x2", "y2"], WR, True, "enable_input"),
        _tool("launch_app", "Launch app", "Start any program, document, folder or store app: a name (notepad, chrome, "
              "winword, code, calc), a full path, or a shell: URI. Installers need the owner's approval.",
              {"target": {"type": "string"}, "arguments": {"type": "string"}, "cwd": PATH}, ["target"], WR, True),
        _tool("open_url", "Open URL", "Open a web address in the default browser or a chosen one "
              "(edge, chrome, firefox, brave, opera, vivaldi).",
              {"url": {"type": "string"}, "browser": {"type": "string"}}, ["url"], WR, True),
        _tool("clipboard_get", "Read clipboard", "Read the clipboard text. Needs the separate clipboard permission "
              "(the clipboard can contain passwords).", {"max_chars": {"type": "integer", "minimum": 1}}, (), RO, True),
        _tool("clipboard_set", "Set clipboard", "Put text on the clipboard.", {"text": {"type": "string"}}, ["text"],
              WR, True),
        _tool("file_batch", "File batch", "Copy, move, recycle or create many files/folders in ONE step with ONE "
              "approval (the owner sees every name and destination first). ops: copy, move, recycle, mkdir.",
              {"operations": {"type": "array", "maxItems": 500, "items": {"type": "object", "properties": {
                  "op": {"type": "string", "enum": ["copy", "move", "recycle", "mkdir"]},
                  "source": {"type": "string"}, "destination": {"type": "string"}}, "required": ["op"]}},
               "overwrite": {"type": "boolean"}}, ["operations"], WR, True),
        _tool("delete_path", "Delete", "Delete a file or folder: to the Recycle Bin by default; permanent=true deletes "
              "for good and needs its own approval.", {"path": PATH, "permanent": {"type": "boolean"}}, ["path"], WR, True),
        _tool("make_directory", "Make folder", "Create a folder (and parents).", {"path": PATH}, ["path"], WR, True),
        _tool("system_info", "System info", "OS, CPU, memory, disks, screens, battery, uptime.", {}),
    ]


class DesktopMixin:
    """Mixed into McpApp. Needs: self.cfg, self.audit, self.screen, self.session, self.broker, self.abort."""

    # ------------------------------------------------------------- policies ----
    def _policy_for(self, sess):
        roots = list(self.cfg["allowed_roots"])
        if sess["mode"] == "full":
            roots += desk.fixed_drives()
        elif sess["mode"] == "scoped":
            roots += sess["scope"]["folders"]
        key = (sess["mode"], tuple(roots))
        cache = getattr(self, "_pcache", {})
        if key not in cache:
            cache[key] = PathPolicy(roots, self.cfg.denied_paths(), self.cfg.denied_names())
            self._pcache = cache
        return cache[key]

    # ---------------------------------------------------------------- gate ----
    def _gate(self, tool, prof, hard_ro):
        """Mode check before a tool runs. Returns the session snapshot."""
        sess = self.session.read() if self.session else {"mode": "full", "scope": {"folders": [], "apps": []},
                                                          "clipboard": True, "blocked_clients": []}
        if prof["name"] in sess.get("blocked_clients", []):
            raise PermissionError(f"the PC owner blocked '{prof['name']}'")
        cat = guard.category(tool)
        mode = "read" if hard_ro else sess["mode"]
        self._local.sess, self._local.mode = sess, mode
        self._local.policy = self._policy_for(dict(sess, mode=mode))
        if cat == "read":
            return sess
        if cat == "clipboard_read":
            if not sess.get("clipboard"):
                raise PermissionError("clipboard reading is a separate permission and it is OFF. Ask the PC owner to "
                                      "allow it in the PC Control MCP window (it can contain passwords).")
            return sess
        if mode == "read":
            raise PermissionError("the PC is in READ-ONLY mode. Ask the PC owner to allow control in the PC Control MCP "
                                  "window (Selected apps & folders, or Device control for a set time).")
        if mode == "scoped" and cat == "shell":
            raise PermissionError("PowerShell is not available in a scoped session (it could reach outside the scope). "
                                  "The owner can grant Device control instead.")
        return sess

    def _scoped(self):
        return getattr(self._local, "mode", "full") == "scoped"

    def _need_path(self, real):
        if self._scoped() and not guard.in_folders(real, self._local.sess["scope"]["folders"]):
            raise PermissionError(f"'{real}' is outside the folders the owner allowed for this session")

    def _need_app(self, process):
        if self._scoped() and (process or "").lower() not in self._local.sess["scope"]["apps"]:
            raise PermissionError(f"'{process or 'this window'}' is not one of the apps the owner allowed for this session")

    def _client_name(self):
        return getattr(self._local, "client_name", "AI client")

    def _approve(self, kind, details, extra=None):
        if self.broker is None:
            return
        started = time.time()
        ok = self.broker.request(kind, self._client_name(), details, extra,
                                 cancel=lambda: self._cancel_requested(started))
        if not ok:
            raise PermissionError("the PC owner did not approve this (" + kind.replace("_", " ") + ")")

    def _approve_sensitive(self, found, source):
        """found: {category: matched text} from guard.classify_*; one approval per category."""
        for cat in guard.SENSITIVE:
            if cat in found:
                self._approve(cat, [f"{source}: {found[cat]}"])

    def _cancel_requested(self, started):
        try:
            self.abort.check(started)
            return False
        except Cancelled:
            return True

    # ---------------------------------------------------------- input safety ----
    def _input_begin(self):
        why = needs_user()
        if why:
            raise PermissionError("NEEDS USER: " + why)
        self._local.started = time.time()
        if self.cfg.get("show_control_border", True):
            border().show(3)

    def _check_abort(self):
        self.abort.check(getattr(self._local, "started", time.time()))

    def _point(self, x, y, space):
        return self._to_screen(x, y, space or "screenshot")[:2]

    def _verify_target(self, sx, sy, space, hwnd=None, shot=None):
        """The window that will receive the click must be the one the AI saw. Otherwise cancel."""
        actual = desk.window_at(sx, sy)
        if hwnd:
            if actual != desk.root_of(int(hwnd)):
                raise Cancelled(f"cancelled: the point is no longer on window {hwnd} (another window is there now). "
                                "Take a new screenshot.")
        elif (space or "screenshot") == "screenshot":
            snap = shot["windows"] if shot else getattr(self, "_shot_windows", None)
            exp = desk.expected_at(snap, sx, sy) if snap else None
            if exp is not None:
                if exp["hwnd"] != actual or desk.current_rect(actual) != tuple(exp["rect"]):
                    raise Cancelled("cancelled: the window under that point changed since the screenshot. "
                                    "Take a new screenshot and try again.")
        return actual

    def _input_end(self):
        if self.cfg.get("show_control_border", True):
            border().show(1.5)

    # ---------------------------------------------------------------- tools ----
    def t_list_windows(self, title_filter="", include_minimized=True, children_of=None):
        if children_of:
            return desk.child_windows(int(children_of))
        return desk.list_windows(title_filter or "", bool(include_minimized))

    def _resolve(self, hwnd=None, title=None):
        if hwnd:
            return desk.resolve_window(hwnd=hwnd)
        if title:
            matches = desk.windows_titled(title)
            if len(matches) > 1:
                raise ValueError("several windows match that title — give hwnd: " +
                                 "; ".join(f"{w['hwnd']}={w['title'][:40]} ({w['process']})" for w in matches[:8]))
        return desk.resolve_window(hwnd=hwnd, title=title)

    def t_focus_window(self, hwnd=None, title=None):
        h = self._resolve(hwnd, title)
        self._need_app(desk.process_of(h)[0])
        self._input_begin()
        from .tools_screen import VK, _key, KEYEVENTF_KEYUP, SENDER
        res = desk.focus_window(hwnd=h, sender=lambda: SENDER["send"]([_key(VK["alt"]),
                                                                        _key(VK["alt"], flags=KEYEVENTF_KEYUP)]))
        self._input_end()
        return res

    def t_window_action(self, action, hwnd=None, title=None, x=None, y=None, width=None, height=None):
        h = self._resolve(hwnd, title)
        self._need_app(desk.process_of(h)[0])
        self._input_begin()
        return desk.window_action(action, hwnd=h, x=x, y=y, width=width, height=height)

    def t_ui_inspect(self, hwnd=None, title=None, max_depth=4, max_elements=150, name_filter=""):
        return uia.inspect(self._resolve(hwnd, title), max_depth, max_elements, name_filter or "")

    def t_what_is_at(self, x, y, coordinate_space="screenshot"):
        sx, sy = self._point(x, y, coordinate_space)
        el = uia.element_at(sx, sy)
        h = desk.window_at(sx, sy)
        return {"x": sx, "y": sy, "element": el, "hwnd": h, "window": desk._title(h) if h else ""}

    def t_ui_action(self, hwnd=None, title=None, name="", automation_id="", control_type="", action="click", text="",
                    index=0):
        h = self._resolve(hwnd, title)
        proc = desk.process_of(h)[0]
        self._need_app(proc)
        self._input_begin()
        if action in ("click", "toggle", "select", "expand"):
            self._approve_sensitive(guard.classify_ui(name or automation_id, control_type, proc), f"click in {proc}")
        self._check_abort()
        res = uia.act(h, action, name or "", automation_id or "", control_type or "", text or "", index or 0)
        if not res.get("method") and res.get("rect") and action in ("click", "set_value", "focus", "toggle", "select"):
            # the control offers no automation for this: do it visually, like a person would
            r = res["rect"]
            res["fallback"] = self.t_mouse_click(r["x"] + r["w"] // 2, r["y"] + r["h"] // 2,
                                                 coordinate_space="screen", hwnd=h)
            if action == "set_value":
                self.screen.press_keys("ctrl+a")
                self.screen.type_text(text or "")
            res["method"] = "mouse" + ("+keyboard" if action == "set_value" else "")
        self._input_end()
        return res

    def t_mouse_drag(self, x1, y1, x2, y2, duration_ms=600, button="left", hwnd=None, coordinate_space="screenshot"):
        from .tools_screen import SENDER, _mouse, MOUSE
        sx1, sy1 = self._point(x1, y1, coordinate_space)
        sx2, sy2 = self._point(x2, y2, coordinate_space)
        self._input_begin()
        target = self._verify_target(sx1, sy1, coordinate_space, hwnd)
        self._need_app(desk.process_of(target)[0])
        down, up = MOUSE[button]
        steps = max(8, int(duration_ms) // 16)
        SENDER["set_cursor"](sx1, sy1)
        time.sleep(0.03)
        SENDER["send"]([_mouse(down)])
        pressed, done = True, 0
        try:
            for i in range(1, steps + 1):
                expected = cursor()
                time.sleep(int(duration_ms) / 1000 / steps)
                self._check_abort()
                if user_moved(expected):
                    raise Cancelled("cancelled: the user moved the mouse — control returned to the user")
                nx = round(sx1 + (sx2 - sx1) * i / steps)
                ny = round(sy1 + (sy2 - sy1) * i / steps)
                SENDER["set_cursor"](nx, ny)
                done = i
            SENDER["send"]([_mouse(up)])
            pressed = False
            return {"from": [sx1, sy1], "to": [sx2, sy2], "steps": done}
        finally:
            if pressed:
                release_all(SENDER["send"])
            self._input_end()

    def t_launch_app(self, target, arguments="", cwd=None):
        found = guard.classify_launch(target, arguments or "")
        name = os.path.basename(str(target)).lower()
        self._need_app(name if name.endswith(".exe") else name + ".exe")
        if cwd:
            cwd = self.policy.resolve(cwd, must_exist=True)
        self._approve_sensitive(found, "launch")
        return desk.launch_app(target, arguments or "", cwd, self.policy)

    def t_open_url(self, url, browser="default"):
        if url.lower().startswith("mailto:"):
            self._approve("external_send", [f"open mail to: {url}"])
        exe = desk.BROWSERS.get((browser or "default").lower(), browser)
        if self._scoped():
            self._need_app((exe or "") + ".exe" if exe else "")
        return desk.open_url(url, browser or "default")

    def t_clipboard_get(self, max_chars=100000):
        return desk.clipboard_get(int(max_chars))

    def t_clipboard_set(self, text):
        return desk.clipboard_set(text)

    def t_file_batch(self, operations, overwrite=False):
        if not isinstance(operations, list) or not operations:
            raise ValueError("operations must be a non-empty list")
        plan = []
        for i, op in enumerate(operations):
            kind = (op or {}).get("op")
            if kind not in ("copy", "move", "recycle", "mkdir"):
                raise ValueError(f"operation {i}: op must be copy, move, recycle or mkdir")
            src = op.get("source") or (op.get("destination") if kind == "mkdir" else None)
            if not src:
                raise ValueError(f"operation {i}: source missing")
            rsrc = self.policy.resolve(src, must_exist=kind != "mkdir")
            rdst = None
            if kind in ("copy", "move"):
                if not op.get("destination"):
                    raise ValueError(f"operation {i}: destination missing")
                rdst = self.policy.resolve(op["destination"])
                self._need_path(rdst)
            if kind in ("move", "recycle", "mkdir"):
                self._need_path(rsrc)
            plan.append((kind, rsrc, rdst))
        lines = [f"{k}: {s}" + (f"  →  {d}" if d else "") for k, s, d in plan]
        self._approve("batch", lines, {"ops": len(plan)})
        done = []
        started = time.time()
        for kind, s, d in plan:
            self.abort.check(started)
            if kind == "copy":
                done.append(desk.copy_path(self.policy, s, d, bool(overwrite)))
            elif kind == "move":
                done.append(desk.move_path(self.policy, s, d, bool(overwrite)))
            elif kind == "recycle":
                done.append(desk.delete_path(self.policy, s))
            else:
                done.append(desk.make_directory(self.policy, s))
        return {"done": len(done), "results": done}

    def t_delete_path(self, path, permanent=False):
        real = self.policy.resolve(path, must_exist=True)
        self._need_path(real)
        if permanent:
            self._approve("delete_permanent", [real])
            if os.path.splitdrive(real)[1] in ("\\", "") or self.policy.is_root(real):
                raise PathDenied("refusing to delete a drive or an allowed root folder")
            if os.path.isdir(real):
                shutil.rmtree(real)
            else:
                os.remove(real)
            return {"deleted_permanently": real}
        self._approve("delete_recycle", [real])
        return desk.delete_path(self.policy, real)

    def t_make_directory(self, path):
        real = self.policy.resolve(path)
        self._need_path(real)
        return desk.make_directory(self.policy, real)

    def t_system_info(self):
        return desk.system_info()
