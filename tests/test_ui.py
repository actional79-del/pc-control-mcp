"""UI tests: strings, approval page, status window toggles, shell folder filter, tunnel lookup."""

import json
import os
import re
import shutil
import tempfile
import time
import unittest
import urllib.parse
from unittest import mock

from helpers import Sandbox, pkce, result_text
from app import gui, i18n, pages, runtime, theme, tools_screen
from app.pathpolicy import PathDenied
from app.tools_shell import check_command_text

REDIRECT = "https://chatgpt.com/connector_platform_oauth_redirect"


class StringTests(unittest.TestCase):
    def test_same_keys_in_both_languages(self):
        self.assertEqual(set(i18n.STRINGS["en"]), set(i18n.STRINGS["ar"]))
        self.assertEqual(set(pages.TEXT["en"]), set(pages.TEXT["ar"]))

    def test_arabic_window_strings_have_no_latin_and_no_trailing_neutral(self):
        for k, v in i18n.STRINGS["ar"].items():
            if k in i18n.LATIN_OK:
                continue
            self.assertIsNone(re.search(r"[A-Za-z]", v), f"{k}: Latin letters break Tk right-to-left")
            self.assertFalse(v.rstrip().endswith((".", "…", ":", "!")), f"{k}: trailing punctuation")

    def test_resolve_language_and_theme(self):
        self.assertEqual(i18n.resolve("ar", "light"), ("ar", "light"))
        lang, th = i18n.resolve("auto", "auto")
        self.assertIn(lang, ("en", "ar"))
        self.assertIn(th, ("dark", "light"))

    def test_theme_helpers(self):
        self.assertEqual(theme.mix("#000000", "#FFFFFF", 0.5), "#7F7F7F")
        self.assertEqual(theme.colorref("#112233"), 0x332211)
        self.assertEqual(set(theme.THEMES["dark"]), set(theme.THEMES["light"]))


