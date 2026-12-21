"""Offline contracts for the host's loopback-only cancellation check."""

from email.message import Message
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest

from app.web.oidc import Provider, Settings
from signin_check import FLOW, cancel_flow

ORIGIN = "https://beta.example.org"
CLIENT = "example.apps.googleusercontent.com"
STATE, NONCE, VERIFIER = (c * 43 for c in "snv")


def headers(location, value, age):
    h = Message()
    h["Location"] = location
    h["Set-Cookie"] = f"{FLOW}={value}; Path=/; Secure; HttpOnly; SameSite=Lax; Max-Age={age}"
    h["Cache-Control"] = "no-store"
    h["Referrer-Policy"] = "no-referrer"
    return h


def flow():
    provider = Provider(Settings(ORIGIN, CLIENT, "test-secret", "a" * 64))
    return (
        headers(provider.authorize(STATE, VERIFIER, NONCE), VERIFIER, 300),
        headers("/login?retry=1", '""', 0),
    )


def run(start, finish):
    calls = []

    def request(path, **options):
        calls.append(path)
        assert len(calls) <= 2
        if len(calls) == 1:
            assert path == "/auth/start" and options["method"] == "POST"
            assert options["headers"]["Origin"] == ORIGIN and options["data"] == b"invitation="
            return 303, start, b""
        url = urlsplit(path)
        assert not url.netloc and not url.scheme and url.path == "/auth/callback"
        assert parse_qs(url.query) == {"state": [STATE], "error": ["access_denied"]}
        assert options == {"headers": {"Cookie": f"{FLOW}={VERIFIER}"}}
        return 303, finish, b""

    cancel_flow(request, ORIGIN, CLIENT)
    assert len(calls) == 2


def test_anonymous_cancellation_contract():
    run(*flow())


@pytest.mark.parametrize(
    "field, value",
    [
        ("scope", "openid email"),
        ("redirect_uri", "https://wrong.example.org/callback"),
        ("response_type", "token"),
        ("code_challenge", "unexpected"),
        ("code_challenge_method", "plain"),
        ("extra", "irrelevant"),
    ],
)
def test_rehearsal_rejects_authorization_drift(field, value):
    start, finish = flow()
    target = urlsplit(start["Location"])
    query = parse_qs(target.query)
    query[field] = [value]
    start.replace_header("Location", target._replace(query=urlencode(query, doseq=True)).geturl())
    with pytest.raises(RuntimeError):
        run(start, finish)


@pytest.mark.parametrize(
    "which, key, value",
    [
        (0, "Location", "https://other.example.org/"),
        (0, "Referrer-Policy", "same-origin"),
        (0, "Cache-Control", "public"),
        (0, "Set-Cookie", f"{FLOW}={VERIFIER}; Path=/; HttpOnly; SameSite=Lax; Max-Age=300"),
        (1, "Location", "/missions"),
        (1, "Set-Cookie", f"{FLOW}={VERIFIER}; Path=/; Secure; HttpOnly; SameSite=Lax; Max-Age=300"),
    ],
)
def test_rehearsal_rejects_wrong_redirect_or_cookie(which, key, value):
    pair = flow()
    pair[which].replace_header(key, value)
    with pytest.raises(RuntimeError) as exc:
        run(*pair)
    assert STATE not in str(exc.value) and VERIFIER not in str(exc.value)


def test_cancellation_cannot_issue_a_second_cookie():
    start, finish = flow()
    finish["Set-Cookie"] = "__Host-ryvex=unexpected; Secure; Path=/"
    with pytest.raises(RuntimeError):
        run(start, finish)


def test_rehearsal_rate_limit_has_an_actionable_error():
    with pytest.raises(RuntimeError, match="rate limited"):
        cancel_flow(lambda *a, **kw: (429, Message(), b""), ORIGIN, CLIENT)
