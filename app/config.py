"""Configuration: load, create and validate the local settings file.

Secrets (client secret, local API token) live only in the config file that
`pcctl.py init` generates. Nothing secret is written in the code.
"""

import json
import os
import secrets

TOOL_HOME = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CONFIG_PATH = os.path.join(TOOL_HOME, "config", "config.json")

USER_HOME = os.path.expanduser("~")

# Default protected names. A path is refused when ANY component matches one of
# these (case-insensitive, fnmatch patterns). Users can add more, but the
# built-in list below is always enforced in addition to the config.
BUILTIN_DENIED_NAMES = [
    ".ssh", ".codex", ".claude", ".gnupg", ".aws", ".azure", ".kube",
    ".docker", ".cloudflared", ".ngrok2", ".gemini", ".cursor", ".codeium", ".copilot", ".git-credentials", ".netrc", "_netrc", ".npmrc", ".pypirc",
    ".env", ".env.*", "*.env",
    "*.keystore", "*.jks", "*.p12", "*.pfx", "*.pem", "*.key", "*.ppk",
    "*.kdbx", "*.keychain", "keystore*", "id_rsa*", "id_dsa*", "id_ecdsa*",
    "id_ed25519*", "credentials", "credentials.*", "*credentials*.json",
    "secrets", "secrets.*", "*.secret", "*.secrets", "key.properties",
    "local.properties", "google-services.json", "GoogleService-Info.plist",
    "Login Data", "Cookies", "Web Data", "logins.json", "key4.db", "cert9.db",
    "*.ovpn", "wallet.dat",
]

# Default protected folders (absolute). The tool's own folder is always added at
# load time, so no AI client can ever read the config secrets or edit the audit log.
def _default_denied_paths():
    local = os.environ.get("LOCALAPPDATA", os.path.join(USER_HOME, "AppData", "Local"))
    roaming = os.environ.get("APPDATA", os.path.join(USER_HOME, "AppData", "Roaming"))
    return [
        os.path.join(local, "Microsoft", "Credentials"),
        os.path.join(roaming, "Microsoft", "Credentials"),
        os.path.join(roaming, "Microsoft", "Protect"),
        os.path.join(local, "Microsoft", "Vault"),
        os.path.join(local, "Google", "Chrome", "User Data"),
        os.path.join(local, "Microsoft", "Edge", "User Data"),
        os.path.join(local, "BraveSoftware"),
        os.path.join(roaming, "Mozilla", "Firefox", "Profiles"),
        os.path.join(roaming, "gh"),
        os.path.join(local, "ngrok"),
        os.path.join(USER_HOME, ".config"),
        os.path.join(USER_HOME, ".claude-mem"),
        os.path.join(local, "Claude-Data"),
        os.path.join(roaming, "Claude"),
        os.path.join(roaming, "ChatGPT"),
    ]


def default_config():
    return {
        "host": "127.0.0.1",
        "port": 8765,
        "public_url": "",
        "tunnel": "none",
        "tunnel_options": {
            "cloudflared_path": "cloudflared",
            "cloudflare_tunnel_name": "",
            "ngrok_path": "ngrok",
            "ngrok_domain": "",
        },
        "read_only": False,
        "enable_shell": True,
        "enable_input": True,
        "enable_screenshot": True,
        "allowed_roots": [
            os.path.join(USER_HOME, "Documents"),
            os.path.join(USER_HOME, "Desktop"),
            os.path.join(USER_HOME, "Downloads"),
        ],
        "denied_paths": _default_denied_paths(),
        "denied_names": [],
        "shell": {
            "default_timeout_sec": 60,
            "max_timeout_sec": 600,
            "max_output_chars": 60000,
            "scrub_env_patterns": ["*KEY*", "*TOKEN*", "*SECRET*", "*PASSWORD*",
                                    "*PASSWD*", "*CREDENTIAL*", "*AUTH*", "*COOKIE*",
                                    "*SESSION*", "*PRIVATE*"],
            "block_protected_names_in_command": True,
        },
        "files": {
            "max_read_bytes": 4 * 1024 * 1024,
            "max_write_bytes": 8 * 1024 * 1024,
            "max_search_files": 20000,
        },
        "protected_process_names": [
            "system", "idle", "registry", "smss.exe", "csrss.exe", "wininit.exe",
            "winlogon.exe", "services.exe", "lsass.exe", "lsaiso.exe",
            "svchost.exe", "dwm.exe", "fontdrvhost.exe", "memcompression",
            "msmpeng.exe", "securityhealthservice.exe", "cloudflared.exe",
            "ngrok.exe",
        ],
        "oauth": {
            "client_id": "",
            "client_secret": "",
            "allow_dynamic_registration": True,
            "allowed_redirect_uri_prefixes": [
                "https://chatgpt.com/",
                "https://chat.openai.com/",
                "https://platform.openai.com/",
            ],
            "allow_loopback_redirects": True,
            "access_token_ttl_sec": 3600,
            "refresh_token_ttl_sec": 30 * 24 * 3600,
            "approval_max_failures": 5,
        },
        "local_api_token": "",
        "audit": {
            "log_dir": "",
            "max_arg_chars": 2000,
        },
        "max_request_bytes": 12 * 1024 * 1024,
        "ui": {"language": "auto", "theme": "auto"},
        "panic_hotkey": "ctrl+alt+shift+f12",
        "keep_awake_while_control": True,
        "approval_timeout_sec": 90,
        "show_control_border": True,
        "classify_clicks": True,
    }


