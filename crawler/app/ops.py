"""Local operator commands. Backups and restores only create new files."""

import argparse
import json
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from sqlalchemy import func, select

from app.db.models import Observation, Project, Registry
from app.db.session import Store
from app.web.views import iso, registry_status


def metrics(s, now):
    peer = s.get(Registry, "pypi")
    rows = list(s.scalars(select(Project).order_by(Project.name)))
    counts = s.execute(
        select(Observation.status, func.count())
        .where(Observation.checked >= now - 86400)
        .group_by(Observation.status)
    ).all()
    return {
        "worker": registry_status(s, now),
        "heartbeat": iso(peer.heartbeat),
        "waiting_until": iso(peer.not_before) if peer.not_before > now else None,
        "source_requests_24h": {str(code) if code else "no_response": n for code, n in counts},
        "in_flight": sum(bool(p.token and p.lease > now) for p in rows),
        "expired_claims": sum(bool(p.token and p.lease <= now) for p in rows),
        "due": sum(p.due is not None and p.due <= now and not p.disabled for p in rows),
        "issues": [
            {
                "project": p.name,
                "failure": p.last_error,
                "disabled": p.disabled,
                "retry_after": iso(p.backoff) if p.backoff > now else None,
            }
            for p in rows
            if p.last_error or p.disabled
        ],
    }


def retry(s, name, now):
    p = s.get(Project, name)
    if not p or not p.disabled:
        raise ValueError("Choose a project in the stopped queue")
    last = s.scalar(select(Observation).filter_by(project=name).order_by(Observation.id.desc()))
    if last and last.status in (401, 403, 404, 410, 451):
        raise ValueError("Access or availability changed. Reassess the source before enabling it.")
    p.disabled = False
    p.attempts = 0
    # Neither per-project nor global Retry-After is bypassed.
    p.due = max(p.backoff, now)


def snapshot(source, destination):
    """SQLite Online Backup includes committed WAL frames without copying a live file."""
    source = Path(source).resolve(strict=True)
    dest = Path(destination).absolute()
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
        if not src.execute("SELECT version_num FROM alembic_version").fetchone():
            raise ValueError("Uninitialized database")
        if not src.execute("SELECT 1 FROM registry WHERE id='pypi'").fetchone():
            raise ValueError("Missing registry")
        fd = os.open(dest, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600)
        os.close(fd)
        try:
            dst = sqlite3.connect(dest)
            try:
                src.backup(dst)
                # Restoring a backup must never resurrect a sign-in code or browser session.
                if dst.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='credentials'"
                ).fetchone():
                    dst.execute("DELETE FROM credentials")
                if dst.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='login_flows'"
                ).fetchone():
                    dst.execute("DELETE FROM login_flows")
                dst.execute("UPDATE projects SET lease=NULL,token=NULL")
                dst.execute("UPDATE registry SET heartbeat=0")
                dst.commit()
                if dst.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise ValueError("Backup integrity check failed")
                if dst.execute("PRAGMA foreign_key_check").fetchone():
                    raise ValueError("Foreign key check failed")
            finally:
                dst.close()
        except BaseException:
            dest.unlink(missing_ok=True)
            raise
    return dest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="command", required=True)
    for name in ("status", "suspend", "resume"):
        actions.add_parser(name)
    actions.add_parser("retry").add_argument("project")
    actions.add_parser("backup").add_argument("destination", type=Path)
    restore = actions.add_parser("restore")
    restore.add_argument("source", type=Path)
    restore.add_argument("destination", type=Path)
    args = parser.parse_args()
    if args.command == "restore":
        print(snapshot(args.source, args.destination))
        return
    store = Store()
    if args.command == "backup":
        if not store.sqlite:
            parser.error("Use pg_dump with PostgreSQL")
        print(snapshot(store.engine.url.database, args.destination))
        return
    with store.write() as s:
        peer = s.get(Registry, "pypi")
        if not peer:
            parser.error("Run python -m app.db.migrate first")
        if args.command in ("suspend", "resume"):
            peer.stopped = args.command == "suspend"
        elif args.command == "retry":
            try:
                retry(s, args.project, time.time())
            except ValueError as exc:
                parser.error(str(exc))
        print(json.dumps(metrics(s, time.time()), indent=2))


if __name__ == "__main__":
    main()
