"""Minimal OAuth 2.1 authorization server for one owner.

* Authorization code flow with PKCE (S256 only).
* Clients: the static client from the config (client_id + client_secret,
  pasted into the AI app by the user) and, if enabled, dynamically registered
  clients (RFC 7591). Redirect URIs must match the configured allow-list.
* The consent page asks for a one-time APPROVAL CODE that is printed only in
  the local server window. Someone who learns the public URL cannot approve
  access without seeing this PC's screen. The code rotates after every use and
  after too many wrong attempts.
* Tokens are random, stored only as SHA-256 hashes in state/tokens.json.
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
import urllib.parse

from . import pages


# Redirect URIs of known MCP clients, always allowed in addition to the config list.
KNOWN_CLIENT_REDIRECTS = [
    "https://chatgpt.com/", "https://chat.openai.com/", "https://platform.openai.com/",  # ChatGPT
    "https://claude.ai/api/mcp/auth_callback", "https://claude.com/api/mcp/auth_callback",  # Claude apps
]


def _h(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _approval_code():
    # 12 chars from an unambiguous alphabet ~ 60 bits; shown as XXXX-XXXX-XXXX.
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    raw = "".join(secrets.choice(alphabet) for _ in range(12))
    return f"{raw[0:4]}-{raw[4:8]}-{raw[8:12]}"


class OAuthError(Exception):
    def __init__(self, error, description="", status=400):
        super().__init__(description or error)
        self.error = error
        self.description = description
        self.status = status


class OAuthStore:
    def __init__(self, cfg, audit, on_new_code=None):
        self.cfg = cfg
        self.o = cfg["oauth"]
        self.audit = audit
        self.on_new_code = on_new_code
        self.lock = threading.RLock()
        self.path = os.path.join(cfg.state_dir, "tokens.json")
        self.pending = {}  # req_id -> authorization request
        self.codes = {}    # hash(code) -> grant
        self.failures = 0
        self.approval_code = None
        self._load()
        self.rotate_approval_code(reason="startup")

    # ---------------- persistence ----------------
    def _load(self):
        self.tokens = {}   # hash -> record (access)
        self.refresh = {}  # hash -> record
        self.clients = {}  # client_id -> registered client
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    d = json.load(f)
                self.tokens = d.get("access", {})
                self.refresh = d.get("refresh", {})
                self.clients = d.get("clients", {})
            except (OSError, ValueError):
                pass
        self._purge()

    def _save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"access": self.tokens, "refresh": self.refresh, "clients": self.clients}, f)
        os.replace(tmp, self.path)

    def _purge(self):
        now = time.time()
        self.tokens = {k: v for k, v in self.tokens.items() if v["exp"] > now}
        self.refresh = {k: v for k, v in self.refresh.items() if v["exp"] > now}

    def revoke_all(self):
        with self.lock:
            self.tokens, self.refresh, self.codes, self.pending = {}, {}, {}, {}
            self._save()
        self.audit.write("auth.revoke_all")

    # ---------------- approval code ----------------
    def rotate_approval_code(self, reason=""):
        with self.lock:
            self.approval_code = _approval_code()
            self.failures = 0
            code = self.approval_code
        self.audit.write("auth.approval_code_rotated", reason=reason)
        if self.on_new_code:
            self.on_new_code(code)
        return code

    # ---------------- metadata ----------------
    def as_metadata(self, base):
        md = {
            "issuer": base,
            "authorization_endpoint": base + "/authorize",
            "token_endpoint": base + "/token",
            "revocation_endpoint": base + "/revoke",
            "response_types_supported": ["code"],
            "grant_types_supported": ["authorization_code", "refresh_token"],
            "code_challenge_methods_supported": ["S256"],
            "token_endpoint_auth_methods_supported": ["client_secret_post", "client_secret_basic", "none"],
            "scopes_supported": ["pc"],
        }
        if self.o.get("allow_dynamic_registration"):
            md["registration_endpoint"] = base + "/register"
        return md

    @staticmethod
    def resource_metadata(base):
        return {
            "resource": base + "/mcp",
            "authorization_servers": [base],
            "scopes_supported": ["pc"],
            "bearer_methods_supported": ["header"],
            "resource_name": "PC Control MCP",
        }

    # ---------------- clients ----------------
    def redirect_allowed(self, uri):
        try:
            u = urllib.parse.urlsplit(uri)
        except ValueError:
            return False
        if u.fragment:
            return False
        if u.scheme == "https" and u.netloc:
            prefixes = list(self.o.get("allowed_redirect_uri_prefixes", [])) + KNOWN_CLIENT_REDIRECTS
            return any(uri.startswith(p) for p in prefixes)
        if u.scheme == "http" and self.o.get("allow_loopback_redirects"):
            return u.hostname in ("127.0.0.1", "localhost", "::1")
        return False

    def register(self, body):
        if not self.o.get("allow_dynamic_registration"):
            raise OAuthError("access_denied", "dynamic client registration is disabled", 403)
        uris = body.get("redirect_uris") or []
        if not isinstance(uris, list) or not uris:
            raise OAuthError("invalid_redirect_uri", "redirect_uris required")
        for u in uris:
            if not isinstance(u, str) or not self.redirect_allowed(u):
                raise OAuthError("invalid_redirect_uri", f"redirect URI not allowed: {u}")
        with self.lock:
            if len(self.clients) >= 50:
                raise OAuthError("access_denied", "too many registered clients; run pcctl.py revoke", 429)
            cid = "dyn-" + secrets.token_hex(12)
            name = str(body.get("client_name") or "unnamed")[:80]
            rec = {"client_id": cid, "client_name": name, "redirect_uris": uris,
                   "token_endpoint_auth_method": "none", "created": int(time.time())}
            self.clients[cid] = rec
            self._save()
        self.audit.write("auth.client_registered", client_id=cid, client_name=name, redirect_uris=uris)
        out = dict(rec)
        out["client_id_issued_at"] = rec["created"]
        out["grant_types"] = ["authorization_code", "refresh_token"]
        out["response_types"] = ["code"]
        return out

    def _client(self, client_id):
        if client_id and client_id == self.o.get("client_id"):
            return {"client_id": client_id, "client_name": "OAuth client (static credentials)",
                    "redirect_uris": None, "confidential": True}
        c = self.clients.get(client_id)
        if c:
            c = dict(c)
            c["confidential"] = False
        return c

    def _check_client_secret(self, client_id, secret):
        expected = self.o.get("client_secret") or ""
        return bool(secret) and hmac.compare_digest(secret.encode(), expected.encode())

    # ---------------- authorize ----------------
    def start_authorize(self, q, accept_language=""):
        """Validate an /authorize request; return a pending request id."""
        client_id = q.get("client_id", "")
        client = self._client(client_id)
        if not client:
            raise OAuthError("invalid_client", "unknown client_id", 400)
        redirect_uri = q.get("redirect_uri", "")
        if not redirect_uri or not self.redirect_allowed(redirect_uri):
            raise OAuthError("invalid_request", "redirect_uri missing or not allowed", 400)
        if client["redirect_uris"] is not None and redirect_uri not in client["redirect_uris"]:
            raise OAuthError("invalid_request", "redirect_uri not registered for this client", 400)
        if q.get("response_type") != "code":
            raise OAuthError("unsupported_response_type", "response_type must be code")
        if q.get("code_challenge_method", "S256") != "S256" or not q.get("code_challenge"):
            raise OAuthError("invalid_request", "PKCE with S256 is required")
        req_id = secrets.token_urlsafe(24)
        with self.lock:
            # keep at most 20 pending requests
            if len(self.pending) > 20:
                oldest = sorted(self.pending.items(), key=lambda kv: kv[1]["t"])[:len(self.pending) - 20]
                for k, _ in oldest:
                    self.pending.pop(k, None)
            self.pending[req_id] = {
                "client_id": client_id, "client_name": client["client_name"],
                "redirect_uri": redirect_uri, "state": q.get("state", ""),
                "code_challenge": q["code_challenge"], "scope": q.get("scope", "pc"),
                "resource": q.get("resource", ""), "t": time.time(),
                "lang": pages.pick_lang(q.get("lang", ""), accept_language),
            }
        self.audit.write("auth.authorize_requested", client_id=client_id, redirect_uri=redirect_uri)
        return req_id, self.pending[req_id]

    def consent_page(self, req_id, pending, error_key=""):
        return pages.consent(req_id, pending, self.cfg, pending.get("lang", "en"), error_key)

    def get_pending(self, req_id, lang=""):
        """Re-open a pending request (used by the language switch link)."""
        with self.lock:
            pending = self.pending.get(req_id)
            if not pending or time.time() - pending["t"] > 600:
                raise OAuthError("invalid_request", "authorization request expired; start again from your AI app")
            if lang in pages.TEXT:
                pending["lang"] = lang
            return pending

    def finish_authorize(self, form):
        """Handle the consent POST. Returns (redirect_url, None) or (None, (req_id, pending, error))."""
        req_id = form.get("req_id", "")
        with self.lock:
            pending = self.pending.get(req_id)
            if not pending or time.time() - pending["t"] > 600:
                self.pending.pop(req_id, None)
                raise OAuthError("invalid_request", "authorization request expired; start again from your AI app")
            if form.get("lang") in pages.TEXT:
                pending["lang"] = form["lang"]
            if form.get("decision") == "deny":
                self.pending.pop(req_id, None)
                self.audit.write("auth.denied_by_user", client_id=pending["client_id"])
                return self._redirect(pending, {"error": "access_denied"}), None
            given = (form.get("approval_code") or "").strip().upper().replace(" ", "")
            if "-" not in given and len(given) == 12:
                given = f"{given[0:4]}-{given[4:8]}-{given[8:12]}"
            ok = hmac.compare_digest(given.encode(), (self.approval_code or "").encode())
            if not ok:
                self.failures += 1
                self.audit.write("auth.approval_code_wrong", client_id=pending["client_id"], failures=self.failures)
                if self.failures >= int(self.o.get("approval_max_failures", 5)):
                    self.pending.clear()
                    self.rotate_approval_code(reason="too many wrong attempts")
                    raise OAuthError("access_denied", "too many wrong codes; a new code is shown in the server window. Start again from your AI app.", 403)
                return None, (req_id, pending, "wrong_code")
            self.pending.pop(req_id, None)
            code = secrets.token_urlsafe(32)
            self.codes[_h(code)] = dict(pending, exp=time.time() + 120)
        self.audit.write("auth.approved", client_id=pending["client_id"])
        self.rotate_approval_code(reason="used")
        return self._redirect(pending, {"code": code}), None

    @staticmethod
    def _redirect(pending, params):
        if pending.get("state"):
            params["state"] = pending["state"]
        sep = "&" if "?" in pending["redirect_uri"] else "?"
        return pending["redirect_uri"] + sep + urllib.parse.urlencode(params)

    # ---------------- token ----------------
    def _authenticate_client(self, form, basic):
        client_id = form.get("client_id", "")
        secret = form.get("client_secret", "")
        if basic:
            client_id, secret = basic
        client = self._client(client_id)
        if not client:
            raise OAuthError("invalid_client", "unknown client", 401)
        if client["confidential"] and not self._check_client_secret(client_id, secret):
            self.audit.write("auth.bad_client_secret", client_id=client_id)
            raise OAuthError("invalid_client", "client authentication failed", 401)
        return client_id

    def token(self, form, basic=None):
        gt = form.get("grant_type")
        client_id = self._authenticate_client(form, basic)
        with self.lock:
            self._purge()
            if gt == "authorization_code":
                grant = self.codes.pop(_h(form.get("code", "")), None)
                if not grant or grant["exp"] < time.time():
                    raise OAuthError("invalid_grant", "code invalid or expired")
                if grant["client_id"] != client_id:
                    raise OAuthError("invalid_grant", "code was issued to another client")
                if form.get("redirect_uri") and form["redirect_uri"] != grant["redirect_uri"]:
                    raise OAuthError("invalid_grant", "redirect_uri mismatch")
                verifier = form.get("code_verifier", "")
                digest = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
                if not verifier or not hmac.compare_digest(digest, grant["code_challenge"]):
                    self.audit.write("auth.pkce_failed", client_id=client_id)
                    raise OAuthError("invalid_grant", "PKCE verification failed")
                scope = grant["scope"]
            elif gt == "refresh_token":
                rec = self.refresh.pop(_h(form.get("refresh_token", "")), None)
                if not rec or rec["exp"] < time.time() or rec["client_id"] != client_id:
                    self._save()
                    raise OAuthError("invalid_grant", "refresh token invalid")
                scope = rec["scope"]
            else:
                raise OAuthError("unsupported_grant_type", "unsupported grant_type")
            access = secrets.token_urlsafe(40)
            refresh = secrets.token_urlsafe(40)
            ttl = int(self.o.get("access_token_ttl_sec", 3600))
            now = time.time()
            self.tokens[_h(access)] = {"client_id": client_id, "scope": scope, "exp": now + ttl}
            self.refresh[_h(refresh)] = {"client_id": client_id, "scope": scope,
                                         "exp": now + int(self.o.get("refresh_token_ttl_sec", 2592000))}
            self._save()
        self.audit.write("auth.token_issued", client_id=client_id, grant_type=gt)
        return {"access_token": access, "token_type": "Bearer", "expires_in": ttl,
                "refresh_token": refresh, "scope": scope}

    def revoke(self, token):
        with self.lock:
            h = _h(token or "")
            hit = self.tokens.pop(h, None) or self.refresh.pop(h, None)
            self._save()
        if hit:
            self.audit.write("auth.token_revoked", client_id=hit["client_id"])

    # ---------------- bearer check ----------------
    def check_bearer(self, token):
        """Return the client id for a valid token, else None."""
        if not token:
            return None
        flag = os.path.join(self.cfg.state_dir, "revoke.request")
        if os.path.exists(flag):  # written by `pcctl.py revoke` while the server runs
            try:
                os.remove(flag)
            except OSError:
                pass
            self.revoke_all()
        local = self.cfg.get("local_api_token") or ""
        if local and hmac.compare_digest(token.encode(), local.encode()):
            return "local-api-token"
        digest = _h(token)
        for c in self._local_clients():
            if hmac.compare_digest(digest, c.get("token_sha256", "")):
                return "local:" + c["name"]
        with self.lock:
            rec = self.tokens.get(digest)
            if rec and rec["exp"] > time.time():
                return rec["client_id"]
        return None

    # ---------------- per-client profiles ----------------
    def _local_clients(self):
        """Named local clients from the config file, re-read when the file changes (no restart needed)."""
        path = self.cfg.path
        if path and os.path.exists(path):
            m = os.path.getmtime(path)
            if m != getattr(self, "_lc_mtime", None):
                try:
                    with open(path, "r", encoding="utf-8-sig") as f:
                        self.cfg.data["local_clients"] = json.load(f).get("local_clients", [])
                    self._lc_mtime = m
                except (OSError, ValueError):
                    pass
        return list(self.cfg.get("local_clients") or [])

    def profile(self, client_id):
        """Display name and access mode of a connected client."""
        cid = str(client_id or "")
        if cid == "local-api-token":
            return {"name": "Local API token", "read_only": False}
        if cid.startswith("local:"):
            name = cid[6:]
            c = next((c for c in self._local_clients() if c.get("name") == name), None)
            return {"name": name, "read_only": bool(c and c.get("read_only"))}
        c = self._client(cid)
        return {"name": c["client_name"] if c else cid, "read_only": False}
