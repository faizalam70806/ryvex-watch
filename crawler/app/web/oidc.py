"""Invitation-only OpenID Connect for the separate HTTPS beta process."""

import base64
import hashlib
import hmac
import os
import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import Request
from fastapi.responses import RedirectResponse
from sqlalchemy import text

from app.domain import members

AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
KEYS = "https://www.googleapis.com/oauth2/v3/certs"
ISSUER = "https://accounts.google.com"
CALLBACK = "/auth/callback"
FLOW = "__Host-ryvex-flow"
SESSION = "__Host-ryvex"
COOKIE = {"secure": True, "httponly": True, "samesite": "lax", "path": "/"}


@dataclass(frozen=True)
class Settings:
    origin: str
    client: str
    secret: str = field(repr=False)
    binding_key: str = field(repr=False)

    def __post_init__(self):
        if not re.fullmatch(
            r"https://(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", self.origin
        ):
            raise ValueError("RYVEX_ORIGIN must be an exact lowercase HTTPS origin without a path")
        if not re.fullmatch(r"[A-Za-z0-9-]{6,200}\.apps\.googleusercontent\.com", self.client):
            raise ValueError("Configure a Google web client ID")
        if not self.secret.strip() or not re.fullmatch(r"[0-9a-f]{64}", self.binding_key):
            raise ValueError("Configure a client secret and a stable 32-byte hex identity key")

    @classmethod
    def environment(cls):
        return cls(
            *(
                os.getenv("RYVEX_" + key, "")
                for key in ("ORIGIN", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "IDENTITY_KEY")
            )
        )


class Provider:
    def __init__(self, settings, transport=None):
        self.settings = settings
        self.transport = transport
        self.lock = threading.Lock()
        self.keys = {}
        self.until = 0
        self.refreshed = float("-inf")

    def authorize(self, state, verifier, nonce):
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        )
        return (
            AUTH
            + "?"
            + urlencode(
                {
                    "client_id": self.settings.client,
                    "redirect_uri": self.settings.origin + CALLBACK,
                    "response_type": "code",
                    "scope": "openid",
                    "state": state,
                    "nonce": nonce,
                    "code_challenge": challenge,
                    "code_challenge_method": "S256",
                    "prompt": "select_account",
                }
            )
        )

    def signing_key(self, client, kid):
        with self.lock:
            now = time.monotonic()
            if now >= self.until or (kid not in self.keys and now - self.refreshed >= 30):
                response = client.get(KEYS).raise_for_status()
                data = response.json()
                keys = jwt.PyJWKSet.from_dict(data).keys
                self.keys = {
                    k.key_id: k
                    for k in keys
                    if k.public_key_use in (None, "sig")
                    and k.key_type == "RSA"
                    and k.algorithm_name == "RS256"
                }
                age = re.search(r"\bmax-age=(\d+)", response.headers.get("cache-control", ""))
                self.until = now + min(int(age[1]) if age else 300, 3600)
                self.refreshed = now
            return self.keys[kid]

    def exchange(self, code, verifier, nonce):
        """Return only the keyed subject reference. No token or provider profile is persisted."""
        try:
            with httpx.Client(
                transport=self.transport, trust_env=False, follow_redirects=False, timeout=8.0
            ) as client:
                response = client.post(
                    TOKEN,
                    data={
                        "client_id": self.settings.client,
                        "client_secret": self.settings.secret,
                        "redirect_uri": self.settings.origin + CALLBACK,
                        "grant_type": "authorization_code",
                        "code": code,
                        "code_verifier": verifier,
                    },
                )
                token = response.raise_for_status().json()["id_token"]
                if not isinstance(token, str) or len(token) > 16384:
                    return None
                header = jwt.get_unverified_header(token)
                if header.get("alg") != "RS256" or not isinstance(header.get("kid"), str):
                    return None
                key = self.signing_key(client, header["kid"])
                claims = jwt.decode(
                    token,
                    key,
                    algorithms=["RS256"],
                    audience=self.settings.client,
                    issuer=[ISSUER, "accounts.google.com"],
                    options={
                        "require": ["exp", "iat", "sub", "iss", "aud", "nonce"],
                        "strict_aud": True,
                    },
                )
                if claims.get("azp", self.settings.client) != self.settings.client:
                    return None
                if not secrets.compare_digest(claims["nonce"], nonce):
                    return None
                subject = claims["sub"]
                if (
                    not isinstance(subject, str)
                    or not 1 <= len(subject) <= 255
                    or not subject.isascii()
                ):
                    return None
                return hmac.digest(
                    bytes.fromhex(self.settings.binding_key),
                    (ISSUER + "\0" + subject).encode(),
                    "sha256",
                ).hex()
        except (
            httpx.HTTPError,
            jwt.PyJWTError,
            ValueError,
            KeyError,
            TypeError,
            OverflowError,
            AttributeError,
        ):
            return None


def register(app, store, provider, page, payload):
    @app.get("/login")
    def login(request: Request):
        if request.state.owner:
            return RedirectResponse("/missions", 303)
        return page(request, "login", failed="retry" in request.query_params)

    @app.post("/auth/start")
    async def begin(request: Request):
        if request.state.owner:
            return RedirectResponse("/missions", 303)
        form = await payload(request)
        raw = form.get("invitation")
        invite = members.digest(raw)
        if raw and not invite:
            return RedirectResponse("/login?retry=1", 303)
        state, verifier, nonce = [secrets.token_urlsafe(32) for _ in range(3)]
        with store.write() as s:
            s.execute(
                text("SELECT public.ryvex_begin_login(:st,:br,:n,:inv)"),
                {
                    "st": members.digest(state),
                    "br": members.digest(verifier),
                    "n": nonce,
                    "inv": invite,
                },
            )
        response = RedirectResponse(provider.authorize(state, verifier, nonce), 303)
        response.set_cookie(FLOW, verifier, max_age=300, **COOKIE)
        return response

    @app.get(CALLBACK)
    def callback(request: Request):
        def finish(token=None):
            # Strip the authorization response from the address before rendering HTML.
            response = RedirectResponse("/missions" if token else "/login?retry=1", 303)
            response.delete_cookie(FLOW, **COOKIE)
            if token:
                response.set_cookie(SESSION, token, max_age=members.SESSION_TTL, **COOKIE)
            return response

        query = request.query_params
        if request.state.owner:
            return RedirectResponse("/missions", 303)
        # A stale tab must not clear a newer sign-in cookie. Only consume the
        # challenge if both the returned state and this browser match.
        if len(query.getlist("state")) != 1:
            return RedirectResponse("/login?retry=1", 303)
        state = members.digest(query["state"])
        verifier = request.cookies.get(FLOW)
        browser = members.digest(verifier)
        if not state or not browser:
            return RedirectResponse("/login?retry=1", 303)
        with store.write() as s:
            flow = s.execute(
                text("SELECT * FROM public.ryvex_take_login(:st,:br)"), {"st": state, "br": browser}
            ).first()
        if not flow:
            return RedirectResponse("/login?retry=1", 303)
        if "error" in query or len(query.getlist("code")) != 1 or not 1 <= len(query["code"]) <= 2048:
            return finish()
        subject = provider.exchange(query["code"], verifier, flow.nonce)
        if not subject:
            return finish()
        token = secrets.token_urlsafe(32)
        with store.write() as s:
            ok = s.scalar(
                text("SELECT public.ryvex_beta_login(:sub,:inv,:tok)"),
                {"sub": subject, "inv": flow.invitation, "tok": members.digest(token)},
            )
        return finish(token if ok else None)
