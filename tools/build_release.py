"""Developer tool: build the release ZIP exactly as people will download it (nothing is published).

  python tools/build_release.py   ->  dist/pc-control-mcp-<version>.zip  +  dist/SHA256SUMS.txt

Only source, docs and assets go in. Never: config/ (secrets), state/ (tokens, session), logs/ (audit), caches.
The build refuses to finish if any file contains a string that looks like a local secret or personal path.
"""

import hashlib
import json
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from app import VERSION  # noqa: E402

EXCLUDE_DIRS = {"config", "state", "logs", "__pycache__", ".git", "dist", "node_modules", ".vscode", ".idea"}
EXCLUDE_FILES = {"desktop.ini", "Thumbs.db"}
TEXT_EXT = {".py", ".md", ".json", ".js", ".css", ".html", ".ps1", ".cmd", ".mjs", ".txt", ""}


def files():
    for d, dirs, names in os.walk(ROOT):
        dirs[:] = sorted(x for x in dirs if x not in EXCLUDE_DIRS)
        for n in sorted(names):
            if n in EXCLUDE_FILES or n.endswith((".pyc", ".tmp")):
                continue
            yield os.path.join(d, n)


def secrets_from_local_config():
    out = []
    try:
        import json
        with open(os.path.join(ROOT, "config", "config.json"), encoding="utf-8-sig") as f:
            c = json.load(f)
        out = [c["oauth"]["client_secret"], c["oauth"]["client_id"], c.get("local_api_token", ""),
               (c.get("tunnel_options") or {}).get("ngrok_domain", "")]
    except (OSError, ValueError, KeyError):
        pass
    return [s for s in out if s and len(s) > 6]


def main():
    name = f"pc-control-mcp-{VERSION}"
    dist = os.path.join(ROOT, "dist")
    os.makedirs(dist, exist_ok=True)
    zpath = os.path.join(dist, name + ".zip")
    user = os.environ.get("USERNAME", "")
    forbidden = secrets_from_local_config() + ([f"\\Users\\{user}\\", f"/Users/{user}/"] if user else [])
    problems, count, listing = [], 0, []

    def put(z, rel, data):
        # fixed time and mode: the same source always gives the same ZIP (same SHA-256)
        zi = zipfile.ZipInfo(f"{name}/{rel}", date_time=(2026, 1, 1, 0, 0, 0))
        zi.compress_type, zi.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
        z.writestr(zi, data)

    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for path in files():
            rel = os.path.relpath(path, ROOT).replace("\\", "/")
            if rel == "BUILD-INFO.json":
                continue
            data = open(path, "rb").read()
            ext = os.path.splitext(path)[1].lower()
            try:   # every .json must be one JSON document, every .jsonl line one JSON value
                if ext == ".json":
                    json.loads(data.decode("utf-8-sig"))
                elif ext == ".jsonl":
                    for line in data.decode("utf-8").splitlines():
                        if line.strip():
                            json.loads(line)
            except ValueError as e:
                problems.append(f"{rel}: not valid JSON ({e})")
            if os.path.splitext(path)[1].lower() in TEXT_EXT:
                text = data.decode("utf-8", "replace")
                for f in forbidden:
                    if f.lower() in text.lower():
                        problems.append(f"{rel}: contains a local secret or personal path")
            put(z, rel, data)
            listing.append((rel, hashlib.sha256(data).hexdigest()))
            count += 1
        # source_id: one hash over every file name and content, so a ZIP can be matched to the exact code
        tree = "".join(f"{r}\0{h}\n" for r, h in sorted(listing)).encode()
        info = {"name": "PC Control MCP", "version": VERSION, "source_id": hashlib.sha256(tree).hexdigest(),
                "files": len(listing), "how_to_check": "python tools/verify_build.py <zip>",
                "sha256": dict(sorted(listing))}
        put(z, "BUILD-INFO.json", json.dumps(info, indent=1).encode())
        count += 1
    if problems:
        os.remove(zpath)
        sys.exit("REFUSED:\n" + "\n".join(problems))
    digest = hashlib.sha256(open(zpath, "rb").read()).hexdigest()
    with open(os.path.join(dist, "SHA256SUMS.txt"), "w") as f:
        f.write(f"{digest}  {name}.zip\n")
    print(f"{zpath}\n{count} files, {os.path.getsize(zpath) // 1024} KB\nsha256 {digest}\n"
          f"source_id {info['source_id']}")


if __name__ == "__main__":
    main()
