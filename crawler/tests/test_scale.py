"""A bounded local fan-out test. Collect timings with pytest -s tests/test_scale.py."""

from concurrent.futures import ThreadPoolExecutor
from time import perf_counter

from conftest import result
from sqlalchemy import func, select

from app.db.models import Notice, Observation, Requirement, Workspace
from app.domain.catalog import DEFAULT, Plan
from app.domain.missions import save
from app.jobs.worker import claim, finish
from app.sources.pypi import Reply


def test_hundred_independent_watchers(store):
    n = 100
    start = perf_counter()
    # Synthetic workspaces and real domain calls, with the HTTP boundary replaced.
    with store.write() as s:
        s.add_all(Workspace(id=f"test-{i}", label=f"Fixture {i}") for i in range(n))
        s.flush()
        for i in range(n):
            save(s, f"test-{i}", Plan("Simulated watch", DEFAULT, {"numpy": ""}), 100, "local")
    seed = perf_counter() - start
    durations = []
    for when, reply in (
        (100, result("1.0.tar.gz")),
        (21700, result("1.0-py3-none-any.whl", serial=2)),
        (23500, Reply(304, "etag", None)),
    ):
        with ThreadPoolExecutor(8) as pool:
            jobs = list(filter(None, pool.map(lambda _, t=when: claim(store, t), range(8))))
        assert len(jobs) == 1
        t = perf_counter()
        assert finish(store, jobs[0], when, reply=reply)
        assert not finish(store, jobs[0], when, reply=reply)
        durations.append(round(1000 * (perf_counter() - t), 1))
    with store.sessions() as s:
        assert s.scalar(select(func.count(Observation.id))) == 3
        assert s.scalar(select(func.count(Requirement.project))) == n
        notes = list(s.scalars(select(Notice)))
        assert len(notes) == len({note.owner for note in notes}) == n
        assert all(note.kind == "ready" and len(note.items) == 1 for note in notes)
    print(
        {
            "simulation": True,
            "db": store.engine.name,
            "watchers": n,
            "seed_ms": round(seed * 1000, 1),
            "finish_with_duplicate_ms": durations,
            "observations": 3,
            "notices": len(notes),
        }
    )


