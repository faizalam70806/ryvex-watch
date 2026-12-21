"""Read-only projections for both HTML and JSON. Scope by workspace before rendering."""

from datetime import UTC, datetime

from sqlalchemy import func, select

from app.db.models import Change, Event, Mission, Notice, Project, Publication, Registry
from app.domain.catalog import TARGETS
from app.domain.missions import evidence, requirements, revision, summarize, unpack, visible_state


def stamp(value):
    if value is None:
        return "—"
    return datetime.fromtimestamp(value, UTC).strftime("%d %b %Y · %H:%M:%S UTC")


def iso(value):
    return datetime.fromtimestamp(value, UTC).isoformat(timespec="seconds") if value else None


def unread(s, owner):
    return s.scalar(select(func.count()).select_from(Notice).filter_by(owner=owner, seen=None))


def registry_status(s, now):
    peer = s.get(Registry, "pypi")
    if peer.stopped:
        return "Suspended"
    if now - peer.heartbeat > 45:
        return "Offline"
    if peer.not_before > now + 2:
        return "Cooling down"
    return "Online"


def summary(s, m, now, rev=None):
    r = rev or revision(s, m)
    counts = summarize(s, r, now)
    return dict(
        id=m.id,
        name=m.name,
        created=m.created,
        revision=r.ordinal,
        active_revision=m.revision,
        paused=m.paused,
        archived=m.archived,
        target=r.target,
        cadence=r.cadence,
        rules=r.rules,
        **counts,
    )


def listing(s, owner, now, archived=False):
    return [
        summary(s, m, now)
        for m in s.scalars(
            select(Mission).filter_by(owner=owner, archived=archived).order_by(Mission.created.desc())
        )
    ]


def events(s, r, after=None, limit=40):
    stmt = select(Event).filter_by(revision=r.id)
    if after is not None:
        stmt = stmt.where(Event.id > after).order_by(Event.id)
    else:
        stmt = stmt.order_by(Event.id.desc())
    rows = [
        {"id": e.id, "at": e.at, "kind": e.kind, "message": e.message, "project": e.project}
        for e in s.scalars(stmt.limit(limit))
    ]
    return rows if after is not None else rows[::-1]


def detail(s, m, now, ordinal=None):
    r = revision(s, m, ordinal)
    data = summary(s, m, now, r)
    current = m.revision == r.ordinal and not m.archived and not m.paused
    rows = []
    for req in requirements(s, r):
        p = s.get(Project, req.project)
        st = visible_state(req, r, now)
        due = max(p.due, p.backoff) if p.due is not None and current and not p.disabled else None
        rows.append(
            {
                "name": req.project,
                "rule": req.rule,
                "status": st,
                "error": req.error,
                "observed": req.observed,
                "pending": req.pending,
                "confirmed": req.confirmed,
                "confirm_at": req.confirm_at,
                "checking": bool(current and p.token and p.lease > now),
                "disabled": p.disabled,
                "next_due": due,
            }
        )
    rows.sort(key=lambda row: (row["status"] == "match", row["name"]))
    data.update(
        rows=rows,
        next_due=min((r["next_due"] for r in rows if r["next_due"] is not None), default=None),
        oldest=min((row["observed"]["checked"] for row in rows if row["observed"]), default=None),
    )
    return data


def history(s, r, limit=80):
    return [
        {
            "id": h.id,
            "at": h.at,
            "kind": h.kind,
            "project": h.project,
            "before": h.before,
            "after": h.after,
        }
        for h in s.scalars(
            select(Change).filter_by(revision=r.id).order_by(Change.id.desc()).limit(limit)
        )
    ]


def inbox(s, owner, before=0, limit=100):
    notices = []
    query = select(Notice).filter_by(owner=owner)
    if before:
        query = query.where(Notice.id < before)
    for note in s.scalars(query.order_by(Notice.id.desc()).limit(limit)):
        items = []
        for item in note.items:
            if item.get("public"):
                public = s.get(Publication, item["mission"])
                if public and public.state == "listed":
                    items.append(dict(item, archived=False))
                else:
                    items.append(
                        {
                            "archived": True,
                            "name": "Withdrawn copy",
                            "project": item["project"],
                            "target": item["target"],
                        }
                    )
                continue
            m = s.get(Mission, item["mission"])
            if m and m.owner == owner:
                items.append(dict(item, archived=m.archived))
        notices.append(
            {
                "id": note.id,
                "kind": note.kind,
                "created": note.created,
                "seen": note.seen,
                "decision": note.decision,
                "decided": note.decided,
                "items": items,
            }
        )
    return notices


def compare(s, m, now):
    """Use each project's same cached serial for all targets. No writes or source calls."""
    r = revision(s, m)
    rows = []
    totals = {target: 0 for target in TARGETS}
    for name, rule in r.rules.items():
        project = s.get(Project, name)
        facts = None
        if project.last_error:
            state = "error"
        elif not project.last_good:
            state = "waiting"
        elif now - project.last_good >= 2 * r.cadence:
            state = "stale"
        else:
            facts = unpack(project)
        cells = {}
        for target in TARGETS:
            result = evidence(project, facts, target, rule) if facts else {"status": state}
            totals[target] += int(result["status"] == "match")
            cells[target] = result
        rows.append(
            {
                "name": name,
                "rule": rule,
                "serial": project.serial,
                "checked": project.last_good,
                "cells": cells,
            }
        )
    rows.sort(key=lambda row: (row["cells"][r.target]["status"] == "match", row["name"]))
    return {
        "name": m.name,
        "id": m.id,
        "target": r.target,
        "revision": r.ordinal,
        "rows": rows,
        "totals": totals,
    }


def scheduled_projects(s, now):
    """Local operator projection. Never display package traffic in the public pilot."""
    from app.db.models import Observation

    rows = []
    query = (
        select(Project, Observation.status, Observation.latency_ms)
        .outerjoin(Observation, Observation.id == Project.latest)
        .where(Project.due.is_not(None) | Project.disabled | Project.lease.is_not(None))
        .order_by(Project.due, Project.name)
    )
    for p, status, latency in s.execute(query):
        due = max(p.due, p.backoff) if p.due is not None and not p.disabled else None
        state = (
            "Stopped"
            if p.disabled
            else "In flight"
            if p.token and p.lease and p.lease > now
            else "Retry"
            if p.backoff > now
            else "Due"
            if due and due <= now
            else "Scheduled"
        )
        rows.append(
            {
                "name": p.name,
                "checked": p.last_good,
                "status": status,
                "latency": latency,
                "due": due,
                "state": state,
                "error": p.last_error,
            }
        )
    return rows
