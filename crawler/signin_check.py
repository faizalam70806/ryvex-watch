"""Exercise the beta's real login and cancellation routes on the private HTTPS listener."""

import base64
import hashlib
import re
from http.client import HTTPException
from http.cookies import CookieError, SimpleCookie
from urllib.parse import parse_qs, urlencode

from app.beta_settings import CALLBACK
from check_host import loopback_requester, probe_edge
from staging import require

# Keep these expectations independent of the web implementation. This operator
# check runs on the host with only the Python standard library.
GOOGLE = "https://accounts.google.com/o/oauth2/v2/auth"
FLOW = "__Host-ryvex-flow"
TOKEN = re.compile(r"[a-zA-Z0-9_-]{43}")


def redirect(response, *, clearing=False):
    status, headers, _ = response
    if status == 429:
        raise RuntimeError("Beta sign-in is rate limited. Wait before retrying.")
    require(status == 303, "Expected a beta sign-in redirect.")
    require(
        headers.get_all("Referrer-Policy") == ["no-referrer"]
        and headers.get_all("Cache-Control") == ["no-store"],
        "Unexpected sign-in privacy headers.",
    )
    locations = headers.get_all("Location", [])
    cookies = headers.get_all("Set-Cookie", [])
    require(len(locations) == len(cookies) == 1, "Unexpected sign-in headers.")
    jar = SimpleCookie()
    jar.load(cookies[0])
    require(list(jar) == [FLOW], "Expected only the temporary flow cookie.")
    flow = jar[FLOW]
    require(
        flow["path"] == "/"
        and not flow["domain"]
        and flow["secure"]
        and flow["httponly"]
        and flow["samesite"].lower() == "lax"
        and flow["max-age"] == ("0" if clearing else "300"),
        "Check the beta flow cookie attributes.",
    )
    if clearing:
        require(not flow.value, "Flow cookie was not cleared.")
    else:
        require(TOKEN.fullmatch(flow.value), "Invalid sign-in flow cookie.")
    return locations[0], flow.value


def cancel_flow(request, origin, client):
    target, verifier = redirect(
        request(
            "/auth/start",
            method="POST",
            headers={"Origin": origin, "Content-Type": "application/x-www-form-urlencoded"},
            data=b"invitation=",
        )
    )
    endpoint, _, params = target.partition("?")
    require(endpoint == GOOGLE and "#" not in params, "Unexpected authorization endpoint.")
    query = parse_qs(params, strict_parsing=True, keep_blank_values=True, max_num_fields=12)
    for name in ("state", "nonce"):
        require(
            len(query.get(name, [])) == 1 and TOKEN.fullmatch(query[name][0]),
            "Missing or invalid sign-in state or nonce.",
        )
    state, nonce = query["state"][0], query["nonce"][0]
    require(len({state, nonce, verifier}) == 3, "Unexpected sign-in challenge.")
    # Use only our local callback and an explicit cancellation. The Location
    # header is never used as a request destination, even on configuration drift.
    path = CALLBACK + "?" + urlencode({"error": "access_denied", "state": state})
    landing, _ = redirect(request(path, headers={"Cookie": f"{FLOW}={verifier}"}), clearing=True)
    require(landing == "/login?retry=1", "Expected cancellation to return to sign-in.")
    require(
        query.get("client_id") == [client], "The running web client ID differs from the settings file."
    )
    require(
        query.get("redirect_uri") == [origin + CALLBACK],
        "Callback mismatch on the running web service.",
    )
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    )
    require(
        query
        == {
            "client_id": [client],
            "redirect_uri": [origin + CALLBACK],
            "scope": ["openid"],
            "response_type": ["code"],
            "code_challenge": [challenge],
            "code_challenge_method": ["S256"],
            "nonce": [nonce],
            "state": [state],
            "prompt": ["select_account"],
        },
        "Unexpected authorization fields, scope or PKCE challenge.",
    )


def rehearse(origin, client, port, ca_file=None):
    try:
        probe_edge(origin, port, ca_file)
        request = loopback_requester(origin, port, ca_file)
        cancel_flow(request, origin, client)
    except (ValueError, CookieError, OSError, HTTPException, TypeError, AttributeError):
        # Never forward response data, provider URLs, state or cookies to terminal output.
        raise RuntimeError(
            "Local sign-in check failed. Check TLS, proxy and response format."
        ) from None
    return {
        "callback": origin + CALLBACK,
        "loopback_tls": "passed",
        "authorization_redirect": "passed",
        "cancellation": "passed",
        "google_contacted": False,
        "still_required": [
            "external TLS",
            "Google consent and token exchange",
            "returning member sign-in",
        ],
    }
