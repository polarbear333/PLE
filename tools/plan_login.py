"""Sign in with ChatGPT for the single-user PLE Lab development app.

Host only. Requires PyJWT[crypto] 2.x. Keep the private registration directory
stable, outside the repo, snapshots and task mounts. Tokens live in RAM only.
https://developers.openai.com/siwc/token-sharing-open-source/sign-in
https://developers.openai.com/siwc/token-sharing-open-source/profiles-and-sessions
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import http.client
import json
import os
import re
import secrets
import tempfile
import threading
import time
import uuid
import webbrowser
from dataclasses import dataclass
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

ISSUER = "https://auth.openai.com"
RESOURCE = "https://api.openai.com/v1"
USAGE_URL = "https://chatgpt.com/settings/usage"
AUTHORIZE = ISSUER + "/api/accounts/authorize"
TOKEN = ISSUER + "/api/accounts/oauth/token"
DISCOVERY = ISSUER + "/.well-known/openid-configuration"
SCOPES = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
DYNAMIC = "dynamic_agent_client"
APP = "PLE Lab"
_TERMINAL = {"invalid_grant", "invalid_refresh_token", "token_expired",
             "refresh_token_expired", "refresh_token_invalidated", "refresh_token_reused"}
_SAFE_CODES = _TERMINAL | {"access_denied", "invalid_client", "invalid_scope",
                           "subscription_sharing_user_not_eligible",
                           "subscription_sharing_usage_limit_exceeded",
                           "subscription_sharing_usage_unavailable"}


class PlanLoginError(RuntimeError):
    """Safe to display. Never include raw requests, token values or provider bodies."""

    def __init__(self, message, *, status=None, code=None):
        super().__init__(message)
        self.status, self.code = status, code


def _require(ok, message):
    if not ok:
        raise PlanLoginError(message)


def _request(url, *, form=None, headers=None):
    """Direct TLS only. Do not follow redirects, use netrc or log responses."""
    target = urlsplit(url)
    _require(target.scheme == "https" and target.netloc in {"auth.openai.com", "api.openai.com"}
             and not target.query and not target.fragment, "Unexpected OpenAI destination.")
    _require(form is None or target.netloc == "auth.openai.com", "Invalid form destination.")
    _require(not headers or url == RESOURCE + "/models", "Invalid catalog destination.")
    body = None if form is None else urlencode(form).encode("ascii")
    fields = {"Accept": "application/json", **(headers or {})}
    if form is not None:
        fields["Content-Type"] = "application/x-www-form-urlencoded"
    conn = http.client.HTTPSConnection(target.netloc, timeout=15)
    try:
        conn.request("GET" if body is None else "POST", target.path, body, fields)
        response = conn.getresponse()
        raw = response.read(2_000_001)
        _require(len(raw) <= 2_000_000, "OpenAI response is too large.")
        try:
            data = json.loads(raw) if raw else {}
        except (ValueError, UnicodeError):
            data = None
        if response.status != 200:
            code = data.get("error") if isinstance(data, dict) else None
            if isinstance(code, dict):
                code = code.get("code")
            if not isinstance(code, str) or code not in _SAFE_CODES:
                code = "request_failed"
            raise PlanLoginError(f"OpenAI returned HTTP {response.status} ({code}).",
                                 status=response.status, code=code)
        _require(isinstance(data, dict), "Invalid OpenAI response.")
        return data
    except (OSError, ValueError, http.client.HTTPException):
        raise PlanLoginError("OpenAI connection failed. Check connectivity before retrying.") from None
    finally:
        conn.close()


def _discovery():
    info = _request(DISCOVERY)
    expected = {"issuer": ISSUER, "authorization_endpoint": AUTHORIZE,
                "token_endpoint": TOKEN, "jwks_uri": ISSUER + "/.well-known/jwks.json",
                "revocation_endpoint": ISSUER + "/api/accounts/oauth/revoke"}
    _require(all(info.get(k) == v for k, v in expected.items()), "Unexpected OpenAI identity settings.")
    return expected


def _subject(token, client, nonce, jwks_uri, *, refresh=False):
    """Validate OpenID Connect identity using only the issuer's published keys."""
    try:
        import jwt
        header = jwt.get_unverified_header(token)
        kid = header["kid"]
        if header.get("alg") != "RS256" or not isinstance(kid, str) or not kid:
            raise ValueError
        keys = [k for k in _request(jwks_uri)["keys"]
                if k.get("kid") == kid and k.get("kty") == "RSA" and
                k.get("use", "sig") == "sig" and k.get("alg", "RS256") == "RS256"]
        if len(keys) != 1:
            raise ValueError
        key = jwt.PyJWK.from_dict(keys[0], algorithm="RS256").key
        required = ["iss", "aud", "sub", "exp", "iat"] + ([] if refresh else ["nonce"])
        claims = jwt.decode(token, key, algorithms=["RS256"], issuer=ISSUER, audience=client,
                            options={"require": required}, leeway=5)
        if "nonce" in claims and not hmac.compare_digest(claims["nonce"], nonce):
            raise ValueError
        aud = claims["aud"]
        if "azp" in claims or (isinstance(aud, list) and len(aud) > 1):
            if claims.get("azp") != client:
                raise ValueError
        if not claims["sub"].strip():
            raise ValueError
        return hashlib.sha256(claims["sub"].encode()).hexdigest()
    except PlanLoginError:
        raise
    except Exception:
        raise PlanLoginError("OpenAI identity verification failed.") from None


