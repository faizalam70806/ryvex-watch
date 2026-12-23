"""A shared PyPI observation, four distinct delivery states, no live contacts."""

import json
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import result
from sqlalchemy import func, select
from test_pilot import GAP, OK, UNCHANGED
from test_trust import join

from app import pilot
from app.db.models import (
    Change,
    Correction,
    Feedback,
    Follow,
    Identity,
    Mission,
    Notice,
    Publication,
    Registry,
)
from app.domain import accounts, community, corrections, outcomes, trust
from app.domain.catalog import DEFAULT
from app.jobs.worker import claim, finish
from app.web.mailbox import inbox


@pytest.fixture
def report(store, mission):
    curator, reader, muted, former, late = people = [
        join(store, handle) for handle in ("curator", "reader", "muted", "former", "late")
    ]
    source = mission(owner=curator)
    mission(owner=reader, name="Private fork")
    with store.write() as s:
        p = community.submission(s, curator, source.id, "Approved watch", 1, 100)
        community.decide(s, p.id, "approve", 100)
        for who in people[1:-1]:
            community.subscribe(s, who, p.id, "follow", 100)
        s.add(Identity(workspace=reader, subject="a" * 64))
    for at, reply in [(100, result(GAP)), (21700, result(OK, serial=2)), (23500, UNCHANGED)]:
        assert finish(store, claim(store, at), at, reply=reply)
    with store.write() as s:
        pub = community.listed(s, p.id)
        ref = trust.card(s, pub, reader)["changes"][0]["reference"]
        trust.respond(s, p.id, ref, reader, "wrong", 23600)
        trust.respond(s, p.id, ref, muted, "useful", 23600)
        community.subscribe(s, muted, p.id, "mute", 23600)
        community.subscribe(s, former, p.id, "unfollow", 23600)
        community.subscribe(s, late, p.id, "follow", 23600)
        note = s.scalar(select(Notice).filter_by(owner=reader))
        note.seen = 23600
        outcomes.respond(s, reader, note.id, "retry", 23600)
        s.flush()
        response = next(row["response"] for row in trust.reports(s) if row["choice"] == "wrong")
    return response, p.id, people


def test_preview_apply_and_repeat(store, report):
    response, listing, people = report
    curator, reader, muted, former, late = people
    with store.write() as s:
        before = inbox(s, reader)[0][0]
        assert len(before["items"]) == 2
        for item in before["items"]:
            proof = item["evidence"]
            assert proof["before"]["serial"] == 1 and proof["before"]["status"] == "gap"
            assert proof["after"]["serial"] == 2 and proof["after"]["file"] == "numpy-" + OK
            assert "observation" not in proof["after"] and "alternatives" not in proof["after"]
        assert outcomes.impact(s, 23700)["first_ten"]["acted_within_seven_days"] == 1
        preview = corrections.correct(s, response, listing, "target", 23700)
        assert not preview["applied"] and preview["subscriptions_ended"] == 3
        assert preview["original_alerts"] == 3 and preview["new_correction_notices"] == 1
        assert all(who not in str(preview) for who in people)
    with store.write() as s:
        assert not corrections.history(s)
        assert inbox(s, reader)[0] == [before]
        assert community.listed(s, listing)
        assert corrections.correct(s, response, listing, "target", 23700, apply=True) == {
            **preview,
            "applied": True,
        }
    with store.write() as s:
        with pytest.raises(LookupError):
            corrections.correct(s, response, listing, "target", 23800, apply=True)
        assert not s.scalar(select(Follow))
        pub = s.get(Publication, listing)
        assert pub.state == "withdrawn" and s.get(Mission, pub.monitor).archived
        assert not trust.reports(s)
        assert outcomes.impact(s, 23800)["first_ten"]["recipients"] == 0
        (log,) = corrections.history(s)
        assert log["affected"] == 3 and log["sent"] == 1 and log["reason"] == "target"
        assert response not in str(log) and all(who not in str(log) for who in people)
        change = s.get(Change, s.get(Correction, listing).change)
        assert change.after["file"] == "numpy-" + OK
        for who in (muted, former):
            (old,) = inbox(s, who)[0]
            assert old["kind"] == "ready" and old["items"][0]["correction"]["reason"] == "target"
            assert listing not in str(old) and OK not in str(old)
        assert not inbox(s, late)[0]
        assert inbox(s, curator)[0][0]["corrected"] is None
        new, original = inbox(s, reader, view="corrections")[0]
        assert original["seen"] == 23600 and original["decision"] == "retry"
        assert new["kind"] == "correction" and new["seen"] is None
        assert new["items"][0]["correction"]["original"] == original["id"]
        assert inbox(s, reader, view="unread")[0] == [new]
        assert not inbox(s, reader, view="unanswered")[0]
        assert any(i["name"] == "Private fork" and i["evidence"] for i in original["items"])
        for data in (accounts.export(s, reader, 23800), original, new):
            assert listing not in str(data) and "Approved watch" not in str(data)
        for note in (new, original):
            with pytest.raises(ValueError):
                outcomes.respond(s, reader, note["id"], "none", 23800)
        outcomes.respond(s, reader, original["id"], "clear", 23800)
        assert s.get(Notice, original["id"]).decision is None


