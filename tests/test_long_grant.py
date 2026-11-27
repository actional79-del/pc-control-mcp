"""Long grants (up to 7 days, or until the owner revokes), keeping the PC awake, and starting with Windows."""

import json
import os
import tempfile
import threading
import time
import unittest
from unittest import mock

from helpers import Sandbox, result_json
from app import server, webui
from app.permissions import DURATIONS, Session
import test_webui


class LongGrantTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="pcc-long-")
        self.s = Session(self.dir)

    def test_days(self):
        for key, secs in (("24h", 86400), ("3d", 3 * 86400), ("7d", 7 * 86400)):
            sess = self.s.grant("full", DURATIONS[key])
            self.assertEqual(sess["mode"], "full")
            self.assertAlmostEqual(sess["remaining_sec"], secs, delta=5)
        with self.assertRaises(ValueError):
            self.s.grant("full", 7 * 86400 + 1)

    def test_until_revoked_survives_a_restart_and_ends_on_revoke(self):
        self.s.grant("full", 0, until_revoked=True)
        again = Session(self.dir).read()   # like the app or Windows restarting
        self.assertEqual(again["mode"], "full")
        self.assertTrue(again["until_revoked"])
        self.assertEqual(again["expires_at"], 0)
        self.s.revoke("test")
        after = Session(self.dir).read()
        self.assertEqual(after["mode"], "read")
        self.assertFalse(after["until_revoked"])
        self.s.grant("scoped", 0, [self.dir], [], until_revoked=True)
        self.s.panic()
        self.assertEqual(self.s.read()["mode"], "read")

    def test_no_end_without_the_choice_is_read_only(self):
        with open(os.path.join(self.dir, "session.json"), "w", encoding="utf-8") as f:
            json.dump({"mode": "full", "expires_at": 0}, f)  # edited by hand / old file: not accepted
        self.assertEqual(Session(self.dir).read()["mode"], "read")

    def test_server_info_reports_it(self):
        sb = Sandbox().start(mode="read")
        try:
            Session(sb.cfg.state_dir).grant("full", 0, until_revoked=True)
            info = result_json(sb.call("server_info"))
            self.assertTrue(info["permission"]["until_revoked"])
            self.assertEqual(info["permission"]["mode"], "full")
        finally:
            sb.close()


class KeepAwakeTests(unittest.TestCase):
    def test_sleep_blocked_only_while_control_is_on(self):
        d = tempfile.mkdtemp(prefix="pcc-awake-")
        sess, stop, calls = Session(d), threading.Event(), []
        import ctypes
        with mock.patch.object(ctypes.windll.kernel32, "SetThreadExecutionState", side_effect=calls.append):
            th = threading.Thread(target=server.keep_awake, args=(sess, stop, 0.05))
            th.start()
            time.sleep(0.15)
            sess.grant("full", 0, until_revoked=True)
            time.sleep(0.2)
            sess.revoke("x")
            time.sleep(0.2)
            stop.set()
            th.join(2)
        self.assertEqual(calls[0], 0x80000001, "asked Windows to stay awake while control was on")
        self.assertEqual(calls[1], 0x80000000, "released at read-only")
        self.assertEqual(calls[-1], 0x80000000)


class ForeverViaWindowTests(test_webui.WebUITests):
    """The window grants 'until I revoke' only with an explicit confirmation."""

    def test_forever_needs_confirmation(self):
        self.login()
        st, _, raw = self.req("POST", "/api/permission", {"mode": "full", "duration": "forever"})
        self.assertEqual(st, 400)
        self.assertIn("confirmed", raw.decode())
        self.assertEqual(Session(self.sb.cfg.state_dir).read()["mode"], "read")
        st, _, _ = self.req("POST", "/api/permission", {"mode": "full", "duration": "forever", "confirm": True})
        self.assertEqual(st, 200)
        self.assertTrue(Session(self.sb.cfg.state_dir).read()["until_revoked"])
        st, _, raw = self.req("GET", "/api/state")
        snap = json.loads(raw)
        self.assertTrue(snap["permission"]["until_revoked"])
        self.assertIn("forever", snap["durations"])
        st, _, _ = self.req("POST", "/api/permission", {"mode": "full", "duration": "99d"})
        self.assertEqual(st, 400)

    def test_autostart_switch(self):
        self.login()
        lnk = os.path.join(self.sb.base, "Startup", "PC Control MCP.lnk")
        os.makedirs(os.path.dirname(lnk))
        with mock.patch.object(webui, "STARTUP_LNK", lnk):
            st, _, raw = self.req("POST", "/api/autostart", {"on": True})
            self.assertEqual(st, 200, raw)
            self.assertTrue(os.path.exists(lnk))
            self.assertTrue(json.loads(self.req("GET", "/api/state")[2])["autostart"])
            st, _, _ = self.req("POST", "/api/autostart", {"on": False})
            self.assertFalse(os.path.exists(lnk))


class BackgroundModeTests(test_webui.WebUITests):
    """Close the window, keep running: no heartbeat needed, approvals go to a Windows dialog, the shortcut reopens it."""

    def test_background_keeps_running_and_reopens(self):
        from app.approvals import Broker
        self.app.HEARTBEAT_TIMEOUT = 1
        self.login()
        self.req("GET", "/api/state")
        st, _, _ = self.req("POST", "/api/background", {})
        self.assertEqual(st, 200)
        time.sleep(0.3)
        self.assertTrue(self.app.background)
        th = threading.Thread(target=self.app.wait, daemon=True)
        th.start()
        time.sleep(3.5)                                   # far longer than HEARTBEAT_TIMEOUT
        self.assertTrue(th.is_alive(), "no window is not a reason to stop")
        self.assertFalse(self.app.runtime.stopped)
        broker = Broker(self.sb.cfg.state_dir)
        self.assertFalse(broker.ui_running(), "approvals use the Windows dialog while the window is closed")
        opened = []
        self.app.edge = "edge.exe"
        with mock.patch.object(self.app, "open_window", side_effect=lambda e: opened.append(e)):
            open(os.path.join(self.sb.cfg.state_dir, self.app.OPEN_REQUEST), "w").close()  # shortcut opened again
            time.sleep(2.5)
            self.assertEqual(opened, ["edge.exe"])
            self.assertFalse(self.app.background)
            th.join(70)                                   # the reopened window never polls -> stops as before
        self.assertTrue(self.app.runtime.stopped)


for name in [n for n in dir(test_webui.WebUITests) if n.startswith("test_")]:
    for cls in (ForeverViaWindowTests, BackgroundModeTests):
        if name not in cls.__dict__:
            setattr(cls, name, None)  # do not run the inherited tests twice
del cls, name  # a TestCase class left at module level would be loaded a second time


if __name__ == "__main__":
    unittest.main()
