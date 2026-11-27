"""run_powershell: run a PowerShell command with a timeout and an output cap.

Security notes (also in README-AR.md):
* The working folder must be inside the allowed folders.
* Environment variables whose NAMES look like secrets are removed from the
  child process, so API keys in the environment are not visible to commands.
* A best-effort filter refuses commands that mention protected names
  (.ssh, .codex, .claude, .env, keystore, ...). A shell can still reach any
  file the Windows user can, so this filter is NOT a security boundary. Use
  read-only mode or `enable_shell: false` when that matters.
"""

import base64
import fnmatch
import os
import re
import subprocess
import threading
import time

from .pathpolicy import PathDenied

# Words a command may not contain (case-insensitive) when the filter is on.
_PROTECTED_COMMAND_PATTERNS = [
    r"\.ssh\b", r"\.codex\b", r"\.claude\b", r"\.gemini\b", r"\.cursor\b", r"\.codeium\b",
    r"\.gnupg\b", r"\.aws\b", r"\.azure\b",
    r"(?<![$\w:])\.env\b", r"keystore", r"\.jks\b", r"\.p12\b", r"\.pfx\b", r"\.pem\b",
    r"\.kdbx\b", r"\.ppk\b", r"id_rsa", r"id_ed25519", r"id_ecdsa", r"key\.properties",
    r"login data", r"\\credentials\b", r"\\vault\b", r"cmdkey", r"Get-StoredCredential",
    r"ConvertFrom-SecureString", r"\bvaultcmd\b", r"\bmimikatz\b", r"\bsekurlsa\b",
    r"\.git-credentials", r"\\protect\\",
]
_PROTECTED_RE = re.compile("|".join(_PROTECTED_COMMAND_PATTERNS), re.I)


def scrubbed_env(patterns):
    env = {}
    for k, v in os.environ.items():
        up = k.upper()
        if any(fnmatch.fnmatchcase(up, p.upper()) for p in patterns):
            continue
        env[k] = v
    env["PCC_SANDBOX"] = "1"
    return env


def check_command_text(command, enabled=True, protected_paths=()):
    """Refuse commands that name a protected file type or a protected folder (best effort).

    protected_paths: the configured protected folders plus this tool's own folder.
    """
    if not enabled:
        return
    m = _PROTECTED_RE.search(command)
    if m:
        raise PathDenied(f"command mentions a protected name ('{m.group(0)}'); refused")
    flat = re.sub(r"[\\/]+", r"\\", command.lower())
    for p in protected_paths:
        p = os.path.normpath(p).lower()
        if len(p) > 3 and p in flat:
            raise PathDenied("command mentions a protected folder; refused")


def _kill_tree(pid):
    subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


class _Reader(threading.Thread):
    def __init__(self, stream, cap):
        super().__init__(daemon=True)
        self.stream, self.cap = stream, cap
        self.chunks, self.size, self.dropped = [], 0, 0

    def run(self):
        while True:
            b = self.stream.read(8192)
            if not b:
                break
            room = self.cap - self.size
            if room > 0:
                self.chunks.append(b[:room])
                self.size += min(len(b), room)
            self.dropped += max(0, len(b) - max(room, 0))

    def text(self):
        return b"".join(self.chunks).decode("utf-8", "replace")


def run_powershell(command, cwd, timeout_sec, max_output_chars, scrub_patterns, filter_on=True,
                   protected_paths=()):
    check_command_text(command, filter_on, protected_paths)
    # Force UTF-8 output so Arabic text survives.
    prologue = ("$ErrorActionPreference='Continue';"
                "[Console]::OutputEncoding=[Text.Encoding]::UTF8;$OutputEncoding=[Text.Encoding]::UTF8;"
                "$ProgressPreference='SilentlyContinue';")
    script = prologue + "\n" + command
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    args = ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive",
            "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded]
    cap_bytes = max_output_chars * 4
    t0 = time.time()
    proc = subprocess.Popen(args, cwd=cwd, env=scrubbed_env(scrub_patterns),
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out_r, err_r = _Reader(proc.stdout, cap_bytes), _Reader(proc.stderr, cap_bytes)
    out_r.start(); err_r.start()
    timed_out = False
    try:
        proc.wait(timeout=timeout_sec)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_tree(proc.pid)
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass
    out_r.join(5); err_r.join(5)
    for s in (proc.stdout, proc.stderr):
        try:
            s.close()
        except OSError:
            pass
    stdout, stderr = out_r.text(), err_r.text()
    truncated = bool(out_r.dropped or err_r.dropped)
    if len(stdout) > max_output_chars:
        stdout, truncated = stdout[:max_output_chars], True
    if len(stderr) > max_output_chars // 4:
        stderr, truncated = stderr[: max_output_chars // 4], True
    return {
        "exit_code": None if timed_out else proc.returncode,
        "timed_out": timed_out,
        "truncated": truncated,
        "duration_sec": round(time.time() - t0, 2),
        "stdout": stdout,
        "stderr": stderr,
    }