def _merge(base, override):
    out = dict(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def new_secret(nbytes=48):
    return secrets.token_urlsafe(nbytes)


def init_config(path=DEFAULT_CONFIG_PATH, overrides=None, force=False):
    """Create a config file with fresh random secrets. Returns the config."""
    if os.path.exists(path) and not force:
        raise FileExistsError(path)
    cfg = _merge(default_config(), overrides or {})
    if not cfg["oauth"].get("client_id"):
        cfg["oauth"]["client_id"] = "pcc-" + secrets.token_hex(12)
    if not cfg["oauth"].get("client_secret"):
        cfg["oauth"]["client_secret"] = new_secret(48)
    if not cfg.get("local_api_token"):
        cfg["local_api_token"] = new_secret(48)
    save_config(cfg, path)
    return cfg


def save_config(cfg, path=DEFAULT_CONFIG_PATH):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


class Config:
    """Validated runtime view of the settings file."""

    def __init__(self, data, path=None, home=None):
        self.path = path
        self.data = _merge(default_config(), data)
        self.home = os.path.abspath(home or (os.path.dirname(os.path.dirname(path)) if path else TOOL_HOME))
        d = self.data
        if d["host"] not in ("127.0.0.1", "::1", "localhost"):
            raise ValueError("host must be a loopback address (127.0.0.1); expose it with a tunnel")
        if d["tunnel"] not in ("none", "cloudflare-quick", "cloudflare-named", "ngrok"):
            raise ValueError("tunnel must be one of none, cloudflare-quick, cloudflare-named, ngrok")
        if not d["oauth"].get("client_secret") or len(d["oauth"]["client_secret"]) < 32:
            raise ValueError("oauth.client_secret missing or too short; run pcctl.py init")
        if d.get("local_api_token") and len(d["local_api_token"]) < 32:
            raise ValueError("local_api_token too short (min 32 chars)")
        self.state_dir = os.path.join(self.home, "state")
        self.log_dir = d["audit"].get("log_dir") or os.path.join(self.home, "logs")
        os.makedirs(self.state_dir, exist_ok=True)
        os.makedirs(self.log_dir, exist_ok=True)

    def __getitem__(self, k):
        return self.data[k]

    def get(self, k, default=None):
        return self.data.get(k, default)

    @property
    def read_only(self):
        return bool(self.data["read_only"])

    def denied_paths(self):
        paths = list(self.data.get("denied_paths") or [])
        paths.append(self.home)  # the tool's own folder: config, tokens, audit log
        if self.path:
            paths.append(os.path.dirname(self.path))
        paths.append(self.log_dir)
        paths.append(self.state_dir)
        return paths

    def denied_names(self):
        return BUILTIN_DENIED_NAMES + list(self.data.get("denied_names") or [])


def load_config(path=DEFAULT_CONFIG_PATH, home=None):
    with open(path, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    return Config(data, path=path, home=home)
