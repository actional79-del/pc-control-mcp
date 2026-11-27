"""Permissions, approvals and user priority (acceptance conditions 1, 2 and 4)."""

import hashlib
import json
import os
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

from helpers import Sandbox, result_json, result_text
from app import approvals, control, guard, mcp_desktop, tools_desktop, tools_screen, uia
from app.permissions import Session


class FakeSender:
    def __init__(self):
        self.sent, self.moves = [], []

    def __enter__(self):
        self.saved = dict(tools_screen.SENDER)
        tools_screen.SENDER["send"] = lambda seq: self.sent.extend(seq) or len(seq)
        tools_screen.SENDER["set_cursor"] = lambda x, y: self.moves.append((x, y)) or True
        return self

    def __exit__(self, *a):
        tools_screen.SENDER.update(self.saved)

    def mouse_flags(self):
        return [i.u.mi.dwFlags for i in self.sent if i.type == 0]


def text(res):
    return result_text(res)


class ModeTests(unittest.TestCase):
    def tearDown(self):
        self.sb.close()

    def test_first_run_is_read_only(self):
        self.sb = Sandbox().start(screen=tools_screen, mode="read")
        sess = Session(self.sb.cfg.state_dir).read()
        self.assertEqual(sess["mode"], "read")
        res = self.sb.call("write_file", {"path": os.path.join(self.sb.allowed, "a.txt"), "content": "x"})
        self.assertTrue(res["isError"])
        self.assertIn("READ-ONLY", text(res))
        self.assertIn("PC Control MCP window", text(res))
        self.assertFalse(self.sb.call("list_directory", {"path": self.sb.allowed})["isError"])
        _, _, d = self.sb.rpc("tools/list")
        self.assertIn("write_file", [t["name"] for t in d["result"]["tools"]])  # visible, refused until granted
        for tool, args in (("run_powershell", {"command": "'x'"}), ("launch_app", {"target": "notepad"}),
                           ("mouse_click", {"x": 1, "y": 1})):
            self.assertIn("READ-ONLY", text(self.sb.call(tool, args)))

    def test_grant_expires_back_to_read(self):
        self.sb = Sandbox().start(mode="read")
        Session(self.sb.cfg.state_dir).grant("full", 1)
        p = os.path.join(self.sb.allowed, "b.txt")
        self.assertFalse(self.sb.call("write_file", {"path": p, "content": "x"})["isError"])
        time.sleep(1.3)
        self.assertIn("READ-ONLY", text(self.sb.call("write_file", {"path": p, "content": "y"})))

    def test_full_needs_a_duration(self):
        self.sb = Sandbox()
        with self.assertRaises(ValueError):
            Session(self.sb.cfg.state_dir).grant("full", 0)

    def test_revoke_applies_to_the_next_call(self):
        self.sb = Sandbox().start(mode="full")
        p = os.path.join(self.sb.allowed, "c.txt")
        self.assertFalse(self.sb.call("write_file", {"path": p, "content": "x"})["isError"])
        Session(self.sb.cfg.state_dir).revoke()
        self.assertIn("READ-ONLY", text(self.sb.call("write_file", {"path": p, "content": "y"})))

    def test_scoped_folders_and_apps(self):
        self.sb = Sandbox()
        proj = os.path.join(self.sb.allowed, "proj")
        os.makedirs(proj)
        self.sb.grant("scoped", folders=[proj], apps=["notepad.exe"])
        self.sb.start(screen=tools_screen, mode="read")  # session already granted above
        self.assertFalse(self.sb.call("write_file", {"path": os.path.join(proj, "in.txt"), "content": "x"})["isError"])
        res = self.sb.call("write_file", {"path": os.path.join(self.sb.allowed, "out.txt"), "content": "x"})
        self.assertIn("outside the folders", text(res))
        self.assertIn("not available in a scoped session", text(self.sb.call("run_powershell", {"command": "'x'"})))
        self.assertIn("not one of the apps", text(self.sb.call("launch_app", {"target": "calc"})))
        with FakeSender() as fs, mock.patch.object(tools_desktop, "process_of", return_value=("chrome.exe", 1)), \
                mock.patch.object(mcp_desktop, "needs_user", return_value=None):
            res = self.sb.call("mouse_click", {"x": 5, "y": 5, "coordinate_space": "screen"})
            self.assertIn("not one of the apps", text(res))
            self.assertEqual(fs.sent, [])

    def test_blocked_client(self):
        self.sb = Sandbox().start(mode="full")
        tok = "blocked-client-token-" + "x" * 30
        d = json.load(open(self.sb.cfg_path, encoding="utf-8"))
        d["local_clients"] = [{"name": "Nosy", "token_sha256": hashlib.sha256(tok.encode()).hexdigest()}]
        json.dump(d, open(self.sb.cfg_path, "w", encoding="utf-8"))
        os.utime(self.sb.cfg_path, (time.time() + 3, time.time() + 3))
        self.assertFalse(self.sb.call("server_info", {}, token=tok)["isError"])
        Session(self.sb.cfg.state_dir).block_client("Nosy")
        self.assertIn("blocked 'Nosy'", text(self.sb.call("server_info", {}, token=tok)))
        self.assertFalse(self.sb.call("server_info", {})["isError"])  # other clients unaffected

    def test_clipboard_is_its_own_permission(self):
        self.sb = Sandbox().start(mode="full")
        try:
            original = tools_desktop.clipboard_get()
        except tools_desktop.DesktopError:
            self.skipTest("clipboard busy")
        try:
            self.assertFalse(self.sb.call("clipboard_set", {"text": "pcc-test-123"})["isError"])
            res = self.sb.call("clipboard_get", {})
            self.assertIn("separate permission", text(res))      # full control does NOT include the clipboard
            Session(self.sb.cfg.state_dir).allow_clipboard(60)
            self.assertEqual(result_json(self.sb.call("clipboard_get", {}))["text"], "pcc-test-123")
        finally:
            if original.get("has_text"):
                tools_desktop.clipboard_set(original["text"])