class ApprovalPageTests(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox().start()

    def tearDown(self):
        self.sb.close()

    def open(self, lang=None, accept=None):
        _, ch = pkce()
        q = {"response_type": "code", "client_id": self.sb.cfg["oauth"]["client_id"], "redirect_uri": REDIRECT,
             "code_challenge": ch, "code_challenge_method": "S256", "state": "s"}
        if lang:
            q["lang"] = lang
        h = {"Accept-Language": accept} if accept else {}
        st, hd, body = self.sb.request("GET", "/authorize?" + urllib.parse.urlencode(q), headers=h)
        self.assertEqual(st, 200)
        return hd, body.decode()

    def test_english_default_with_csp_and_brand(self):
        hd, page = self.open()
        self.assertIn('dir="ltr"', page)
        self.assertIn(pages.TEXT["en"]["title"], page)
        self.assertIn("default-src 'none'", hd["Content-Security-Policy"])
        self.assertIn("frame-ancestors 'none'", hd["Content-Security-Policy"])
        self.assertNotIn("<script", page)
        self.assertIn("chatgpt.com", page)

    def test_arabic_from_accept_language_and_param(self):
        _, page = self.open(accept="ar-SA,ar;q=0.9,en;q=0.5")
        self.assertIn('dir="rtl"', page)
        self.assertIn(pages.TEXT["ar"]["title"], page)
        _, page = self.open(lang="ar")
        self.assertIn('lang="ar"', page)

    def test_language_switch_link_keeps_the_request(self):
        _, page = self.open()
        href = re.search(r'href="(authorize\?req=[^"]+)"', page).group(1).replace("&amp;", "&")
        st, _, body = self.sb.request("GET", "/" + href)
        self.assertEqual(st, 200)
        self.assertIn('dir="rtl"', body.decode())

    def test_wrong_code_message_localised(self):
        _, page = self.open(lang="ar")
        req_id = re.search(r'name="req_id" value="([^"]+)"', page).group(1)
        st, _, body = self.sb.request("POST", "/authorize", form={"req_id": req_id, "approval_code": "AAAA-BBBB-CCCC",
                                                                  "decision": "approve", "lang": "ar"})
        self.assertIn(pages.TEXT["ar"]["wrong_code"], body.decode())

    def test_permissions_follow_config(self):
        _, page = self.open()
        for k in ("p_shell", "p_write", "p_input"):
            self.assertIn(pages.TEXT["en"][k], page)
        self.sb.cfg.data["read_only"] = True
        _, page = self.open()
        self.assertIn(pages.TEXT["en"]["p_ro"], page)
        for k in ("p_shell", "p_write", "p_input"):
            self.assertNotIn(pages.TEXT["en"][k], page)

    def test_errors_are_html_pages(self):
        st, hd, body = self.sb.request("GET", "/authorize?client_id=nope&lang=ar")
        self.assertEqual(st, 400)
        self.assertIn("text/html", hd["Content-Type"])
        self.assertIn(pages.TEXT["ar"]["err_title"], body.decode())

    def test_user_text_is_escaped(self):
        st, _, raw = self.sb.request("POST", "/register", body={"client_name": "<img src=x onerror=alert(1)>",
                                                                "redirect_uris": [REDIRECT]})
        cid = json.loads(raw)["client_id"]
        _, ch = pkce()
        q = {"response_type": "code", "client_id": cid, "redirect_uri": REDIRECT, "code_challenge": ch}
        _, _, body = self.sb.request("GET", "/authorize?" + urllib.parse.urlencode(q))
        self.assertNotIn("<img src=x", body.decode())
        self.assertIn("&lt;img", body.decode())


class ShellFolderFilterTests(unittest.TestCase):
    def test_protected_folders_named_in_command_refused(self):
        sec = r"C:\Users\Someone\AppData\Local\Vendor\signing"
        for cmd in [f"Get-ChildItem {sec}", f"gci '{sec.lower()}\\key.txt'", "type C:/Users/Someone/AppData/Local/Vendor//signing/x"]:
            with self.assertRaises(PathDenied, msg=cmd):
                check_command_text(cmd, True, [sec])
        check_command_text("Get-ChildItem C:\\Users\\Someone\\Documents", True, [sec])  # allowed

    def test_server_refuses_command_naming_tool_home(self):
        sb = Sandbox().start()
        try:
            res = sb.call("run_powershell", {"command": f"Get-Content '{sb.cfg_path}'"})
            self.assertTrue(res["isError"])
            self.assertIn("DENIED", result_text(res))
        finally:
            sb.close()


class FindExeTests(unittest.TestCase):
    def test_store_alias_skipped_for_ngrok(self):
        empty = tempfile.mkdtemp()
        try:
            store = r"C:\Users\x\AppData\Local\Microsoft\WindowsApps\ngrok.exe"
            with mock.patch.object(runtime.shutil, "which", return_value=store), \
                    mock.patch.dict(os.environ, {"LOCALAPPDATA": empty, "ProgramFiles": empty,
                                                 "ProgramFiles(x86)": empty}):
                self.assertIsNone(runtime.find_exe("ngrok"))
                cf = store.replace("ngrok", "cloudflared")
                runtime.shutil.which.return_value = cf
                self.assertEqual(runtime.find_exe("cloudflared"), cf)
        finally:
            shutil.rmtree(empty, ignore_errors=True)

    def test_winget_package_found(self):
        base = tempfile.mkdtemp()
        try:
            pkg = os.path.join(base, "Microsoft", "WinGet", "Packages", "Ngrok.Ngrok_Microsoft.Winget.Source_x")
            os.makedirs(pkg)
            exe = os.path.join(pkg, "ngrok.exe")
            open(exe, "w").close()
            with mock.patch.object(runtime.shutil, "which", return_value=None), \
                    mock.patch.dict(os.environ, {"LOCALAPPDATA": base}):
                self.assertEqual(runtime.find_exe("ngrok"), exe)
        finally:
            shutil.rmtree(base, ignore_errors=True)


class FakeRuntime:
    def __init__(self, cfg, screen, on_url, on_code, on_event, on_tunnel):
        self.on_url, self.on_code, self.on_event, self.on_tunnel = on_url, on_code, on_event, on_tunnel
        self.server, self.local_url, self.stopped = None, "http://127.0.0.1:1", False

    def start(self):
        self.on_code("ABCD-EFGH-JKLM")
        self.on_tunnel("connected", "x")
        self.on_url("https://demo.example")
        return self

    def stop(self):
        self.stopped = True

    def restart_tunnel(self, kind=None, options=None):
        self.kind = kind

    def revoke_all(self):
        pass


class WindowTests(unittest.TestCase):
    def make(self, **ui):
        sb = Sandbox(ui=ui)
        w = gui.StatusWindow(sb.cfg, tools_screen, runtime_factory=FakeRuntime)
        w.root.withdraw()
        for _ in range(10):
            w.root.update()
            time.sleep(0.02)
        w._drain()
        return sb, w

    def test_builds_in_both_languages_and_themes(self):
        for lang in ("en", "ar"):
            for th in ("dark", "light"):
                sb, w = self.make(language=lang, theme=th)
                try:
                    self.assertEqual(w.status.cget("text"), i18n.t(lang, "status_connected"))
                    self.assertEqual(w.code_lbl.cget("text"), "ABCD-EFGH-JKLM")
                    self.assertEqual(w.url_lbl.cget("text"), "https://demo.example/mcp")
                    self.assertEqual(w.A, "e" if lang == "ar" else "w")
                    self.assertEqual(w.root.cget("bg"), theme.THEMES[th]["bg"])
                finally:
                    w.close_ui()
                    sb.close()

    def test_toggles_rebuild_and_persist(self):
        sb, w = self.make(language="en", theme="dark")
        try:
            w.toggle_lang()
            w.toggle_theme()
            self.assertEqual((w.lang, w.theme_name), ("ar", "light"))
            self.assertEqual(w.status.cget("text"), i18n.t("ar", "status_connected"))
            self.assertEqual(w.code_lbl.cget("text"), "ABCD-EFGH-JKLM")  # state survives the rebuild
            with open(sb.cfg_path, encoding="utf-8") as f:
                saved = json.load(f)
            self.assertEqual(saved["ui"], {"language": "ar", "theme": "light"})
            self.assertEqual(saved["oauth"]["client_secret"], sb.cfg["oauth"]["client_secret"])  # secrets kept
        finally:
            w.close_ui()
            sb.close()

    def test_copy_and_stop(self):
        sb, w = self.make(language="en", theme="light")
        try:
            w._copy("https://demo.example/mcp", w.copy_url)
            self.assertEqual(w.root.clipboard_get(), "https://demo.example/mcp")
            self.assertEqual(w.copy_url.text, i18n.t("en", "copied"))
            rt = w.rt
            w.stop_and_close()
            self.assertTrue(rt.stopped)
        finally:
            sb.close()


if __name__ == "__main__":
    unittest.main()
