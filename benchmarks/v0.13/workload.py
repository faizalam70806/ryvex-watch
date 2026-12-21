"""Supplemental synthetic fan-out workload. Run through measure.py only."""

import json
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter

import pytest
from app.db.models import Follow, Member, Notice, Observation, Workspace
from app.domain import community, members
from app.domain.catalog import DEFAULT, Plan
from app.domain.missions import save
from app.jobs.worker import claim, finish
from app.sources.pypi import Reply
from conftest import result
from sqlalchemy import event, func, insert, select, text


@pytest.mark.parametrize("trial", [1, 2, 3])
@pytest.mark.parametrize("size", [100, 1000, 10000])
def test_followers(pair, scheduler, size, trial):
    store, _ = pair
    with store.write() as s:
        assert s.scalar(text("SHOW listen_addresses")) == ""
        version = s.scalar(text("SHOW server_version")).split()[0]
        members.issue(s, "bench-curator", 100)
        curator = s.get(Member, "bench-curator").workspace
        mission = save(
            s, curator, Plan("Private", DEFAULT, {"numpy": ""}), 100, "fixture"
        )
        pub = community.submission(s, curator, mission.id, "Shared watch", 1, 100)
        community.decide(s, pub.id, "approve", 100)
        s.flush()
        actors = [f"synthetic-{i}" for i in range(size)]
        muted = set(actors[::100])
        s.execute(insert(Workspace), [{"id": who, "label": who} for who in actors])
        s.execute(
            insert(Follow),
            [
                {
                    "owner": who,
                    "publication": pub.id,
                    "created": 110,
                    "muted": who in muted,
                }
                for who in actors
            ],
        )
    counts = {"notice_reads": 0, "notice_inserts": 0}

    def count_sql(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith("SELECT") and "FROM notices" in statement:
            counts["notice_reads"] += 1
        if statement.startswith("INSERT INTO notices"):
            counts["notice_inserts"] += 1

    for when, reply in [
        (100, result("1.0.tar.gz")),
        (21700, result("1.0-py3-none-any.whl", serial=2)),
    ]:
        assert finish(scheduler, claim(scheduler, when), when, reply=reply)
    with store.sessions() as s:
        assert s.scalar(select(func.count(Notice.id))) == 0
    with ThreadPoolExecutor(8) as pool:
        jobs = list(filter(None, pool.map(lambda _: claim(scheduler, 23500), range(8))))
    assert len(jobs) == 1
    reply = Reply(304, "etag2", None)
    event.listen(scheduler.engine, "before_cursor_execute", count_sql)
    try:
        start = perf_counter()
        assert finish(scheduler, jobs[0], 23500, reply=reply)
        elapsed = (perf_counter() - start) * 1000
    finally:
        event.remove(scheduler.engine, "before_cursor_execute", count_sql)
    assert not finish(scheduler, jobs[0], 23500, reply=reply)
    with store.sessions() as s:
        assert s.scalar(select(func.count(Observation.id))) == 3
        expected = (set(actors) - muted) | {curator}
        seen = set()
        for note in s.scalars(select(Notice)):
            assert note.owner not in seen and note.kind == "ready"
            seen.add(note.owner)
            assert len(note.items) == 1
            item = note.items[0]
            if note.owner == curator:
                assert not item["public"] and item["mission"] == mission.id
            else:
                assert item["public"] and item["mission"] == pub.id
                assert item["name"] != "Private"
        assert seen == expected
    print(
        "RYVEX_RESULT="
        + json.dumps(
            dict(
                trial=trial,
                pg=version,
                followers=size,
                muted=len(muted),
                follower_notices=len(seen) - 1,
                private_notices=1,
                observations=3,
                claimants=8,
                accepted_claims=len(jobs),
                commit_ms=round(elapsed, 2),
                **counts,
            )
        )
    )
