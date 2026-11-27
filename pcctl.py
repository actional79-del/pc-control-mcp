"""PC Control MCP — command line.

  python pcctl.py init                  create config/config.json with new random secrets
  python pcctl.py gui [--read-only]     status window: link, approval code, activity, STOP button
  python pcctl.py start [--read-only]   same, in a console window
  python pcctl.py stop [--revoke]       stop the server and the tunnel immediately
  python pcctl.py status                is it running? which URL?
  python pcctl.py credentials           print Client ID / Client Secret to paste into ChatGPT
  python pcctl.py revoke                revoke every token ChatGPT holds (forces re-approval)
  python pcctl.py rotate-secret         new client secret + new local API token (+ revoke)
  python pcctl.py tunnel <none|cloudflare-quick|cloudflare-named|ngrok> [--name N] [--domain D]
  python pcctl.py read-only <on|off>
  python pcctl.py add-root <folder>     allow another folder
  python pcctl.py remove-root <folder>
  python pcctl.py stdio [--name N] [--read-only]      MCP over stdio (started by desktop AI apps)
  python pcctl.py connect <app> [--read-only]          print setup for chatgpt, claude, claude-code,
                                                       claude-desktop, gemini-cli, cursor, vscode, codex, ...
  python pcctl.py client add <name> [--read-only]     named HTTP token for another MCP client (shown once)
  python pcctl.py client list | client remove <name>
"""

import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from app import config as config_mod  # noqa: E402
from app import VERSION  # noqa: E402

CFG_PATH = config_mod.DEFAULT_CONFIG_PATH
STATE = os.path.join(HERE, "state")
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _load():
    if not os.path.exists(CFG_PATH):
        sys.exit("لا يوجد ملف إعدادات. شغّل أولًا:  python pcctl.py init")
    return config_mod.load_config(CFG_PATH)


