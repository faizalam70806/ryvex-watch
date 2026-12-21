"""Review and reconcile privacy decisions on an isolated PostgreSQL restore."""

import argparse
import hashlib
import json
import os
import stat
import subprocess
import time
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError

from app.db.archive import OWNER, encrypted_output
from app.db.models import (
    Credential,
    Erasure,
    Feedback,
    Follow,
    Identity,
    LoginFlow,
    Member,
    Mission,
    Project,
    Publication,
    Registry,
)
from app.db.session import Store
from app.domain import community
from app.domain.missions import control, later
from app.recovery import validate_database

ACTIONS = {
    "members": {"retain", "hold", "erase"},
    "copies": {"retain", "withdraw"},
    "responses": {"retain", "invalidate"},
    "watches": {"retain", "pause"},
    "follows": {"retain", "mute", "remove"},
}


def fingerprint(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def inventory(s):
    """Opaque immutable keys. No handles, provider references, votes or watch contents."""
    pending = set(s.scalars(select(Erasure.workspace)))
    return {
        "members": {
            m.workspace: [m.workspace in pending, m.verified, bool(m.alias), m.created]
            for m in s.scalars(select(Member))
        },
        "copies": {
            p.id: [p.curator, p.state]
            for p in s.scalars(select(Publication).where(Publication.state.in_(("pending", "listed"))))
        },
        "responses": {
            f.id: [f.owner, f.updated]
            for f in s.scalars(select(Feedback).where(Feedback.moderation.is_(None)))
        },
        "watches": {
            m.id: [m.owner, m.revision]
            for m in s.scalars(
                select(Mission).where(
                    Mission.owner != community.GALLERY,
                    Mission.paused.is_(False),
                    Mission.archived.is_(False),
                )
            )
        },
        "follows": {f.owner + "/" + f.publication: [f.muted] for f in s.scalars(select(Follow))},
    }


def template(database, state):
    decisions = {kind: {k: "review" for k in rows} for kind, rows in state.items()}
    for key, member in state["members"].items():
        if member[0]:
            decisions["members"][key] = "erase"
    return {
        "format": "ryvex-review-v1",
        "database": database,
        "inventory": state,
        "decisions": decisions,
    }


def validate(review, database, state):
    expected = template(database, state)
    if not isinstance(review, dict) or set(review) != set(expected):
        raise ValueError("Unexpected review format")
    decisions = review["decisions"]
    if fingerprint({**review, "decisions": expected["decisions"]}) != fingerprint(expected):
        raise ValueError("Review belongs to a different database or the inventory changed")
    if not isinstance(decisions, dict) or set(decisions) != set(ACTIONS):
        raise ValueError("Missing review section")
    for kind, allowed in ACTIONS.items():
        rows = decisions[kind]
        if (
            not isinstance(rows, dict)
            or set(rows) != set(state[kind])
            or not all(isinstance(action, str) and action in allowed for action in rows.values())
        ):
            raise ValueError(f"Review every item in {kind}")
    for key, member in state["members"].items():
        if member[0] and decisions["members"][key] != "erase":
            raise ValueError("A pending deletion cannot be cancelled")
    for kind, required in (
        ("copies", "withdraw"),
        ("responses", "invalidate"),
        ("watches", "pause"),
        ("follows", "remove"),
    ):
        for key, item in state[kind].items():
            owner = key.split("/")[0] if kind == "follows" else item[0]
            if (
                decisions["members"].get(owner) in ("erase", "hold")
                and decisions[kind][key] != required
            ):
                raise ValueError(f"Held or erased accounts require {required} in {kind}")
            if (
                kind == "follows"
                and decisions["copies"].get(key.split("/")[1]) == "withdraw"
                and decisions[kind][key] != "remove"
            ):
                raise ValueError("Remove subscriptions to withdrawn copies")
    return decisions


def check_isolation(s, database):
    ok = s.scalar(
        text("""
        SELECT current_user='ryvex_app' AND current_database()=:name AND current_schema()='public'
        AND NOT has_database_privilege('ryvex_web',current_database(),'CONNECT')
        AND NOT has_database_privilege('ryvex_worker',current_database(),'CONNECT')
        AND NOT EXISTS (SELECT FROM pg_stat_activity WHERE datname=current_database()
                        AND pid<>pg_backend_pid())
    """),
        {"name": database},
    )
    peer = s.get(Registry, "pypi")
    if not ok or not peer or not peer.stopped or peer.heartbeat:
        raise RuntimeError("Expected a restored, paused database with runtime connections blocked")
    if (
        s.scalar(select(Identity.workspace).filter_by(disabled=False).limit(1))
        or s.scalar(select(Credential.digest).limit(1))
        or s.scalar(select(LoginFlow.state).limit(1))
    ):
        raise RuntimeError("Expected disabled identities and no credentials or login flows")


def execute(s, decisions, now):
    for key, action in decisions["watches"].items():
        if action == "pause":
            control(s, s.get(Mission, key), "pause", now)
    for key, action in decisions["follows"].items():
        owner, publication = key.split("/")
        follow = s.get(Follow, (publication, owner))
        if action == "remove":
            s.delete(follow)
        elif action == "mute":
            follow.muted = True
    s.flush()
    for key, action in decisions["copies"].items():
        if action == "withdraw":
            community.withdraw(s, s.get(Publication, key).curator, key, now)
    for row in s.scalars(select(Feedback).where(Feedback.moderation.is_(None))):
        if decisions["responses"][row.id] == "invalidate":
            row.moderation = "invalidate"
            row.reviewed = now
    for member in s.scalars(select(Member)):
        action = decisions["members"][member.workspace]
        if action in ("erase", "hold"):
            member.verified = False
            member.alias = None
        if action == "erase" and not s.get(Erasure, member.workspace):
            s.add(Erasure(workspace=member.workspace, requested=now))
    s.flush()
    for _ in range(sum(a == "erase" for a in decisions["members"].values())):
        if not s.scalar(text("SELECT public.ryvex_purge_next()")):
            raise RuntimeError("Queued deletion failed")
    s.expire_all()
    if s.scalar(select(Erasure.workspace).limit(1)):
        raise RuntimeError("Unexpected deletion still queued")
    # Never replay one-off scan requests from the old installation.
    for project in s.scalars(select(Project)):
        project.manual_due = None
        later(s, project, now)
    s.flush()


def write_private(path, review):
    with open(path, "x", encoding="utf-8", opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
        json.dump(review, f, indent=2, sort_keys=True)
        f.write("\n")


def unique_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate key in review")
    return obj


def load_private(path):
    with open(
        path, "r", encoding="utf-8", opener=lambda p, flags: os.open(p, flags | os.O_NOFOLLOW)
    ) as f:
        meta = os.fstat(f.fileno())
        if meta.st_uid != os.getuid() or meta.st_mode & 0o077 or not stat.S_ISREG(meta.st_mode):
            raise ValueError("Use a private file owned by this operator")
        return json.load(f, object_pairs_hook=unique_keys)


def record(database, path, recipient):
    """Take a separate, encrypted inventory from a single read-only snapshot."""
    validate_database(database)
    if database.startswith("ryvex_restore_"):
        raise ValueError("Take records from the active source before a disaster")
    store = Store(f"postgresql+psycopg://{OWNER}@/{database}")
    try:
        with store.sessions.begin() as s:
            s.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
            if s.scalar(text("SELECT current_database()")) != database or not s.get(Registry, "pypi"):
                raise RuntimeError("Expected a dedicated Ryvex database")
            report = {
                "format": "ryvex-record-v1",
                "database": database,
                "captured": float(s.scalar(text("SELECT extract(epoch FROM transaction_timestamp())"))),
                "inventory": inventory(s),
                "disabled": list(s.scalars(select(Identity.workspace).filter_by(disabled=True))),
            }
    finally:
        store.engine.dispose()
    with encrypted_output(recipient, path) as output:
        subprocess.run(
            ["age", "--encrypt", "--recipient", recipient],
            input=json.dumps(report, sort_keys=True, indent=2).encode(),
            stdout=output,
            check=True,
        )
    return {"recorded": True}


def reconcile(database, path, mode, confirmation=None):
    validate_database(database, restore=True)
    store = Store(f"postgresql+psycopg://{OWNER}@/{database}")
    try:
        with store.write() as s:
            check_isolation(s, database)
            state = inventory(s)
            if mode == "prepare":
                write_private(path, template(database, state))
                return {"prepared": True}
            review = load_private(path)
            decisions = validate(review, database, state)
            digest = fingerprint(review)
            report = {
                k: {a: list(rows.values()).count(a) for a in sorted(ACTIONS[k])}
                for k, rows in decisions.items()
            }
            if mode == "preview":
                return {"preview": report, "confirmation": digest}
            if mode != "apply" or confirmation != digest:
                raise ValueError("Preview the reviewed file and confirm its exact digest")
            execute(s, decisions, time.time())
            check_isolation(s, database)
            return {"applied": report, "access": "disabled", "scheduler": "paused"}
    finally:
        store.engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["record", "prepare", "preview", "apply"])
    parser.add_argument("--database", required=True)
    parser.add_argument("review", type=Path)
    parser.add_argument("--confirm")
    parser.add_argument("--recipient")
    args = parser.parse_args()
    try:
        if args.mode == "record":
            if not args.recipient or args.confirm:
                parser.error("Use --recipient with record")
            result = record(args.database, args.review, args.recipient)
        else:
            if args.recipient or (args.confirm and args.mode != "apply"):
                parser.error("Use --recipient only with record and --confirm only with apply")
            result = reconcile(args.database, args.review, args.mode, args.confirm)
        print(json.dumps(result, indent=2))
    except (
        OSError,
        subprocess.SubprocessError,
        SQLAlchemyError,
        LookupError,
        ValueError,
        RuntimeError,
    ) as exc:
        parser.error(
            str(exc)
            if isinstance(exc, (ValueError, RuntimeError))
            else "Check the private review file, roles, schema and database isolation."
        )


if __name__ == "__main__":
    main()
