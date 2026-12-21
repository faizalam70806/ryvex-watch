"""Three real ASGI sessions. All users and registry responses here are synthetic."""

import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager

import httpx
import pytest
from conftest import result
from sqlalchemy import func, select

from app.db.models import Credential, Follow, Mission, Notice, Observation, Project, Publication
from app.domain import community, members
from app.domain.catalog import DEFAULT
from app.domain.missions import Conflict, revision
from app.jobs.worker import claim, finish
from app.sources.pypi import Reply
from app.web.server import create_app

ORIGIN = "http://127.0.0.1:8180"
PRIVATE = "Never share this label"
BODY = {"name": PRIVATE, "rules": {"numpy": ""}, "target": DEFAULT}
PUBLIC = "Approved data stack"
GAP = "1.0.tar.gz"
OK = "1.0-py3-none-any.whl"
UNCHANGED = Reply(304, "e2", None)


@asynccontextmanager
async def browser(app):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url=ORIGIN, headers={"Origin": ORIGIN}
    ) as client:
        yield client


async def sign_in(store, client, handle):
    with store.write() as s:
        code = members.issue(s, handle, time.time())
    response = await client.post("/login", data={"code": code})
    assert response.status_code == 303
    assert (
        "HttpOnly" in response.headers["set-cookie"]
        and "SameSite=strict" in response.headers["set-cookie"]
    )
    return code


def test_codes_and_expiration(store):
    with store.write() as s:
        code = members.issue(s, "member", 100)
    with store.sessions() as s:
        assert code != s.scalar(select(Credential)).digest
        assert members.identify(s, code, 105) is None

    def try_code(_):
        with store.write() as s:
            return members.redeem(s, code, 110)

    with ThreadPoolExecutor(2) as pool:
        tokens = list(filter(None, pool.map(try_code, range(2))))
    assert len(tokens) == 1
    with store.write() as s:
        assert members.identify(s, tokens[0], 120)
        assert not members.identify(s, tokens[0], 110 + members.SESSION_TTL)
        members.revoke(s, "member")
        assert members.identify(s, tokens[0], 121) is None
        fresh = members.issue(s, "member", 130)
    with store.write() as s:
        assert not members.redeem(s, fresh, 130 + members.CODE_TTL)
        with pytest.raises(ValueError):
            members.issue(s, "bad handle", 150)


def test_collaboration_and_access(local_member_store):
    collaboration_flow(local_member_store, create_app(local_member_store, members=True))


