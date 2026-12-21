"""Synthetic independent private watches sharing one upstream project."""

import json
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter

import pytest
from app.db.models import Notice, Observation, Workspace
from app.domain.catalog import DEFAULT, Plan
from app.domain.missions import save
from app.jobs.worker import claim, finish
from app.sources.pypi import Reply
from conftest import result
from sqlalchemy import event, func, insert, select, text


@pytest.mark.parametrize("trial", [1, 2, 3])
@pytest.mark.parametrize("size", [10, 100, 1000])
def test_private(pair, scheduler, size, trial):
    owner, _ = pair
    actors = [f"private-{i}" for i in range(size)]
    expected = {}
    with owner.write() as s:
        assert s.scalar(text("SHOW listen_addresses")) == ""
        version = s.scalar(text("SHOW server_version")).split()[0]
        s.execute(insert(Workspace), [{"id": who, "label": who} for who in actors])
        for who in actors:
            plan = Plan("Watch " + who, DEFAULT, {"numpy": ""})
            expected[who] = save(s, who, plan, 100, "fixture").id
    counts = {"notice_reads": 0, "notice_inserts": 0, "sql_calls": 0}

    def count_sql(conn, cursor, statement, parameters, context, executemany):
        counts["sql_calls"] += 1
        if statement.startswith("SELECT") and "FROM notices" in statement:
            counts["notice_reads"] += 1
        if statement.startswith("INSERT INTO notices"):
            counts["notice_inserts"] += 1

    times = []
    for when, reply in [
        (100, result("1.0.tar.gz")),
        (21700, result("1.0-py3-none-any.whl", serial=2)),
        (23500, Reply(304, "etag2", None)),
    ]:
        with ThreadPoolExecutor(8) as pool:
            jobs = list(
                filter(None, pool.map(lambda _, t=when: claim(scheduler, t), range(8)))
            )
        assert len(jobs) == 1
        if when == 23500:
            event.listen(scheduler.engine, "before_cursor_execute", count_sql)
        try:
            start = perf_counter()
            assert finish(scheduler, jobs[0], when, reply=reply)
            times.append(round((perf_counter() - start) * 1000, 2))
        finally:
            if when == 23500:
                event.remove(scheduler.engine, "before_cursor_execute", count_sql)
        assert not finish(scheduler, jobs[0], when, reply=reply)
        if when < 23500:
            with owner.sessions() as s:
                assert s.scalar(select(func.count(Notice.id))) == 0
    with owner.sessions() as s:
        assert s.scalar(select(func.count(Observation.id))) == 3
        recipients = set()
        for note in s.scalars(select(Notice)):
            assert note.owner not in recipients and note.kind == "ready"
            recipients.add(note.owner)
            assert len(note.items) == 1
            item = note.items[0]
            assert not item["public"] and item["mission"] == expected[note.owner]
            assert item["name"] == "Watch " + note.owner
        assert recipients == set(actors)
    print(
        "RYVEX_RESULT="
        + json.dumps(
            dict(
                trial=trial,
                pg=version,
                private_watches=size,
                notices=len(recipients),
                observations=3,
                baseline_ms=times[0],
                pending_ms=times[1],
                commit_ms=times[2],
                **counts,
            )
        )
    )
