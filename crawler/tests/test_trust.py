"""Synthetic users in disposable schemas. No live votes or public copies."""

import pytest
from conftest import result
from sqlalchemy import select

from app.db.models import Feedback, Member
from app.domain import community, members, trust
from app.domain.catalog import TARGETS
from app.domain.missions import Conflict, control, owned
from app.jobs.worker import claim, finish
from app.sources.pypi import Reply


def join(store, handle):
    with store.write() as s:
        members.issue(s, handle, 100)
        s.flush()
        trust.verify(s, handle, True)
        return s.get(Member, handle).workspace


def test_invited_limits_and_duplicate_publication(store, mission):
    leader = join(store, "leader")
    other = join(store, "observer")
    a = mission(name="First", owner=leader)
    mission(name="Second", owner=leader)
    mission(name="Third", owner=leader)
    with pytest.raises(Conflict):
        mission(name="Fourth", owner=leader)
    with store.write() as s:
        control(s, owned(s, leader, a.id), "archive", 110)
    mission(name="Replacement", owner=leader)
    with store.write() as s, pytest.raises(Conflict):
        control(s, owned(s, leader, a.id, archived=True), "restore", 115)
    b = mission(owner=other)
    with store.write() as s:
        one = community.submission(s, other, b.id, "New title", 1, 120)
        with pytest.raises(Conflict):
            community.submission(s, other, b.id, "Other title", 1, 130)
        community.decide(s, one.id, "approve", 150)
        two = community.submission(s, other, b.id, "New name", 1, 90000)
        with pytest.raises(Conflict):
            community.decide(s, two.id, "approve", 90001)


def test_verified_impact_and_moderation(store, mission):
    entries = []
    for idx, target in enumerate(list(TARGETS)[:3]):
        owner = join(store, "private-" + str(idx))
        m = mission(owner=owner, target=target)
        with store.write() as s:
            with pytest.raises(ValueError):
                trust.alias(s, owner, "private-" + str(idx))
            trust.alias(s, owner, "public-" + str(idx))
            pub = community.submission(s, owner, m.id, "Windows packages " + str(idx), 1, 100)
            community.decide(s, pub.id, "approve", 100)
            entries.append(pub)
    people = [join(store, "tester-" + str(i)) for i in range(7)]
    with store.write() as s:
        for pub in entries:
            for voter in people:
                community.subscribe(s, voter, pub.id, "follow", 100)
    unchanged = Reply(304, "e", None)
    for now, reply in [
        (100, result("1.0.tar.gz")),
        (21700, result("1.0-py3-none-any.whl", serial=2)),
        (23500, unchanged),
        (45100, result("2.0-py3-none-any.whl", serial=3)),
        (46900, unchanged),
    ]:
        assert finish(store, claim(store, now), now, reply=reply)
    with store.write() as s:
        for pub in entries:
            changes = trust.card(s, pub, people[0])["changes"]
            assert len(changes) == 2
            with pytest.raises(LookupError):
                trust.respond(s, pub.id, changes[0]["reference"], pub.curator, "useful", 47000)
            for i, person in enumerate(people[:5]):
                ref = changes[i % 2]["reference"]
                trust.respond(s, pub.id, ref, person, "useful", 47000)
                s.flush()
                trust.respond(s, pub.id, ref, person, "useful", 47000)
            if pub.id != entries[-1].id:
                assert trust.leaderboard(s, 47000) == []
        trust.respond(s, pub.id, changes[0]["reference"], people[5], "build_failed", 47000)
        s.flush()
        assert not trust.card(s, pub, people[5])["changes"][0]["flagged"]
        trust.respond(s, pub.id, changes[0]["reference"], people[6], "wrong", 47000)
        s.flush()
        assert trust.card(s, pub, people[6])["changes"][0]["flagged"]
        board = trust.leaderboard(s, 47001)
        assert [r["rank"] for r in board] == [1, 1, 1] and board[-1]["total"] == 7
        assert all(row["score"] == 5 for row in board)
        assert trust.leaderboard(s, 40 * 86400) == []
        report = next(row for row in trust.reports(s) if row["choice"] == "wrong")
        trust.review(s, report["response"], "dismiss", 48000)
        s.flush()
        assert not trust.card(s, pub, None)["changes"][0]["flagged"]
        vote = s.scalar(select(Feedback).filter_by(choice="useful"))
        trust.review(s, vote.id, "invalidate", 48100)
        assert trust.leaderboard(s, 48200) == []
