"""Rehearse a populated upgrade, correction, restore and rollback between two real releases.

Both source trees come from Git history and run as separate processes on a disposable SQLite
store. No existing database, network source, container or account is used.
"""

import argparse
import io
import json
import os
import subprocess
import sys
import tarfile
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from staging import ROOT, require
from verify_release import clean_environment

OLD = "43a9296"  # v0.17-rc1, schema 008
NEW = "6ee1518"  # v0.18-local, schema 009
PROBE = (ROOT / "upgrade_probe.py").read_text(encoding="utf-8")


def export(revision, folder):
    """Extract only tracked files. The checkout's var directory and settings never follow."""
    folder.mkdir()
    # git archive scopes to the current directory, which also works from a worktree.
    data = subprocess.run(
        ["git", "archive", "--format=tar", revision], cwd=ROOT, capture_output=True, check=False
    )
    require(
        data.returncode == 0,
        f"Could not export {revision}. Run from a clone with full history (git fetch --unshallow).",
    )
    with tarfile.open(fileobj=io.BytesIO(data.stdout)) as archive:
        archive.extractall(folder, filter="data")
    require((folder / "app").is_dir(), "Unexpected source tree")
    return folder


class Release:
    """One exported build bound to one lab store. Every call is a new process."""

    def __init__(self, source, database):
        self.source, self.database = source, database

    def on(self, database):
        return Release(self.source, database)

    def run(self, *args, state=None, fail=False):
        env = {
            **clean_environment(),
            "RYVEX_DATABASE_URL": f"sqlite:///{self.database}",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        env.pop("PYTHONPATH", None)
        result = subprocess.run(
            [sys.executable, *args],
            cwd=self.source,
            env=env,
            input=json.dumps(state or {}),
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if (result.returncode != 0) != fail:
            detail = "unexpected success" if fail else result.stderr[-2000:]
            raise RuntimeError(f"{args[-1]} in {self.source.name}: {detail}")
        return result.stdout

    def probe(self, phase, state=None):
        return json.loads(self.run("-c", PROBE, phase, state=state))

    def migrate(self, **kwargs):
        return self.run("-m", "app.db.migrate", **kwargs)

    def backup(self, destination):
        self.run("-m", "app.ops", "backup", str(destination))

    def correct(self, state, *options, **kwargs):
        args = ("correct", state["response"], "--listing", state["listing"], "--reason", "target")
        return self.run("-m", "app.pilot", *args, *options, **kwargs)


def race(release, state):
    """Two operators apply the same reviewed correction. Exactly one may win."""
    from concurrent.futures import ThreadPoolExecutor

    def attempt(_):
        try:
            return json.loads(release.correct(state, "--apply"))
        except RuntimeError as exc:
            require("Expected an open evidence report" in str(exc), "Unexpected correction failure")
            return None

    with ThreadPoolExecutor(2) as pool:
        won = [r for r in pool.map(attempt, range(2)) if r]
    require(len(won) == 1, "The correction must be applied exactly once")
    return won[0]


def item(row, public):
    """A redacted copy has no public flag, only its replacement name."""
    (found,) = [
        i for i in row["items"] if bool(i.get("public") or i.get("name") == "Withdrawn copy") == public
    ]
    return found


def check_access(view, *, signed_in=True):
    expected = {"reader": 200} if signed_in else {}
    for handle, row in view.items():
        require(
            row["status"] == (200 if signed_in and handle != "anonymous" else 401),
            f"Unexpected inbox access for {handle}",
        )
        if signed_in and handle != "anonymous":
            require(row["report"] == expected.get(handle, 404), f"Private report open to {handle}")
        else:
            require(row["report"] in (303, 401), f"Private report open to {handle}")


def check_before(view, state):
    check_access(view)
    (alert,) = view["reader"]["inbox"]
    require(alert["id"] == state["alert"] and len(alert["items"]) == 2, "Grouped alert missing")
    require(alert["decision"] == "retry" and alert["seen"], "Decision or read time missing")
    require(view["reader"]["evidence_visible"], "The private evidence report is incomplete")
    require(view["reader"]["title_visible"] and view["muted"]["title_visible"], "Shared title missing")
    require(len(view["muted"]["inbox"]) == 1, "Muted member should keep the earlier delivery")
    require(not view["stranger"]["inbox"], "Unrelated member received an alert")
    return alert


def check_upgraded(view, state, earlier):
    alert = check_before(view, state)
    for key in ("id", "kind", "created", "seen", "decision", "decided"):
        require(alert[key] == earlier[key], f"Upgrade changed the alert's {key}")
    for row in alert["items"]:
        proof = row["evidence"]
        require(
            proof["before"]["status"] == "gap"
            and proof["before"]["serial"] == 1
            and proof["after"]["status"] == "match"
            and proof["after"]["serial"] == 2,
            "Historical evidence differs from the scripted observations",
        )


def check_corrected(view, state, earlier):
    check_access(view)
    new, original = view["reader"]["inbox"]
    require(new["kind"] == "correction" and new["seen"] is None, "Expected one unread correction")
    require(
        original["id"] == state["alert"]
        and original["corrected"]
        and all(original[k] == earlier[k] for k in ("seen", "decision", "decided", "created")),
        "The original alert or decision changed",
    )
    private = item(original, False)
    require(private["evidence"]["after"]["serial"] == 2, "Private evidence was lost")
    require(view["reader"]["evidence_visible"], "Private report was lost")
    (muted,) = view["muted"]["inbox"]
    for row in (item(original, True), new["items"][0], muted["items"][0]):
        require(
            row["archived"] and row["correction"]["reason"] == "target" and "evidence" not in row,
            "Withdrawn item was not redacted",
        )
    require(muted["kind"] != "correction", "Muted member was notified")
    require(not view.get("stranger", {}).get("inbox"), "Correction reached an unrelated member")
    (own,) = view["curator"]["inbox"]
    require(own["corrected"] is None and item(own, False)["evidence"], "Curator's own alert changed")
    for handle, row in view.items():
        require(
            not row["title_visible"] and state["listing"] not in json.dumps(row["inbox"]),
            f"Withdrawn listing still visible to {handle}",
        )


def check_ledger(facts):
    require(len(facts["history"]) == 1, "Expected one correction record")
    require(
        facts["history"][0]["affected"] == 2 and facts["history"][0]["sent"] == 1,
        "Unexpected correction counts",
    )
    require(
        facts["listing"] == "withdrawn" and facts["monitor_archived"] and not facts["follows"],
        "The listing is still active",
    )
    require(
        facts["notices"] == {"curator": 0, "reader": 1, "muted": 0, "stranger": 0},
        "A correction must reach one eligible member once",
    )


def rehearse(old_source, new_source, folder, say=print):
    live = folder / "live.sqlite3"
    old, new = Release(old_source, live), Release(new_source, live)

    old.migrate()
    state = {"now": time.time()}
    state.update(old.probe("seed", state))
    before = old.probe("snapshot")
    require(before["schema"] == "008", "The old release must start at schema 008")
    earlier = check_before(old.probe("view", state), state)
    say("old release: grouped alert, decision and evidence recorded at schema 008")

    saved = folder / "before-upgrade.sqlite3"
    old.backup(saved)
    require(saved.stat().st_mode & 0o077 == 0, "The backup is readable by other users")

    new.migrate()
    upgraded = new.probe("snapshot")
    require(upgraded["schema"] == "009", "The new release must reach schema 009")
    require(upgraded["tables"] == before["tables"], "The upgrade changed existing records")
    require(not upgraded["corrections"] and not upgraded["corrected"], "Unexpected corrections")
    new.migrate()
    require(new.probe("snapshot") == upgraded, "Repeating the migration changed the store")
    check_upgraded(new.probe("view", state), state, earlier)
    say(f"upgrade: 009 reached twice, {len(upgraded['tables'])} tables unchanged row for row")

    preview = json.loads(new.correct(state))
    require(new.probe("snapshot") == upgraded, "Preview wrote to the store")
    applied = race(new, state)
    require(
        preview == {**applied, "applied": False} and applied["applied"],
        "Applied counts differ from the preview",
    )
    after = new.probe("snapshot")
    new.correct(state, "--apply", fail=True)
    require(new.probe("snapshot") == after, "A refused retry changed the store")
    check_corrected(new.probe("view", state), state, earlier)
    check_ledger(new.probe("ledger", state))
    say("correction: preview wrote nothing, two concurrent operators produced one delivery")

    archive = folder / "corrected-backup.sqlite3"
    new.backup(archive)
    target = folder / "restored.sqlite3"
    new.run("-m", "app.ops", "restore", str(archive), str(target))
    restored = new.on(target)
    restored.migrate()
    recovered = restored.probe("snapshot")
    require(recovered["tables"] == after["tables"], "Restored records differ from the backup source")
    require(not recovered["credentials"], "A restore must not revive sessions")
    check_access(restored.probe("view", state), signed_in=False)
    fresh = {**state, "tokens": restored.probe("mint", state)}
    check_corrected(restored.probe("view", fresh), state, earlier)
    check_ledger(restored.probe("ledger", state))
    say("restore: separate target matches, old sessions refused, redaction and ledger kept")

    restored.probe("erase", {**fresh, "erase": "curator"})
    remaining = restored.probe("snapshot")
    require(not remaining["corrections"], "Erasure left the correction record")
    (kept,) = restored.probe("view", fresh)["reader"]["inbox"]
    require(
        len(kept["items"]) == 1 and item(kept, False)["evidence"] and kept["decision"] == "retry",
        "Erasing the publisher damaged a follower's private alert",
    )
    require(new.probe("snapshot") == after, "Work on the restored copy reached the source")
    say("erasure on the restored copy: ledger gone, follower's private evidence kept")

    old.migrate(fail=True)
    require(new.probe("snapshot") == after, "The refused old build changed the corrected store")
    previous = folder / "rollback.sqlite3"
    old.run("-m", "app.ops", "restore", str(saved), str(previous))
    rollback = old.on(previous)
    rollback.migrate()
    returned = rollback.probe("snapshot")
    require(
        returned["schema"] == "008" and returned["tables"] == before["tables"],
        "Rollback differs from the state before the upgrade",
    )
    fresh = {**state, "tokens": rollback.probe("mint", state)}
    check_before(rollback.probe("view", fresh), state)
    say("rollback: old build refused schema 009 and ran on its own matching backup")
    return {"tables": len(after["tables"]), "schema": [before["schema"], after["schema"]]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--old", default=OLD, help="Commit of the installed release")
    parser.add_argument("--new", default=NEW, help="Commit of the candidate, for example HEAD")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        with TemporaryDirectory(prefix="ryvex-upgrade-") as name:
            folder = Path(name)
            old, new = export(args.old, folder / "old"), export(args.new, folder / "new")
            rehearse(old, new, folder, lambda line: print("ok", line, flush=True))
        print(f"Upgrade rehearsal passed on SQLite, {args.old} to {args.new}.")
        print("Not covered here: Docker, PostgreSQL roles and the Compose volume.")
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        sys.exit(f"Upgrade rehearsal failed: {exc}")


if __name__ == "__main__":
    main()
