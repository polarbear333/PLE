"""Offline PLE sign-in tests. Only synthetic data and a one-shot loopback browser."""
import base64
import contextlib
import hashlib
import http.client
import io
import json
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

from tools import plan_login as login

try:
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa
except ImportError:
    jwt = None

CLIENT = "oaiapp_test_1"
DISCOVERY = {"issuer": login.ISSUER, "authorization_endpoint": login.AUTHORIZE,
             "token_endpoint": login.TOKEN, "jwks_uri": login.ISSUER + "/.well-known/jwks.json",
             "revocation_endpoint": login.ISSUER + "/api/accounts/oauth/revoke"}


def grant(**changes):
    return dict({"token_type": "Bearer", "access_token": "synthetic-access",
                 "refresh_token": "synthetic-refresh", "scope": login.SCOPES,
                 "expires_in": 3600}, **changes)


class AuthBoundary(unittest.TestCase):
    def test_login_request_pkce_and_returning_account(self):
        redirect = "http://127.0.0.1:13331/auth/callback"
        first = login._Attempt("urn:uuid:fixture", redirect)
        later = login._Attempt("urn:uuid:fixture", redirect, CLIENT)
        original = parse_qs(urlsplit(first.url).query)
        again = parse_qs(urlsplit(later.url).query)
        self.assertEqual(original["client_id"], [login.DYNAMIC])
        self.assertEqual(original["agent_name_hint"], ["PLE Lab"])
        self.assertNotIn("agent_name_hint", again)
        self.assertNotIn("prompt", again)
        self.assertEqual(again["client_id"], [CLIENT])
        self.assertNotEqual(first.nonce, later.nonce)
        self.assertNotEqual(first.state, later.state)
        self.assertNotEqual(first.verifier, later.verifier)
        self.assertEqual(original["code_challenge_method"], ["S256"])
        self.assertNotIn(first.verifier, first.url)
        self.assertEqual(original["resource"], [login.RESOURCE])
        self.assertEqual(original["scope"], [login.SCOPES])
        with patch.object(login, "_request") as post:
            later.exchange(urlencode(dict(code="example", state=later.state)))
            form = post.call_args.kwargs["form"]
            self.assertEqual(form["redirect_uri"], redirect)
            self.assertEqual(form["client_id"], CLIENT)
            self.assertNotIn("client_secret", form)
            digest = hashlib.sha256(form["code_verifier"].encode()).digest()
            self.assertEqual(again["code_challenge"], [base64.urlsafe_b64encode(digest).decode().rstrip("=")])

    def test_bad_callbacks_never_exchange(self):
        with patch.object(login, "_request") as request:
            for pending, args in [(None, {}), (None, {"client_id": login.DYNAMIC}),
                                  (None, {"state": "wrong", "client_id": CLIENT}),
                                  (None, {"code": "", "client_id": CLIENT}),
                                  (CLIENT, {"client_id": "alternate"}),
                                  (CLIENT, {"iss": "https://example.invalid"}),
                                  (CLIENT, {"error": "access_denied"})]:
                attempt = login._Attempt("host", "http://127.0.0.1:1234/auth/callback", pending)
                query = urlencode(dict(dict(code="fixture", state=attempt.state), **args))
                with self.assertRaises(login.PlanLoginError):
                    attempt.exchange(query)
            with self.assertRaises(login.PlanLoginError):
                attempt.exchange("state=x&state=y&code=fixture")
            request.assert_not_called()

    def test_reject_redirects_no_secret_in_errors(self):
        with patch("http.client.HTTPSConnection") as ctor:
            res = ctor.return_value.getresponse.return_value
            res.status = 302
            res.read.return_value = b'{"error":"synthetic-secret"}'
            with self.assertRaises(login.PlanLoginError) as exc:
                login._request(login.TOKEN, form={"code": "private-code"})
            self.assertEqual(exc.exception.status, 302)
            self.assertNotIn("synthetic-secret", str(exc.exception))
            self.assertNotIn("private-code", str(exc.exception))
            self.assertEqual(ctor.call_count, 1)
            ctor.return_value.close.assert_called_once()
            for url in ("https://evil.example/authorize", "http://auth.openai.com/token",
                        "https://auth.openai.com@evil.example/token"):
                with self.assertRaises(login.PlanLoginError):
                    login._request(url, form={"code": "fixture"})
            self.assertEqual(ctor.call_count, 1)

    def test_reject_discovery_endpoint_substitution(self):
        for k in DISCOVERY:
            with patch.object(login, "_request", return_value=dict(DISCOVERY, **{k: "https://evil.example"})):
                with self.assertRaises(login.PlanLoginError):
                    login._discovery()

    def test_denied_grant_no_fallback(self):
        for changes in ({"scope": "openid profile"}, {"scope": ""}, {"scope": None},
                        {"refresh_token": ""}, {"token_type": "Basic"}, {"expires_in": 0},
                        {"access_token": "x\nHeader:test"}, {"earliest_refresh_at": "bad"}):
            with self.assertRaises(login.PlanLoginError):
                login._tokens(grant(**changes))
        with tempfile.TemporaryDirectory() as d, patch.object(login, "_request") as http:
            session = login.PlanSession(Path(d))
            with self.assertRaises(login.PlanLoginError):
                session.models()
            http.assert_not_called()


