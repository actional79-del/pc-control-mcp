"""Ready-to-paste setup for each AI app.

Two ways in:
* remote (web and mobile apps: ChatGPT, Claude): the public HTTPS tunnel URL + OAuth + your approval code;
* local (desktop and command-line apps): the app starts `pcctl.py stdio` itself — no network, no token.
Any other MCP client can use either; `pcctl.py client add NAME` creates a named token for plain HTTP clients.
"""

import json
import os
import sys

HOME = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PCCTL = os.path.join(HOME, "pcctl.py")
SERVER_KEY = "pc-control"


def python_exe():
    """python.exe (console), never pythonw.exe: stdio needs real standard streams."""
    exe = sys.executable or "python"
    d, base = os.path.split(exe)
    if base.lower() == "pythonw.exe" and os.path.exists(os.path.join(d, "python.exe")):
        return os.path.join(d, "python.exe")
    return exe


def stdio_args(name, read_only):
    args = [PCCTL, "stdio", "--name", name]
    if read_only:
        args.append("--read-only")
    return args


def _json(obj):
    return json.dumps(obj, indent=2, ensure_ascii=False)


def _mcp_servers(name, ro, key="mcpServers", extra=None):
    entry = {"command": python_exe(), "args": stdio_args(name, ro)}
    entry.update(extra or {})
    return _json({key: {SERVER_KEY: entry}})


def _toml_str(s):
    return "'" + s.replace("'", "") + "'"  # TOML literal string: backslashes stay as they are


TEXT = {
    "en": {
        "remote": "Web & mobile", "local": "Desktop & CLI",
        "chatgpt": ["Settings → Apps & Connectors → Advanced settings → turn on Developer mode.",
                    "Apps & Connectors → Create. Paste the URL, choose OAuth.",
                    "Optional: paste Client ID and Client Secret into the advanced OAuth fields.",
                    "Approve on the page that opens with the approval code from this window."],
        "claude": ["Claude (web, desktop or mobile): Settings → Connectors → Add custom connector.",
                   "Paste the URL. Leave OAuth on automatic, or use Client ID / Secret under Advanced.",
                   "Press Connect and approve with the approval code from this window.",
                   "Works on claude.ai, Claude Desktop and the mobile apps once added."],
        "claude-code": ["Run this once in PowerShell. Claude Code starts the server itself (no tunnel).",
                        "Check with: claude mcp list"],
        "claude-desktop": ["Claude Desktop → Settings → Developer → Edit Config, merge this into claude_desktop_config.json.",
                           "Restart Claude Desktop. This local link needs no tunnel."],
        "gemini-cli": ["Add this to %USERPROFILE%\\.gemini\\settings.json (merge with what is there).",
                       "Restart Gemini CLI; check with /mcp."],
        "cursor": ["Cursor → Settings → MCP → Add new global MCP server, or edit %USERPROFILE%\\.cursor\\mcp.json."],
        "vscode": ["VS Code (Copilot agent mode): Command Palette → MCP: Open User Configuration, add this.",
                   "Then start the server from the MCP view or the chat tools menu."],
        "codex": ["Add this to %USERPROFILE%\\.codex\\config.toml, then restart Codex."],
        "windsurf": ["Windsurf → Settings → Cascade → MCP servers → View raw config (mcp_config.json), merge this."],
        "lmstudio": ["LM Studio → Program → Install → Edit mcp.json, merge this."],
        "other": ["Any MCP client: start the command below over stdio,",
                  "or use HTTP at the local URL with a named token: python pcctl.py client add \"My app\"",
                  "(add --read-only to limit it). Legacy SSE clients: use /sse instead of /mcp."],
        "need_tunnel": "Needs the tunnel (green status).",
        "no_tunnel": "Local — no tunnel needed.",
    },
    "ar": {
        "remote": "الويب والجوال", "local": "سطح المكتب وسطر الأوامر",
        "chatgpt": ["الإعدادات ← التطبيقات والموصّلات ← إعدادات متقدمة ← فعّل وضع المطوّر.",
                    "التطبيقات والموصّلات ← إنشاء. الصق الرابط واختر OAuth.",
                    "اختياري: الصق Client ID وClient Secret في حقول OAuth المتقدمة.",
                    "وافق في الصفحة التي تُفتح بكتابة رمز الموافقة من هذه النافذة."],
        "claude": ["في Claude (الويب أو سطح المكتب أو الجوال): الإعدادات ← الموصّلات ← إضافة موصّل مخصص.",
                   "الصق الرابط. اترك OAuth تلقائيًا، أو استخدم Client ID وSecret من الخيارات المتقدمة.",
                   "اضغط اتصال، ووافق برمز الموافقة من هذه النافذة.",
                   "بعد إضافته يعمل في claude.ai وClaude Desktop وتطبيقات الجوال."],
        "claude-code": ["نفّذ هذا مرة واحدة في PowerShell. يشغّل Claude Code الخادم بنفسه دون نفق.",
                        "للتحقق: claude mcp list"],
        "claude-desktop": ["في Claude Desktop: الإعدادات ← المطوّر ← تعديل الإعدادات، وادمج هذا في claude_desktop_config.json.",
                           "أعد تشغيل Claude Desktop. هذا الربط المحلي لا يحتاج نفقًا."],
        "gemini-cli": ["أضف هذا إلى %USERPROFILE%\\.gemini\\settings.json مع دمجه بما فيه.",
                       "أعد تشغيل Gemini CLI، وتحقق بالأمر ‎/mcp."],
        "cursor": ["في Cursor: الإعدادات ← MCP ← إضافة خادم عام، أو عدّل %USERPROFILE%\\.cursor\\mcp.json."],
        "vscode": ["في VS Code (وضع وكيل Copilot): لوحة الأوامر ← MCP: Open User Configuration، وأضف هذا.",
                   "ثم شغّل الخادم من عرض MCP أو من قائمة أدوات المحادثة."],
        "codex": ["أضف هذا إلى %USERPROFILE%\\.codex\\config.toml، ثم أعد تشغيل Codex."],
        "windsurf": ["في Windsurf: الإعدادات ← Cascade ← خوادم MCP ← عرض الإعدادات الخام (mcp_config.json)، وادمج هذا."],
        "lmstudio": ["في LM Studio: Program ← Install ← Edit mcp.json، وادمج هذا."],
        "other": ["أي عميل MCP: شغّل الأمر التالي عبر stdio،",
                  "أو استخدم HTTP على الرابط المحلي برمز مسمّى: python pcctl.py client add \"My app\"",
                  "(أضف ‎--read-only لتقييده). وعملاء SSE القديمة: استخدم ‎/sse بدل ‎/mcp."],
        "need_tunnel": "يحتاج النفق (الحالة الخضراء).",
        "no_tunnel": "محلي، لا يحتاج نفقًا.",
    },
}

