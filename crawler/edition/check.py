"""Check the approved catalog once and record settled changes as plain JSON.

The public edition has no server or database. This runs on a schedule, reuses the
application's fetching, matching and confirmation rules, and keeps its memory in
a data folder. It stores package metadata only and knows nothing about visitors.
"""

import argparse
import json
import time
from pathlib import Path
from types import SimpleNamespace

import httpx
from packaging.version import Version

from app.domain.catalog import PROJECTS, TARGETS
from app.domain.evaluate import POLICY, evaluate, fingerprint, settle
from app.sources.pypi import SourceError, fetch

FRESH = 600
STALE = 43200
KEEP = 500
STOP = (401, 403, 404, 410, 451)
REFUSED = 86400
WAIT = (403, 429, 503)


def read(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def write(path, value):
    """Replace a file whole, so an interrupted run cannot leave half a record."""
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_suffix(".tmp")
    draft.write_text(
        json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    draft.replace(path)


def releases(facts, previous, now):
    """Evaluate every stable release alone, so a browser only has to compare versions.

    A result that differs from the prior check carries the time it was first seen.
    The first check of a project is a baseline and carries none.
    """
    old = {version: results for version, results in previous or []}
    rows = []
    for version in sorted(facts["versions"], key=Version, reverse=True):
        alone = {"serial": facts["serial"], "versions": {version: facts["versions"][version]}}
        results = {}
        for target in TARGETS:
            found = evaluate(alone, target)
            entry = [found["status"], found["file"]]
            before = old.get(version, {}).get(target)
            if before and before[:2] == entry:
                entry = before
            elif previous:
                entry.append(now)
            results[target] = entry
        rows.append([version, results])
    return rows


def kind(before, after):
    was, is_now = before["status"] == "match", after["status"] == "match"
    return "update" if was == is_now else "ready" if is_now else "lost"


def brief(evidence):
    return {k: evidence[k] for k in ("status", "version", "file", "serial", "checked")}


def record(name, entry, reply, now):
    """Apply one successful reply and return its settled changes, newest facts included."""
    entry["count"] += 1
    changes = []
    for target in TARGETS:
        slot = entry["targets"].setdefault(target, {"confirmed": None, "pending": None, "seen": None})
        if reply.code == 200:
            candidate = evaluate(reply.facts, target)
        else:
            candidate = dict(slot["seen"])
        candidate.update(project=name, checked=now, observation=entry["count"])
        old = slot["confirmed"]
        confirmed, pending, _ = settle(SimpleNamespace(**slot), candidate, now)
        slot.update(confirmed=confirmed, pending=pending, seen=candidate)
        if old and confirmed and fingerprint(old) != fingerprint(confirmed):
            changes.append(
                {
                    "id": f"{name}-{target}-{entry['count']}",
                    "at": now,
                    "project": name,
                    "target": target,
                    "kind": kind(old, confirmed),
                    "before": brief(old),
                    "after": brief(confirmed),
                }
            )
    if reply.code == 200:
        entry["serial"] = reply.facts["serial"]
    entry.update(etag=reply.etag, checked=now, error=None, stopped=False, policy=POLICY)
    return changes


def failed(entry, error, now):
    """A failure never confirms or withdraws a result. It only interrupts a pending one.

    Nobody watches this edition daily, so a refusal rests for a day instead of forever.
    """
    entry["error"] = str(error)[:160]
    entry["stopped"] = error.code in STOP
    entry["retry"] = now + REFUSED if entry["stopped"] else 0
    for slot in entry["targets"].values():
        slot["pending"] = None


def run(folder, client, clock=time.time, pause=time.sleep):
    """Make at most one bounded request per project."""
    folder = Path(folder)
    state = read(folder / "state.json", {"began": int(clock()), "not_before": 0, "projects": {}})
    history = read(folder / "changes.json", [])
    checked = 0
    for name in PROJECTS:
        now = int(clock())
        if state["not_before"] > now:
            break
        entry = state["projects"].setdefault(
            name,
            {
                "etag": None,
                "serial": None,
                "checked": None,
                "count": 0,
                "error": None,
                "stopped": False,
                "policy": POLICY,
                "targets": {},
            },
        )
        if entry["stopped"] and now < entry.get("retry", 0):
            continue
        if entry["checked"] and now - entry["checked"] < FRESH and not entry["error"]:
            continue
        table = folder / "releases" / (name + ".json")
        known = read(table, None)
        # New rules or a missing table need the whole index, not a "not modified".
        current = known and entry["policy"] == POLICY and set(entry["targets"]) == set(TARGETS)
        try:
            reply = fetch(name, entry["etag"] if current else None, client)
            if reply.code == 200 and entry["serial"] and reply.facts["serial"] < entry["serial"]:
                raise SourceError("Registry snapshot older than prior observation")
        except SourceError as error:
            failed(entry, error, now)
            if error.code in WAIT or error.retry:
                state["not_before"] = int(clock()) + max(error.retry, 60)
            continue
        now = int(clock())
        history[:0] = record(name, entry, reply, now)
        if reply.code == 200:
            rows = releases(reply.facts, known, now)
            if rows != known:
                write(table, rows)
        checked += 1
        pause(1)
    state["ran"] = int(clock())
    write(folder / "changes.json", history[:KEEP])
    write(folder / "state.json", state)
    return checked


def visible(entry, target, now):
    """The same precedence as a private mission. Only fresh, settled evidence counts."""
    slot = entry["targets"].get(target)
    if entry["error"]:
        return "error"
    if not slot or not slot["seen"]:
        return "waiting"
    if now - entry["checked"] >= STALE:
        return "stale"
    if slot["seen"]["status"] == "unknown":
        return "unknown"
    if slot["pending"]:
        return "pending"
    return slot["confirmed"]["status"] if slot["confirmed"] else "waiting"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Folder that holds the recorded checks")
    args = parser.parse_args()
    with httpx.Client(trust_env=False) as http:
        done = run(args.folder, http)
    print(f"Checked {done} of {len(PROJECTS)} projects")