def test_reach_counts_private_exposure_without_naming_it(store, mission, report):
    """The withdrawal fixes one listing. The same result also sits in private watches."""
    response, listing, people = report
    late = people[-1]
    mission(owner=late, name="Late baseline", now=23600)
    mission(owner=late, name="Other rule", rules={"numpy": "==9.9"}, now=23600)
    mission(owner=late, name="Other target", target="cp314-win_amd64", now=23600)
    with store.write() as s:
        before = corrections.reach(s, response)
        assert not s.dirty and not s.new and not s.deleted
        assert before == {
            "project": "numpy",
            "target": DEFAULT,
            "status": "match",
            "version": "1.0",
            "file": "numpy-" + OK,
            "serial": 2,
            # The curator, the reader's fork and a later silent baseline.
            "active_private_watches": 3,
            "active_listings": [listing],
            "unmarked_alerts_from_private_watches": 2,
            "unmarked_alerts_from_listings": 3,
            "alerts_already_corrected": 0,
            "scheduling_suspended": False,
        }
        assert all(who not in str(before) for who in people)
        assert "Private fork" not in str(before) and "Late baseline" not in str(before)
        corrections.correct(s, response, listing, "target", 23700, apply=True)
    with store.write() as s:
        s.get(Registry, "pypi").stopped = True
        s.flush()
        after = corrections.reach(s, response)
        assert after["active_listings"] == [] and after["unmarked_alerts_from_listings"] == 0
        assert after["active_private_watches"] == 3 and after["alerts_already_corrected"] == 3
        assert after["unmarked_alerts_from_private_watches"] == 2 and after["scheduling_suspended"]
        useful = s.scalar(select(Feedback.id).filter_by(choice="useful"))
        for unknown in (useful, "missing"):
            with pytest.raises(LookupError):
                corrections.reach(s, unknown)


def test_operator_guards_and_rollback(store, report):
    response, listing, _ = report
    with store.write() as s:
        useful = s.scalar(select(Feedback.id).filter_by(choice="useful"))
        for args in [
            (useful, listing, "target"),
            (response, "other", "target"),
            (response, listing, "free text"),
        ]:
            with pytest.raises((LookupError, ValueError)):
                corrections.correct(s, *args, 23700, apply=True)
    with pytest.raises(RuntimeError), store.write() as s:
        corrections.correct(s, response, listing, "target", 23700, apply=True)
        s.flush()
        raise RuntimeError("simulate failure before commit")
    with store.write() as s:
        assert not corrections.history(s)
        assert not s.scalar(select(Notice).where(Notice.corrected.is_not(None)))
        assert not s.scalar(select(Notice).filter_by(kind="correction"))
        assert s.scalar(select(func.count()).select_from(Follow)) == 3
        trust.review(s, response, "dismiss", 23800)
    with store.write() as s, pytest.raises(LookupError):
        corrections.correct(s, response, listing, "version", 23900, apply=True)


def test_two_operator_retries_only_deliver_once(store, report):
    response, listing, _ = report

    def attempt(_):
        try:
            with store.write() as s:
                return corrections.correct(s, response, listing, "file", 23700, apply=True)["applied"]
        except LookupError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt, range(2))) == [False, True]
    with store.sessions() as s:
        assert len(corrections.history(s)) == 1
        assert s.scalar(select(func.count()).select_from(Notice).filter_by(kind="correction")) == 1


def test_cli_is_preview_first(store, report, monkeypatch, capsys):
    response, listing, people = report
    monkeypatch.setattr(pilot, "Store", lambda: store)

    def run(*args):
        monkeypatch.setattr(sys, "argv", ["app.pilot", *args])
        pilot.main()
        data = capsys.readouterr().out
        assert all(who not in data for who in people)
        return json.loads(data)

    command = ("correct", response, "--listing", listing, "--reason", "file")
    assert run("reach", response)["active_listings"] == [listing]
    assert not run(*command)["applied"] and run("corrections") == []
    assert run(*command, "--apply")["applied"]
    assert run("corrections")[0]["sent"] == 1


def test_upgrade_preserves_old_decisions_and_marks_only_new_corrections(store):
    """Use the isolated test database to rehearse an upgrade from the previous ZIP."""
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text

    from app.db.session import ROOT

    cfg = Config()
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    with store.engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "008")
        assert conn.scalar(text("SELECT version_num FROM alembic_version")) == "008"
        conn.execute(
            text("""
            INSERT INTO notices(owner, dedupe, kind, items, created, seen, decision, decided)
            VALUES ('local', 'legacy', 'ready', '[]', 100, 120, 'retry', 125)
        """)
        )
    store.setup()
    store.setup()
    with store.sessions() as s:
        assert s.scalar(text("SELECT version_num FROM alembic_version")) == "009"
        (note,) = inbox(s, "local")[0]
        assert note["corrected"] is None and note["decision"] == "retry"
        assert note["decided"] == 125 and note["seen"] == 120
        assert not inbox(s, "local", view="unanswered")[0]
        assert not corrections.history(s)