@unittest.skipUnless(jwt, "Host-only tests require PyJWT[crypto] 2.x")
class LocalFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.jwk = dict(json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(cls.key.public_key())),
                       kid="fixture", alg="RS256")

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.directory = Path(d.name)
        self.session = login.PlanSession(self.directory)
        self.grants = []
        self.browser_pages = []
        self.changes = {}
        self.current_subject = "private-example-subject"
        self.query = None
        self.choice = "new"
        self.refreshes = 0
        self.revoke = True
        mock = patch.object(login, "_request", side_effect=self.fake_openai)
        self.http = mock.start()
        self.addCleanup(mock.stop)

    def signed(self, nonce, **changes):
        now = int(time.time())
        claims = dict(iss=login.ISSUER, aud=CLIENT, nonce=nonce, sub=self.current_subject,
                      iat=now, exp=now + 500)
        return jwt.encode(dict(claims, **changes), self.key, algorithm="RS256", headers={"kid": "fixture"})

    def fake_openai(self, url, form=None, headers=None):
        if url == login.DISCOVERY:
            return DISCOVERY
        if url == DISCOVERY["jwks_uri"]:
            return {"keys": [self.jwk]}
        if url == login.TOKEN:
            self.grants.append(form)
            self.assertEqual(form["client_id"], CLIENT)
            if form["grant_type"] == "authorization_code":
                self.assertEqual(form["code"], "one-time-fixture")
                self.assertEqual(form["redirect_uri"], self.query["redirect_uri"])
                return grant(id_token=self.signed(self.query["nonce"]), **self.changes)
            self.assertEqual(form["grant_type"], "refresh_token")
            self.assertNotIn("scope", form)
            self.assertEqual(form["refresh_token"], "synthetic-refresh" if not self.refreshes
                             else f"replacement-{self.refreshes}")
            self.refreshes += 1
            return grant(access_token=f"new-{self.refreshes}",
                         refresh_token=f"replacement-{self.refreshes}", **self.changes)
        if url == login.RESOURCE + "/models":
            self.assertEqual(headers, {"Authorization": "Bearer synthetic-access"})
            return {"models": [{"slug": "visible-model", "display_name": "A model", "visibility": "list"},
                               {"slug": "private-model", "visibility": "hide"}]}
        if url == DISCOVERY["revocation_endpoint"]:
            self.assertEqual(form["client_id"], CLIENT)
            self.assertEqual(form["token_type_hint"], "refresh_token")
            if not self.revoke:
                raise login.PlanLoginError("Synthetic network failure")
            return {}
        self.fail("Unexpected request in the login flow.")

    def open_browser(self, url):
        uri = urlsplit(url)
        self.assertEqual(uri.hostname, "127.0.0.1")
        def visit(method, path, body=None):
            con = http.client.HTTPConnection(uri.hostname, uri.port, timeout=3)
            try:
                con.request(method, path, body=body, headers={"Origin": "http://" + uri.netloc})
                response = con.getresponse()
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                self.assertEqual(response.headers["Referrer-Policy"],
                                 "same-origin" if path == uri.path else "no-referrer")
                self.browser_pages.append(response.read().decode())
                return response.status, response.headers.get("Location")
            finally:
                con.close()

        self.assertEqual(visit("GET", uri.path)[0], 200)
        self.assertIn("Continue with ChatGPT", self.browser_pages[-1])
        status, location = visit("POST", uri.path, urlencode({"account": self.choice}))
        self.assertEqual(status, 303)
        self.assertEqual(location.split("?", 1)[0], login.AUTHORIZE)
        self.query = {k: v[0] for k, v in parse_qs(urlsplit(location).query).items()}
        self.assertEqual(self.query["redirect_uri"], "http://" + uri.netloc + "/auth/callback")
        params = {"code": "one-time-fixture", "state": self.query["state"]}
        if self.choice == "new":
            params["client_id"] = CLIENT
        return visit("GET", "/auth/callback?" + urlencode(params))[0]

    def connect(self):
        with ThreadPoolExecutor(1) as worker, contextlib.redirect_stderr(io.StringIO()) as errors:
            def start(url):
                self.result = worker.submit(self.open_browser, url)
            try:
                self.session.login(timeout=5, open_url=start)
            finally:
                self.result.result(timeout=5)
                self.assertNotIn("one-time-fixture", errors.getvalue())

    def test_browser_models_and_returning_registration(self):
        self.connect()
        self.assertEqual(self.result.result(), 200)
        self.assertEqual(self.session.account_label, "Registration 1")
        self.assertEqual(self.session.models(), ["visible-model"])
        self.assertEqual(self.session.model_labels, {"visible-model": "A model"})
        before = self.query
        saved = next(self.directory.iterdir()).read_text()
        for s in ("one-time-fixture", "synthetic-access", "synthetic-refresh",
                  self.current_subject, "access_token", "id_token", "refresh_token"):
            self.assertNotIn(s, saved + "".join(self.browser_pages))
        self.assertTrue(self.session.close())
        with self.assertRaises(login.PlanLoginError):
            self.session.headers()
        self.choice = "0"
        self.session = login.PlanSession(self.directory)
        self.connect()
        self.assertEqual(before["ext_agent_host_id"], self.query["ext_agent_host_id"])
        self.assertEqual(self.query["client_id"], CLIENT)
        self.assertNotIn("agent_name_hint", self.query)
        self.assertNotEqual(self.query["state"], before["state"])

    def test_saved_account_change_blocked(self):
        self.connect()
        self.session.close()
        self.choice = "0"
        self.current_subject = "other-user"
        with self.assertRaisesRegex(login.PlanLoginError, "identity changed"):
            self.connect()
        with self.assertRaises(login.PlanLoginError):
            self.session.headers()

    def test_missing_plan_scope_keeps_registration_disables_model(self):
        self.changes = {"scope": "openid profile offline_access"}
        with self.assertRaisesRegex(login.PlanLoginError, "plan and renewable"):
            self.connect()
        self.assertEqual(self.result.result(), 400)
        self.assertIn(CLIENT, next(self.directory.iterdir()).read_text())
        with self.assertRaises(login.PlanLoginError):
            self.session.headers()

    def test_rotating_tokens_serialized_and_failed_signout(self):
        self.connect()
        real_now = time.time()
        with patch.object(login.time, "time", return_value=real_now + 3550):
            with ThreadPoolExecutor(4) as pool:
                results = list(pool.map(lambda _: self.session.headers(), range(8)))
            self.assertEqual(self.refreshes, 1)
            self.assertTrue(all(r == {"Authorization": "Bearer new-1"} for r in results))
        with patch.object(login.time, "time", return_value=real_now + 7100):
            self.assertEqual(self.session.headers()["Authorization"], "Bearer new-2")
        self.assertEqual(self.refreshes, 2)
        self.revoke = False
        with patch.object(login.time, "sleep") as sleep:
            self.assertFalse(self.session.close())
            self.assertEqual(sleep.call_count, 2)
        with self.assertRaises(login.PlanLoginError):
            self.session.headers()

    def test_token_checks(self):
        nonce = "my-nonce"
        key = DISCOVERY["jwks_uri"]
        for modifications in ({"iss": "https://example.invalid"}, {"aud": "another-client"},
                              {"azp": "somebody-else"}, {"iat": int(time.time())+1000},
                              {"sub": ""}, {"exp": 1}):
            with self.assertRaises(login.PlanLoginError):
                login._subject(self.signed(nonce, **modifications), CLIENT, nonce, key)
        with self.assertRaises(login.PlanLoginError):
            login._subject(self.signed("different-nonce"), CLIENT, nonce, key)
        with self.assertRaises(login.PlanLoginError):
            login._subject(self.signed(nonce)[:-8] + "c2FtcGxl", CLIENT, nonce, key)

    def test_expired_refresh_stops(self):
        self.connect()
        self.http.side_effect = login.PlanLoginError("Expired", code="invalid_grant")
        with patch.object(login.time, "time", return_value=time.time() + 3700):
            with self.assertRaisesRegex(login.PlanLoginError, "Expired"):
                self.session.headers()
            with self.assertRaisesRegex(login.PlanLoginError, "sign-in is required"):
                self.session.headers()


if __name__ == "__main__":
    unittest.main()
