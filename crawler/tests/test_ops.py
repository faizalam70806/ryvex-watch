import sqlite3

import pytest
from sqlalchemy import select

from app.db.models import Credential, Mission, Project, Registry
from app.db.session import Store
from app.jobs.worker import claim, finish
from app.ops import metrics, retry, snapshot
from app.replay import make_message, replay
from app.sources.pypi import SourceError


def test_offline_replay(monkeypatch, tmp_path):
    fake = tmp_path / "do-not-touch.sqlite3"
    monkeypatch.setenv("RYVEX_DATABASE_URL", "sqlite:///" + str(fake))
    report = replay()
    assert not fake.exists()
    assert report["after_two_missed_checks"] == "stale"
    assert [row["inbox"] for row in report["timeline"]] == [0, 0, 0, 0, 1, 1]
    assert [row["status"] for row in report["timeline"]] == [
        "gap",
        "pending",
        "error",
        "pending",
        "match",
        "match",
    ]
    assert len(report["delivery"]["covered"]) == 2
    assert report["observations"] == 6
    message = make_message(report)
    assert "SYNTHETIC REPLAY" in message["Subject"]
    assert message["To"].endswith(".invalid")
    assert report["delivery"]["file"] in message.get_content()


def test_non_destructive_backup(tmp_path):
    source = tmp_path / "local.sqlite3"
    db = Store("sqlite:///" + str(source))
    db.setup()
    with db.write() as s:
        s.add(Credential(workspace="local", kind="session", digest="fixture", expires=123))
        s.add(Mission(owner="local", name="Recover me", created=123, request_id="unique"))
    saved = snapshot(source, tmp_path / "backup")
    with pytest.raises(FileExistsError):
        snapshot(source, saved)
    with pytest.raises(FileExistsError):
        snapshot(saved, source)
    restored = snapshot(saved, tmp_path / "restored")
    with sqlite3.connect(restored) as c:
        assert c.execute("SELECT name FROM missions").fetchall() == [("Recover me",)]
        assert not c.execute("SELECT * FROM credentials").fetchall()
    with db.sessions() as s:
        assert s.get(Credential, "fixture")
    db.engine.dispose()
    check = Store("sqlite:///" + str(restored))
    check.setup()
    with check.sessions() as s:
        assert s.scalar(select(Mission)).name == "Recover me"
    check.engine.dispose()


def test_stop_and_source_denial(store, mission):
    mission()
    with store.write() as s:
        s.get(Registry, "pypi").stopped = True
    assert claim(store, 100) is None
    with store.write() as s:
        assert metrics(s, 101)["worker"] == "Suspended"
        s.get(Registry, "pypi").stopped = False
    finish(store, claim(store, 102), 102, error=SourceError("Denied", 403))
    with store.write() as s:
        info = metrics(s, 103)
        assert info["issues"][0]["disabled"]
        with pytest.raises(ValueError, match="Reassess"):
            retry(s, "numpy", 104)
    assert claim(store, 20000) is None


def test_retry_keeps_backoff(store, mission):
    mission()
    with store.write() as s:
        p = s.get(Project, "numpy")
        p.disabled = True
        p.backoff = 400
        retry(s, "numpy", 200)
    assert claim(store, 399) is None
    assert claim(store, 400).project == "numpy"


def test_queue_tracks_attempt_separately_from_last_good_response(store, mission):
    from conftest import result

    from app.web.views import scheduled_projects

    mission()
    job = claim(store, 100)
    with store.sessions() as s:
        assert metrics(s, 100)["due"] == 0
        assert metrics(s, 100)["in_flight"] == 1
        assert scheduled_projects(s, 100)[0]["state"] == "In flight"
    assert finish(store, job, 101, reply=result("1.0.tar.gz"))
    assert finish(store, claim(store, 21701), 21702, error=SourceError("Rate limited", 429, 300))
    with store.write() as s:
        p = scheduled_projects(s, 21704)[0]
        assert p["status"] == 429 and p["attempted"] == 21702 and p["checked"] == 101
        assert p["due"] == 22002 and p["state"] == "Retry"
        assert metrics(s, 21704)["due"] == 0
        peer = s.get(Registry, "pypi")
        peer.not_before = 22200
        assert scheduled_projects(s, 22002)[0]["state"] == "Cooling down"
        assert metrics(s, 22003)["due"] == 0
        assert metrics(s, 22200)["due"] == 1
        peer.stopped = True
        assert metrics(s, 22200)["due"] == 0
        assert scheduled_projects(s, 22200)[0]["due"] is None


def test_request_history_boundaries_and_invalid_payload(store):
    from app.db.models import Observation
    from app.web.views import request_history

    now = 200000.75
    start = now - 86400
    with store.write() as s:
        for i, (offset, status, error) in enumerate(
            [
                (-1, 200, None),
                (0, 200, None),
                (3599.99, 304, None),
                (3600, 0, "timeout"),
                (7200, 200, "invalid"),
                (86400, 429, "limit"),
                (86401, 200, None),
            ]
        ):
            s.add(
                Observation(
                    claim=str(i),
                    project="numpy",
                    checked=start + offset,
                    status=status,
                    latency_ms=5,
                    error=error,
                )
            )
    with store.sessions() as s:
        rows = request_history(s, now)
        assert len(rows) == 24
        assert rows[0]["metadata"] == rows[0]["unchanged"] == 1
        assert rows[1]["failed"] == rows[2]["failed"] == rows[-1]["failed"] == 1
        assert rows[3]["total"] == 0
        assert (
            sum(r["total"] for r in rows) == sum(metrics(s, now)["source_requests_24h"].values()) == 5
        )


def test_community_replay_uses_disposable_storage(monkeypatch, tmp_path):
    from app.community_replay import replay as community_replay

    sentinel = tmp_path / "must-not-exist.sqlite3"
    monkeypatch.setenv("RYVEX_DATABASE_URL", "sqlite:///" + str(sentinel))
    steps = community_replay()
    assert not sentinel.exists()
    assert [s["observations"] for s in steps] == [1, 2, 3, 3, 3]
    assert [s["serial"] for s in steps] == [1, 2, 2, 2, 2]
    assert [s["reader"] for s in steps] == [0, 0, 1, 1, 2]
    assert [s["creator"] for s in steps] == [0, 0, 1, 1, 1]
    assert steps[1]["status"] == "pending"
    assert steps[3]["reports"] == steps[3]["preview"] == steps[4]["sent"] == 1
    assert steps[3]["following"] and steps[3]["decision"] == "Retried the build"
    assert not steps[4]["following"] and steps[4]["listing"] == "withdrawn"
