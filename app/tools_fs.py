"""File tools: read, write, list, search, info. All paths go through PathPolicy."""

import datetime
import fnmatch
import os
import re
import secrets
import threading
import time

from .pathpolicy import PathDenied


def _iso(ts):
    return datetime.datetime.fromtimestamp(ts).isoformat(timespec="seconds")


def _looks_binary(data):
    return b"\x00" in data[:8192]


def _detect_encoding(head):
    if head[:3] == b"\xef\xbb\xbf":
        return "utf-8-sig"
    if head[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return "utf-16"
    try:
        (head[:-4] if len(head) > 4 else head).decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        return "cp1256"


def read_file(policy, path, max_bytes, offset_line=0, max_lines=0):
    """Whole file (up to max_bytes), or a page of lines: offset_line is 0-based; a page holds at most max_lines
    lines and at most max_bytes of text. Pages can go past max_bytes, into big files."""
    real = policy.resolve(path, must_exist=True)
    if os.path.isdir(real):
        raise IsADirectoryError("path is a folder; use list_directory")
    size = os.path.getsize(real)
    with open(real, "rb") as f:
        head = f.read(65536)
    if _looks_binary(head):
        return {"path": real, "size": size, "binary": True,
                "text": "", "note": "binary file; content not returned"}
    enc = _detect_encoding(head)
    if not (offset_line or max_lines):
        with open(real, "rb") as f:
            data = f.read(max_bytes + 1)
        truncated = len(data) > max_bytes
        out = {"path": real, "size": size, "binary": False, "encoding": enc, "truncated": truncated,
               "has_more": truncated, "total_lines": None, "text": data[:max_bytes].decode(enc, "replace")}
        if truncated:
            out["note"] = "cut at the size limit: read the rest with offset_line and max_lines"
        return out
    lines, used, n, cut = [], 0, 0, False
    with open(real, "r", encoding=enc, errors="replace", newline="") as f:
        for line in f:
            n += 1
            if n <= offset_line:
                continue
            if cut:
                continue  # only counting the lines (small files), so total_lines is known
            size_b = len(line.encode("utf-8"))
            if (max_lines and len(lines) >= max_lines) or (lines and used + size_b > max_bytes):
                cut = True
                if size > 32 * 1024 * 1024:
                    n = None
                    break
                continue
            lines.append(line)
            used += size_b
    out = {"path": real, "size": size, "binary": False, "encoding": enc, "text": "".join(lines),
           "line_numbering": "offset_line is 0-based: offset_line=0 is the first line",
           "first_line": offset_line, "lines_returned": len(lines), "has_more": cut,
           "next_offset_line": offset_line + len(lines) if cut else None,
           "total_lines": n, "truncated": cut}
    if not lines and not cut and offset_line:
        out["note"] = f"offset_line {offset_line} is past the end of the file ({n} lines)"
    return out


def write_file(policy, path, content, max_bytes, mode="overwrite", create_dirs=False):
    if mode not in ("overwrite", "append", "create"):
        raise ValueError("mode must be overwrite, append or create")
    data = content.encode("utf-8")
    if len(data) > max_bytes:
        raise ValueError(f"content too large ({len(data)} bytes > {max_bytes})")
    real = policy.resolve(path)
    if os.path.isdir(real):
        raise IsADirectoryError("path is a folder")
    parent = os.path.dirname(real)
    if not os.path.isdir(parent):
        if not create_dirs:
            raise FileNotFoundError(f"folder does not exist: {parent} (set create_dirs=true)")
        policy.resolve(parent)
        os.makedirs(parent, exist_ok=True)
    # Re-check after creating folders: a junction could have appeared.
    real = policy.resolve(path)
    flag = {"overwrite": "wb", "append": "ab", "create": "xb"}[mode]
    with open(real, flag) as f:
        f.write(data)
    return {"path": real, "bytes_written": len(data), "mode": mode}


def file_info(policy, path):
    real = policy.resolve(path, must_exist=True)
    st = os.stat(real)
    return {"path": real, "type": "folder" if os.path.isdir(real) else "file",
            "size": st.st_size, "modified": _iso(st.st_mtime), "created": _iso(st.st_ctime)}


def list_directory(policy, path, recursive=False, max_entries=500, include_hidden_count=True):
    real = policy.resolve(path, must_exist=True)
    if not os.path.isdir(real):
        raise NotADirectoryError("not a folder")
    entries, hidden, more = [], 0, False

    def visit(folder, depth):
        nonlocal hidden, more
        try:
            items = sorted(os.scandir(folder), key=lambda e: (not e.is_dir(follow_symlinks=False), e.name.lower()))
        except PermissionError:
            return
        for e in items:
            if len(entries) >= max_entries:
                more = True
                return
            if policy.entry_hidden(e.path):
                hidden += 1
                continue
            is_dir = e.is_dir(follow_symlinks=False)
            try:
                st = e.stat(follow_symlinks=False)
                size, mtime = st.st_size, _iso(st.st_mtime)
            except OSError:
                size, mtime = None, None
            rel = os.path.relpath(e.path, real)
            entries.append({"name": rel, "type": "folder" if is_dir else "file",
                            "size": None if is_dir else size, "modified": mtime})
            if recursive and is_dir and not e.is_symlink() and depth < 8:
                visit(e.path, depth + 1)

    visit(real, 0)
    out = {"path": real, "entries": entries, "truncated": more}
    if include_hidden_count:
        out["protected_entries_hidden"] = hidden
    return out


class SearchCursors:
    """Paused searches, so the next page goes on exactly where the last one stopped (no result twice, none lost).
    A cursor belongs to one client and expires after 10 minutes."""

    TTL = 600

    def __init__(self, limit=32):
        self.limit, self._items, self._lock = limit, {}, threading.Lock()

    def put(self, owner, state):
        cid = secrets.token_urlsafe(12)
        with self._lock:
            now = time.time()
            for k in [k for k, v in self._items.items() if v[1] < now]:
                del self._items[k]
            while len(self._items) >= self.limit:
                del self._items[min(self._items, key=lambda k: self._items[k][1])]
            self._items[cid] = (owner, now + self.TTL, state)
        return cid

    def take(self, owner, cid):
        with self._lock:
            item = self._items.get(cid)
            if item and item[0] == owner:
                del self._items[cid]
        if not item or item[1] < time.time():
            raise ValueError("cursor expired or unknown: run the search again without a cursor")
        if item[0] != owner:
            raise PermissionError("this cursor belongs to another client")
        return item[2]


def _is_link(entry):
    try:
        if entry.is_symlink():
            return True
        return bool(getattr(entry, "is_junction", lambda: False)())
    except OSError:
        return True


def _search_walk(st, policy_fn, cancel):
    """Yields ('results', [dict, ...]) or ('tick', None) after each entry. Breadth first: the folder itself, then each level."""
    while st["queue"]:
        folder, depth, *flags = st["queue"][0]
        reparse = bool(flags and flags[0])
        if st["items"] is None:
            try:
                pol = policy_fn()
                if pol is not st.get("checked_policy") or depth == 0 or reparse:
                    # Access changed (grant, revoke, expiry) or a new page: check this folder in full. While the
                    # policy stays the same, sub-folders of a checked folder are covered by entry_hidden (no links).
                    folder = pol.resolve(folder, must_exist=True)  # its real path (reparse points: the target)
                    st["checked_policy"] = pol
                with os.scandir(folder) as it:
                    items = sorted(it, key=lambda e: e.name.lower())
            except PermissionError:
                st["denied"] += 1
                st["queue"].pop(0)
                continue
            except OSError:
                st["unreadable"] += 1
                st["queue"].pop(0)
                continue
            st["items"], st["pos"] = items, 0
            st["folders_visited"] += 1
        items, policy = st["items"], policy_fn()
        while st["pos"] < len(items):
            e = items[st["pos"]]
            st["pos"] += 1
            st["entries_visited"] += 1
            if cancel():
                st["cancelled"] = True
                return
            if (policy.entry_hidden_fast(e) if hasattr(policy, "entry_hidden_fast") else policy.entry_hidden(e.path)):
                st["hidden"] += 1
                yield "tick", None
                continue
            try:
                is_dir = e.is_dir(follow_symlinks=False)
            except OSError:
                continue
            if is_dir:
                if st["recursive"] and not _is_link(e) and (st["max_depth"] is None or depth < st["max_depth"]):
                    try:
                        rp = bool(e.stat(follow_symlinks=False).st_file_attributes & 0x400)
                    except (OSError, AttributeError):
                        rp = True
                    st["queue"].append((e.path, depth + 1, rp))
                yield "tick", None
                continue
            if not fnmatch.fnmatch(e.name.lower(), st["pattern"]):
                yield "tick", None
                continue
            st["name_matches"] += 1
            rel = os.path.relpath(e.path, st["root"])
            if st["rx"] is None:
                yield "results", [{"file": rel}]
                continue
            try:
                if e.stat().st_size > st["max_file_bytes"]:
                    st["skipped_large"] += 1
                    continue
                with open(e.path, "rb") as f:
                    data = f.read()
            except OSError:
                continue
            st["files_read"] += 1
            found = []
            if not _looks_binary(data):
                for i, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
                    if st["rx"].search(line):
                        found.append({"file": rel, "line": i, "text": line.strip()[:300]})
                        if len(found) >= 1000:
                            found.append({"file": rel, "note": "more than 1000 matching lines; only the first 1000"})
                            break
            # one file's lines come together, so a page boundary inside a file loses nothing
            yield ("results", found) if found else ("tick", None)
        st["queue"].pop(0)
        st["items"] = None


def search_files(policy, path, name_pattern="*", content_query="", regex=False, case_sensitive=False,
                 max_results=100, max_files=20000, max_file_bytes=2 * 1024 * 1024, recursive=True, max_depth=None,
                 time_budget_sec=8.0, cursor=None, cursors=None, owner="", policy_fn=None, cancel=None,
                 max_entries=500000, quick_return_sec=2.0):
    """Find files by name (glob) and optionally by text inside them.

    Breadth first (this folder before its sub-folders). Stops at max_results, at the time budget, at max_entries
    visited, when cancelled, or quick_return_sec after the first result was found, and always returns what it
    found so far. has_more + cursor continue the same search
    with no result twice and none lost."""
    policy_fn = policy_fn or (lambda: policy)
    cancel = cancel or (lambda: False)
    t0 = time.monotonic()
    max_results = max(1, int(max_results))
    if cursor:
        if cursors is None:
            raise ValueError("cursors are not available here")
        st = cursors.take(owner, cursor)
        policy_fn().resolve(st["root"], must_exist=True)  # access may have been revoked since the last page
        st["checked_policy"] = None
        st["page"] += 1
    else:
        real = policy.resolve(path, must_exist=True)
        if not os.path.isdir(real):
            raise NotADirectoryError("not a folder")
        rx = None
        if content_query:
            rx = re.compile(content_query if regex else re.escape(content_query), 0 if case_sensitive else re.I)
        st = {"root": real, "queue": [(real, 0)], "items": None, "pos": 0, "pattern": (name_pattern or "*").lower(),
              "rx": rx, "recursive": bool(recursive), "max_depth": None if max_depth is None else int(max_depth),
              "max_file_bytes": max_file_bytes, "buffer": [], "page": 1, "folders_visited": 0,
              "entries_visited": 0, "name_matches": 0, "files_read": 0, "hidden": 0, "denied": 0, "unreadable": 0,
              "skipped_large": 0, "cancelled": False}
    budget = max(0.5, float(time_budget_sec))
    results, first_at = [], None
    while st["buffer"] and len(results) < max_results:
        results.append(st["buffer"].pop(0))
        first_at = first_at or time.monotonic()
    start_entries, reason = st["entries_visited"], None
    if len(results) >= max_results:
        reason = "max_results"
    walk = _search_walk(st, policy_fn, cancel)
    while reason is None:
        try:
            kind, item = next(walk)
        except StopIteration:
            reason = "cancelled" if st["cancelled"] else "complete"
            break
        if kind == "results":
            for it in item:
                (results if len(results) < max_results else st["buffer"]).append(it)
            first_at = first_at or time.monotonic()
            if len(results) >= max_results:
                reason = "max_results"
                break
        now = time.monotonic()
        if now - t0 > budget:
            reason = "time_budget"
        elif results and quick_return_sec and now - t0 > quick_return_sec:
            reason = "quick_answer"  # something was found: answer now, the cursor continues the rest
        elif st["entries_visited"] - start_entries >= max_entries:
            reason = "max_entries"
        elif st["rx"] is not None and st["files_read"] >= max_files:
            reason = "max_files"
    if reason == "max_results" and not st["buffer"]:
        # Limit reached: look a little further (at most 0.05 s) to tell "more exist" from "that was all".
        peek_end = min(time.monotonic() + 0.05, t0 + budget + 0.05)
        while True:
            try:
                kind, item = next(walk)
            except StopIteration:
                break
            if kind == "results":
                st["buffer"].extend(item)  # kept for the next page
                break
            if time.monotonic() > peek_end:
                break
    walk.close()
    exhausted = not st["queue"] and not st["buffer"]
    if st["cancelled"]:
        reason = "cancelled"
    has_more = not exhausted and reason != "cancelled"
    if reason == "max_results" and exhausted:
        reason = "complete"
    out = {"path": st["root"], "results": results, "page": st["page"], "stopped_reason": reason,
           "has_more": has_more, "more_results_confirmed": bool(st["buffer"]),
           "entries_visited": st["entries_visited"], "folders_visited": st["folders_visited"],
           "files_name_matched": st["name_matches"], "files_content_read": st["files_read"],
           "files_scanned": st["name_matches"],
           "protected_entries_skipped": st["hidden"], "folders_denied": st["denied"],
           "folders_unreadable": st["unreadable"], "large_files_skipped": st["skipped_large"],
           "first_result_sec": round(first_at - t0, 3) if first_at else None,
           "elapsed_sec": round(time.monotonic() - t0, 3), "time_budget_sec": budget,
           "scope": ("this folder and its sub-folders" if st["recursive"] else "this folder only")
                    + (f" (max_depth {st['max_depth']})" if st["recursive"] and st["max_depth"] is not None else ""),
           "truncated": has_more}
    if has_more and cursors is not None:
        out["cursor"] = cursors.put(owner, st)
        out["next"] = "call search_files with this cursor (and nothing else needed) to get the next page"
    elif has_more:
        out["next"] = "narrow the folder or pattern, or raise time_budget_sec"
    return out
