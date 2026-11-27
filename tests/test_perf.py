"""Field-report fixes (1.3.1): search that answers in time and continues, request timing, paging, keys,
screenshot preview and shot ids, and the bounded input sequence."""

import glob
import json
import os
import threading
import time
import unittest
from unittest import mock

from helpers import Sandbox, result_json, result_text
from app import mcp_desktop, tools_desktop, tools_fs, tools_screen
from app.pathpolicy import PathPolicy
from app.permissions import Session
from test_permissions import FakeSender

KNOWN = "PC Control MCP.lnk"


def make_tree(root, folders=12, sub=10, files=12):
    """A shortcut at the top and many deep folders below it (like a real desktop)."""
    open(os.path.join(root, KNOWN), "wb").close()
    for i in range(folders):
        for j in range(sub):
            d = os.path.join(root, f"proj{i:02d}", f"part{j:02d}", "deep", "deeper")
            os.makedirs(d)
            for k in range(files):
                with open(os.path.join(d, f"f{k:02d}.txt"), "w") as f:
                    f.write(f"line one\nneedle {i}-{j}-{k}\n")


class slow_policy:
    """Makes every entry check slow (both the full and the fast check), to test time limits."""

    def __init__(self, delay=0.0004):
        self.delay = delay

    def __enter__(self):
        full, fast, d = PathPolicy.entry_hidden, PathPolicy.entry_hidden_fast, self.delay

        def hidden(self, path):
            time.sleep(d)
            return full(self, path)

        def hidden_fast(self, entry):
            time.sleep(d)
            return fast(self, entry)
        self.p = [mock.patch.object(PathPolicy, "entry_hidden", hidden),
                  mock.patch.object(PathPolicy, "entry_hidden_fast", hidden_fast)]
        for x in self.p:
            x.start()
        return self

    def __exit__(self, *a):
        for x in self.p:
            x.stop()


class SearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sb = Sandbox().start(mode="full")
        cls.root = os.path.join(cls.sb.allowed, "desk")
        os.makedirs(cls.root)
        make_tree(cls.root)

    @classmethod
    def tearDownClass(cls):
        cls.sb.close()

    def search(self, **a):
        return result_json(self.sb.call("search_files", dict({"path": self.root}, **a)))

    def test_known_file_with_limit_1_and_8(self):
        for limit in (1, 8):
            with slow_policy():
                t = time.monotonic()
                r = self.search(name_pattern=KNOWN, max_results=limit, time_budget_sec=30)
                took = time.monotonic() - t
            self.assertEqual([x["file"] for x in r["results"]], [KNOWN], limit)
            self.assertLess(took, 10, "a partial answer must come within 10 s")
            self.assertLess(r["first_result_sec"], 0.5, "this folder is searched before its sub-folders")
            self.assertIn(r["stopped_reason"], ("max_results", "quick_answer", "complete"))
            self.assertLess(took, 4, "once the file is found the answer comes about 2 s later at most")
            if limit == 8:
                self.assertTrue(r["has_more"] or r["stopped_reason"] == "complete")

    def test_pages_lose_nothing_and_repeat_nothing(self):
        truth = sorted(os.path.relpath(p, self.root) for p in glob.glob(os.path.join(self.root, "**", "*.txt"),
                                                                         recursive=True))
        got, r, pages = [], self.search(name_pattern="*.txt", max_results=150, time_budget_sec=1), 1
        got += [x["file"] for x in r["results"]]
        while r["has_more"]:
            self.assertIn("cursor", r)
            r = self.search(cursor=r["cursor"], max_results=150)
            got += [x["file"] for x in r["results"]]
            pages += 1
        self.assertGreater(pages, 1)
        self.assertEqual(len(got), len(set(got)), "no result twice")
        self.assertEqual(sorted(got), truth, "no result lost")
        self.assertEqual(r["stopped_reason"], "complete")

    def test_time_budget_pages_with_content_query(self):
        with slow_policy(0.002):
            r = self.search(name_pattern="*.txt", content_query="needle", max_results=1000, time_budget_sec=1)
        self.assertEqual(r["stopped_reason"], "time_budget")
        self.assertTrue(r["has_more"])
        self.assertLess(r["elapsed_sec"], 3)
        hits = len(r["results"])
        while r["has_more"]:
            r = self.search(cursor=r["cursor"], max_results=1000, time_budget_sec=5)
            hits += len(r["results"])
        self.assertEqual(hits, 12 * 10 * 12)
        self.assertGreater(r["files_content_read"], 0)

    def test_more_confirmed_vs_limit(self):
        r = self.search(name_pattern="*.txt", max_results=5)
        self.assertEqual(r["stopped_reason"], "max_results")
        self.assertTrue(r["has_more"])
        self.assertTrue(r["more_results_confirmed"])
        r = self.search(name_pattern=KNOWN, max_results=1, recursive=False)
        self.assertEqual(r["stopped_reason"], "complete")
        self.assertFalse(r["has_more"])
        self.assertFalse(r["more_results_confirmed"])

    def test_scope_this_folder_and_depth(self):
        r = self.search(name_pattern="*", recursive=False, max_results=1000)
        self.assertEqual(r["folders_visited"], 1)
        self.assertEqual(r["scope"], "this folder only")
        r = self.search(name_pattern="*.txt", max_depth=2, max_results=1000)
        self.assertEqual(r["results"], [])
        self.assertEqual(r["stopped_reason"], "complete")
        r = self.search(name_pattern="*.txt", max_depth=4, max_results=5000)
        self.assertEqual(len(r["results"]), 12 * 10 * 12)

    def test_counters_are_clear(self):
        r = self.search(name_pattern="nothing-like-this.*", max_results=5)
        self.assertEqual(r["results"], [])
        self.assertEqual(r["files_name_matched"], 0)
        self.assertGreater(r["entries_visited"], 1000)
        self.assertGreater(r["folders_visited"], 100)

    def test_cursor_belongs_to_one_client(self):
        r = self.search(name_pattern="*.txt", max_results=3)
        app = self.sb.server.app
        msg = {"jsonrpc": "2.0", "id": 9, "method": "tools/call",
               "params": {"name": "search_files", "arguments": {"cursor": r["cursor"]}}}
        other = app.handle(msg, "another-client", "127.0.0.1")
        self.assertTrue(other["result"]["isError"])
        self.assertIn("another client", result_text(other["result"]))
        mine = self.search(cursor=r["cursor"])  # still usable by its owner
        self.assertEqual(mine["page"], 2)

    def test_cancel_notification_stops_the_walk(self):
        app, out = self.sb.server.app, {}
        msg = {"jsonrpc": "2.0", "id": 77, "method": "tools/call",
               "params": {"name": "search_files", "arguments": {"path": self.root, "name_pattern": "none.*",
                                                                "time_budget_sec": 30}}}
        with slow_policy(0.003):
            th = threading.Thread(target=lambda: out.update(r=app.handle(msg, "c1", "127.0.0.1")))
            t = time.monotonic()
            th.start()
            time.sleep(0.5)
            app.handle({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 77}},
                       "c1", "127.0.0.1")
            th.join(10)
        r = out["r"]["result"]["structuredContent"]
        self.assertEqual(r["stopped_reason"], "cancelled")
        self.assertFalse(r["has_more"])
        self.assertLess(time.monotonic() - t, 3)


