"""Optional PostgreSQL role tests. Only run on a disposable cluster with pilot roles."""

import asyncio
import os
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import result
from sqlalchemy import select, update
from sqlalchemy.exc import DBAPIError
from test_pilot import collaboration_flow

from app.db.access import provision
from app.db.models import (
    Change,
    Credential,
    Event,
    Feedback,
    Follow,
    Member,
    Mission,
    Notice,
    Project,
    Requirement,
    Revision,
    Workspace,
)
from app.db.session import Store
from app.domain import community, members, trust
from app.domain.catalog import DEFAULT, TARGETS, Plan
from app.domain.missions import Conflict, control, owned, save
from app.jobs.worker import claim, finish
from app.sources.pypi import Reply
from app.web.server import create_app

pytestmark = pytest.mark.skipif(
    not os.environ.get("RYVEX_TEST_ADMIN_DB"), reason="needs disposable PostgreSQL pilot roles"
)


def account(owner, handle):
    with owner.write() as s:
        code = members.issue(s, handle, time.time())
        s.flush()
        trust.verify(s, handle, True)
        person = s.get(Member, handle)
        token = members.redeem(s, code, time.time())
        return person.workspace, members.digest(token)


def test_role_collaboration(pair):
    owner, web = pair
    provision(owner)  # upgrade + rerun without duplicate policies
    collaboration_flow(owner, create_app(web, members=True))


def test_unfiltered_reads_writes_and_transaction_reuse(pair):
    owner, web = pair
    alice, a = account(owner, "alice")
    bob, b = account(owner, "bobby")
    now = time.time()
    with owner.write() as s:
        for actor in [alice, bob]:
            save(s, actor, Plan("Private " + actor, DEFAULT, {"numpy": ""}), now, "save")
    finish(owner, claim(owner, now), now, reply=result("1.0.tar.gz"))
    with owner.write() as s:
        for who in [alice, bob]:
            s.add(Notice(owner=who, kind="ready", items=[], dedupe="one", created=now))
    with web.identity(a), web.sessions() as s:
        assert list(s.scalars(select(Workspace.id))) == [alice]
        assert list(s.scalars(select(Member.handle))) == ["alice"]
        assert list(s.scalars(select(Mission.owner))) == [alice]
        assert list(s.scalars(select(Notice.owner))) == [alice]
        key = s.scalar(select(Revision.id))
        for model in [Requirement, Change, Event]:
            assert set(s.scalars(select(model.revision))) == {key}
        assert s.execute(update(Mission).where(Mission.owner == bob).values(paused=True)).rowcount == 0
        assert s.execute(update(Notice).where(Notice.owner == bob).values(seen=now)).rowcount == 0
        s.commit()
    with web.identity(a), pytest.raises(DBAPIError), web.write() as s:
        s.add(Mission(owner=bob, name="out of scope", created=now, request_id="untrusted"))
        s.flush()
    with web.identity(b), web.sessions() as s:
        assert list(s.scalars(select(Mission.owner))) == [bob]
        assert not s.scalar(select(Mission.paused))
        assert s.scalar(select(Revision.id)) != key
    with web.sessions() as s:
        assert not s.scalar(select(Workspace.id))
        assert not s.scalar(select(Mission.id))
        assert not s.scalar(select(Notice.id))
    for stmt in [
        select(Credential),
        update(Member).values(verified=False),
        update(Project).values(disabled=True),
    ]:
        with web.identity(a), pytest.raises(DBAPIError), web.write() as s:
            s.execute(stmt)

    def request(identity):
        with web.identity(identity), web.sessions() as s:
            return list(s.scalars(select(Mission.owner)))

    with ThreadPoolExecutor(6) as pool:
        assert list(pool.map(request, [a, b, None] * 8)) == [[alice], [bob], []] * 8
    with owner.write() as s:
        members.revoke(s, "alice")
    assert request(a) == []


def test_member_actions_preserve_shared_schedule(pair):
    owner, web = pair
    alice, a = account(owner, "alice")
    bob, b = account(owner, "bobby")
    now = time.time()
    with web.identity(a), web.write() as s:
        one = save(s, alice, Plan("Faster", DEFAULT, {"numpy": ""}, 21600), now, "first")
    with web.identity(b), web.write() as s:
        two = save(s, bob, Plan("Daily", DEFAULT, {"numpy": ""}, 86400), now, "second")
    job = claim(owner, now + 3)
    assert finish(owner, job, now + 4, reply=result("1.0.tar.gz"))
    for actor, token, mission, verb, interval in [
        (bob, b, two, "pause", 21600),
        (bob, b, two, "resume", 21600),
        (alice, a, one, "pause", 86400),
        (alice, a, one, "resume", 21600),
    ]:
        with web.identity(token), web.write() as s:
            control(s, owned(s, actor, mission.id), verb, now + 5)
        with owner.sessions() as s:
            assert s.get(Project, "numpy").due == now + 4 + interval


def test_browser_role_refuses_privileged_login(pair):
    owner, web = pair
    with pytest.raises(RuntimeError, match="separate PostgreSQL worker"):
        create_app(web, background=True, members=True)
    with pytest.raises(RuntimeError, match="restricted web store"):
        create_app(owner, members=True)
    privileged = Store(owner.engine.url.render_as_string(hide_password=False), restricted=True)
    try:
        with pytest.raises(RuntimeError, match="elevated web login"):
            create_app(privileged, members=True)
    finally:
        privileged.engine.dispose()


