"""Read-only readiness checks for a private HTTPS beta, without contacting the provider."""

import argparse
import json
import sys
import time
from urllib.parse import urlsplit

import httpx
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.db.access import verify_web, verify_worker
from app.db.models import Registry
from app.db.session import Store
from app.web.oidc import CALLBACK, Settings


def check(store, settings, now):
    if not store.external:
        raise RuntimeError("A restricted beta connection is required")
    verify_web(store)
    with store.sessions() as s:
        if s.scalar(text("SELECT public.ryvex_actor()")) is not None:
            raise RuntimeError("Anonymous identity check failed")
        peer = s.get(Registry, "pypi")
        heartbeat = peer and 0 < peer.heartbeat and abs(now - peer.heartbeat) <= 45
        return {
            "origin": settings.origin,
            "redirect_uri": settings.origin + CALLBACK,
            "restricted_role": True,
            "worker_online": bool(heartbeat),
            "suspended": bool(peer and peer.stopped),
            "provider_exchange": "requires real sign-in",
        }


def worker_online(store, now):
    verify_worker(store)
    with store.sessions() as s:
        peer = s.get(Registry, "pypi")
        # A deliberate source suspension still allows account cleanup.
        return bool(peer and peer.heartbeat > 0 and abs(now - peer.heartbeat) <= 45)


def check_listener(client):
    health = client.get("/health").raise_for_status()
    if health.json().get("database") != "online":
        return False
    login = client.get("/login")
    private = client.get("/missions")
    wrong_host = client.get("/health", headers={"Host": "invalid"})
    return (
        login.status_code == 200
        and 'action="/auth/start"' in login.text
        and login.headers.get("referrer-policy") == "same-origin"
        and "no-store" in login.headers.get("cache-control", "")
        and private.status_code == 303
        and private.headers.get("location") == "/login"
        and wrong_host.status_code == 403
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--worker", action="store_true", help="Check scheduler role and heartbeat")
    modes.add_argument("--listener", action="store_true", help="Check anonymous beta routes")
    modes.add_argument(
        "--http", action="store_true", help="Check the local beta HTTP listener in its container"
    )
    args = parser.parse_args()
    try:
        if args.worker:
            store = Store(scheduler=True)
            try:
                return 0 if worker_online(store, time.time()) else 1
            finally:
                store.engine.dispose()
        settings = Settings.environment()
        if args.http or args.listener:
            with httpx.Client(
                base_url="http://127.0.0.1:8182",
                headers={"Host": urlsplit(settings.origin).netloc},
                timeout=3,
                trust_env=False,
            ) as client:
                if args.listener:
                    return 0 if check_listener(client) else 1
                health = client.get("/health").raise_for_status().json()
                return 0 if health.get("database") == "online" else 1
        store = Store(restricted=True, external=True)
        try:
            result = check(store, settings, time.time())
        finally:
            store.engine.dispose()
        print(json.dumps(result, indent=2))
        return 0 if result["worker_online"] and not result["suspended"] else 1
    except (ValueError, RuntimeError, SQLAlchemyError, httpx.HTTPError):
        print(
            "Preflight failed. Check the service role, policies, configuration and service health.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
