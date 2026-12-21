"""An offline identity provider signs synthetic tokens. No Google account or HTTP traffic."""

import asyncio
import base64
import hashlib
import json
import secrets
import time
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import select, update
from sqlalchemy.exc import DBAPIError

from app.db.models import Credential, Identity, LoginFlow
from app.domain import members
from app.web.oidc import AUTH, CALLBACK, FLOW, ISSUER, KEYS, SESSION, TOKEN, Provider, Settings
from app.web.server import create_app

ORIGIN = "https://beta.example.org"
CLIENT = "test-id.apps.googleusercontent.com"


class FakeGoogle:
    def __init__(self):
        self.private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.settings = Settings(ORIGIN, CLIENT, "simulated-client-secret", secrets.token_hex(32))
        self.provider = Provider(self.settings, httpx.MockTransport(self.answer))
        self.claims = {}
        self.exchanges = 0
        self.downloads = 0
        self.fail = False

    def answer(self, request):
        assert "cookie" not in request.headers
        if str(request.url) == KEYS:
            self.downloads += 1
            key = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.private.public_key()))
            return httpx.Response(200, json={"keys": [dict(key, kid="demo", use="sig", alg="RS256")]})
        assert str(request.url) == TOKEN and request.method == "POST"
        self.exchanges += 1
        form = parse_qs(request.content.decode())
        assert form["client_id"] == [CLIENT]
        assert form["client_secret"] == [self.settings.secret]
        assert form["redirect_uri"] == [ORIGIN + CALLBACK]
        assert form["code_verifier"] == [self.verifier]
        assert form["grant_type"] == ["authorization_code"]
        if self.fail:
            return httpx.Response(503, text="sensitive upstream message")
        claims = {
            "iat": int(time.time()),
            "exp": int(time.time()) + 60,
            "aud": CLIENT,
            "iss": ISSUER,
            "sub": "private-google-subject",
            "nonce": self.nonce,
            **self.claims,
        }
        signed = jwt.encode(claims, self.private, algorithm="RS256", headers={"kid": "demo"})
        return httpx.Response(200, json={"id_token": signed, "access_token": "never-store-me"})

    async def begin(self, client, invite=""):
        r = await client.post("/auth/start", data={"invitation": invite})
        assert r.status_code == 303
        assert r.headers["location"].startswith(AUTH + "?")
        assert r.headers["referrer-policy"] == "no-referrer"
        policy = r.headers["content-security-policy"]
        assert (
            "form-action 'self' https://accounts.google.com;" in policy and "base-uri 'none'" in policy
        )
        params = parse_qs(urlsplit(r.headers["location"]).query)
        assert params["scope"] == ["openid"]
        assert params["code_challenge_method"] == ["S256"]
        assert params["redirect_uri"] == [ORIGIN + CALLBACK]
        self.verifier = client.cookies[FLOW]
        self.nonce = params["nonce"][0]
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(self.verifier.encode()).digest())
            .decode()
            .rstrip("=")
        )
        assert params["code_challenge"] == [challenge]
        assert self.verifier not in r.headers["location"]
        assert not invite or invite not in r.headers["location"]
        return CALLBACK + "?code=example&state=" + params["state"][0]


def test_signed_provider_rules_and_cache():
    google = FakeGoogle()
    google.nonce = secrets.token_urlsafe(32)
    google.verifier = secrets.token_urlsafe(32)

    def exchange():
        return google.provider.exchange("one-use", google.verifier, google.nonce)

    subject = exchange()
    assert len(subject) == 64
    for claims in [
        {"nonce": "unrelated"},
        {"sub": ""},
        {"iat": int(time.time()) + 60},
        {"exp": 1},
        {"aud": "another-client"},
        {"azp": "a-different-client"},
        {"iss": "https://other.example"},
        {"aud": [CLIENT, "other"]},
    ]:
        google.claims = claims
        assert exchange() is None
    google.claims = {"email": "changed@example.invalid", "iss": "accounts.google.com"}
    assert exchange() == subject
    assert google.downloads == 1
    google.fail = True
    assert exchange() is None


