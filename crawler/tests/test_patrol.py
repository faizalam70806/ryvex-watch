from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import result
from sqlalchemy import func, select

from app.db.models import Change, Notice, Observation, Project, Requirement, Workspace
from app.domain.catalog import Plan
from app.domain.missions import (
    Conflict,
    control,
    owned,
    prepare,
    requirements,
    revision,
    save,
    summarize,
    visible_state,
)
from app.jobs.worker import claim, finish
from app.sources.pypi import Reply, SourceError

X64 = "cp315-win_amd64"
OK = "1.0-py3-none-any.whl"
GAP = "1.0.tar.gz"
NO_CHANGE = Reply(304, "hint", None)


def run(store, t, reply):
    job = claim(store, t)
    assert job and finish(store, job, t, reply=reply)
    return job


def request_check(store, m, t):
    with store.write() as s:
        return control(s, owned(s, "local", m.id), "check", t)


def total(s, cls):
    return s.scalar(select(func.count()).select_from(cls))


def test_durable_overlap_and_shared_notice(store, mission):
    a = mission()
    mission(name="Independent watch")
    with ThreadPoolExecutor(2) as pool:
        claimed = list(pool.map(lambda _: claim(store, 100), range(2)))
    assert sum(j is not None for j in claimed) == 1
    job = next(j for j in claimed if j)
    assert finish(store, job, 100, reply=result(GAP))
    assert not finish(store, job, 100, reply=result(GAP))
    assert claim(store, 105) is None
    with store.sessions() as s:
        assert total(s, Requirement) == 2
        assert total(s, Observation) == 1
        assert total(s, Notice) == 0
    assert request_check(store, a, 500) == 0
    assert request_check(store, a, 710) == 1
    run(store, 710, result(GAP, OK, serial=2))
    assert claim(store, 2509) is None
    store.engine.dispose()
    final = run(store, 2510, NO_CHANGE)
    assert final.etag == "etag2"
    with store.sessions() as s:
        assert total(s, Notice) == 1
        assert len(s.scalar(select(Notice)).items) == 2
        assert summarize(s, revision(s, a), 2510)["ready"]
    assert request_check(store, a, 4000) == 1
    run(store, 4000, NO_CHANGE)
    with store.sessions() as s:
        assert total(s, Notice) == 1


def test_late_wheel_cancels_alarm(store, mission):
    a = mission()
    run(store, 100, result(OK))
    run(store, 21700, result(OK, "2.0.tar.gz", serial=2))
    with store.sessions() as s:
        assert visible_state(s.scalar(select(Requirement)), revision(s, a), 22000) == "pending"
    run(store, 43300, result(OK, "2.0-py3-none-any.whl", serial=3))
    run(store, 45100, NO_CHANGE)
    with store.sessions() as s:
        assert total(s, Notice) == 0 and summarize(s, revision(s, a), 45200)["ready"]
        assert [c.kind for c in s.scalars(select(Change).order_by(Change.id))] == [
            "baseline",
            "pending",
            "pending",
            "confirmed",
        ]


def test_regression_requires_day(store, mission):
    m = mission()
    run(store, 100, result(OK))
    run(store, 21700, result("2.0.tar.gz", serial=2))
    for t in [43300, 64900, 86500]:
        run(store, t, NO_CHANGE)
    with store.sessions() as s:
        assert total(s, Notice) == 0
    run(store, 108100, NO_CHANGE)
    with store.sessions() as s:
        assert s.scalar(select(Notice)).kind == "regression"
        assert summarize(s, revision(s, m), 108100)["gaps"] == 1


def test_failed_fetch_stale_and_recovery(store, mission):
    m = mission()
    run(store, 100, result(OK))
    assert finish(store, claim(store, 21700), 21700, error=SourceError("Timeout"))
    assert claim(store, 21759) is None
    with store.sessions() as s:
        r = revision(s, m)
        assert visible_state(requirements(s, r)[0], r, 21701) == "error"
    run(store, 21760, NO_CHANGE)
    with store.sessions() as s:
        assert total(s, Notice) == 0
        assert summarize(s, revision(s, m), 21761)["ready"]
        assert not summarize(s, revision(s, m), 70000)["ready"]


def test_old_lease_cannot_overwrite(store, mission):
    mission()
    lost = claim(store, 100)
    assert not claim(store, 101)
    run(store, 180, result(GAP))
    assert not finish(store, lost, 181, reply=result(OK))
    with store.sessions() as s:
        assert total(s, Observation) == 1


def test_pause_and_baseline_reset(store, mission):
    m = mission()
    run(store, 100, result("1.0-cp315-cp315-win_amd64.whl"))
    p = Plan("different target", X64, {"numpy": ""})
    with store.write() as s:
        assert prepare(s, p, 150)[0]["status"] == "match"
        rev = save(s, "local", p, 150, "edit", m.id, 1)
        assert rev.revision == 2
        assert total(s, Notice) == 0
        assert summarize(s, revision(s, rev), 150)["ready"]
        control(s, rev, "pause", 151)
    assert claim(store, 100000) is None
    with store.write() as s:
        with pytest.raises(Conflict):
            save(s, "local", p, 160, "again", m.id, 1)
        control(s, owned(s, "local", m.id), "resume", 100001)
    assert claim(store, 100002)


def test_other_workspace_and_idempotence(store, mission):
    m = mission()
    assert mission().id == m.id
    with store.write() as s:
        s.add(Workspace(id="other", label="Other workspace"))
    with store.sessions() as s, pytest.raises(LookupError):
        owned(s, "other", m.id)
    assert mission(owner="other").id != m.id


def test_stale_sibling_suppresses_ready(store, mission):
    m = mission({"numpy": "", "pandas": ""})
    run(store, 100, result(GAP))
    run(store, 102, result(OK, name="pandas"))
    run(store, 21700, result(OK, serial=2))
    finish(store, claim(store, 21702), 21702, error=SourceError("Failed"))
    # Recheck the affected project while its sibling is down.
    with store.write() as s:
        s.get(Project, "pandas").backoff = 60000
    run(store, 23500, NO_CHANGE)
    with store.sessions() as s:
        assert total(s, Notice) == 0
        assert not summarize(s, revision(s, m), 23500)["ready"]
    store.engine.dispose()
    # By the time pandas recovers numpy may itself have expired.
    run(store, 60000, NO_CHANGE)
    run(store, 60002, NO_CHANGE)
    with store.sessions() as s:
        assert total(s, Notice) == 1
        note = s.scalar(select(Notice))
        assert note.kind == "ready" and note.items[0]["project"] == "numpy"
        assert note.created >= 60000
        assert summarize(s, revision(s, m), 60002)["ready"]


def test_backoff_and_serial_guard(store, mission):
    mission()
    run(store, 100, result(OK, serial=5))
    run(store, 21700, result(GAP, serial=4))
    with store.sessions() as s:
        p = s.get(Project, "numpy")
        assert p.serial == 5 and p.last_error and p.last_good == 100
    finish(store, claim(store, 21761), 21761, error=SourceError("Rate limited", 429, 600))
    assert claim(store, 22360) is None
    assert claim(store, 22362)