def collaboration_flow(store, app):

    async def scenario():
        async with browser(app) as creator, browser(app) as follower, browser(app) as visitor:
            assert (await visitor.get("/missions")).headers["location"] == "/login"
            assert (await visitor.get("/login")).status_code == 200
            assert (await visitor.get("/v1/missions")).status_code == 401
            assert (await visitor.post("/v1/missions", json=BODY)).status_code == 401
            assert (await visitor.post("/login", json={"code": "invalid"})).status_code == 401
            code = await sign_in(store, creator, "owner-one")
            assert (await follower.post("/login", json={"code": code})).status_code == 401
            await sign_in(store, follower, "follower-two")
            private = (await creator.post("/v1/missions", json=BODY)).json()
            key = private["id"]
            private_uri = "/v1/missions/" + key
            for path in (
                private_uri,
                private_uri + "/events",
                "/missions/" + key + "/report",
                "/missions/" + key + "/compare",
                "/?mission=" + key,
                "/share/" + key,
                "/missions/new?clone=" + key,
            ):
                assert (await follower.get(path)).status_code == 404
            assert (await follower.post(private_uri + "/pause")).status_code == 404
            assert (await follower.get("/v1/missions")).json() == []
            assert (await creator.get("/share/" + key)).status_code == 200
            submission = {"revision": "1", "title": PUBLIC, "reviewed": "yes"}
            assert (await creator.post("/share/" + key, data={"revision": "1"})).status_code == 422
            assert (await creator.post("/share/" + key, data=submission)).status_code == 303
            assert (await creator.post("/share/" + key, data=submission)).status_code == 409
            assert PUBLIC in (await creator.get("/sharing")).text
            assert PUBLIC not in (await follower.get("/sharing")).text
            with store.sessions() as s:
                pub = s.scalar(select(Publication))
                assert pub.monitor is None
                public_key = pub.id
            uri = "/watch/" + public_key
            assert (await visitor.get(uri)).status_code == 404
            assert PUBLIC not in (await visitor.get("/discover")).text
            now = time.time()
            with store.write() as s:
                community.decide(s, public_key, "approve", now)
                monitor = s.get(Publication, public_key).monitor
                assert monitor != key
            for path in (uri, "/discover", "/discover?q=numpy"):
                text = (await visitor.get(path)).text
                assert PUBLIC in text
                assert all(
                    secret not in text
                    for secret in [PRIVATE, key, monitor, "owner-one", "follower-two"]
                )
            assert PUBLIC not in (await visitor.get("/discover?q=other")).text
            assert (await visitor.post(uri + "/follow")).status_code == 401
            assert (await creator.post(uri + "/follow")).status_code == 409
            assert (await follower.post("/sharing/" + public_key + "/withdraw")).status_code == 404
            assert (await follower.get("/v1/missions/" + monitor)).status_code == 404
            assert PUBLIC in (await follower.get("/missions/new?fork=" + public_key)).text
            for action in ["follow", "follow", "mute", "unmute"]:
                assert (await follower.post(uri + "/" + action)).status_code == 303
            assert PUBLIC in (await follower.get("/discover?scope=following")).text
            with store.sessions() as s:
                assert s.scalar(select(func.count(Follow.owner))) == 1
                assert s.scalar(select(func.count(Mission.id))) == 2
            for moment, reply in [
                (now, result(GAP)),
                (now + 21600, result(OK, serial=2)),
                (now + 23400, UNCHANGED),
            ]:
                job = claim(store, moment)
                assert job and job.project == "numpy"
                assert finish(store, job, moment, reply=reply)
                assert not finish(store, job, moment, reply=reply)
                assert not claim(store, moment + 1)
            with store.sessions() as s:
                assert s.scalar(select(func.count(Observation.id))) == 3
                assert s.scalar(select(func.count(Notice.id))) == 2
            for client, identifier in ((creator, key), (follower, public_key)):
                notices = (await client.get("/v1/me/inbox")).json()
                assert len(notices) == 1 and notices[0]["kind"] == "ready"
                assert notices[0]["items"][0]["mission"] == identifier
                page = (await client.get("/inbox")).text
                assert identifier in page
                if client == follower:
                    assert key not in page and PRIVATE not in page
                    read = "/inbox/" + str(notices[0]["id"]) + "/read"
                    assert (await creator.post(read)).status_code == 404
                    assert (await client.post(read)).status_code == 303
            assert "No wheel → Matched" in (await visitor.get("/discover")).text
            assert "numpy-1.0-py3-none-any.whl" in (await visitor.get(uri)).text
            assert (
                await creator.post(
                    private_uri + "/revisions", json=BODY | {"rules": {"pandas": "==2"}, "revision": 1}
                )
            ).status_code == 200
            assert "pandas" not in (await visitor.get(uri)).text
            await sign_in(store, visitor, "third-member")
            assert (await visitor.get(private_uri)).status_code == 404
            assert (await visitor.get("/v1/me/inbox")).json() == []
            assert (await follower.post(uri + "/unfollow")).status_code == 303
            assert (await follower.post(uri + "/follow")).status_code == 303
            assert (await creator.post("/sharing/" + public_key + "/withdraw")).status_code == 303
            assert (await visitor.get(uri)).status_code == 404
            assert PUBLIC not in (await follower.get("/inbox")).text
            assert PUBLIC not in (await visitor.get("/discover")).text
            assert (await follower.get("/missions/new?fork=" + public_key)).status_code == 404
            with store.sessions() as s:
                assert not s.scalar(select(Follow))
                assert s.get(Mission, monitor).archived
            assert (await follower.post("/logout")).status_code == 303
            assert (await follower.get("/v1/missions")).status_code == 401
            with store.write() as s:
                members.revoke(s, "owner-one")
            assert (await creator.get(private_uri)).status_code == 401

    asyncio.run(scenario())


def test_review_and_subscription_fences(store, mission):
    private = mission()
    with store.write() as s:
        with pytest.raises(Conflict):
            community.submission(s, "local", private.id, "Public rule", 2, 110)
        with pytest.raises(ValueError):
            community.submission(s, "local", private.id, private.name, 1, 110)
        pub = community.submission(s, "local", private.id, "First copy", 1, 115)
        community.decide(s, pub.id, "reject", 120)
        with pytest.raises(LookupError):
            community.decide(s, pub.id, "approve", 140)
        assert s.get(Project, "numpy").due == 100
        assert revision(s, private).ordinal == 1


def test_login_rate_limit(local_member_store):
    app = create_app(local_member_store, members=True)

    async def scenario():
        async with browser(app) as visitor:
            for _ in range(12):
                assert (await visitor.post("/login", json={"code": "invalid"})).status_code == 401
            limited = await visitor.post("/login", json={"code": "invalid"})
            assert limited.status_code == 429 and 1 <= int(limited.headers["retry-after"]) <= 60
            assert (await visitor.get("/discover")).status_code == 200

    asyncio.run(scenario())


def test_status_omits_private_traffic(local_member_store):
    app = create_app(local_member_store, members=True)

    async def scenario():
        async with browser(app) as a, browser(app) as anon:
            await sign_in(local_member_store, a, "pilot-member")
            assert (
                await a.post("/v1/missions", json=BODY, headers={"Idempotency-Key": "first"})
            ).status_code in (200, 201)
            for c in (a, anon):
                report = await c.get("/status")
                assert report.status_code == 200 and "Scheduler" in report.text
                for value in [
                    PRIVATE,
                    "numpy",
                    "Project queue",
                    "PyPI requests",
                    "Source activity",
                    "data-hour=",
                ]:
                    assert value not in report.text
            assert "pilot-member" not in (await anon.get("/status")).text
            assert "operator-issued" in (await anon.get("/privacy")).text

    asyncio.run(scenario())