def test_beta_requires_explicit_configuration(local_member_store):
    for origin in (
        "http://localhost",
        "https://user@beta.example.org",
        "https://beta.example.org/",
        "https://beta.example.org?x",
    ):
        with pytest.raises(ValueError):
            Settings(origin, CLIENT, "test", secrets.token_hex(32))
    with pytest.raises(RuntimeError, match="external PostgreSQL"):
        create_app(local_member_store, members=True, provider=FakeGoogle().provider)


def browser(app):
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url=ORIGIN, headers={"Origin": ORIGIN}
    )


def invitation(owner, handle="tester"):
    with owner.write() as s:
        return members.issue(s, handle, time.time(), invitation=True)


def test_beta_signin_and_invitations(beta):
    owner, web, google, app = beta
    invite = invitation(owner)
    with owner.write() as s:
        assert members.redeem(s, invite, time.time()) is None
        with pytest.raises(ValueError):
            members.issue(s, "tester", time.time())
        members.issue(s, "pilot-user", time.time())
        with pytest.raises(ValueError):
            members.issue(s, "pilot-user", time.time(), invitation=True)

    async def scenario():
        async with browser(app) as a, browser(app) as b:
            login = await a.get("/login")
            assert "Sign in with Google" in login.text
            assert login.headers["referrer-policy"] == "same-origin"
            assert (await a.post("/auth/start", headers={"Origin": "null"})).status_code == 403
            assert (
                "form-action 'self' https://accounts.google.com;"
                in login.headers["content-security-policy"]
            )
            assert (await a.post("/login", data={"code": invite})).status_code == 405
            assert (
                await a.post("/auth/start", headers={"Origin": "https://other.example"})
            ).status_code == 403
            assert (await a.get("/login", headers={"Host": "other.example"})).status_code == 403
            missing = await google.begin(a)
            assert (await a.get(missing)).headers["location"] == "/login?retry=1"
            url = await google.begin(a, invite)
            assert (await b.get(url)).headers["location"] == "/login?retry=1"
            assert google.exchanges == 1
            verifier = google.verifier
            logged = await a.get(url)
            assert logged.headers["location"] == "/missions"
            assert logged.headers["referrer-policy"] == "no-referrer"
            assert logged.headers["cache-control"] == "no-store"
            cookie = next(
                v for v in logged.headers.get_list("set-cookie") if v.startswith(SESSION + "=")
            )
            assert all(flag in cookie for flag in ["Secure", "HttpOnly", "SameSite=lax", "Path=/"])
            assert "Domain" not in cookie and FLOW not in a.cookies
            assert "tester" in (await a.get("/missions")).text
            b.cookies.set(FLOW, verifier, domain="beta.example.org", path="/")
            assert (await b.get(url)).headers["location"] == "/login?retry=1"
            assert google.exchanges == 2
            with owner.sessions() as s:
                linked = s.scalar(select(Identity.subject))
                assert len(linked) == 64 and linked != "private-google-subject"
                assert s.scalar(select(Credential).filter_by(kind="invite")) is None
                assert s.scalar(select(LoginFlow)) is None
            with (
                web.identity(members.digest(a.cookies[SESSION])),
                web.sessions() as s,
                pytest.raises(DBAPIError),
            ):
                s.scalar(select(Identity))
            assert (await a.post("/logout")).status_code == 303
            assert (await a.get("/v1/missions")).status_code == 401
            google.claims = {"sub": "other-user"}
            assert (await b.get(await google.begin(b, invite))).headers["location"] == "/login?retry=1"
            google.claims = {}
            assert (await a.get(await google.begin(a))).headers["location"] == "/missions"
            with owner.write() as s:
                s.execute(update(Identity).values(disabled=True))
            assert (await a.get("/v1/missions")).status_code == 401
            assert (await b.get(await google.begin(b))).headers["location"] == "/login?retry=1"

    asyncio.run(scenario())


