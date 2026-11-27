"""End-to-end run from the release ZIP, the way a new user gets it, recorded as a short video.

  python tools/e2e_clean_run.py dist/pc-control-mcp-<v>.zip

1. Extracts the ZIP into a brand-new folder (fresh config, fresh tokens, first-run read-only mode).
2. Starts the status window exactly like the desktop shortcut does (pythonw pcctl.py gui).
3. The PC owner grants "Selected apps & folders" for a test folder (clicks in the real window).
4. An AI client connected over stdio (as Claude Desktop / Cursor / Gemini CLI do) sorts the messy test folder:
   one batch of moves -> ONE approval preview in the window -> the owner clicks Allow; then writes a report.
5. The owner presses "Revoke now". The client's next request is refused.
Frames are taken from that window only (PrintWindow on its own process tree) and assembled with ffmpeg.
Test files are throw-away files created here; nothing else on the PC is touched.
"""

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
sys.path.insert(0, SRC)
sys.path.insert(0, HERE)
from app import tools_screen, uia  # noqa: E402
import screenshots as shots  # noqa: E402

FFMPEG = os.environ.get("FFMPEG") or shutil.which("ffmpeg") or os.path.join(
    os.environ.get("LOCALAPPDATA", ""), "MustafaDevTools", "ffmpeg", "ffmpeg-9.0.2-essentials_build", "bin", "ffmpeg.exe")
LOG = []


HIDE = []


def log(msg):
    for h in HIDE:
        msg = msg.replace(h, "<new folder>")
    line = f"{time.strftime('%H:%M:%S')}  {msg}"
    LOG.append(line)
    print(line, flush=True)


class Recorder:
    def __init__(self, pid_root, out_dir):
        self.pid_root, self.out_dir = pid_root, out_dir
        self.caption = ""
        self.frames = []
        self.stop = threading.Event()
        os.makedirs(out_dir, exist_ok=True)

    def hwnd(self):
        return shots._find_window_of(self.pid_root, title="PC Control MCP")

    def run(self):
        while not self.stop.is_set():
            h = self.hwnd()
            if h:
                try:
                    im = shots._grab_hwnd(h, None)
                    self.frames.append((im, self.caption))
                except Exception:
                    pass
            time.sleep(0.33)

    def video(self, path):
        from PIL import Image, ImageDraw, ImageFont
        if not self.frames:
            return None
        w = max(f[0].width for f in self.frames)
        h = max(f[0].height for f in self.frames)
        w, h = w - w % 2, h - h % 2
        try:
            font = ImageFont.truetype("segoeuib.ttf", 26)
        except OSError:
            font = ImageFont.load_default()
        for i, (im, cap) in enumerate(self.frames):
            canvas = Image.new("RGB", (w, h + 64), (9, 12, 21))
            canvas.paste(im.resize((w, h)) if im.size != (w, h) else im, (0, 64))
            d = ImageDraw.Draw(canvas)
            d.rectangle([0, 0, w, 64], fill=(79, 70, 229))
            d.text((24, 16), cap, fill=(255, 255, 255), font=font)
            canvas.save(os.path.join(self.out_dir, f"f{i:05d}.png"))
        subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-framerate", "3", "-i", os.path.join(self.out_dir, "f%05d.png"),
                        "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart", path], check=True)
        return path


class StdioClient:
    """A plain MCP client over stdio (the official SDK was verified separately in tests/smoke_clients.mjs)."""

    def __init__(self, pkg, name):
        self.p = subprocess.Popen([sys.executable, os.path.join(pkg, "pcctl.py"), "stdio", "--name", name],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=pkg)
        self.mid = 0

    def rpc(self, method, params=None):
        self.mid += 1
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.mid, "method": method, "params": params or {}}).encode() + b"\n")
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())

    def call(self, name, **args):
        return self.rpc("tools/call", {"name": name, "arguments": args})["result"]

    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(10)
        except Exception:
            self.p.kill()


def ui(hwnd, name, action="click", text=""):
    for _ in range(6):
        try:
            return uia.act(hwnd, action, name=name, text=text)
        except uia.UiaError:
            time.sleep(0.8)
    raise RuntimeError(f"could not {action} '{name}' in the status window")


