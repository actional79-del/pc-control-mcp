"""Runtime (server + tunnel as one unit) and status-window tests."""

import os
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request

from helpers import Sandbox
from app import runtime as rt_mod
from app.runtime import Runtime

FAKE_TUNNEL = r'''
import sys, time
print("2026-11-25T00:00:00Z INF Requesting new quick Tunnel on trycloudflare.com...", flush=True)
print("2026-11-25T00:00:01Z INF |  https://brave-test-words.trycloudflare.com  |", flush=True)
time.sleep(120)
'''


def _fake_exe(folder):
    """A tiny cloudflared stand-in: a .cmd that runs a python script printing a quick-tunnel URL."""
    script = os.path.join(folder, "fake_tunnel.py")
    with open(script, "w") as f:
        f.write(FAKE_TUNNEL)
    exe = os.path.join(folder, "cloudflared.cmd")
    with open(exe, "w") as f:
        f.write(f'@"{sys.executable}" "{script}"\r\n')
    return exe


def wait(pred, timeout=15):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if pred():
            return True
        time.sleep(0.1)
    return False


class RuntimeTests(unittest.TestCase):
    def test_local_only_start_stop(self):
        sb = Sandbox()
        events = []
        try:
            rt = Runtime(sb.cfg, on_tunnel=lambda s, d: events.append(s)).start()
            self.assertEqual(events[-1], "off")
            self.assertTrue(rt.approval_code)
            with urllib.request.urlopen(rt.local_url + "/healthz", timeout=5) as r:
                self.assertEqual(r.status, 200)
            self.assertTrue(os.path.exists(os.path.join(sb.cfg.state_dir, "server.pid")))
            rt.stop()
            with self.assertRaises(OSError):
                urllib.request.urlopen(rt.local_url + "/healthz", timeout=2)
            self.assertFalse(os.path.exists(os.path.join(sb.cfg.state_dir, "server.pid")))
        finally:
            sb.close()

    def test_missing_tunnel_reported(self):
        sb = Sandbox(tunnel="ngrok", tunnel_options={"ngrok_path": "definitely-not-installed-xyz"})
        states = []
        try:
            rt = Runtime(sb.cfg, on_tunnel=lambda s, d: states.append((s, d))).start()
            self.assertEqual(states[-1][0], "missing")
            self.assertIn("winget install", states[-1][1])
            rt.stop()
        finally:
            sb.close()

    def test_quick_tunnel_url_detected_and_stopped(self):
        sb = Sandbox()
        exe = _fake_exe(sb.base)
        sb.cfg.data["tunnel"] = "cloudflare-quick"
        sb.cfg.data["tunnel_options"]["cloudflared_path"] = exe
        urls, calls = [], []
        try:
            rt = Runtime(sb.cfg, on_url=urls.append,
                         on_event=lambda r: calls.append(r) if r["event"] == "tool.call" else None).start()
            self.assertTrue(wait(lambda: urls), "tunnel URL not detected")
            self.assertEqual(urls[0], "https://brave-test-words.trycloudflare.com")
            with open(os.path.join(sb.cfg.state_dir, "public_url.txt")) as f:
                self.assertEqual(f.read(), urls[0])
            # metadata now advertises the public URL
            with urllib.request.urlopen(rt.local_url + "/.well-known/oauth-authorization-server") as r:
                self.assertIn(b"brave-test-words.trycloudflare.com", r.read())
            # activity reaches the UI callback
            sb.url = rt.local_url
            sb.call("server_info")
            self.assertTrue(wait(lambda: calls))
            self.assertEqual(calls[-1]["tool"], "server_info")
            tunnel_pid = rt.tunnel.pid
            rt.stop()
            self.assertTrue(wait(lambda: rt.tunnel.poll() is not None, 10), "tunnel still running")
            self.assertFalse(os.path.exists(os.path.join(sb.cfg.state_dir, "public_url.txt")))
            out = subprocess.run(["tasklist", "/FI", f"PID eq {tunnel_pid}"], capture_output=True, text=True).stdout
            self.assertNotIn(str(tunnel_pid), out)
        finally:
            sb.close()

    def test_restart_tunnel_switches_kind(self):
        sb = Sandbox()
        states = []
        try:
            rt = Runtime(sb.cfg, on_tunnel=lambda s, d: states.append(s)).start()
            rt.restart_tunnel("ngrok", {"ngrok_path": "definitely-not-installed-xyz"})
            self.assertEqual(states[-1], "missing")
            rt.restart_tunnel("none")
            self.assertEqual(states[-1], "off")
            rt.stop()
        finally:
            sb.close()

    def test_find_exe(self):
        self.assertTrue(rt_mod.find_exe("cmd"))
        self.assertIsNone(rt_mod.find_exe("definitely-not-installed-xyz"))


class GuiTests(unittest.TestCase):
    def test_window_shows_code_url_activity_and_stop(self):
        from app import gui, i18n, tools_screen
        sb = Sandbox(ui={"language": "en", "theme": "dark"})
        exe = _fake_exe(sb.base)
        sb.cfg.data["tunnel"] = "cloudflare-quick"
        sb.cfg.data["tunnel_options"]["cloudflared_path"] = exe
        try:
            w = gui.StatusWindow(sb.cfg, tools_screen)
            w.root.withdraw()

            def pump(pred, timeout=15):
                t0 = time.time()
                while time.time() - t0 < timeout:
                    w.root.update()
                    if pred():
                        return True
                    time.sleep(0.05)
                return False

            self.assertTrue(pump(lambda: w.code_lbl.cget("text") == w.rt.approval_code))
            self.assertTrue(pump(lambda: w.url_lbl.cget("text").endswith(".trycloudflare.com/mcp")))
            self.assertEqual(w.status.cget("text"), i18n.t("en", "status_connected"))
            sb.url = w.rt.local_url
            sb.call("read_file", {"path": os.path.join(sb.allowed, ".env")})
            self.assertTrue(pump(lambda: w.n_calls.cget("text") == "1" and w.n_blocked.cget("text") == "1"))
            self.assertIn("read_file", w.last_lbl.cget("text"))
            local = w.rt.local_url
            w.stop_and_close()
            with self.assertRaises(OSError):
                urllib.request.urlopen(local + "/healthz", timeout=2)
        finally:
            sb.close()


if __name__ == "__main__":
    unittest.main()