def test_public_feedback_and_withdrawal(pair):
    owner, web = pair
    entries = []
    for i, target in enumerate(list(TARGETS)[:3]):
        actor, digest = account(owner, f"private-{i}")
        with web.identity(digest), web.write() as s:
            trust.alias(s, actor, f"public-{i}")
            mission = save(s, actor, Plan("Secret", target, {"numpy": ""}), 100, "private")
            key = community.submission(s, actor, mission.id, f"Package list {i}", 1, 100).id
        with owner.write() as s:
            community.decide(s, key, "approve", 100)
        entries.append((actor, digest, key))

    followers = [account(owner, f"tester-{i}") for i in range(6)]
    for actor, digest in followers:
        with web.identity(digest), web.write() as s:
            with pytest.raises(Conflict):
                trust.alias(s, actor, "public-0")
            for _, _, key in entries:
                community.subscribe(s, actor, key, "follow", 100)

    for moment, reply in [
        (100, result("1.0.tar.gz")),
        (21700, result("1.0-py3-none-any.whl", serial=2)),
        (23500, Reply(304, "etag2", None)),
        (45100, result("2.0-py3-none-any.whl", serial=3)),
        (46900, Reply(304, "etag3", None)),
    ]:
        assert finish(owner, claim(owner, moment), moment, reply=reply)
    # Move the synthetic discoveries into the database's current ranking window.
    now = time.time()
    with owner.write() as s:
        s.execute(update(Change).where(Change.kind == "confirmed").values(at=now))
    for i, (actor, digest) in enumerate(followers):
        with web.identity(digest), web.write() as s:
            for _, _, key in entries:
                card = trust.card(s, community.listed(s, key), actor)
                assert len(card["changes"]) == 2 and card["can_rate"]
                ref = card["changes"][i % 2]["reference"]
                trust.respond(s, key, ref, actor, "useful" if i < 5 else "wrong", now)
    with owner.sessions() as s:
        expected = trust.leaderboard(s, now)
        assert len(expected) == 3
    curator, token, key = entries[0]
    with web.sessions() as s:
        assert trust.leaderboard(s, now) == expected
        public = trust.card(s, community.listed(s, key), None)
        assert public["alias"] == "public-0"
        assert public["changes"][1]["flagged"]
        assert not any(row["response"] for row in public["changes"])
        assert not s.scalar(select(Feedback.owner))
        assert not s.scalar(select(Follow.owner))
        assert not s.scalar(select(Event.id))
        assert set(s.scalars(select(Change.kind))) == {"confirmed"}
        assert set(s.scalars(select(Mission.owner))) == {"gallery"}
    with web.identity(token), web.write() as s:
        assert not s.scalar(select(Feedback.owner))
        community.withdraw(s, curator, key, now)
    with web.sessions() as s:
        with pytest.raises(LookupError):
            community.listed(s, key)
        assert trust.leaderboard(s, now) == []
    with owner.sessions() as s:
        assert not s.scalar(select(Follow.owner).filter_by(publication=key))
        assert s.get(Project, "numpy").due == 46900 + 21600


def test_expired_session_loses_access_on_next_statement(pair):
    owner, web = pair
    actor, token = account(owner, "expired")
    with web.identity(token), web.sessions() as s:
        assert s.scalar(select(Workspace.id)) == actor
        with owner.write() as admin:
            admin.execute(update(Credential).filter_by(digest=token).values(expires=1))
        assert not s.scalar(select(Workspace.id))


def test_revoke_during_live_stream(pair):
    owner, web = pair
    with owner.write() as s:
        code = members.issue(s, "watcher", time.time())
        token = members.redeem(s, code, time.time())
        actor = s.get(Member, "watcher").workspace
        key = save(s, actor, Plan("Patrol", DEFAULT, {"numpy": ""}), time.time(), "mission").id
    app = create_app(web, members=True)
    path = f"/v1/missions/{key}/events"
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "method": "GET",
        "path": path,
        "query_string": b"",
        "scheme": "http",
        "headers": [(b"host", b"127.0.0.1:8180"), (b"cookie", f"ryvex_8180={token}".encode())],
        "client": ("127.0.0.1", 1234),
        "server": ("127.0.0.1", 8180),
        "http_version": "1.1",
    }
    frames = []

    async def receive():
        await asyncio.Event().wait()

    async def send(message):
        if message["type"] == "http.response.start":
            assert message["status"] == 200
        elif message.get("body"):
            body = message["body"]
            frames.append(body)
            if body.startswith(b": keepalive"):
                with owner.write() as s:
                    members.revoke(s, "watcher")
                    control(s, owned(s, actor, key), "pause", time.time())

    async def scenario():
        await asyncio.wait_for(app(scope, receive, send), timeout=6)

    asyncio.run(scenario())
    assert frames[0].startswith(b"id: ")
    assert frames[-2:] == [b": keepalive\n\n", b"event: reset\ndata: {}\n\n"]


def test_shared_windows_across_instances(pair):
    from app.db.models import RequestWindow
    from app.web.limits import Windows

    owner, web = pair
    actor, token = account(owner, "tester")
    _, other = account(owner, "other")

    def attempt(identity):
        with web.identity(identity):
            return Windows().check("local", None, "/account/export", "POST", web)

    with ThreadPoolExecutor(8) as pool:
        delays = list(pool.map(attempt, [token] * 12))
    assert delays.count(0) == 3
    assert all(1 <= d <= 60 for d in delays if d)
    assert attempt(other) == 0
    with web.identity(token), web.sessions() as s, pytest.raises(DBAPIError):
        s.execute(select(RequestWindow))
    with owner.write() as s:
        row = s.get(RequestWindow, (actor, "export"))
        assert len(row.hits) == 3
        row.hits = [time.time() - 61] * 3
    assert attempt(token) == 0
    with owner.sessions() as s:
        assert len(s.get(RequestWindow, (actor, "export")).hits) == 1
