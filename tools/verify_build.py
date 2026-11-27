"""Check a release ZIP (or an unzipped copy of it) against its BUILD-INFO.json.

    python tools/verify_build.py dist/pc-control-mcp-<version>.zip [expected-sha256]
    python tools/verify_build.py C:\\Tools\\pc-control-mcp-<version>        (an unzipped folder)

ZIP: prints its SHA-256 and checks that every file matches BUILD-INFO.json and its source_id.
Folder: checks that the release files in the folder are unchanged (files the app creates while it runs, such as
config/, state/, logs/ and __pycache__, are not part of the release and are ignored).
"""

import hashlib
import json
import os
import sys
import zipfile

RUNTIME_DIRS = {"config", "state", "logs", "__pycache__"}


def tree_id(sha):
    return hashlib.sha256("".join(f"{r}\0{h}\n" for r, h in sorted(sha.items())).encode()).hexdigest()


def check_zip(path, expected):
    digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        top = names[0].split("/")[0]
        info = json.loads(z.read(f"{top}/BUILD-INFO.json"))
        bad, seen = [], set()
        for n in names:
            rel = n.split("/", 1)[1]
            if rel == "BUILD-INFO.json" or n.endswith("/"):
                continue
            seen.add(rel)
            if hashlib.sha256(z.read(n)).hexdigest() != info["sha256"].get(rel):
                bad.append(rel)
    missing = sorted(set(info["sha256"]) - seen)
    rep = {"zip": os.path.basename(path), "sha256": digest, "version": info["version"], "source_id": info["source_id"],
           "files": info["files"], "files_match": not bad and not missing,
           "source_id_matches": tree_id(info["sha256"]) == info["source_id"], "changed": bad, "missing": missing,
           "expected_sha256_ok": (digest == expected.lower()) if expected else None}
    ok = rep["files_match"] and rep["source_id_matches"] and (not expected or rep["expected_sha256_ok"])
    return rep, ok


def check_folder(path):
    info = json.load(open(os.path.join(path, "BUILD-INFO.json"), encoding="utf-8"))
    changed, missing = [], []
    for rel, h in info["sha256"].items():
        p = os.path.join(path, *rel.split("/"))
        if not os.path.exists(p):
            missing.append(rel)
        elif hashlib.sha256(open(p, "rb").read()).hexdigest() != h:
            changed.append(rel)
    extra = []
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d not in RUNTIME_DIRS]
        for n in files:
            rel = os.path.relpath(os.path.join(root, n), path).replace("\\", "/")
            if rel != "BUILD-INFO.json" and rel not in info["sha256"] and not n.endswith(".pyc"):
                extra.append(rel)
    rep = {"folder": os.path.basename(os.path.normpath(path)), "version": info["version"],
           "source_id": info["source_id"], "files": info["files"], "unchanged": not changed and not missing,
           "changed": sorted(changed), "missing": sorted(missing), "extra_files": sorted(extra)}
    return rep, rep["unchanged"]


def main():
    path = sys.argv[1]
    expected = sys.argv[2] if len(sys.argv) > 2 else None
    rep, ok = check_folder(path) if os.path.isdir(path) else check_zip(path, expected)
    print(json.dumps(rep, indent=1))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