def test_flow_expiry_and_provider_failure(beta):
    owner, _, google, app = beta
    invite = invitation(owner)

    async def scenario():
        async with browser(app) as a:
            expired = await google.begin(a, invite)
            with owner.write() as s:
                s.execute(update(LoginFlow).values(expires=1))
            assert (await a.get(expired)).headers["location"] == "/login?retry=1"
            assert google.exchanges == 0
            google.fail = True
            assert (await a.get(await google.begin(a, invite))).headers["location"] == "/login?retry=1"
            assert SESSION not in a.cookies
            google.fail = False
            with owner.write() as s:
                s.execute(update(Credential).values(expires=1))
            assert (await a.get(await google.begin(a, invite))).headers["location"] == "/login?retry=1"
            assert (await a.get("/v1/missions")).status_code == 401

    asyncio.run(scenario())


def test_beta_account_removal_and_pilot_separation(beta, pair, scheduler):
    from app.domain import accounts

    owner, _, google, app = beta
    _, web = pair
    pilot = create_app(web, members=True)
    invite = invitation(owner)

    async def scenario():
        async with browser(app) as a, browser(app) as b:
            assert (await a.get(await google.begin(a, invite))).headers["location"] == "/missions"
            assert (await b.get(await google.begin(b))).headers["location"] == "/missions"
            assert "2 open" in (await b.get("/account")).text
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=pilot), base_url="http://127.0.0.1:8180"
            ) as local:
                local.cookies.set("ryvex_8180", a.cookies[SESSION])
                assert (await local.get("/v1/missions")).status_code == 401
            assert (await a.post("/account/sessions/others")).status_code == 303
            assert (await b.get("/v1/missions")).status_code == 401
            private = await a.post("/account/export")
            assert private.status_code == 200
            assert all(
                value not in private.text
                for value in (invite, "private-google-subject", a.cookies[SESSION])
            )
            for _ in range(2):
                assert (await a.post("/account/export")).status_code == 200
            assert (await a.post("/account/export")).status_code == 429
            removed = await a.post("/account/delete", data={"handle": "tester", "understood": "delete"})
            assert "Deletion requested" in removed.text
            assert SESSION not in a.cookies
            assert (await a.get(await google.begin(a))).headers["location"] == "/login?retry=1"
            assert accounts.purge_next(scheduler)
            with owner.sessions() as s:
                assert not s.scalar(select(Identity))
            assert (await b.get(await google.begin(b))).headers["location"] == "/login?retry=1"

    asyncio.run(scenario())


def test_staging_preflight_redacts_secrets(beta):
    from app.db.models import Registry
    from app.preflight import check

    owner, web, google, _ = beta
    cfg = google.settings
    now = time.time()
    with pytest.raises(RuntimeError):
        check(owner, cfg, now)
    assert not check(web, cfg, now)["worker_online"]
    with owner.write() as s:
        s.get(Registry, "pypi").heartbeat = now
    result = check(web, cfg, now)
    assert result["worker_online"] and result["redirect_uri"] == ORIGIN + CALLBACK
    for value in (cfg.secret, cfg.binding_key):
        assert value not in repr(cfg) and value not in json.dumps(result)


def test_cancelled_and_superseded_login(beta):
    owner, _, google, app = beta
    invite = invitation(owner)

    async def scenario():
        async with browser(app) as a:
            stale = await google.begin(a, invite)
            current = await google.begin(a, invite)
            verifier = a.cookies[FLOW]
            assert (await a.get(stale)).headers["location"] == "/login?retry=1"
            assert a.cookies[FLOW] == verifier
            denied = current.replace("code=example", "error=access_denied")
            assert (await a.get(denied)).headers["location"] == "/login?retry=1"
            assert FLOW not in a.cookies
            a.cookies.set(FLOW, verifier, domain="beta.example.org", path="/")
            assert (await a.get(current)).headers["location"] == "/login?retry=1"
            assert google.exchanges == 0
            assert (await a.get(await google.begin(a, invite))).headers["location"] == "/missions"

    asyncio.run(scenario())


