"""One rule set for every way an AI can act: file tools, PowerShell commands and clicks inside programs.

Every action is mapped to the same sensitive categories, so the same approval is required no matter how the
action is attempted:

  delete_permanent   files removed without the Recycle Bin (Remove-Item, del, rd, "Delete permanently" ...)
  external_send      a file or message leaving the PC (mail, upload, POST, "Send", Enter in a chat app ...)
  install            installing or uninstalling software (winget, msiexec, setup.exe, "Install" ...)
  process_stop       stopping a program (Stop-Process, taskkill, "End task" ...)

Detection is pattern based and errs on the side of asking. It cannot understand every possible command; the
limits are documented in docs/LIMITS.md.
"""

import os
import re

SENSITIVE = ("delete_permanent", "external_send", "install", "process_stop")

# ----------------------------------------------------------------- PowerShell ----
_PS_RULES = {
    "delete_permanent": [
        r"\bremove-item\b", r"(^|[\s;|&(])(rm|del|erase|rd|rmdir|ri)\s", r"\bclear-recyclebin\b",
        r"\[(system\.)?io\.(file|directory)\]::delete", r"\bformat-volume\b", r"\bclear-disk\b",
        r"\bremove-partition\b", r"\bcipher\s+/w", r"\.delete\(\)", r"\bsdelete\b",
    ],
    "external_send": [
        r"\bsend-mailmessage\b", r"\bnew-object\s+-comobject\s+outlook\.application\b", r"\.send\(\)",
        r"\binvoke-(webrequest|restmethod)\b[^\n]*-(method\s+(post|put|patch)|infile|body|form)\b",
        r"\b(iwr|irm)\b[^\n]*-(method\s+(post|put|patch)|infile|body|form)\b",
        r"\bcurl(\.exe)?\b[^\n]*\s(-d|--data[\w-]*|-f|--form|-t|--upload-file|-x\s*(post|put))\b",
        r"\b(scp|sftp|ftp|rsync)\b", r"\bnet\.webclient\b[^\n]*upload", r"\.upload(file|data|string)",
        r"\bsend-(mailkitmessage|teamsmessage)\b", r"\bcopy-item\b[^\n]*\\\\[a-z0-9.-]+\\",
        r"\bstart-bitstransfer\b[^\n]*-transfertype\s+upload", r"\bgh\s+(gist|release|issue|pr)\s+create\b",
        r"\bgit\s+push\b",
    ],
    "install": [
        r"\bwinget\s+(install|uninstall|upgrade|remove)\b", r"\bchoco(latey)?\s+(install|uninstall|upgrade)\b",
        r"\bscoop\s+(install|uninstall)\b", r"\bmsiexec\b", r"\binstall-(package|module|script)\b",
        r"\buninstall-(package|module)\b", r"\badd-appx(package|provisionedpackage)\b", r"\bremove-appxpackage\b",
        r"\b(setup|install(er)?)[\w.-]*\.(exe|msi)\b", r"\.msi\b", r"\bpip3?\s+install\b", r"\bnpm\s+(i|install)\s+-g\b",
        r"\bdism\b[^\n]*/(add|enable)-", r"\benable-windowsoptionalfeature\b", r"\bset-executionpolicy\b",
    ],
    "process_stop": [
        r"\bstop-process\b", r"\b(spps|kill)\b\s", r"\btaskkill\b", r"\bstop-service\b", r"\brestart-service\b",
        r"\bstop-computer\b", r"\brestart-computer\b", r"\bshutdown(\.exe)?\s", r"\blogoff\b", r"\.kill\(\)",
    ],
}
_PS_RE = {k: re.compile("|".join(v), re.I) for k, v in _PS_RULES.items()}


def classify_command(command):
    """Sensitive categories a PowerShell command touches, with the matching text for the approval preview."""
    found = {}
    for cat, rx in _PS_RE.items():
        m = rx.search(command or "")
        if m:
            found[cat] = m.group(0).strip()
    return found