APPS = [  # id, display name, kind
    ("chatgpt", "ChatGPT", "remote"),
    ("claude", "Claude", "remote"),
    ("claude-code", "Claude Code", "local"),
    ("claude-desktop", "Claude Desktop", "local"),
    ("gemini-cli", "Gemini CLI", "local"),
    ("cursor", "Cursor", "local"),
    ("vscode", "VS Code · Copilot", "local"),
    ("codex", "Codex CLI", "local"),
    ("windsurf", "Windsurf", "local"),
    ("lmstudio", "LM Studio", "local"),
    ("other", "Other MCP clients", "local"),
]


def snippet(app_id, name, ro, public_url="", local_url="http://127.0.0.1:8765"):
    if app_id in ("chatgpt", "claude"):
        return (public_url + "/mcp") if public_url else ""
    if app_id == "claude-code":
        args = " ".join(f'"{a}"' if " " in a or "\\" in a else a for a in stdio_args(name, ro))
        return f'claude mcp add {SERVER_KEY} --scope user -- "{python_exe()}" {args}'
    if app_id == "vscode":
        return _json({"servers": {SERVER_KEY: {"type": "stdio", "command": python_exe(),
                                               "args": stdio_args(name, ro)}}})
    if app_id == "codex":
        args = ", ".join(_toml_str(a) for a in stdio_args(name, ro))
        return f"[mcp_servers.{SERVER_KEY}]\ncommand = {_toml_str(python_exe())}\nargs = [{args}]"
    if app_id == "other":
        return (f'"{python_exe()}" "{PCCTL}" stdio --name "{name}"' + (" --read-only" if ro else "")
                + f"\n\nHTTP: {local_url}/mcp   (Authorization: Bearer <token from: pcctl.py client add>)"
                + f"\nSSE:  {local_url}/sse")
    return _mcp_servers(name, ro)


def build(lang="en", read_only=False, public_url="", local_url="http://127.0.0.1:8765"):
    t = TEXT.get(lang, TEXT["en"])
    out = []
    for app_id, display, kind in APPS:
        out.append({
            "id": app_id, "name": display, "kind": kind, "group": t[kind],
            "steps": t[app_id], "note": t["need_tunnel"] if kind == "remote" else t["no_tunnel"],
            "snippet": snippet(app_id, display, read_only, public_url, local_url),
            "language": "shell" if app_id in ("claude-code", "other") else
                        "toml" if app_id == "codex" else "url" if kind == "remote" else "json",
        })
    return out