class ApprovalTests(unittest.TestCase):
    def setUp(self):
        self.answer = True
        self.sb = Sandbox().start(screen=tools_screen, mode="full", approve=lambda kind, details: self.answer)

    def tearDown(self):
        self.sb.close()

    def kinds(self):
        return [a["kind"] for a in self.sb.approvals]

    def test_stop_process_needs_approval(self):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        try:
            self.answer = False
            res = self.sb.call("kill_process", {"pid": child.pid})
            self.assertIn("did not approve", text(res))
            self.assertIsNone(child.poll())
            self.assertEqual(self.kinds(), ["process_stop"])
            self.answer = True
            self.assertFalse(self.sb.call("kill_process", {"pid": child.pid})["isError"])
            child.wait(10)
        finally:
            if child.poll() is None:
                child.kill()

    def test_powershell_same_rules(self):
        f = os.path.join(self.sb.allowed, "keep.txt")
        open(f, "w").write("x")
        self.answer = False
        res = self.sb.call("run_powershell", {"command": f"Remove-Item '{f}'"})
        self.assertIn("did not approve", text(res))
        self.assertTrue(os.path.exists(f))
        self.assertEqual(self.kinds(), ["delete_permanent"])
        self.sb.approvals.clear()
        self.assertFalse(self.sb.call("run_powershell", {"command": "Write-Output hello"})["isError"])
        self.assertEqual(self.sb.approvals, [])                       # harmless commands ask nothing

    def test_command_classifier(self):
        cases = {
            "Remove-Item C:\\x -Recurse": "delete_permanent", "del /q x.txt": "delete_permanent",
            "rd /s /q build": "delete_permanent", "Clear-RecycleBin -Force": "delete_permanent",
            "Send-MailMessage -To a@b.c": "external_send",
            "Invoke-RestMethod https://x -Method Post -Body $d": "external_send",
            "curl.exe -F file=@a.txt https://x": "external_send", "git push origin main": "external_send",
            "winget install Git.Git": "install", "msiexec /i a.msi": "install", ".\\setup.exe /S": "install",
            "Stop-Process -Name notepad": "process_stop", "taskkill /IM chrome.exe /F": "process_stop",
        }
        for cmd, cat in cases.items():
            self.assertIn(cat, guard.classify_command(cmd), cmd)
        for cmd in ("Get-ChildItem", "Get-Process | Sort CPU", "Write-Output 'hi'", "Invoke-WebRequest https://x"):
            self.assertEqual(guard.classify_command(cmd), {}, cmd)

    def test_ui_classifier_any_language(self):
        self.assertIn("external_send", guard.classify_ui("Send"))
        self.assertIn("external_send", guard.classify_ui("إرسال"))
        self.assertIn("install", guard.classify_ui("Install"))
        self.assertIn("install", guard.classify_ui("تثبيت"))
        self.assertIn("process_stop", guard.classify_ui("End task"))
        self.assertIn("delete_permanent", guard.classify_ui("Delete"))
        self.assertIn("delete_permanent", guard.classify_ui("حذف"))
        self.assertEqual(guard.classify_ui("Open"), {})
        self.assertEqual(guard.classify_ui("مورد"), {})        # no false hit inside longer Arabic words
        self.assertTrue(guard.enter_sends("Telegram.exe", "hello\n"))
        self.assertFalse(guard.enter_sends("notepad.exe", "hello\n"))

    def test_click_on_send_button_needs_the_same_approval(self):
        self.answer = False
        with FakeSender() as fs, \
                mock.patch.object(uia, "element_at", return_value={"name": "Send", "type": "Button", "process": "outlook.exe"}), \
                mock.patch.object(tools_desktop, "window_at", return_value=4242), \
                mock.patch.object(tools_desktop, "process_of", return_value=("outlook.exe", 1)), \
                mock.patch.object(mcp_desktop, "needs_user", return_value=None):
            res = self.sb.call("mouse_click", {"x": 10, "y": 10, "coordinate_space": "screen"})
        self.assertIn("did not approve", text(res))
        self.assertEqual(self.kinds(), ["external_send"])
        self.assertEqual(fs.mouse_flags(), [])                 # nothing was clicked

    def test_enter_in_chat_app_needs_approval(self):
        self.answer = False
        with FakeSender() as fs, \
                mock.patch("app.mcp.McpApp._keyboard_target", return_value=(77, "telegram.exe")), \
                mock.patch.object(mcp_desktop, "needs_user", return_value=None):
            res = self.sb.call("type_text", {"text": "hello\n"})
        self.assertIn("did not approve", text(res))
        self.assertEqual(self.kinds(), ["external_send"])
        self.assertEqual(fs.sent, [])

    def test_batch_has_one_preview_with_names_and_destinations(self):
        a = self.sb.allowed
        for n in ("1.txt", "2.txt", "3.txt"):
            open(os.path.join(a, n), "w").write(n)
        os.makedirs(os.path.join(a, "dest"))
        ops = [{"op": "move", "source": os.path.join(a, "1.txt"), "destination": os.path.join(a, "dest")},
               {"op": "copy", "source": os.path.join(a, "2.txt"), "destination": os.path.join(a, "dest", "two.txt")},
               {"op": "recycle", "source": os.path.join(a, "3.txt")}]
        self.answer = False
        self.assertIn("did not approve", text(self.sb.call("file_batch", {"operations": ops})))
        self.assertEqual(len(self.sb.approvals), 1)
        details = self.sb.approvals[0]["details"]
        self.assertEqual(len(details), 3)
        self.assertTrue(details[0].startswith("move:") and "→" in details[0] and "dest" in details[0])
        self.assertTrue(all(os.path.exists(os.path.join(a, n)) for n in ("1.txt", "2.txt", "3.txt")))  # untouched
        self.answer = True
        self.assertEqual(result_json(self.sb.call("file_batch", {"operations": ops}))["done"], 3)
        self.assertTrue(os.path.exists(os.path.join(a, "dest", "1.txt")))
        self.assertTrue(os.path.exists(os.path.join(a, "dest", "two.txt")))
        self.assertFalse(os.path.exists(os.path.join(a, "3.txt")))

    def test_permanent_delete_is_a_separate_approval(self):
        f = os.path.join(self.sb.allowed, "p.txt")
        open(f, "w").write("x")
        self.answer = False
        self.sb.call("delete_path", {"path": f, "permanent": True})
        self.assertEqual(self.kinds(), ["delete_permanent"])
        self.assertTrue(os.path.exists(f))
        self.answer = True
        self.sb.call("delete_path", {"path": f, "permanent": True})
        self.assertFalse(os.path.exists(f))

    def test_installer_launch_needs_approval(self):
        self.answer = False
        res = self.sb.call("launch_app", {"target": "C:\\Downloads\\setup.exe"})
        self.assertIn("did not approve", text(res))
        self.assertEqual(self.kinds(), ["install"])