class SearchSafetyTests(unittest.TestCase):
    """The fast entry check must hide exactly what the full check hides."""

    def test_protected_names_denied_folders_and_junctions_stay_hidden(self):
        import subprocess
        sb = Sandbox().start(mode="full")
        try:
            a = sb.allowed
            for sub in (".ssh", os.path.join("work", "deep"), os.path.join("work", "inner-denied")):
                os.makedirs(os.path.join(a, sub))
            for p in (os.path.join(".ssh", "id_rsa"), os.path.join("work", "deep", "hit.txt"),
                      os.path.join("work", "inner-denied", "hit.txt"), os.path.join("work", "deep", ".env")):
                open(os.path.join(a, p), "w").close()
            open(os.path.join(sb.secret, "hit.txt"), "w").close()
            subprocess.run(["cmd", "/c", "mklink", "/J", os.path.join(a, "work", "to-secret"), sb.secret],
                           capture_output=True)
            app = sb.server.app
            app.cfg.data["denied_paths"] = list(app.cfg.data.get("denied_paths") or []) + [
                os.path.join(a, "work", "inner-denied")]
            app._pcache = {}  # policies are rebuilt with the new protected folder
            got = []
            for pat in ("hit.txt", "id_rsa", ".env", "*"):
                r = result_json(sb.call("search_files", {"path": a, "name_pattern": pat, "max_results": 500}))
                got += [x["file"] for x in r["results"]]
            self.assertIn(os.path.join("work", "deep", "hit.txt"), got)
            for bad in ("id_rsa", ".env", "to-secret", ".ssh"):
                self.assertFalse([g for g in got if bad in g], (bad, got))
            self.assertFalse([g for g in got if "inner-denied" in g], got)
        finally:
            sb.close()


class SearchRevokeTests(unittest.TestCase):
    def test_access_rechecked_on_the_next_page(self):
        sb = Sandbox().start(mode="read")
        try:
            folder = os.path.join(sb.outside, "work")
            os.makedirs(folder)
            make_tree(folder, folders=3, sub=3, files=5)
            Session(sb.cfg.state_dir).grant("scoped", 600, [folder], [])
            r = result_json(sb.call("search_files", {"path": folder, "name_pattern": "*.txt", "max_results": 4}))
            self.assertTrue(r["has_more"])
            Session(sb.cfg.state_dir).revoke("test")
            res = sb.call("search_files", {"cursor": r["cursor"]})
            self.assertTrue(res["isError"])
            self.assertIn("DENIED", result_text(res))
        finally:
            sb.close()


class ExpiryDuringRequestTests(unittest.TestCase):
    """The permission ends while a request is still running."""

    def setUp(self):
        self.sb = Sandbox().start(screen=tools_screen, mode="read")

    def tearDown(self):
        self.sb.close()

    def test_search_stops_reading_new_folders(self):
        folder = os.path.join(self.sb.outside, "work")
        os.makedirs(folder)
        make_tree(folder, folders=6, sub=6, files=4)
        Session(self.sb.cfg.state_dir).grant("scoped", 1, [folder], [])
        with slow_policy(0.01):
            r = result_json(self.sb.call("search_files", {"path": folder, "name_pattern": "*.txt",
                                                          "max_results": 1000, "time_budget_sec": 30}))
        self.assertGreater(r["folders_denied"], 0, "folders after the expiry are refused")
        self.assertLess(len(r["results"]), 6 * 6 * 4)
        self.assertLess(r["elapsed_sec"], 15)

    def test_sequence_stops_at_expiry(self):
        Session(self.sb.cfg.state_dir).grant("full", 1)
        steps = [{"action": "wait", "ms": 3000}, {"action": "keys", "keys": "enter"}]
        with FakeSender() as fs, mock.patch.object(mcp_desktop, "needs_user", return_value=None):
            res = self.sb.call("input_sequence", {"steps": steps})
        self.assertIn("revoked", result_text(res))
        self.assertEqual([i for i in fs.sent if i.type == 1], [], "nothing typed after the permission ended")


