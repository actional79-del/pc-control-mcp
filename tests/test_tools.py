import base64
import json
import os
import struct
import subprocess
import sys
import time
import unittest
import zlib

from helpers import Sandbox, result_json, result_text
from app import tools_screen


class FakeSender:
    """Captures SendInput / SetCursorPos so tests never touch the real desktop."""

    def __init__(self):
        self.sent, self.moves = [], []

    def __enter__(self):
        self.saved = dict(tools_screen.SENDER)
        tools_screen.SENDER["send"] = lambda seq: self.sent.extend(seq) or len(seq)
        tools_screen.SENDER["set_cursor"] = lambda x, y: self.moves.append((x, y)) or True
        return self

    def __exit__(self, *a):
        tools_screen.SENDER.update(self.saved)


class ToolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tools_screen.make_dpi_aware()
        cls.sb = Sandbox().start(screen=tools_screen)
        cls.A = cls.sb.allowed

    @classmethod
    def tearDownClass(cls):
        cls.sb.close()

    def call(self, name, **args):
        return self.sb.call(name, args)

    def assertDenied(self, res):
        self.assertTrue(res["isError"], res)
        self.assertIn("DENIED", result_text(res))

    # ------------------------------------------------------------ listing ---
    def test_tools_list_complete(self):
        _, _, d = self.sb.rpc("tools/list")
        names = {t["name"] for t in d["result"]["tools"]}
        for n in ["server_info", "run_powershell", "read_file", "write_file", "list_directory", "search_files",
                  "get_file_info", "list_processes", "kill_process", "take_screenshot", "mouse_click",
                  "mouse_move", "mouse_scroll", "type_text", "press_keys"]:
            self.assertIn(n, names)
        for t in d["result"]["tools"]:
            self.assertIn("readOnlyHint", t["annotations"])
            self.assertEqual(t["inputSchema"]["type"], "object")

    def test_server_info(self):
        info = result_json(self.call("server_info"))
        self.assertFalse(info["read_only"])
        self.assertEqual(info["permission"]["mode"], "full")
        self.assertIn(self.A, info["allowed_roots"])
        self.assertTrue(any(r.endswith(":\\") for r in info["allowed_roots"]))  # whole drives in Device control

    # ------------------------------------------------------------ shell -----
    def test_powershell_basic_and_arabic(self):
        r = result_json(self.call("run_powershell", command="Write-Output ('مرحبا ' + (1+2))"))
        self.assertEqual(r["exit_code"], 0)
        self.assertIn("مرحبا 3", r["stdout"])
        self.assertFalse(r["timed_out"])

    def test_powershell_cwd_and_exit_code(self):
        r = result_json(self.call("run_powershell", command="(Get-Location).Path; exit 7"))
        self.assertEqual(r["exit_code"], 7)
        self.assertEqual(os.path.normcase(r["stdout"].strip()), os.path.normcase(self.A))
        # Device control reaches the whole PC; protected folders stay refused
        self.assertDenied(self.call("run_powershell", command="dir", cwd=self.sb.secret))

    def test_powershell_timeout_kills(self):
        t0 = time.time()
        r = result_json(self.call("run_powershell", command="Start-Sleep -Seconds 30; 'late'", timeout_sec=2))
        self.assertTrue(r["timed_out"])
        self.assertNotIn("late", r["stdout"])
        self.assertLess(time.time() - t0, 20)

    def test_powershell_output_cap(self):
        r = result_json(self.call("run_powershell", command="'x' * 50000", max_output_chars=1000))
        self.assertTrue(r["truncated"])
        self.assertLessEqual(len(r["stdout"]), 1000)

    def test_powershell_env_scrubbed(self):
        os.environ["PCC_TEST_API_KEY"] = "should-not-leak-123"
        try:
            r = result_json(self.call("run_powershell", command="Get-ChildItem env: | ForEach-Object { $_.Name + '=' + $_.Value }"))
        finally:
            del os.environ["PCC_TEST_API_KEY"]
        self.assertNotIn("should-not-leak-123", r["stdout"])
        self.assertIn("PCC_SANDBOX=1", r["stdout"])

    def test_powershell_protected_words_refused(self):
        for cmd in ["Get-Content $HOME\\.ssh\\id_rsa", "type C:\\x\\.codex\\auth.json", "gc .claude\\x",
                    "Get-Content .env", "dir *.keystore", "cmdkey /list"]:
            self.assertDenied(self.call("run_powershell", command=cmd))
        # $env: is NOT blocked
        r = result_json(self.call("run_powershell", command="$env:PCC_SANDBOX"))
        self.assertEqual(r["stdout"].strip(), "1")

    # ------------------------------------------------------------ files -----
    def test_write_read_append_info(self):
        p = os.path.join(self.A, "notes", "a.txt")
        self.assertTrue(self.call("write_file", path=p, content="x")["isError"])  # folder missing
        r = result_json(self.call("write_file", path=p, content="سطر1\nline2\n", create_dirs=True))
        self.assertGreater(r["bytes_written"], 0)
        result_json(self.call("write_file", path=p, content="line3\n", mode="append"))
        self.assertTrue(self.call("write_file", path=p, content="no", mode="create")["isError"])
        r = result_json(self.call("read_file", path=p))
        self.assertEqual(r["text"], "سطر1\nline2\nline3\n")
        r = result_json(self.call("read_file", path=p, offset_line=1, max_lines=1))
        self.assertEqual(r["text"], "line2\n")
        self.assertEqual(r["total_lines"], 3)
        info = result_json(self.call("get_file_info", path=p))
        self.assertEqual(info["type"], "file")

    def test_read_binary_and_missing(self):
        p = os.path.join(self.A, "b.bin")
        with open(p, "wb") as f:
            f.write(b"\x00\x01\x02" * 10)
        self.assertTrue(result_json(self.call("read_file", path=p))["binary"])
        res = self.call("read_file", path=os.path.join(self.A, "nope.txt"))
        self.assertTrue(res["isError"])

    def test_list_and_search(self):
        d = os.path.join(self.A, "proj")
        os.makedirs(os.path.join(d, "src"), exist_ok=True)
        os.makedirs(os.path.join(d, ".ssh"), exist_ok=True)
        with open(os.path.join(d, "src", "main.py"), "w") as f:
            f.write("print('hello')\nNEEDLE = 1\n")
        with open(os.path.join(d, ".env"), "w") as f:
            f.write("NEEDLE=secret\n")
        with open(os.path.join(d, ".ssh", "id_rsa"), "w") as f:
            f.write("NEEDLE private\n")
        r = result_json(self.call("list_directory", path=d, recursive=True))
        names = [e["name"] for e in r["entries"]]
        self.assertIn(os.path.join("src", "main.py"), names)
        self.assertNotIn(".env", names)
        self.assertNotIn(".ssh", names)
        self.assertEqual(r["protected_entries_hidden"], 2)
        r = result_json(self.call("search_files", path=d, name_pattern="*.py"))
        self.assertEqual([x["file"] for x in r["results"]], [os.path.join("src", "main.py")])
        r = result_json(self.call("search_files", path=d, content_query="needle"))
        self.assertEqual(len(r["results"]), 1)
        self.assertEqual(r["results"][0]["line"], 2)
        r = result_json(self.call("search_files", path=d, content_query=r"NEE.LE\s*=", regex=True, case_sensitive=True))
        self.assertEqual(len(r["results"]), 1)

    def test_file_tools_refuse_protected(self):
        for tool, extra in [("read_file", {}), ("get_file_info", {}), ("write_file", {"content": "x"})]:
            for p in [os.path.join(self.A, ".ssh", "id_rsa"), os.path.join(self.A, ".env"),
                      os.path.join(self.A, "app.keystore"), os.path.join(self.A, ".codex", "auth.json"),
                      os.path.join(self.A, ".claude", "settings.json"), os.path.join(self.sb.secret, "x"),
                      self.sb.cfg_path]:
                self.assertDenied(self.call(tool, path=p, **extra))
        self.assertDenied(self.call("list_directory", path=self.sb.home))
        self.assertDenied(self.call("search_files", path=self.sb.secret))

    def test_unknown_args_and_tool(self):
        self.assertTrue(self.call("read_file", path=os.path.join(self.A, "x"), bogus=1)["isError"])
        self.assertTrue(self.call("no_such_tool")["isError"])
        self.assertTrue(self.call("read_file")["isError"])

    # ------------------------------------------------------------ processes -
    def test_list_and_kill_process(self):
        r = result_json(self.call("list_processes", name_filter="python"))
        self.assertTrue(any(p["pid"] == os.getpid() for p in r["processes"]))
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
        try:
            r = result_json(self.call("kill_process", pid=child.pid))
            self.assertTrue(r["stopped"])
            child.wait(timeout=10)
        finally:
            if child.poll() is None:
                child.kill()

    def test_kill_refuses_protected(self):
        procs = result_json(self.call("list_processes", max_results=2000))["processes"]
        lsass = next((p for p in procs if p["name"].lower() == "lsass.exe"), None)
        if lsass:
            self.assertDenied(self.call("kill_process", pid=lsass["pid"]))
        self.assertDenied(self.call("kill_process", pid=os.getpid()))  # the server itself
        self.assertDenied(self.call("kill_process", pid=4))
        self.assertTrue(self.call("kill_process", pid=999999999)["isError"])

    # ------------------------------------------------------------ screen ----
    def test_screenshot_png(self):
        res = self.call("take_screenshot", max_width=800)
        self.assertFalse(res["isError"], res)
        img = next(c for c in res["content"] if c["type"] == "image")
        png = base64.b64decode(img["data"])
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        w, h = struct.unpack(">II", png[16:24])
        self.assertLessEqual(w, 800)
        self.assertGreater(h, 0)
        # decompress IDAT to prove the image is valid
        idat = png[33 + 8: 33 + 8 + struct.unpack(">I", png[33:37])[0]]
        self.assertEqual(len(zlib.decompress(idat)), (w * 3 + 1) * h)

    def test_mouse_and_keyboard_with_fake_sender(self):
        self.call("take_screenshot", max_width=800)
        scale = tools_screen._last_shot["scale"]
        ox, oy = tools_screen._last_shot["x"], tools_screen._last_shot["y"]
        with FakeSender() as fs:
            r = result_json(self.call("mouse_click", x=100, y=50, button="right", clicks=2))
            self.assertEqual(fs.moves[-1], (round(ox + 100 / scale), round(oy + 50 / scale)))
            clicks = [i.u.mi.dwFlags for i in fs.sent if i.u.mi.dwFlags != 0x0001]  # ignore the move event
            self.assertEqual(clicks, [0x0008, 0x0010, 0x0008, 0x0010])  # 2 x (right down, right up)
            result_json(self.call("mouse_move", x=10, y=20, coordinate_space="screen"))
            self.assertEqual(fs.moves[-1], (10, 20))
            fs.sent.clear()
            result_json(self.call("mouse_scroll", amount=-3))
            self.assertEqual(fs.sent[0].u.mi.dwFlags, 0x0800)
            fs.sent.clear()
            result_json(self.call("type_text", text="aب\n"))
            codes = [i.u.ki.wScan for i in fs.sent if i.u.ki.dwFlags & 0x4]
            self.assertEqual(codes, [ord("a"), ord("a"), ord("ب"), ord("ب")])
            self.assertEqual(fs.sent[-1].u.ki.wVk, 0x0D)  # Enter
            fs.sent.clear()
            result_json(self.call("press_keys", keys="ctrl+s"))
            self.assertEqual([i.u.ki.wVk for i in fs.sent], [0x11, ord("S"), ord("S"), 0x11])
            self.assertEqual(fs.sent[2].u.ki.dwFlags & 0x2, 0x2)  # key-up
            self.assertDenied(self.call("press_keys", keys="ctrl+alt+delete"))
            self.assertTrue(self.call("press_keys", keys="ctrl+nosuchkey")["isError"])

    def test_real_mouse_move_to_same_spot(self):
        x, y = tools_screen.cursor_pos()
        result_json(self.call("mouse_move", x=x, y=y, coordinate_space="screen"))
        self.assertEqual(tools_screen.cursor_pos(), (x, y))

    # ------------------------------------------------------------ audit -----
    def test_every_call_audited_without_file_bodies(self):
        p = os.path.join(self.A, "audit-check.txt")
        self.call("write_file", path=p, content="TOP-SECRET-BODY-XYZ")
        self.call("run_powershell", command="'audit-marker-42'")
        self.call("read_file", path=os.path.join(self.A, ".env"))
        lines = [json.loads(l) for l in open(self.sb.server.audit.path_for_today(), encoding="utf-8")]
        calls = [l for l in lines if l["event"] == "tool.call"]
        self.assertTrue(any(c["tool"] == "write_file" and "sha256=" in c["args"]["content"] for c in calls))
        self.assertTrue(any(c["tool"] == "run_powershell" and "audit-marker-42" in c["args"]["command"] for c in calls))
        self.assertTrue(any(c["tool"] == "read_file" and c["status"] == "denied" for c in calls))
        raw = open(self.sb.server.audit.path_for_today(), encoding="utf-8").read()
        self.assertNotIn("TOP-SECRET-BODY-XYZ", raw)
        for c in calls:
            self.assertIn("client", c)
            self.assertIn("ms", c)


class ReadOnlyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sb = Sandbox(read_only=True).start(screen=tools_screen)

    @classmethod
    def tearDownClass(cls):
        cls.sb.close()

    def test_write_tools_hidden_and_blocked(self):
        _, _, d = self.sb.rpc("tools/list")
        names = {t["name"] for t in d["result"]["tools"]}
        for n in ["run_powershell", "write_file", "kill_process", "mouse_click", "type_text", "press_keys"]:
            self.assertNotIn(n, names)
        for n in ["read_file", "list_directory", "search_files", "list_processes", "take_screenshot"]:
            self.assertIn(n, names)
        for n, a in [("run_powershell", {"command": "'x'"}),
                     ("write_file", {"path": os.path.join(self.sb.allowed, "x.txt"), "content": "x"}),
                     ("kill_process", {"pid": 1}), ("type_text", {"text": "x"}),
                     ("mouse_click", {"x": 1, "y": 1}), ("press_keys", {"keys": "enter"})]:
            res = self.sb.call(n, a)
            self.assertTrue(res["isError"])
            self.assertIn("read-only", result_text(res))
        self.assertFalse(os.path.exists(os.path.join(self.sb.allowed, "x.txt")))


class FeatureToggleTests(unittest.TestCase):
    def test_shell_and_input_can_be_disabled(self):
        sb = Sandbox(enable_shell=False, enable_input=False).start(screen=tools_screen)
        try:
            _, _, d = sb.rpc("tools/list")
            names = {t["name"] for t in d["result"]["tools"]}
            self.assertNotIn("run_powershell", names)
            self.assertNotIn("mouse_click", names)
            self.assertTrue(sb.call("run_powershell", {"command": "'x'"})["isError"])
        finally:
            sb.close()


if __name__ == "__main__":
    unittest.main()