def _client_id(value):
    _require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9._~-]{1,256}", value)
             and value != DYNAMIC, "Registration needs a valid issued client ID.")
    return value


def _save(path, data):
    """Atomic registration metadata. Deliberately excludes all OAuth tokens."""
    tmp = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
    try:
        with tmp:
            json.dump(data, tmp)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


@dataclass(frozen=True, repr=False)
class _Tokens:
    access: str
    refresh: str
    expires: float
    renew: float
    scopes: frozenset[str]


def _tokens(data, previous=None):
    _require(str(data.get("token_type", "")).lower() == "bearer", "Missing bearer authorization.")
    scope = data.get("scope")
    if scope is None and previous is not None:
        scopes = previous.scopes
    else:
        scopes = frozenset(scope.split()) if isinstance(scope, str) else frozenset()
    _require({"chatgpt.tokens.use.direct", "resource.invoke", "offline_access"} <= scopes,
             "ChatGPT plan and renewable access are required. No other billing route will be used.")
    for name in ("access_token", "refresh_token"):
        _require(isinstance(data.get(name), str) and re.fullmatch(r"[!-~]+", data[name]),
                 "Missing or invalid OpenAI credentials.")
    _require(type(data.get("expires_in")) is int and data["expires_in"] > 0,
             "Invalid OpenAI token lifetime.")
    now = time.time()
    expires = now + data["expires_in"]
    earliest = data.get("earliest_refresh_at") or 0
    try:
        if isinstance(earliest, str) and not earliest.isdigit():
            earliest = datetime.fromisoformat(earliest).timestamp()
        earliest = float(earliest)
        if earliest > 1e12:
            earliest /= 1000
    except (TypeError, ValueError, OverflowError, OSError):
        raise PlanLoginError("Invalid renewal time.") from None
    _require(0 <= earliest <= expires + 5, "Unexpected OpenAI renewal window.")
    return _Tokens(data["access_token"], data["refresh_token"], expires,
                   max(earliest, expires - min(90, data["expires_in"] / 4)), scopes)


