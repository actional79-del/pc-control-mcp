import base64
import json
import os
import re
import unittest
import urllib.parse

from helpers import Sandbox, pkce

REDIRECT = "https://chatgpt.com/connector_platform_oauth_redirect"


class AuthTests(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox().start()
        self.oauth = self.sb.server.oauth

    def tearDown(self):
        self.sb.close()

    # ---------------------------------------------------------------- helpers
    def authorize(self, client_id, redirect=REDIRECT, challenge=None, state="st-1"):
        q = {"response_type": "code", "client_id": client_id, "redirect_uri": redirect,
             "code_challenge": challenge, "code_challenge_method": "S256", "state": state, "scope": "pc"}
        st, _, body = self.sb.request("GET", "/authorize?" + urllib.parse.urlencode(q))
        return st, body.decode()

    def consent(self, page, code):
        req_id = re.search(r'name="req_id" value="([^"]+)"', page).group(1)
        return self.sb.request("POST", "/authorize", form={"req_id": req_id, "approval_code": code,
                                                           "decision": "approve"})

    def full_flow(self, client_id, secret=None):
        verifier, challenge = pkce()
        st, page = self.authorize(client_id, challenge=challenge)
        self.assertEqual(st, 200, page)
        st, hd, _ = self.consent(page, self.oauth.approval_code)
        self.assertEqual(st, 302)
        loc = urllib.parse.urlsplit(hd["Location"])
        self.assertTrue(hd["Location"].startswith(REDIRECT))
        q = urllib.parse.parse_qs(loc.query)
        self.assertEqual(q["state"], ["st-1"])
        form = {"grant_type": "authorization_code", "code": q["code"][0], "redirect_uri": REDIRECT,
                "code_verifier": verifier, "client_id": client_id}
        if secret:
            form["client_secret"] = secret
        st, _, raw = self.sb.request("POST", "/token", form=form)
        self.assertEqual(st, 200, raw)
        return json.loads(raw)

    # ------------------------------------------------------------------ tests
    def test_no_token_401_with_discovery(self):
        st, hd, d = self.sb.rpc("tools/list", token="")
        self.assertEqual(st, 401)
        self.assertIn("resource_metadata=", hd["WWW-Authenticate"])
        st, _, raw = self.sb.request("GET", "/.well-known/oauth-protected-resource")
        md = json.loads(raw)
        self.assertEqual(st, 200)
        st, _, raw = self.sb.request("GET", "/.well-known/oauth-authorization-server")
        asm = json.loads(raw)
        self.assertIn("S256", asm["code_challenge_methods_supported"])
        self.assertEqual(md["authorization_servers"], [asm["issuer"]])

    def test_wrong_token_401(self):
        for tok in ["x", "Bearer", self.sb.token[:-1] + ("A" if self.sb.token[-1] != "A" else "B"),
                    self.sb.cfg["oauth"]["client_secret"]]:
            st, _, _ = self.sb.rpc("tools/list", token=tok)
            self.assertEqual(st, 401, tok[:6])
        st, _, _ = self.sb.request("GET", "/mcp")
        self.assertEqual(st, 401)

    def test_local_token_ok(self):
        st, hd, d = self.sb.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                               "clientInfo": {"name": "t", "version": "1"}})
        self.assertEqual(st, 200)
        self.assertIn("Mcp-Session-Id", hd)
        st, _, d = self.sb.rpc("tools/list")
        self.assertEqual(st, 200)
        self.assertTrue(any(t["name"] == "run_powershell" for t in d["result"]["tools"]))

    def test_static_client_full_flow(self):
        o = self.sb.cfg["oauth"]
        tok = self.full_flow(o["client_id"], o["client_secret"])
        st, _, d = self.sb.rpc("tools/list", token=tok["access_token"])
        self.assertEqual(st, 200)
        # refresh
        st, _, raw = self.sb.request("POST", "/token", form={
            "grant_type": "refresh_token", "refresh_token": tok["refresh_token"],
            "client_id": o["client_id"], "client_secret": o["client_secret"]})
        self.assertEqual(st, 200)
        new = json.loads(raw)
        st, _, _ = self.sb.rpc("tools/list", token=new["access_token"])
        self.assertEqual(st, 200)
        # the old refresh token is single-use
        st, _, _ = self.sb.request("POST", "/token", form={
            "grant_type": "refresh_token", "refresh_token": tok["refresh_token"],
            "client_id": o["client_id"], "client_secret": o["client_secret"]})
        self.assertEqual(st, 400)

    def test_static_client_wrong_secret_basic_and_post(self):
        o = self.sb.cfg["oauth"]
        verifier, challenge = pkce()
        st, page = self.authorize(o["client_id"], challenge=challenge)
        st, hd, _ = self.consent(page, self.oauth.approval_code)
        code = urllib.parse.parse_qs(urllib.parse.urlsplit(hd["Location"]).query)["code"][0]
        st, _, _ = self.sb.request("POST", "/token", form={
            "grant_type": "authorization_code", "code": code, "code_verifier": verifier,
            "client_id": o["client_id"], "client_secret": "wrong" * 10})
        self.assertEqual(st, 401)
        basic = base64.b64encode(f"{o['client_id']}:{o['client_secret']}".encode()).decode()
        st, _, raw = self.sb.request("POST", "/token", headers={"Authorization": "Basic " + basic}, form={
            "grant_type": "authorization_code", "code": code, "code_verifier": verifier})
        self.assertEqual(st, 200, raw)  # code still unused because client auth failed first

    def test_dynamic_registration_flow(self):
        st, _, raw = self.sb.request("POST", "/register", body={"client_name": "ChatGPT", "redirect_uris": [REDIRECT]})
        self.assertEqual(st, 201, raw)
        cid = json.loads(raw)["client_id"]
        tok = self.full_flow(cid)
        st, _, _ = self.sb.rpc("tools/list", token=tok["access_token"])
        self.assertEqual(st, 200)

    def test_register_rejects_foreign_redirect(self):
        for bad in ["https://evil.example/cb", "http://evil.example/cb", "https://chatgpt.com.evil.example/x",
                    "javascript:alert(1)"]:
            st, _, _ = self.sb.request("POST", "/register", body={"redirect_uris": [bad]})
            self.assertEqual(st, 400, bad)

    def test_authorize_rejects_bad_requests(self):
        o = self.sb.cfg["oauth"]
        _, ch = pkce()
        self.assertEqual(self.authorize("nope", challenge=ch)[0], 400)
        self.assertEqual(self.authorize(o["client_id"], redirect="https://evil.example/cb", challenge=ch)[0], 400)
        self.assertEqual(self.authorize(o["client_id"], challenge="")[0], 400)  # PKCE required

    def test_wrong_approval_code_and_lockout(self):
        o = self.sb.cfg["oauth"]
        _, ch = pkce()
        st, page = self.authorize(o["client_id"], challenge=ch)
        first_code = self.oauth.approval_code
        for i in range(4):
            st, _, body = self.consent(page, "AAAA-BBBB-CCCC")
            self.assertEqual(st, 200)
            self.assertIn('data-error="wrong_code"', body.decode())
        st, _, _ = self.consent(page, "AAAA-BBBB-CCCC")
        self.assertEqual(st, 403)  # 5th wrong attempt -> locked
        self.assertNotEqual(self.oauth.approval_code, first_code)  # code rotated
        st, _, _ = self.consent(page, self.oauth.approval_code)
        self.assertEqual(st, 400)  # pending request was discarded

    def test_code_rotates_after_use_and_pkce_enforced(self):
        o = self.sb.cfg["oauth"]
        verifier, ch = pkce()
        st, page = self.authorize(o["client_id"], challenge=ch)
        used = self.oauth.approval_code
        st, hd, _ = self.consent(page, used)
        self.assertEqual(st, 302)
        self.assertNotEqual(self.oauth.approval_code, used)
        code = urllib.parse.parse_qs(urllib.parse.urlsplit(hd["Location"]).query)["code"][0]
        st, _, _ = self.sb.request("POST", "/token", form={
            "grant_type": "authorization_code", "code": code, "code_verifier": "wrong-verifier-" * 4,
            "client_id": o["client_id"], "client_secret": o["client_secret"]})
        self.assertEqual(st, 400)
        # the second page with the OLD approval code must fail
        _, ch2 = pkce()
        st, page2 = self.authorize(o["client_id"], challenge=ch2)
        st, _, body = self.consent(page2, used)
        self.assertIn('data-error="wrong_code"', body.decode())

    def test_deny_button(self):
        o = self.sb.cfg["oauth"]
        _, ch = pkce()
        st, page = self.authorize(o["client_id"], challenge=ch)
        req_id = re.search(r'name="req_id" value="([^"]+)"', page).group(1)
        st, hd, _ = self.sb.request("POST", "/authorize", form={"req_id": req_id, "decision": "deny"})
        self.assertEqual(st, 302)
        self.assertIn("error=access_denied", hd["Location"])

    def test_revoke_all_and_flag_file(self):
        o = self.sb.cfg["oauth"]
        tok = self.full_flow(o["client_id"], o["client_secret"])
        with open(os.path.join(self.sb.cfg.state_dir, "revoke.request"), "w") as f:
            f.write("1")
        st, _, _ = self.sb.rpc("tools/list", token=tok["access_token"])
        self.assertEqual(st, 401)

    def test_tokens_stored_hashed(self):
        o = self.sb.cfg["oauth"]
        tok = self.full_flow(o["client_id"], o["client_secret"])
        with open(os.path.join(self.sb.cfg.state_dir, "tokens.json"), encoding="utf-8") as f:
            stored = f.read()
        self.assertNotIn(tok["access_token"], stored)
        self.assertNotIn(tok["refresh_token"], stored)

    def test_foreign_origin_refused(self):
        st, _, raw = self.sb.request("POST", "/mcp", body={"jsonrpc": "2.0", "id": 1, "method": "ping"},
                                     headers={"Authorization": "Bearer " + self.sb.token,
                                              "Origin": "https://evil.example"})
        self.assertEqual(st, 403)

    def test_config_rejects_public_bind(self):
        from app.config import Config
        with self.assertRaises(ValueError):
            Config(dict(self.sb.cfg.data, host="0.0.0.0"), path=self.sb.cfg_path)

    def test_audit_has_no_secrets(self):
        o = self.sb.cfg["oauth"]
        tok = self.full_flow(o["client_id"], o["client_secret"])
        self.sb.rpc("tools/list", token="bad-token")
        log = open(self.sb.server.audit.path_for_today(), encoding="utf-8").read()
        for secret in (tok["access_token"], tok["refresh_token"], o["client_secret"], self.sb.token):
            self.assertNotIn(secret, log)
        self.assertIn("auth.approved", log)
        self.assertIn("auth.rejected", log)


if __name__ == "__main__":
    unittest.main()