@pytest.mark.parametrize("same_invitation", [True, False])
def test_simultaneous_first_sign_ins(beta, same_invitation):
    """Two processes share a database and identity key with independent browser flows."""
    owner, web, first, app = beta
    second = FakeGoogle()
    second.provider.settings = first.settings
    other = create_app(web, members=True, provider=second.provider)
    invite = invitation(owner, "early")
    if same_invitation:
        second.claims = {"sub": "another-synthetic-member"}
        other_invite = invite
    else:
        other_invite = invitation(owner, "later")

    async def scenario():
        async with browser(app) as a, browser(other) as b:
            one, two = await asyncio.gather(first.begin(a, invite), second.begin(b, other_invite))
            responses = await asyncio.gather(a.get(one), b.get(two))
            assert sorted(r.headers["location"] for r in responses) == ["/login?retry=1", "/missions"]
            assert sorted(SESSION in c.cookies for c in (a, b)) == [False, True]
            private = await asyncio.gather(a.get("/v1/missions"), b.get("/v1/missions"))
            assert sorted(r.status_code for r in private) == [200, 401]

    asyncio.run(scenario())
    with owner.sessions() as s:
        linked = s.scalars(select(Identity).where(Identity.subject.is_not(None))).one()
        assert s.scalars(select(Credential).filter_by(kind="beta")).one().workspace == linked.workspace
        remaining = s.scalars(select(Credential).filter_by(kind="invite")).all()
        assert len(remaining) == int(not same_invitation)
        assert all(c.workspace != linked.workspace for c in remaining)


def test_operator_can_replace_a_pending_invitation_during_consent(beta):
    owner, _, google, app = beta
    old = invitation(owner)

    async def scenario():
        async with browser(app) as client:
            callback = await google.begin(client, old)
            replacement = invitation(owner)
            assert (await client.get(callback)).headers["location"] == "/login?retry=1"
            assert SESSION not in client.cookies
            assert (await client.get(await google.begin(client, replacement))).headers[
                "location"
            ] == "/missions"

    asyncio.run(scenario())


def test_rotated_web_client_returns_to_existing_workspace(beta, tmp_path):
    from test_hosted import HOST, fake_client

    import hosted
    from app.domain.catalog import DEFAULT

    owner, web, _, _ = beta
    original, candidate = tmp_path / "original.env", tmp_path / "next.env"
    hosted.initialize(HOST, fake_client(tmp_path, client_id=CLIENT), original)
    source = fake_client(tmp_path, client_id=CLIENT, client_secret="second-synthetic-value")
    hosted.rotate(original, source, candidate)

    def launch(path):
        google = FakeGoogle()
        google.settings = hosted.validate(hosted.load(path))
        google.provider = Provider(google.settings, httpx.MockTransport(google.answer))
        return google, create_app(web, members=True, provider=google.provider)

    async def scenario():
        first, old_app = launch(original)
        async with browser(old_app) as user:
            url = await first.begin(user, invitation(owner))
            assert (await user.get(url)).headers["location"] == "/missions"
            body = {"name": "Rotation check", "target": DEFAULT, "rules": {"numpy": ""}}
            mission = (await user.post("/v1/missions", json=body)).raise_for_status().json()
            assert (await user.post("/logout")).status_code == 303
        second, new_app = launch(candidate)
        async with browser(new_app) as returning:
            assert (await returning.get(await second.begin(returning))).headers[
                "location"
            ] == "/missions"
            page = await returning.get("/missions/" + mission["id"])
            assert page.status_code == 200 and body["name"] in page.text
        with owner.sessions() as s:
            assert len(s.scalars(select(Identity)).all()) == 1

    asyncio.run(scenario())