class _Attempt:
    def __init__(self, host_id, redirect, client=None, consent=False):
        self.client, self.redirect = client, redirect
        self.state, self.nonce, self.verifier = (secrets.token_urlsafe(n) for n in (32, 32, 64))
        digest = hashlib.sha256(self.verifier.encode("ascii")).digest()
        args = dict(client_id=client or DYNAMIC, ext_agent_host_id=host_id,
                    response_type="code", redirect_uri=redirect, scope=SCOPES, resource=RESOURCE,
                    state=self.state, nonce=self.nonce, code_challenge_method="S256",
                    code_challenge=base64.urlsafe_b64encode(digest).decode().rstrip("="))
        if not client:
            args["agent_name_hint"] = APP
        elif consent:
            args["prompt"] = "consent"
        self.url = AUTHORIZE + "?" + urlencode(args)

    def exchange(self, query):
        fields = parse_qs(query, keep_blank_values=True, max_num_fields=16)
        _require(all(len(v) == 1 for v in fields.values()), "Duplicate sign-in parameter.")
        fields = {k: v[0] for k, v in fields.items()}
        _require(hmac.compare_digest(fields.get("state", "").encode(), self.state.encode()),
                 "Sign-in state mismatch.")
        _require(fields.get("iss", ISSUER) == ISSUER, "Unexpected authorization issuer.")
        _require("error" not in fields, "Sign-in declined or cancelled. No plan access enabled.")
        client = _client_id(fields.get("client_id", self.client))
        _require(self.client in (None, client), "The account registration changed.")
        _require(fields.get("code"), "Authorization code was missing.")
        self.client = client
        return _request(TOKEN, form=dict(grant_type="authorization_code", client_id=client,
                                         code=fields["code"], code_verifier=self.verifier,
                                         redirect_uri=self.redirect, resource=RESOURCE))


class PlanSession:
    """One local PLE process. Do not forward these headers to a task or third party."""

    def __init__(self, workdir: Path):
        self._dir = Path(workdir)
        self._lock = threading.RLock()
        self._tokens = None
        self._client = None
        self._context = None
        self.model_labels = {}
        self.account_label = None

    def _load(self):
        self._dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._path = self._dir / "ple-registrations.json"
        if not self._path.exists():
            _save(self._path, {"host": uuid.uuid4().urn, "accounts": {}})
        try:
            record = json.loads(self._path.read_text(encoding="utf-8"))
            host = record["host"]
            if uuid.UUID(host).urn != host or not isinstance(record["accounts"], dict):
                raise ValueError
            for client, sub in record["accounts"].items():
                _client_id(client)
                if not re.fullmatch("[a-f0-9]{64}", sub):
                    raise ValueError
            self._record = record
        except (ValueError, OSError, AttributeError, KeyError, TypeError):
            raise PlanLoginError("Cannot read PLE registration. Restore it before signing in.") from None

    def _complete(self, attempt, query):
        data = attempt.exchange(query)
        client = attempt.client
        sub = _subject(data.get("id_token"), client, attempt.nonce, self._context["jwks_uri"])
        accounts = self._record["accounts"]
        _require(accounts.get(client, sub) == sub, "The selected account identity changed.")
        first = client not in accounts
        if first:
            accounts[client] = sub
            _save(self._path, self._record)
        tokens = _tokens(data)
        self._client, self._nonce, self._tokens = client, attempt.nonce, tokens
        self.account_label = "Registration " + str(list(accounts).index(client) + 1)
        return first

    def login(self, timeout=600, *, account=None, consent=False, open_url=None,cancel=None,on_stage=None):
        """Block until sign-in or timeout. open_url receives a local launch link only.

        The account chooser defaults to the first saved registration. A specific
        issued client ID may be supplied as account. consent=True explicitly
        requests renewed authorization following an earlier declined permission.
        """
        try:
            import jwt
            import cryptography
        except ImportError:
            raise PlanLoginError("Install PyJWT[crypto] 2.x in the PLE host environment.") from None
        with self._lock:
            _require(self._tokens is None, "Sign out of the active PLE session first.")
            self._load()
            _require(account is None or account in self._record["accounts"], "Unknown registration.")
            self._context = _discovery()
            with _LoginServer(self, account, consent) as server:
                server.cancel=cancel
                server.on_stage=on_stage
                server.run(timeout, open_url or webbrowser.open)
            _require(self._tokens is not None, "ChatGPT sign-in did not complete.")

    def headers(self) -> dict[str, str]:
        """Use only on the signed-in user's PLE request to the public Responses API."""
        with self._lock:
            current = self._tokens
            _require(current is not None, "ChatGPT sign-in is required.")
            if time.time() >= current.renew:
                try:
                    data = _request(TOKEN, form=dict(grant_type="refresh_token",
                                    refresh_token=current.refresh, client_id=self._client, resource=RESOURCE))
                except PlanLoginError as exc:
                    if exc.code in _TERMINAL:
                        self._clear()
                    raise
                self._tokens = None  # never reuse a rotated refresh token
                if "id_token" in data:
                    sub = _subject(data["id_token"], self._client, self._nonce,
                                   self._context["jwks_uri"], refresh=True)
                    _require(sub == self._record["accounts"][self._client],
                             "Renewal changed the PLE account.")
                self._tokens = _tokens(data, current)
            _require(time.time() < self._tokens.expires, "OpenAI authorization expired.")
            return {"Authorization": "Bearer " + self._tokens.access}

    def models(self) -> list[str]:
        """List only visible account-specific slugs. This does not prove inference access."""
        with self._lock:
            catalog = _request(RESOURCE + "/models", headers=self.headers()).get("models")
            _require(isinstance(catalog, list), "Missing ChatGPT model catalog.")
            self.model_labels = {m["slug"]: str(m.get("display_name") or m["slug"]) for m in catalog
                                 if isinstance(m, dict) and m.get("visibility") == "list"
                                 and isinstance(m.get("slug"), str) and m["slug"]}
            return list(self.model_labels)

    def _clear(self):
        self._client = self._tokens = self._context = self.account_label = None
        self.model_labels = {}

    def close(self) -> bool:
        """Forget local tokens. False means remote revocation was unconfirmed."""
        with self._lock:
            try:
                if self._tokens is None:
                    return True
                for delay in (0, 1, 2):
                    if delay:
                        time.sleep(delay)
                    try:
                        _request(self._context["revocation_endpoint"],
                                 form=dict(token=self._tokens.refresh, token_type_hint="refresh_token",
                                           client_id=self._client))
                        return True
                    except PlanLoginError as exc:
                        if exc.status and exc.status < 500:
                            break
                return False
            finally:
                self._clear()