def _raw():
    with open(CFG_PATH, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def _pid_alive(pid, names):
    from app import tools_proc
    for p in tools_proc._snapshot():
        if p["pid"] == pid:
            return any(n in p["name"].lower() for n in names)
    return False


def _read_pid(name):
    try:
        with open(os.path.join(STATE, name)) as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return None


# ------------------------------------------------------------------ init ----
def cmd_init(a):
    if os.path.exists(CFG_PATH) and not a.force:
        print("ملف الإعدادات موجود مسبقًا:", CFG_PATH)
        return
    config_mod.init_config(CFG_PATH, force=a.force)
    print("تم إنشاء الإعدادات بأسرار عشوائية جديدة:", CFG_PATH)
    print("الأسرار محفوظة في هذا الملف فقط. لعرض بيانات الربط:  python pcctl.py credentials")


def cmd_credentials(a):
    cfg = _load()
    o = cfg["oauth"]
    print("انسخ هذه القيم إلى ChatGPT (Settings > Connectors > Create > Authentication: OAuth):")
    print("  Client ID     :", o["client_id"])
    print("  Client Secret :", o["client_secret"])
    url = _public_url(cfg)
    print("  MCP Server URL:", (url + "/mcp") if url else "(شغّل الأداة مع النفق أولًا لمعرفة الرابط)")
    print("لا تشارك هذه القيم مع أحد. لتغييرها:  python pcctl.py rotate-secret")


def _public_url(cfg):
    if cfg.get("public_url"):
        return cfg["public_url"].rstrip("/")
    try:
        with open(os.path.join(STATE, "public_url.txt"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


# ----------------------------------------------------------------- start ----
def _already_running():
    old = _read_pid("server.pid")
    return old if (old and old != os.getpid() and _pid_alive(old, ("python",))) else None


def cmd_start(a):
    """Console mode: same runtime as the status window, output printed here."""
    cfg = _load()
    if a.read_only:
        cfg.data["read_only"] = True
    old = _already_running()
    if old:
        sys.exit(f"الخادم يعمل مسبقًا (PID {old}). أوقفه أولًا بـ  python pcctl.py stop")
    from app import tools_screen
    from app.runtime import Runtime
    tools_screen.make_dpi_aware()
    bar = "=" * 60

    def on_url(u):
        print(f"\n{bar}\n  MCP URL:  {u}/mcp\n{bar}\n", flush=True)

    def on_code(c):
        print(f"\n{bar}\n  APPROVAL CODE:  {c}\n{bar}\n", flush=True)

    def on_tunnel(state, detail):
        print(f"[tunnel] {state}: {detail}", flush=True)

    def on_event(rec):
        if rec.get("event") == "tool.call":
            print(f"[call] {rec.get('tool')} -> {rec.get('status')} {rec.get('detail', '')[:120]}", flush=True)

    rt = Runtime(cfg, tools_screen, on_url=on_url, on_code=on_code, on_event=on_event, on_tunnel=on_tunnel).start()
    mode = "READ-ONLY" if cfg.read_only else "FULL"
    print(f"PC Control MCP {VERSION} on {rt.local_url}/mcp  mode={mode}  (Ctrl+C or the STOP shortcut stops it)",
          flush=True)
    try:
        while rt.thread.is_alive():
            rt.thread.join(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        rt.stop()


def cmd_gui(a):
    """Status window (what the desktop shortcut opens)."""
    import tkinter.messagebox as mb
    if not os.path.exists(CFG_PATH):
        config_mod.init_config(CFG_PATH)
    old = _already_running()
    if old:
        # already running (maybe without its window): ask it to show the window
        req = os.path.join(STATE, "ui.open.request")
        with open(req, "w") as f:
            f.write(str(time.time()))
        for _ in range(30):
            time.sleep(0.2)
            if not os.path.exists(req):
                return
        os.remove(req)
        mb.showinfo("PC Control MCP", f"الخادم يعمل مسبقًا (PID {old}).")
        return
    try:
        cfg = _load()
        if a.read_only:
            cfg.data["read_only"] = True
        from app import tools_screen
        tools_screen.make_dpi_aware()
        if a.tk:
            from app import gui
            gui.main(cfg, tools_screen)
        else:
            from app import webui  # Edge app window; falls back to the Tk window without Edge
            webui.main(cfg, tools_screen, background=getattr(a, "background", False))
    except Exception as e:  # pythonw has no console: show the error
        mb.showerror("PC Control MCP", f"{type(e).__name__}: {e}")
        raise


def cmd_stop(a):
    stopped = []
    for name, procs in (("tunnel.pid", ("cloudflared", "ngrok")), ("server.pid", ("python",))):
        pid = _read_pid(name)
        if pid and _pid_alive(pid, procs):
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, creationflags=NOWIN)
            stopped.append(f"{name.split('.')[0]} PID {pid}")
        try:
            os.remove(os.path.join(STATE, name))
        except OSError:
            pass
    try:
        os.remove(os.path.join(STATE, "public_url.txt"))
    except OSError:
        pass
    # stdio servers started by desktop AI apps (Claude Desktop, Cursor, Gemini CLI, ...)
    for fn in (os.listdir(STATE) if os.path.isdir(STATE) else []):
        if fn.startswith("stdio-") and fn.endswith(".pid"):
            try:
                pid = int(open(os.path.join(STATE, fn)).read().split()[0])
            except (OSError, ValueError, IndexError):
                pid = None
            if pid and _pid_alive(pid, ("python",)):
                subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, creationflags=NOWIN)
                stopped.append(f"stdio PID {pid}")
            try:
                os.remove(os.path.join(STATE, fn))
            except OSError:
                pass
    if getattr(a, "revoke", False):
        cmd_revoke(a)
    _audit("server.stop_command", stopped=stopped)
    print("تم الإيقاف:" if stopped else "لا شيء يعمل.", ", ".join(stopped))


def _audit(event, **kw):
    try:
        cfg = _load()
        from app.audit import AuditLog
        AuditLog(cfg.log_dir).write(event, **kw)
    except SystemExit:
        pass


def cmd_status(a):
    cfg = _load()
    pid = _read_pid("server.pid")
    up = bool(pid and _pid_alive(pid, ("python",)))
    print("الخادم:", f"يعمل (PID {pid})" if up else "متوقف")
    from app.permissions import Session
    sess = Session(cfg.state_dir).read()
    names = {"read": "قراءة فقط", "scoped": "تطبيقات ومجلدات محددة", "full": "التحكم بالجهاز"}
    left = f" ({sess['remaining_sec'] // 60} د متبقية)" if sess.get("remaining_sec") else ""
    print("الصلاحية:", "قراءة فقط (مفروضة بالتشغيل)" if cfg.read_only else names[sess["mode"]] + left,
          "| النفق:", cfg["tunnel"])
    url = _public_url(cfg)
    print("الرابط:", (url + "/mcp") if url else "-")
    print("المجلدات المسموحة:", "; ".join(cfg["allowed_roots"]))
    if up:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{cfg['port']}/healthz", timeout=3) as r:
                print("healthz:", r.read().decode())
        except OSError as e:
            print("healthz: فشل", e)


def cmd_revoke(a):
    cfg = _load()
    path = os.path.join(cfg.state_dir, "tokens.json")
    if os.path.exists(path):
        os.remove(path)
    with open(os.path.join(cfg.state_dir, "revoke.request"), "w") as f:
        f.write(str(time.time()))  # a running server applies it on the next request
    _audit("auth.revoke_all_cli")
    print("أُلغيت كل الرموز. سيطلب ChatGPT موافقة جديدة.")


def cmd_rotate(a):
    d = _raw()
    d["oauth"]["client_secret"] = config_mod.new_secret(48)
    d["local_api_token"] = config_mod.new_secret(48)
    config_mod.save_config(d, CFG_PATH)
    cmd_revoke(a)
    print("تم توليد Client Secret ورمز محلي جديدين. حدّث الـ Client Secret في ChatGPT.")


def cmd_tunnel(a):
    d = _raw()
    d["tunnel"] = a.kind
    if a.name:
        d["tunnel_options"]["cloudflare_tunnel_name"] = a.name
    if a.domain:
        d["tunnel_options"]["ngrok_domain"] = a.domain
    if a.url is not None:
        d["public_url"] = a.url
    config_mod.save_config(d, CFG_PATH)
    print("النفق الآن:", a.kind)


def cmd_read_only(a):
    d = _raw()
    d["read_only"] = a.state == "on"
    config_mod.save_config(d, CFG_PATH)
    print("وضع القراءة فقط:", "مفعّل" if d["read_only"] else "متوقف", "(أعد التشغيل ليُطبّق)")


def cmd_roots(a, add):
    d = _raw()
    folder = os.path.abspath(a.folder)
    roots = [r for r in d.get("allowed_roots", []) if os.path.normcase(r) != os.path.normcase(folder)]
    if add:
        if not os.path.isdir(folder):
            sys.exit("المجلد غير موجود: " + folder)
        roots.append(folder)
    d["allowed_roots"] = roots
    config_mod.save_config(d, CFG_PATH)
    print("المجلدات المسموحة:", "; ".join(roots))



# ------------------------------------------------------------- AI apps ----
def cmd_stdio(a):
    """No output on stdout except protocol messages."""
    if not os.path.exists(CFG_PATH):
        config_mod.init_config(CFG_PATH)
    cfg = config_mod.load_config(CFG_PATH)
    from app import stdio, tools_screen
    tools_screen.make_dpi_aware()
    stdio.main(cfg, tools_screen, a.name, a.read_only)


def cmd_connect(a):
    from app import connect
    cfg = _load()
    ids = [x[0] for x in connect.APPS]
    if a.app not in ids:
        sys.exit("apps: " + ", ".join(ids))
    item = next(i for i in connect.build("en", a.read_only, _public_url(cfg), f"http://127.0.0.1:{cfg['port']}")
                if i["id"] == a.app)
    print(item["name"], "—", item["note"])
    for st in item["steps"]:
        print(" -", st)
    print()
    print(item["snippet"] or "(start the app with a tunnel first to get the URL)")


def cmd_client(a):
    import hashlib
    import secrets as _s
    d = _raw()
    clients = d.setdefault("local_clients", [])
    if a.action == "list":
        for c in clients:
            print(f"{c['name']}  {'read-only' if c.get('read_only') else 'full'}")
        print(f"{len(clients)} client(s)")
        return
    if not a.name:
        sys.exit("name required")
    clients[:] = [c for c in clients if c["name"] != a.name]
    if a.action == "add":
        token = _s.token_urlsafe(40)
        clients.append({"name": a.name[:60], "read_only": bool(a.read_only), "created": int(time.time()),
                        "token_sha256": hashlib.sha256(token.encode()).hexdigest()})
        config_mod.save_config(d, CFG_PATH)
        print(f"Client '{a.name}' ({'read-only' if a.read_only else 'full access'}). Token (shown once, keep it secret):")
        print(token)
        print("Use it as:  Authorization: Bearer <token>   on  http://127.0.0.1:<port>/mcp")
    else:
        config_mod.save_config(d, CFG_PATH)
        print(f"Removed '{a.name}'.")

def main(argv=None):
    p = argparse.ArgumentParser(prog="pcctl", description=f"PC Control MCP {VERSION}")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("init"); s.add_argument("--force", action="store_true"); s.set_defaults(f=cmd_init)
    s = sub.add_parser("start"); s.add_argument("--read-only", action="store_true"); s.set_defaults(f=cmd_start)
    s = sub.add_parser("gui"); s.add_argument("--read-only", action="store_true")
    s.add_argument("--tk", action="store_true", help="use the classic Tk window instead of the web app")
    s.add_argument("--background", action="store_true", help="start without the window (shortcut opens it later)")
    s.set_defaults(f=cmd_gui)
    s = sub.add_parser("stop"); s.add_argument("--revoke", action="store_true"); s.set_defaults(f=cmd_stop)
    sub.add_parser("status").set_defaults(f=cmd_status)
    s = sub.add_parser("stdio"); s.add_argument("--name", default="stdio"); s.add_argument("--read-only", action="store_true")
    s.set_defaults(f=cmd_stdio)
    s = sub.add_parser("connect"); s.add_argument("app"); s.add_argument("--read-only", action="store_true")
    s.set_defaults(f=cmd_connect)
    s = sub.add_parser("client"); s.add_argument("action", choices=["add", "list", "remove"]); s.add_argument("name", nargs="?")
    s.add_argument("--read-only", action="store_true"); s.set_defaults(f=cmd_client)
    sub.add_parser("credentials").set_defaults(f=cmd_credentials)
    sub.add_parser("revoke").set_defaults(f=cmd_revoke)
    sub.add_parser("rotate-secret").set_defaults(f=cmd_rotate)
    s = sub.add_parser("tunnel")
    s.add_argument("kind", choices=["none", "cloudflare-quick", "cloudflare-named", "ngrok"])
    s.add_argument("--name"); s.add_argument("--domain"); s.add_argument("--url")
    s.set_defaults(f=cmd_tunnel)
    s = sub.add_parser("read-only"); s.add_argument("state", choices=["on", "off"]); s.set_defaults(f=cmd_read_only)
    s = sub.add_parser("add-root"); s.add_argument("folder"); s.set_defaults(f=lambda a: cmd_roots(a, True))
    s = sub.add_parser("remove-root"); s.add_argument("folder"); s.set_defaults(f=lambda a: cmd_roots(a, False))
    a = p.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    main()