class ReadPagingTests(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox().start(mode="read")
        self.p = os.path.join(self.sb.allowed, "73.txt")
        with open(self.p, "w", encoding="utf-8", newline="\n") as f:
            f.write("".join(f"سطر {i}\n" for i in range(73)))

    def tearDown(self):
        self.sb.close()

    def test_one_line_page_says_more_follows(self):
        r = result_json(self.sb.call("read_file", {"path": self.p, "max_lines": 1}))
        self.assertEqual(r["text"], "سطر 0\n")
        self.assertTrue(r["has_more"])
        self.assertTrue(r["truncated"])
        self.assertEqual(r["next_offset_line"], 1)
        self.assertEqual(r["total_lines"], 73)
        self.assertIn("0-based", r["line_numbering"])

    def test_pages_cover_the_file(self):
        seen, off = [], 0
        while off is not None:
            r = result_json(self.sb.call("read_file", {"path": self.p, "offset_line": off, "max_lines": 10}))
            seen += r["text"].splitlines()
            off = r["next_offset_line"]
        self.assertEqual(seen, [f"سطر {i}" for i in range(73)])
        self.assertFalse(r["has_more"])

    def test_search_works_in_read_only_mode(self):
        r = result_json(self.sb.call("search_files", {"path": self.sb.allowed, "name_pattern": "73.txt"}))
        self.assertEqual([x["file"] for x in r["results"]], ["73.txt"])
        self.assertEqual(r["stopped_reason"], "complete")

    def test_emergency_stop_cancels_a_search(self):
        Session(self.sb.cfg.state_dir).panic()
        app, msg = self.sb.server.app, {"jsonrpc": "2.0", "id": 5, "method": "tools/call",
                                        "params": {"name": "search_files", "arguments": {"path": self.sb.allowed}}}
        with mock.patch.object(app.abort, "at", time.time() + 1), mock.patch.object(app.abort.event, "is_set",
                                                                                   return_value=True):
            r = app.handle(msg, "c1", "127.0.0.1")["result"]["structuredContent"]
        self.assertEqual(r["stopped_reason"], "cancelled")

    def test_past_the_end(self):
        r = result_json(self.sb.call("read_file", {"path": self.p, "offset_line": 500, "max_lines": 5}))
        self.assertEqual(r["text"], "")
        self.assertIn("past the end", r["note"])


class KeyTests(unittest.TestCase):
    def test_plus_and_symbols(self):
        with FakeSender() as fs:
            self.assertEqual(tools_screen.press_keys("+")["sent_as"], "character +")
            uni = [i.u.ki for i in fs.sent if i.type == 1]
            self.assertEqual(uni[0].wScan, ord("+"))
        for combo in ("plus", "ctrl++", "ctrl+plus", "numpad+", "ctrl+numpad+", "shift+=", "-", "=", "ctrl+s"):
            self.assertTrue(tools_screen.parse_combo(combo), combo)

    def test_errors_explain_what_to_use(self):
        for bad in ("", "ctrl+", "nonsense"):
            with self.assertRaises(ValueError) as cm:
                tools_screen.parse_combo(bad)
            self.assertIn("type_text", str(cm.exception))


class ScreenAndTimingTests(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox().start(screen=tools_screen, mode="full")

    def tearDown(self):
        self.sb.close()

    def shot(self, **a):
        res = self.sb.call("take_screenshot", a)
        self.assertFalse(res["isError"], res)
        meta = json.loads(res["content"][1]["text"].split("\n", 1)[1])
        return res, meta

    def test_preview_is_smaller_and_timed(self):
        _, normal = self.shot(max_width=800)
        _, prev = self.shot(detail="preview", max_width=800)
        self.assertLess(prev["png_bytes"], normal["png_bytes"])
        for k in ("capture_ms", "convert_ms", "encode_ms", "base64_ms", "windows_ms"):
            self.assertIn(k, prev["server_ms"])
        self.assertGreater(prev["shot_id"], normal["shot_id"])

    def test_click_uses_the_named_shot(self):
        _, a = self.shot(max_width=400)
        _, b = self.shot(max_width=800)
        with FakeSender() as fs, mock.patch.object(mcp_desktop, "needs_user", return_value=None), \
                mock.patch.object(tools_desktop, "window_at", side_effect=lambda x, y: 0), \
                mock.patch.object(tools_desktop, "expected_at", return_value=None), \
                mock.patch("app.uia.element_at", return_value={}):
            r = result_json(self.sb.call("mouse_click", {"x": 100, "y": 50, "shot_id": a["shot_id"]}))
        sx = a["screen_left"] + round(100 / a["scale"])
        self.assertEqual(r["x"], sx)
        self.assertEqual(fs.moves[0][0], sx)
        res = self.sb.call("mouse_click", {"x": 1, "y": 1, "shot_id": 999999})
        self.assertIn("unknown shot_id", result_text(res))
        res = self.sb.call("mouse_click", {"x": 5000, "y": 5, "shot_id": b["shot_id"]})
        self.assertIn("outside screenshot", result_text(res))

    def test_timing_log_and_meta(self):
        res = self.sb.call("list_directory", {"path": self.sb.allowed})
        rid = res["_meta"]["pcc/timing"]["request_id"]
        time.sleep(0.2)  # the line is written once the reply has been sent
        path = glob.glob(os.path.join(self.sb.cfg.log_dir, "timing-*.jsonl"))[0]
        lines = [json.loads(x) for x in open(path, encoding="utf-8")]
        rec = next(x for x in lines if x["rid"] == rid)
        for k in ("transport", "method", "tool", "status", "queue_ms", "tool_ms", "build_ms", "send_ms",
                  "bytes_in", "bytes_out", "total_ms"):
            self.assertIn(k, rec)
        self.assertEqual(rec["tool"], "list_directory")
        raw = open(path, encoding="utf-8").read()
        self.assertNotIn(self.sb.allowed.replace("\\", "\\\\"), raw, "no paths in the timing log")
        self.assertNotIn(self.sb.token, raw)


class SequenceTests(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox().start(screen=tools_screen, mode="full")
        self.p = [mock.patch.object(mcp_desktop, "needs_user", return_value=None),
                  mock.patch.object(tools_desktop, "window_at", side_effect=lambda x, y: 0),
                  mock.patch("app.uia.element_at", return_value={})]
        for p in self.p:
            p.start()

    def tearDown(self):
        for p in self.p:
            p.stop()
        self.sb.close()

    STEPS = [{"action": "click", "x": 10, "y": 10, "coordinate_space": "screen"},
             {"action": "type", "text": "2+3"}, {"action": "keys", "keys": "enter"}, {"action": "wait", "ms": 10}]

    def test_all_steps_in_one_call(self):
        with FakeSender() as fs:
            r = result_json(self.sb.call("input_sequence", {"steps": self.STEPS}))
        self.assertTrue(r["ok"])
        self.assertEqual(r["completed"], 4)
        self.assertTrue(fs.mouse_flags())
        self.assertTrue([i for i in fs.sent if i.type == 1])

    def test_stops_when_control_is_revoked(self):
        calls = {"n": 0}
        orig = self.sb.server.app.t_type_text

        def type_then_revoke(*a, **k):
            out = orig(*a, **k)
            Session(self.sb.cfg.state_dir).revoke("owner pressed Revoke")
            return out
        with FakeSender() as fs, mock.patch.object(self.sb.server.app, "t_type_text", side_effect=type_then_revoke):
            r = result_json(self.sb.call("input_sequence", {"steps": self.STEPS}))
        self.assertFalse(r["ok"])
        self.assertEqual(r["completed"], 2)
        self.assertEqual(r["stopped"]["step"], 3)
        self.assertEqual(r["stopped"]["status"], "cancelled")
        self.assertIn("NOT done", r["note"])
        keys = [i.u.ki.wVk for i in fs.sent if i.type == 1]
        self.assertNotIn(0x0D, keys, "enter must not be sent after the revoke")

    def test_refused_in_read_mode(self):
        Session(self.sb.cfg.state_dir).revoke("x")
        with FakeSender() as fs:
            res = self.sb.call("input_sequence", {"steps": self.STEPS})
        self.assertIn("READ-ONLY", result_text(res))
        self.assertEqual(fs.sent, [])

    def test_bad_step_is_refused_before_anything_is_sent(self):
        with FakeSender() as fs:
            res = self.sb.call("input_sequence", {"steps": [{"action": "click", "x": 1}]})
        self.assertIn("needs y", result_text(res))
        self.assertEqual(fs.sent, [])


if __name__ == "__main__":
    unittest.main()