def test_thousand_subscriptions(pair, scheduler):
    from sqlalchemy import event, insert

    from app.db.models import Follow, Member
    from app.domain import community, corrections, members, trust

    store, _ = pair
    with store.write() as s:
        members.issue(s, "test-curator", 100)
        curator = s.get(Member, "test-curator").workspace
        m = save(s, curator, Plan("Private title", DEFAULT, {"numpy": ""}), 100, "initial")
        pub = community.submission(s, curator, m.id, "Review copy", 1, 100)
        community.decide(s, pub.id, "approve", 100)
        s.flush()
        actors = [f"synthetic-{i}" for i in range(1000)]
        s.execute(insert(Workspace), [{"id": x, "label": x} for x in actors])
        s.execute(
            insert(Follow),
            [
                {"publication": pub.id, "owner": x, "created": 110, "muted": i % 100 == 0}
                for i, x in enumerate(actors)
            ],
        )
    for t, r in [(100, result("1.0.tar.gz")), (21700, result("1.0-py3-none-any.whl", serial=2))]:
        assert finish(scheduler, claim(scheduler, t), t, reply=r)
    with ThreadPoolExecutor(8) as pool:
        jobs = list(filter(None, pool.map(lambda _: claim(scheduler, 23500), range(8))))
    assert len(jobs) == 1
    counts = {"reads": 0, "inserts": 0}

    def record(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith("SELECT") and "FROM notices" in statement:
            counts["reads"] += 1
        if statement.startswith("INSERT INTO notices"):
            counts["inserts"] += 1

    event.listen(scheduler.engine, "before_cursor_execute", record)
    started = perf_counter()
    try:
        confirmed = Reply(304, "etag2", None)
        assert finish(scheduler, jobs[0], 23500, reply=confirmed)
        assert not finish(scheduler, jobs[0], 23500, reply=confirmed)
    finally:
        event.remove(scheduler.engine, "before_cursor_execute", record)
    print(
        {
            "simulation": True,
            "followers": len(actors),
            "confirmation_ms": round(1000 * (perf_counter() - started), 1),
            **counts,
        }
    )
    assert counts["reads"] <= 5
    assert counts["inserts"] <= 6
    with store.sessions() as s:
        rows = {n.owner: n for n in s.scalars(select(Notice))}
        assert set(rows) == {curator} | {x for i, x in enumerate(actors) if i % 100}
        assert all(
            len(n.items) == 1 and n.items[0]["mission"] == (m.id if who == curator else pub.id)
            for who, n in rows.items()
        )
        assert s.scalar(select(func.count(Observation.id))) == 3

    # After the alert one person mutes and another leaves. They keep an annotation
    # on the old record. Neither receives a fresh notification.
    with store.write() as s:
        reporter = actors[1]
        s.add(Member(handle="reviewer", workspace=reporter, verified=True, created=100))
        s.flush()
        reference = trust.card(s, community.listed(s, pub.id), reporter)["changes"][0]["reference"]
        trust.respond(s, pub.id, reference, reporter, "wrong", 23510)
        community.subscribe(s, actors[2], pub.id, "mute", 23510)
        community.subscribe(s, actors[3], pub.id, "unfollow", 23510)
        s.flush()
        (report,) = trust.reports(s)
    counts.update(reads=0, inserts=0)
    event.listen(store.engine, "before_cursor_execute", record)
    started = perf_counter()
    try:
        with store.write() as s:
            outcome = corrections.correct(s, report["response"], pub.id, "file", 23520, apply=True)
    finally:
        event.remove(store.engine, "before_cursor_execute", record)
    print(
        {
            "simulation": True,
            "corrected": outcome["original_alerts"],
            "sent": outcome["new_correction_notices"],
            "correction_ms": round(1000 * (perf_counter() - started), 1),
            **counts,
        }
    )
    assert 0 < counts["reads"] <= 2 and 0 < counts["inserts"] <= 5
    assert outcome["original_alerts"] == 990 and outcome["new_correction_notices"] == 988
    with store.sessions() as s:
        original = set(s.scalars(select(Notice.owner).where(Notice.corrected.is_not(None))))
        updated = set(s.scalars(select(Notice.owner).filter_by(kind="correction")))
        assert original == set(rows) - {curator}
        assert updated == original - {actors[2], actors[3]}
        assert s.scalar(select(func.count(Observation.id))) == 3


def test_public_and_private_alerts_only_group_within_their_owner(pair, scheduler):
    from app.db.models import Member
    from app.domain import community, members

    store, _ = pair
    with store.write() as s:
        names = ("curator", "reader", "muted", "observer")
        owners = {}
        watches = {}
        for handle in names:
            members.issue(s, handle, 100)
            owners[handle] = s.get(Member, handle).workspace
            if handle != "observer":
                plan = Plan("Private " + handle, DEFAULT, {"numpy": ""})
                watches[handle] = save(s, owners[handle], plan, 100, "fixture").id
        copy = community.submission(s, owners["curator"], watches["curator"], "Shared copy", 1, 100)
        community.decide(s, copy.id, "approve", 100)
        for handle in ("reader", "muted", "observer"):
            community.subscribe(s, owners[handle], copy.id, "follow", 110)
        community.subscribe(s, owners["muted"], copy.id, "mute", 115)

    for when, reply in [
        (100, result("1.0.tar.gz")),
        (21700, result("1.0-py3-none-any.whl", serial=2)),
        (23500, Reply(304, "etag2", None)),
        (45100, result("2.0.tar.gz", serial=3)),
        (131500, Reply(304, "etag3", None)),
    ]:
        job = claim(scheduler, when)
        assert finish(scheduler, job, when, reply=reply)
        assert not finish(scheduler, job, when, reply=reply)

    with store.sessions() as s:
        notes = list(s.scalars(select(Notice)))
        assert len(notes) == 8
        for handle, owner in owners.items():
            mine = [n for n in notes if n.owner == owner]
            assert {n.kind for n in mine} == {"ready", "regression"}
            for n in mine:
                expected = set()
                if handle in watches:
                    expected.add((False, watches[handle], "Private " + handle))
                if handle in ("reader", "observer"):
                    expected.add((True, copy.id, "Shared copy"))
                assert len(n.items) == len(expected)
                assert {(item["public"], item["mission"], item["name"]) for item in n.items} == expected