# ------------------------------------------------------- clicks inside programs ----
_UI_RULES = {
    "delete_permanent": [r"permanently", r"\bshift\s*\+\s*delete\b", r"empty (the )?recycle bin",
                         r"حذف نهائي", r"حذف بشكل دائم", r"إفراغ سلة", r"افراغ سلة"],
    "external_send": [r"^\s*send\b", r"\bsend (now|message|email|mail|file)\b", r"\bpost\b", r"\bshare\b", r"\bupload\b",
                      r"\bpublish\b", r"\breply( all)?\b", r"\bforward\b", r"\bsubmit\b", r"\btweet\b",
                      r"إرسال", r"ارسال", r"\bأرسل\b", r"\bارسل\b", r"\bنشر\b", r"\bمشاركة\b", r"\bرفع\b", r"\bرد\b",
                      r"إعادة توجيه"],
    "install": [r"\binstall\b", r"\buninstall\b", r"\bget\b$", r"\bupdate (now|and restart)\b", r"تثبيت", r"إلغاء التثبيت"],
    "process_stop": [r"\bend task\b", r"\bend process\b", r"\bkill\b", r"\bforce quit\b", r"\brestart\b", r"\bshut ?down\b",
                     r"إنهاء المهمة", r"إنهاء العملية", r"إيقاف التشغيل", r"إعادة التشغيل"],
}
_UI_RE = {k: re.compile("|".join(v), re.I) for k, v in _UI_RULES.items()}

# Programs where pressing Enter usually SENDS a message.
MESSAGING_APPS = {"outlook.exe", "olk.exe", "thunderbird.exe", "whatsapp.exe", "whatsapp.root.exe", "telegram.exe",
                  "slack.exe", "teams.exe", "ms-teams.exe", "discord.exe", "signal.exe", "skype.exe", "zoom.exe",
                  "mailspring.exe", "hxoutlook.exe", "messenger.exe", "viber.exe", "line.exe", "element.exe"}


def classify_ui(element_name, control_type="", process=""):
    """Sensitive categories for clicking a control with this name (any language we know)."""
    name = (element_name or "").strip()
    found = {}
    if not name:
        return found
    for cat, rx in _UI_RE.items():
        m = rx.search(name)
        if m:
            found[cat] = name
    if "delete_permanent" not in found and re.search(r"^\s*(delete|حذف|remove|إزالة)\b", name, re.I):
        # A plain "Delete" button: we cannot know whether it is recoverable, so ask as for a permanent delete.
        found["delete_permanent"] = name
    if (process or "").lower() == "taskmgr.exe" and re.search(r"end|إنهاء", name, re.I):
        found["process_stop"] = name
    return found


def enter_sends(process, keys_or_text):
    """True when Enter is pressed in a messaging app (that usually sends a message)."""
    if (process or "").lower() not in MESSAGING_APPS:
        return False
    s = (keys_or_text or "").lower()
    return s.endswith("\n") or s.strip() in ("enter", "return", "ctrl+enter", "alt+s", "ctrl+return")


# ------------------------------------------------------------------ launching ----
def classify_launch(target, arguments=""):
    t = f"{target} {arguments}".lower()
    found = {}
    if re.search(r"(^|\\|/)(setup|install(er)?|uninstall)[\w.-]*\.(exe|msi)\b|\.msi\b|\bmsiexec\b|\bwinget\b|\bchoco\b|"
                 r"ms-windows-store:|appinstaller", t):
        found["install"] = target
    if re.search(r"\btaskkill\b", t):
        found["process_stop"] = target
    if re.search(r"^mailto:", (target or "").lower()):
        found["external_send"] = target
    return found


# ------------------------------------------------------------- tool categories ----
READ_TOOLS = {"server_info", "read_file", "list_directory", "search_files", "get_file_info", "list_processes",
              "take_screenshot", "list_windows", "ui_inspect", "system_info", "what_is_at"}
INPUT_TOOLS = {"mouse_click", "mouse_move", "mouse_scroll", "mouse_drag", "type_text", "press_keys", "input_sequence",
               "focus_window", "window_action", "ui_action", "clipboard_set"}
FILE_TOOLS = {"write_file", "file_batch", "delete_path", "make_directory"}
LAUNCH_TOOLS = {"launch_app", "open_url"}


def category(tool):
    if tool in READ_TOOLS:
        return "read"
    if tool == "clipboard_get":
        return "clipboard_read"
    if tool in INPUT_TOOLS:
        return "input"
    if tool in FILE_TOOLS:
        return "files"
    if tool in LAUNCH_TOOLS:
        return "launch"
    if tool == "run_powershell":
        return "shell"
    if tool == "kill_process":
        return "process"
    return "other"


def in_folders(path, folders):
    p = os.path.normcase(os.path.normpath(path))
    for f in folders:
        f = os.path.normcase(os.path.normpath(f))
        if p == f or p.startswith(f.rstrip("\\") + "\\"):
            return True
    return False
