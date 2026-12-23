"""Keep the upgrade rehearsal usable with this release, and prove that its checks can fail."""

import copy
import json
import time

import pytest

import upgrade_compose
import upgrade_probe as probe
from app.domain import corrections
from upgrade_lab import check_before, check_corrected, check_ledger, export


@pytest.fixture
def lab(local_member_store):
    state = {"now": time.time()}
    state.update(probe.seed(local_member_store, state))
    return local_member_store, state


def read(store, state):
    # The orchestrator always receives JSON from another process.
    return json.loads(json.dumps(probe.view(store, state)))


def test_probe_follows_one_correction(lab):
    store, state = lab
    before = probe.snapshot(store, state)
    earlier = check_before(read(store, state), state)
    with store.write() as s:
        corrections.correct(s, state["response"], state["listing"], "target", time.time())
    assert probe.snapshot(store, state) == before
    with store.write() as s:
        corrections.correct(s, state["response"], state["listing"], "target", time.time(), apply=True)
    after = probe.snapshot(store, state)
    # Private watches keep the same demand, so the shared package schedule must not move.
    changed = {k for k, v in after["tables"].items() if before["tables"][k] != v}
    assert changed == {
        "events",
        "feedback",
        "follows",
        "missions",
        "notices",
        "publications",
    }
    view = read(store, state)
    check_corrected(view, state, earlier)
    facts = probe.ledger(store, state)
    check_ledger(facts)

    # Negative controls for the failures this rehearsal exists to catch.
    def tampered(change):
        bad = copy.deepcopy(view)
        change(bad)
        with pytest.raises((RuntimeError, ValueError)):
            check_corrected(bad, state, earlier)

    tampered(lambda v: v["reader"]["inbox"].insert(0, v["reader"]["inbox"][0]))
    tampered(lambda v: v["reader"]["inbox"][1].update(decision=None))
    tampered(lambda v: v["reader"].update(evidence_visible=False))
    tampered(lambda v: v["muted"].update(title_visible=True))
    tampered(lambda v: v["muted"].update(report=200))
    tampered(lambda v: v["stranger"]["inbox"].append(v["reader"]["inbox"][0]))
    tampered(lambda v: v["anonymous"].update(status=200))
    with pytest.raises(RuntimeError, match="once"):
        check_ledger({**facts, "notices": {**facts["notices"], "reader": 2}})


def test_seed_refuses_a_store_with_members(lab):
    store, state = lab
    with pytest.raises(RuntimeError, match="Refusing to seed"):
        probe.seed(store, state)


def test_probe_never_falls_back_to_the_desktop_store(monkeypatch):
    monkeypatch.delenv("RYVEX_DATABASE_URL", raising=False)
    monkeypatch.setattr(probe, "Store", lambda: pytest.fail("Opened the default store"))
    with pytest.raises(RuntimeError, match="disposable lab store"):
        probe.main()


@pytest.mark.parametrize("problem", ["online", "container", "volume"])
def test_compose_lab_requires_an_empty_offline_engine(tmp_path, monkeypatch, problem):
    def docker(*args, **kwargs):
        assert args in (("ps", "-aq"), ("volume", "ls", "-q")), "Changed an engine before checking it"
        return "existing\n" if (args[0] == "ps") == (problem == "container") else ""

    monkeypatch.setattr(upgrade_compose, "offline", lambda: problem != "online")
    monkeypatch.setattr(upgrade_compose, "docker", docker)
    with pytest.raises(RuntimeError, match="outbound access|dedicated Docker engine"):
        upgrade_compose.rehearse(tmp_path, tmp_path, tmp_path, print)


def test_export_explains_a_missing_revision(tmp_path):
    with pytest.raises(RuntimeError, match="full history"):
        export("0" * 40, tmp_path / "missing")