class WindowSafetyTests(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox().start(screen=tools_screen, mode="full")

    def tearDown(self):
        self.sb.close()

    def test_click_cancelled_if_window_changed_since_screenshot(self):
        self.sb.call("take_screenshot", {"max_width": 400})
        snap = self.sb.server.app._shot_windows
        self.assertTrue(snap)
        with FakeSender() as fs, mock.patch.object(tools_desktop, "window_at", return_value=999999), \
                mock.patch.object(mcp_desktop, "needs_user", return_value=None):
            res = self.sb.call("mouse_click", {"x": 50, "y": 50})
        self.assertIn("CANCELLED", text(res))
        self.assertIn("changed since the screenshot", text(res))
        self.assertEqual(fs.mouse_flags(), [])

    def test_click_cancelled_if_expected_window_is_not_there(self):
        with FakeSender() as fs, mock.patch.object(tools_desktop, "window_at", return_value=111), \
                mock.patch.object(mcp_desktop, "needs_user", return_value=None):
            res = self.sb.call("mouse_click", {"x": 5, "y": 5, "coordinate_space": "screen", "hwnd": 222})
        self.assertIn("CANCELLED", text(res))
        self.assertEqual(fs.mouse_flags(), [])

    def test_same_title_windows_need_hwnd(self):
        two = [{"hwnd": 1, "title": "Report", "process": "a.exe"}, {"hwnd": 2, "title": "Report", "process": "b.exe"}]
        with mock.patch.object(tools_desktop, "windows_titled", return_value=two):
            res = self.sb.call("focus_window", {"title": "Report"})
        self.assertIn("several windows match", text(res))
        self.assertIn("1=", text(res))
        self.assertIn("2=", text(res))

    def test_lock_screen_or_uac_means_needs_user(self):
        with FakeSender() as fs, mock.patch.object(mcp_desktop, "needs_user",
                                                   return_value="the PC is locked or on the sign-in screen"):
            res = self.sb.call("type_text", {"text": "x"})
        self.assertIn("NEEDS USER", text(res))
        self.assertEqual(fs.sent, [])


class UserPriorityTests(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox().start(screen=tools_screen, mode="full")

    def tearDown(self):
        self.sb.close()

    def test_emergency_during_drag_releases_button_and_revokes(self):
        out = {}
        with FakeSender() as fs, mock.patch.object(tools_desktop, "window_at", return_value=0), \
                mock.patch.object(mcp_desktop, "needs_user", return_value=None):
            th = threading.Thread(target=lambda: out.update(res=self.sb.call("mouse_drag", {
                "x1": 10, "y1": 10, "x2": 400, "y2": 400, "duration_ms": 3000, "coordinate_space": "screen"})))
            th.start()
            time.sleep(0.6)
            t0 = time.time()
            Session(self.sb.cfg.state_dir).panic()                     # what the emergency hotkey does
            th.join(5)
            stopped_in = time.time() - t0
            flags = fs.mouse_flags()
            after = self.sb.call("mouse_click", {"x": 5, "y": 5, "coordinate_space": "screen"})
        self.assertIn("CANCELLED", text(out["res"]))
        self.assertLess(stopped_in, 1.0)                                # control returns at once
        self.assertEqual(flags[0], 0x0002)                              # LEFTDOWN at the start …
        self.assertIn(0x0004, flags[1:])                                # … and LEFTUP after the stop
        self.assertIn("READ-ONLY", text(after))                         # the next request is refused

    def test_pending_approval_cancelled_by_revoke(self):
        b = approvals.Broker(self.sb.cfg.state_dir, timeout=30)
        open(os.path.join(self.sb.cfg.state_dir, "ui.alive"), "w").write("1")
        sess = Session(self.sb.cfg.state_dir)
        ab = control.Abort(sess)
        started = time.time()
        res = {}
        th = threading.Thread(target=lambda: res.update(ok=b.request("install", "Test", ["x"],
                                                                     cancel=lambda: _cancelled(ab, started))))
        th.start()
        time.sleep(0.5)
        self.assertEqual(len(b.pending()), 1)
        sess.revoke()
        th.join(5)
        self.assertFalse(res["ok"])
        self.assertEqual(b.pending(), [])

    def test_hotkey_spec(self):
        self.assertEqual(control.parse_hotkey("ctrl+alt+shift+f12"), (0x2 | 0x1 | 0x4, 0x7B))
        with self.assertRaises(ValueError):
            control.parse_hotkey("f12")            # needs a modifier
        with self.assertRaises(ValueError):
            control.parse_hotkey("ctrl+nosuchkey")


def _cancelled(ab, started):
    try:
        ab.check(started)
        return False
    except control.Cancelled:
        return True


class BrokerTests(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox()
        self.b = approvals.Broker(self.sb.cfg.state_dir, timeout=5)
        open(os.path.join(self.sb.cfg.state_dir, "ui.alive"), "w").write("1")

    def tearDown(self):
        self.sb.close()

    def test_window_decides(self):
        res = {}
        th = threading.Thread(target=lambda: res.update(ok=self.b.request("batch", "Claude", ["move: a → b"])))
        th.start()
        for _ in range(30):
            if self.b.pending():
                break
            time.sleep(0.1)
        req = self.b.pending()[0]
        self.assertEqual((req["kind"], req["client"], req["details"]), ("batch", "Claude", ["move: a → b"]))
        self.b.decide(req["id"], True)
        th.join(5)
        self.assertTrue(res["ok"])

    def test_no_answer_means_no(self):
        self.b.timeout = 1
        self.assertFalse(self.b.request("install", "X", ["y"]))

    def test_decide_rejects_bad_ids(self):
        with self.assertRaises(ValueError):
            self.b.decide("../../config", True)


if __name__ == "__main__":
    unittest.main()