def main(zpath):
    import socket
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", 8765)) == 0:
            raise SystemExit("PC Control MCP is already running on port 8765: stop it first "
                             "(the fresh copy from the ZIP uses the same default port).")
    tools_screen.make_dpi_aware()
    # a neutral location so no user name appears in the window or the video
    root = os.environ.get("PCC_E2E_ROOT", os.path.join(os.path.splitdrive(sys.executable)[0] + os.sep, "PCC-E2E"))
    try:
        os.makedirs(root, exist_ok=True)
        base = tempfile.mkdtemp(prefix="run-", dir=root)
    except OSError:
        base = tempfile.mkdtemp(prefix="pcc-clean-")
    with zipfile.ZipFile(zpath) as z:
        z.extractall(base)
    pkg = os.path.join(base, os.listdir(base)[0])
    HIDE.extend([base, base.replace("\\", "\\\\")])
    log(f"extracted {os.path.basename(zpath)} to a new folder; config/ exists before first start: "
        f"{os.path.exists(os.path.join(pkg, 'config'))}")
    data = os.path.join(base, "data", "Downloads")
    os.makedirs(data)
    for n, body in {"invoice-0425.pdf": "%PDF-1.4 demo", "invoice-0426.pdf": "%PDF-1.4 demo", "receipt-march.txt": "receipt",
                    "holiday-01.jpg": "jpg", "holiday-02.jpg": "jpg", "meeting-notes.docx": "docx", "budget.xlsx": "xlsx",
                    "setup-old.tmp": "tmp"}.items():
        with open(os.path.join(data, n), "w") as f:
            f.write(body)
    result = {"steps": {}}
    # Guide, section 2: create the shortcuts (into a test folder here, not the real desktop), then start from one
    desk = os.path.join(base, "Desktop")
    os.makedirs(desk)
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                        os.path.join(pkg, "install-shortcuts.ps1"), "-Desktop", desk], capture_output=True, text=True,
                       cwd=pkg)
    links = sorted(os.listdir(desk))
    result["steps"]["shortcuts_created"] = r.returncode == 0 and len(links) == 3
    log(f"install-shortcuts.ps1 -> {r.returncode}, created: {', '.join(links)}")
    lnk = os.path.join(desk, "PC Control MCP.lnk")
    t_lnk = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "$s=New-Object -ComObject WScript.Shell; $l=$s.CreateShortcut($env:L); "
                            "$l.Arguments + '|' + $l.WorkingDirectory"], env=dict(os.environ, L=lnk),
                           capture_output=True, text=True).stdout.strip()
    result["steps"]["shortcut_points_to_this_copy"] = pkg.lower() in t_lnk.lower()
    os.startfile(lnk)                                                  # double-click the shortcut
    for _ in range(80):
        pidf = os.path.join(pkg, "state", "server.pid")
        if os.path.exists(pidf) and open(pidf).read().strip():
            break
        time.sleep(0.25)

    class _App:  # the process the shortcut started
        pid = int(open(os.path.join(pkg, "state", "server.pid")).read().strip())

        def poll(self):
            return None
    app = _App()
    rec = Recorder(app.pid, os.path.join(base, "frames"))
    threading.Thread(target=rec.run, daemon=True).start()
    client = None
    try:
        rec.caption = "1/5  First start from the release ZIP: READ-ONLY by default"
        for _ in range(120):
            h = rec.hwnd()
            if h:
                break
            time.sleep(0.25)
        if not h:
            raise RuntimeError("status window did not open")
        time.sleep(4)
        sess = json.load(open(os.path.join(pkg, "state", "session.json"))) if os.path.exists(
            os.path.join(pkg, "state", "session.json")) else {"mode": "read"}
        result["steps"]["first_start_read_only"] = sess.get("mode", "read") == "read"
        log(f"status window open; mode = {sess.get('mode', 'read')}")

        cfg_text = subprocess.run([sys.executable, os.path.join(pkg, "pcctl.py"), "connect", "cursor"],
                                  capture_output=True, text=True, cwd=pkg, encoding="utf-8").stdout
        snippet = json.loads(cfg_text[cfg_text.index("{"):])["mcpServers"]["pc-control"]
        result["steps"]["connect_config_uses_this_copy"] = any(pkg.lower() in a.lower() for a in snippet["args"]) \
            and "mustafadevtools" not in cfg_text.lower()
        log("Connect an app -> Cursor config: " + " ".join(os.path.basename(a) for a in snippet["args"]))
        client = StdioClient(pkg, "Demo AI (stdio)")
        client.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                  "clientInfo": {"name": "e2e", "version": "1"}})
        r = client.call("make_directory", path=os.path.join(data, "Invoices"))
        result["steps"]["refused_before_grant"] = r["isError"] and "READ-ONLY" in r["content"][0]["text"]
        log("AI asks to change files before any permission -> " + r["content"][0]["text"][:60])
        time.sleep(2)

        rec.caption = "2/5  Owner grants 'Selected apps & folders' for the test folder"
        ui(h, "Selected apps & folders")
        time.sleep(1.2)
        ui(h, "Folders (one per line)", "set_value", os.path.join(base, "data"))
        time.sleep(1.0)
        ui(h, "Allow")
        time.sleep(2.5)
        sess = json.load(open(os.path.join(pkg, "state", "session.json")))
        result["steps"]["granted_scoped"] = sess["mode"] == "scoped"
        log(f"granted: mode={sess['mode']} folders={sess['scope']['folders']}")

        found = client.call("search_files", path=data, name_pattern="invoice-*", max_results=8)
        hits = json.loads(found["content"][0]["text"]).get("results", []) if not found["isError"] else []
        result["steps"]["search_found_files"] = sorted(x["file"] for x in hits) == ["invoice-0425.pdf",
                                                                                     "invoice-0426.pdf"]
        log(f"search_files invoice-* -> {len(hits)} found")
        shot = client.call("take_screenshot", hwnd=h, detail="preview")
        meta = json.loads(shot["content"][1]["text"].split("\n", 1)[1]) if not shot["isError"] else {}
        result["steps"]["window_captured"] = meta.get("source") in ("window", "screen") and meta.get("hwnd") == h
        log(f"take_screenshot of the status window -> {meta.get('width')}x{meta.get('height')}, "
            f"source {meta.get('source')}, {meta.get('png_bytes')} bytes")

        rec.caption = "3/5  The AI sorts the folder: ONE approval preview for the whole batch"
        listing = json.loads(client.call("list_directory", path=data)["content"][0]["text"])
        names = [e["name"] for e in listing["entries"]]
        rules = {".pdf": "Invoices", ".txt": "Invoices", ".jpg": "Pictures", ".docx": "Documents", ".xlsx": "Documents"}
        ops = [{"op": "mkdir", "source": os.path.join(data, d)} for d in sorted(set(rules.values()))]
        ops += [{"op": "move", "source": os.path.join(data, n), "destination": os.path.join(data, rules[os.path.splitext(n)[1]])}
                for n in names if os.path.splitext(n)[1] in rules]
        ops += [{"op": "recycle", "source": os.path.join(data, n)} for n in names if n.endswith(".tmp")]
        out = {}
        th = threading.Thread(target=lambda: out.update(r=client.call("file_batch", operations=ops)))
        th.start()
        shown = False
        for _ in range(40):          # the approval appears in the window
            time.sleep(0.5)
            if os.listdir(os.path.join(pkg, "state", "approvals")):
                shown = True
                break
        time.sleep(3.5)              # the owner reads the preview
        result["steps"]["one_approval_preview"] = shown
        ui(h, "Allow")
        th.join(30)
        result["steps"]["batch_done"] = not out["r"]["isError"]
        log(f"batch of {len(ops)} operations approved once -> {out['r']['content'][0]['text'][:80]}")
        report = "# Downloads sorted\n\n" + "\n".join(f"- {o['op']}: {os.path.basename(o['source'])}" for o in ops) + "\n"
        r = client.call("write_file", path=os.path.join(data, "SORTED-REPORT.md"), content=report)
        result["steps"]["report_written"] = not r["isError"]
        time.sleep(3)

        rec.caption = "4/5  Owner presses 'Revoke now'"
        ui(h, "Revoke now")
        time.sleep(2.5)
        sess = json.load(open(os.path.join(pkg, "state", "session.json")))
        result["steps"]["revoked"] = sess["mode"] == "read"

        rec.caption = "5/5  The AI's next request is refused"
        r = client.call("write_file", path=os.path.join(data, "after-revoke.txt"), content="should not exist")
        result["steps"]["refused_after_revoke"] = r["isError"] and "READ-ONLY" in r["content"][0]["text"]
        log("after revoke -> " + r["content"][0]["text"][:70])
        time.sleep(4)
    finally:
        if client:
            client.close()
        rec.stop.set()
        time.sleep(0.5)
        h = rec.hwnd()
        if h:
            try:
                ui(h, "Stop server")
            except Exception:
                pass
        time.sleep(2)
        if app.poll() is None:
            subprocess.run(["taskkill", "/PID", str(app.pid), "/T", "/F"], capture_output=True)

    expect = {"Invoices": {"invoice-0425.pdf", "invoice-0426.pdf", "receipt-march.txt"},
              "Pictures": {"holiday-01.jpg", "holiday-02.jpg"}, "Documents": {"meeting-notes.docx", "budget.xlsx"}}
    result["steps"]["files_sorted"] = all(set(os.listdir(os.path.join(data, d))) == f for d, f in expect.items())
    result["steps"]["tmp_recycled"] = not os.path.exists(os.path.join(data, "setup-old.tmp"))
    result["steps"]["nothing_after_revoke"] = not os.path.exists(os.path.join(data, "after-revoke.txt"))
    audit = os.path.join(pkg, "logs")
    result["audit_lines"] = sum(len(open(os.path.join(audit, f), encoding="utf-8").readlines()) for f in os.listdir(audit))
    out_dir = os.path.join(SRC, "docs", "e2e")
    os.makedirs(out_dir, exist_ok=True)
    video = rec.video(os.path.join(out_dir, "e2e-permission-flow.mp4"))
    result["video"] = os.path.relpath(video, SRC) if video else None
    result["frames"] = len(rec.frames)
    result["log"] = LOG
    result["passed"] = all(result["steps"].values())
    with open(os.path.join(out_dir, "e2e-result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1, ensure_ascii=False)
    shutil.rmtree(base, ignore_errors=True)
    try:
        os.rmdir(os.path.dirname(base))  # the neutral root, only if empty
    except OSError:
        pass
    print(json.dumps(result["steps"], indent=1), "\nPASSED" if result["passed"] else "\nFAILED")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
