"""Path policy: allowed roots plus a deny list for keys and passwords.

Every file tool resolves the requested path to its real target (following
symlinks and junctions, collapsing `..`) BEFORE checking it, so a link inside
an allowed folder cannot reach a protected one.
"""

import fnmatch
import ntpath
import os
import re


class PathDenied(PermissionError):
    pass


_DRIVE_RE = re.compile(r"^[A-Za-z]:\\")


def _norm(p):
    return os.path.normcase(os.path.normpath(p))


def _is_within(child, parent):
    child, parent = _norm(child), _norm(parent)
    if child == parent:
        return True
    if not parent.endswith(os.sep):
        parent += os.sep
    return child.startswith(parent)


def _realpath(p):
    """Resolve links for the deepest existing ancestor, then re-append the rest."""
    p = os.path.abspath(p)
    rest = []
    cur = p
    while not os.path.lexists(cur):
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        rest.append(os.path.basename(cur))
        cur = parent
    real = os.path.realpath(cur)
    for part in reversed(rest):
        real = os.path.join(real, part)
    return os.path.normpath(real)


class PathPolicy:
    def __init__(self, allowed_roots, denied_paths, denied_names):
        self.allowed_roots = [_realpath(os.path.expandvars(os.path.expanduser(r))) for r in allowed_roots if r]
        self.denied_paths = [_realpath(os.path.expandvars(os.path.expanduser(r))) for r in denied_paths if r]
        self.denied_names = [n.lower() for n in denied_names]
        # One compiled pattern for all protected names, and a cache per path part: a search checks the same
        # folder names over and over (same result as fnmatchcase on each pattern, about 20 times faster).
        self._names_rx = re.compile("|".join(f"(?:{fnmatch.translate(p)})" for p in self.denied_names)) \
            if self.denied_names else None
        self._name_cache = {}

    @classmethod
    def from_config(cls, cfg):
        return cls(cfg["allowed_roots"], cfg.denied_paths(), cfg.denied_names())

    def name_is_protected(self, name):
        n = name.lower().rstrip(". ")  # Windows ignores trailing dots/spaces
        hit = self._name_cache.get(n)
        if hit is None:
            hit = bool(self._names_rx and self._names_rx.match(n))
            if len(self._name_cache) > 50000:
                self._name_cache.clear()
            self._name_cache[n] = hit
        return hit

    def check_raw(self, raw):
        if not isinstance(raw, str) or not raw.strip():
            raise PathDenied("empty path")
        if "\x00" in raw:
            raise PathDenied("NUL byte in path")
        p = os.path.expandvars(os.path.expanduser(raw.strip()))
        p = p.replace("/", "\\")
        if p.startswith("\\\\"):
            raise PathDenied("UNC and device paths (\\\\server, \\\\?\\, \\\\.\\) are not allowed")
        if not _DRIVE_RE.match(p):
            raise PathDenied("use an absolute path with a drive letter, e.g. C:\\Users\\...")
        if ":" in p[2:]:
            raise PathDenied("alternate data streams (file:stream) are not allowed")
        if "~" in p and re.search(r"~\d", p):
            # 8.3 short names could hide a protected long name; refuse them.
            raise PathDenied("8.3 short path names are not allowed; use the full name")
        return p

    def resolve(self, raw, must_exist=False):
        """Return the checked real path, or raise PathDenied."""
        p = self.check_raw(raw)
        lexical = os.path.normpath(p)
        real = _realpath(lexical)
        for candidate in (lexical, real):
            self._check_resolved(candidate)
        if must_exist and not os.path.exists(real):
            raise FileNotFoundError(raw)
        return real

    def _check_resolved(self, p):
        drive, tail = ntpath.splitdrive(p)
        for part in tail.split("\\"):
            if part and self.name_is_protected(part):
                raise PathDenied(f"protected name '{part}' (keys/passwords are blocked)")
        for d in self.denied_paths:
            if _is_within(p, d):
                raise PathDenied("this folder is protected (keys, passwords or the tool's own data)")
        if not any(_is_within(p, r) for r in self.allowed_roots):
            raise PathDenied("path is outside the allowed folders: " + "; ".join(self.allowed_roots))

    def is_allowed(self, raw):
        try:
            self.resolve(raw)
            return True
        except (PathDenied, FileNotFoundError):
            return False

    def entry_hidden_fast(self, entry):
        """entry_hidden for a DirEntry of a folder that was already checked: an ordinary entry (not a link,
        junction or other reparse point) has the folder's real path plus its name, so only the name and the
        protected folders need checking (no file is opened). Anything else gets the full check."""
        try:
            attrs = entry.stat(follow_symlinks=False).st_file_attributes
        except (OSError, AttributeError):
            return self.entry_hidden(entry.path)
        if attrs & 0x400:  # FILE_ATTRIBUTE_REPARSE_POINT
            return self.entry_hidden(entry.path)
        if self.name_is_protected(entry.name):
            return True
        return any(_is_within(entry.path, d) for d in self.denied_paths)

    def entry_hidden(self, full_path):
        """For listings/searches: True if this entry must not be shown."""
        try:
            self._check_resolved(_realpath(full_path))
            return False
        except PathDenied:
            return True

    def is_root(self, p):
        return any(_norm(p) == _norm(r) for r in self.allowed_roots)