class _LoginServer(HTTPServer):
    """One-shot loopback picker with a random launch path and exact Host checks."""
    allow_reuse_address = False

    def __init__(self, session, account, consent):
        super().__init__(("127.0.0.1", 0), _Callback)
        self.session, self.account, self.consent = session, account, consent
        self.host = f"127.0.0.1:{self.server_port}"
        self.start = "/start/" + secrets.token_urlsafe(32)
        self.redirect = "http://" + self.host + "/auth/callback"
        self.attempt = self.error = None
        self.cancel=self.on_stage=None
        self.finished = False

    def run(self, timeout, opener):
        deadline = time.monotonic() + timeout
        _require(opener("http://" + self.host + self.start) is not False,
                 "The local sign-in page could not be opened.")
        while not self.finished:
            _require(self.cancel is None or not self.cancel.is_set(), "Sign-in cancelled.")
            self.timeout = min(1., deadline - time.monotonic())
            _require(self.timeout > 0, "ChatGPT sign-in timed out.")
            self.handle_request()
        if self.error:
            raise self.error

    def handle_error(self, request, client_address):
        # Never let the base server print a request or traceback with OAuth data.
        self.error = PlanLoginError("The local sign-in connection failed.")
        self.finished = True


class _Callback(BaseHTTPRequestHandler):
    timeout = 4

    def log_message(self, *args):
        pass

    def _page(self, body, status=200, location=None):
        html = ("""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PLE Lab · ChatGPT sign-in</title>
<style>body{font:17px/1.55 system-ui;max-width:36em;margin:8vh auto;padding:1em;color:#19333c}
a{color:#116452}button,select{font:inherit;padding:.6em .8em;border-radius:.5em}
button{background:#123d36;color:white;border:none;cursor:pointer}small{display:block;margin-top:1em}
dialog{border:1px solid #ccd;border-radius:.8em;padding:1em}</style>
<h1>PLE Lab</h1>""" + body + "</html>").encode()
        self.send_response(status)
        self.send_header("Cache-Control", "no-store")
        # Native browser POSTs need a non-opaque Origin. Keep the random
        # picker path local and never refer the callback outside this app.
        self.send_header("Referrer-Policy", "same-origin" if self.path==self.server.start else "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(html)))
        if location:
            self.send_header("Location", location)
        self.end_headers()
        self.wfile.write(html)

    def _valid_host(self):
        return self.headers.get_all("Host") == [self.server.host]

    def do_GET(self):
        s = self.server
        if not self._valid_host():
            return self._page("Invalid host.", 400)
        if self.path == s.start and s.attempt is None:
            if s.on_stage:
                s.on_stage("picker")
            records = s.session._record["accounts"]
            options = "".join(f'<option value="{i}" {"selected" if client == s.account else ""}>'
                              f'Registration {i+1}</option>' for i, client in enumerate(records))
            return self._page(f"""<p>Connect your own ChatGPT account to this local PLE research session.
Authorized runs send engineering prompts and tool results to OpenAI. The app is free.
Eligible requests consume your shared allowance and may consume credits if enabled.</p>
<p>For included usage only, check the app limit is below 100% before starting a trial.
<a href="{USAGE_URL}" target="_blank" rel="noreferrer">Manage usage</a></p>
<form method="post" action="{s.start}"><p><select aria-label="Account" name="account">{options}
<option value="new">Add a ChatGPT account or workspace</option></select></p>
<button>Continue with ChatGPT</button></form>
<small>Sign-in shares your basic profile and grants renewable access. The app keeps credentials
in memory only. It saves a local host ID, client ID and account fingerprint to recognize later
sign-ins. Disconnect this app in ChatGPT settings to revoke access. You can close this page to cancel.</small>""")
        path = urlsplit(self.path)
        if path.path != "/auth/callback" or path.netloc or path.scheme or s.attempt is None:
            return self._page("Page unavailable.", 404)
        s.finished = True
        try:
            first = s.session._complete(s.attempt, path.query)
        except PlanLoginError as exc:
            s.error = exc
        except (ValueError, OSError, TypeError):
            s.error = PlanLoginError("Cannot complete the local sign-in.")
        if s.error:
            return self._page("Sign-in did not complete. Return to PLE Lab for details.", 400)
        intro = ('<dialog open><b>You’re using your ChatGPT plan</b><p>Review your app limit '
                 'before starting trials.</p><form method="dialog"><button>Got it</button></form></dialog>'
                 if first else "")
        self._page(intro + f"""<h2>{s.session.account_label} connected</h2>
<p>Eligible requests use your ChatGPT plan. <a href="{USAGE_URL}" target="_blank"
rel="noreferrer">Manage usage</a> before starting the experiment. You can now close this tab.</p>""")

    def do_POST(self):
        s = self.server
        if not self._valid_host() or self.path != s.start or s.attempt:
            return self._page("Page unavailable.", 404)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 64 or self.headers.get("Origin") not in (None, "http://" + s.host):
                raise ValueError
            data = parse_qs(self.rfile.read(size).decode("ascii"), strict_parsing=True)
            selection, = data["account"]
            if selection != "new" and not selection.isdigit():
                raise ValueError
            chosen = None if selection == "new" else list(s.session._record["accounts"])[int(selection)]
        except (ValueError, IndexError, KeyError):
            return self._page("Invalid selection.", 400)
        s.attempt = _Attempt(s.session._record["host"], s.redirect, chosen, s.consent)
        if s.on_stage:
            s.on_stage("provider")
        self._page("Continue in your browser.", 303, s.attempt.url)
