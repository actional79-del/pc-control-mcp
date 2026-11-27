import os
import subprocess
import unittest

from helpers import Sandbox
from app.pathpolicy import PathDenied, PathPolicy


class PathPolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sb = Sandbox()
        cls.p = PathPolicy.from_config(cls.sb.cfg)
        a = cls.sb.allowed
        os.makedirs(os.path.join(a, "proj", "sub"))
        with open(os.path.join(a, "proj", "ok.txt"), "w") as f:
            f.write("ok")

    @classmethod
    def tearDownClass(cls):
        cls.sb.close()

    def ok(self, path):
        return self.p.resolve(path)

    def denied(self, path):
        with self.assertRaises(PathDenied, msg=path):
            self.p.resolve(path)

    def test_allowed_inside_root(self):
        self.assertTrue(self.ok(os.path.join(self.sb.allowed, "proj", "ok.txt")).endswith("ok.txt"))
        self.ok(os.path.join(self.sb.allowed, "proj", "new-file.txt"))  # not yet existing
        self.ok(self.sb.allowed.replace("\\", "/") + "/proj")  # forward slashes
        self.ok(self.sb.allowed.upper())  # case-insensitive

    def test_outside_root_denied(self):
        self.denied(os.path.join(self.sb.outside, "x.txt"))
        self.denied("C:\\Windows\\System32\\drivers\\etc\\hosts")

    def test_traversal_denied(self):
        self.denied(os.path.join(self.sb.allowed, "proj", "..", "..", "outside", "x.txt"))
        self.denied(self.sb.allowed + "\\..\\secret")

    def test_prefix_trick_denied(self):
        # "allowed-evil" starts with the same text as "allowed" but is another folder
        self.denied(self.sb.allowed + "-evil\\x.txt")

    def test_protected_names(self):
        a = self.sb.allowed
        for rel in [".ssh\\id_rsa", ".codex\\auth.json", ".claude\\settings.json", "proj\\.env",
                    "proj\\.env.local", "proj\\prod.env", "release.keystore", "upload.jks", "cert.p12",
                    "cert.pfx", "server.pem", "my.key", "id_ed25519", "passwords.kdbx", "proj\\.SSH\\x",
                    ".ssh", "proj\\key.properties", "proj\\.env.", ".ssh ", ".git-credentials",
                    "Google\\Chrome\\Login Data", ".aws\\credentials", ".gnupg\\x"]:
            self.denied(os.path.join(a, rel))

    def test_protected_folders(self):
        self.denied(os.path.join(self.sb.secret, "anything.txt"))
        self.denied(os.path.join(self.sb.home, "config", "config.json"))  # tool's own secrets
        self.denied(os.path.join(self.sb.home, "logs", "audit.jsonl"))

    def test_real_user_secret_dirs_denied(self):
        home = os.path.expanduser("~")
        from app import config as c
        pol = PathPolicy([home], c._default_denied_paths() + [c.TOOL_HOME], c.BUILTIN_DENIED_NAMES)
        for rel in [".ssh\\id_rsa", ".codex\\auth.json", ".claude\\.credentials.json",
                    "AppData\\Roaming\\Microsoft\\Protect\\x", ".cloudflared\\cert.pem",
                    "AppData\\Local\\ngrok\\ngrok.yml"]:
            with self.assertRaises(PathDenied):
                pol.resolve(os.path.join(home, rel))
        # the tool's own config (secrets) wherever the tool is installed
        if os.path.normcase(c.TOOL_HOME).startswith(os.path.normcase(home)):
            with self.assertRaises(PathDenied):
                pol.resolve(os.path.join(c.TOOL_HOME, "config", "config.json"))

    def test_bad_forms_denied(self):
        for raw in ["", "relative\\path.txt", "\\\\server\\share\\x", "\\\\?\\C:\\x", "\\\\.\\PhysicalDrive0",
                    self.sb.allowed + "\\ok.txt:secret", self.sb.allowed + "\\PROGRA~1\\x", "x\x00y"]:
            with self.assertRaises(PathDenied, msg=repr(raw)):
                self.p.resolve(raw)

    def test_junction_to_protected_denied(self):
        link = os.path.join(self.sb.allowed, "sneaky")
        r = subprocess.run(["cmd", "/c", "mklink", "/J", link, self.sb.secret], capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.denied(os.path.join(link, "x.txt"))
        link2 = os.path.join(self.sb.allowed, "sneaky2")
        subprocess.run(["cmd", "/c", "mklink", "/J", link2, self.sb.outside], capture_output=True, check=True)
        self.denied(os.path.join(link2, "x.txt"))
        self.assertTrue(self.p.entry_hidden(link))


if __name__ == "__main__":
    unittest.main()
