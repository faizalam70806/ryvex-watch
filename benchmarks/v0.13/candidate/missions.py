"""Mission lifecycle. Both the web app and the worker use the same read model."""

import json
import zlib
from collections import defaultdict

from app.db.models import (
    Change,
    Event,
    Follow,
    Member,
    Mission,
    Notice,
    Project,
    Publication,
    Requirement,
    Revision,
)
from sqlalchemy import func, select, text

from .evaluate import evaluate, fingerprint, settle

FRESH = 600


class Conflict(Exception):
    pass


def owned(s, owner, key, archived=False):
    mission = s.get(Mission, key)
    if not mission or mission.owner != owner or mission.archived != archived:
        raise LookupError("Mission not found")
    return mission


def revision(s, m, ordinal=None):
    result = s.scalar(
        select(Revision).filter_by(
            mission=m.id, ordinal=m.revision if ordinal is None else ordinal
        )
    )
    if not result:
        raise LookupError("Revision not found")
    return result


def requirements(s, r):
    return list(
        s.scalars(
            select(Requirement).filter_by(revision=r.id).order_by(Requirement.project)
        )
    )


def demand(name, *columns):
    return (
        select(*columns)
        .select_from(Requirement)
        .join(Revision, Revision.id == Requirement.revision)
        .join(Mission, Mission.id == Revision.mission)
        .where(
            Requirement.project == name,
            Revision.ordinal == Mission.revision,
            Mission.archived.is_(False),
            Mission.paused.is_(False),
        )
    )


def subscribers(s, name):
    return list(s.execute(demand(name, Requirement, Revision, Mission)))


def emit(s, rev, now, kind, message, name=None):
    s.add(Event(revision=rev.id, at=now, kind=kind, message=message, project=name))


def unpack(p):
    return json.loads(zlib.decompress(p.payload))


def later(s, project, now):
    """Recompute the next check from active demand. No scheduler tick per user."""
    due = [project.manual_due] if project.manual_due is not None else []
    if s.info.get("restricted"):
        s.flush()
        shared = s.scalar(
            text("SELECT public.ryvex_due(:package)"), {"package": project.name}
        )
        if shared is not None:
            due.append(shared)
        project.due = min(due) if due else None
        return
    cadence, confirm_at = s.execute(
        demand(
            project.name, func.min(Revision.cadence), func.min(Requirement.confirm_at)
        )
    ).one()
    if cadence is not None:
        due.append(
            project.last_good + cadence if project.last_good is not None else now
        )
    if confirm_at is not None:
        due.append(confirm_at)
    project.due = min(due) if due else None


def queue(p, now, manual=False):
    if p.disabled or p.backoff > now or (p.token and p.lease and p.lease > now):
        return False
    if p.last_good is not None and now - p.last_good < FRESH and not p.last_error:
        return False
    if manual:
        p.manual_due = now
    p.due = now if p.due is None else min(p.due, now)
    return True


def evidence(p, facts, target, rule):
    return dict(
        evaluate(facts, target, rule),
        project=p.name,
        checked=p.last_good,
        observation=p.latest,
    )


def visible_state(req, rev, now):
    if rev.closed_at is not None:
        now = rev.closed_at
    if req.error:
        return "error"
    if not req.observed:
        return "waiting"
    if now - req.observed["checked"] >= 2 * rev.cadence:
        return "stale"
    if req.observed["status"] == "unknown":
        return "unknown"
    if req.pending:
        return "pending"
    if not req.confirmed:
        return "waiting"
    return req.confirmed["status"]


def summarize(s, rev, now):
    rows = requirements(s, rev)
    states = [visible_state(row, rev, now) for row in rows]
    matched = states.count("match")
    gaps = sum(st in ("gap", "unavailable", "excluded", "withdrawn") for st in states)
    return {
        "total": len(rows),
        "matched": matched,
        "gaps": gaps,
        "other": len(rows) - matched - gaps,
        "ready": bool(rows) and matched == len(rows),
    }


def chunks(items):
    for start in range(0, len(items), 300):
        yield items[start : start + 300]


def deliver_batch(s, deliveries, now):
    """Group by observation, target, event kind and recipient within the writer lock."""
    by_key = {}
    monitors = {}
    for ids in chunks([m.id for m, _, _, _ in deliveries]):
        for pub in s.scalars(
            select(Publication).where(
                Publication.monitor.in_(ids), Publication.state == "listed"
            )
        ):
            monitors[pub.monitor] = pub

    for mission, rev, change, kind in deliveries:
        public = monitors.get(mission.id)
        key = f"{change.observation}/{kind}/{rev.target}"
        groups = by_key.setdefault((key, kind), defaultdict(dict))
        recipients = (
            [mission.owner]
            if not public
            else s.scalars(
                select(Follow.owner).filter_by(publication=public.id, muted=False)
            )
        )
        item = {
            "public": bool(public),
            "mission": public.id if public else mission.id,
            "name": mission.name,
            "revision": rev.ordinal,
            "project": change.project,
            "change": change.id,
            "target": rev.target,
        }
        for owner in recipients:
            groups[owner][change.id] = item

    for (key, kind), groups in by_key.items():
        for batch in chunks(list(groups)):
            existing = {
                note.owner: note
                for note in s.scalars(
                    select(Notice).where(Notice.dedupe == key, Notice.owner.in_(batch))
                )
            }
            for owner in batch:
                items = groups[owner]
                notice = existing.get(owner)
                if notice is None:
                    s.add(
                        Notice(
                            owner=owner,
                            dedupe=key,
                            kind=kind,
                            items=list(items.values()),
                            created=now,
                        )
                    )
                    continue
                seen = {row["change"] for row in notice.items}
                additions = [item for cid, item in items.items() if cid not in seen]
                if additions:
                    notice.items = [*notice.items, *additions]
                    notice.seen = None


def finalize(s, transitions, now):
    """Resolve freshly confirmed changes and older alerts waiting on a sibling."""
    if not transitions:
        return
    # Assign IDs once and make all sibling evidence visible to the readiness read.
    s.flush()
    deliveries = []
    waiting = {}
    for m, rev, change in transitions:
        if change is not None:
            before, after = change.before["status"], change.after["status"]
            if after == "match" and before != "match":
                rev.awaiting_ready = change.id
            elif before == "match" and after != "match":
                rev.awaiting_ready = None
                loss = "withdrawn" if after == "withdrawn" else "regression"
                deliveries.append((m, rev, change, loss))
        if rev.awaiting_ready and not m.paused and not m.archived:
            waiting[rev.id] = (m, rev)

    for ids in chunks(list(waiting)):
        matched = defaultdict(int)
        for req in s.scalars(select(Requirement).where(Requirement.revision.in_(ids))):
            rev = waiting[req.revision][1]
            if visible_state(req, rev, now) == "match":
                matched[rev.id] += 1
        ready = {
            rev.awaiting_ready: (m, rev)
            for m, rev in (waiting[i] for i in ids)
            if rev.rules and matched[rev.id] == len(rev.rules)
        }
        if not ready:
            continue
        for change in s.scalars(select(Change).where(Change.id.in_(ready))):
            m, rev = ready[change.id]
            if change.revision != rev.id:
                continue
            deliveries.append((m, rev, change, "ready"))
            emit(
                s,
                rev,
                now,
                "ready",
                "All required projects have confirmed matches",
                change.project,
            )
            rev.awaiting_ready = None
    deliver_batch(s, deliveries, now)


def apply(s, m, rev, req, candidate, now, transitions=None):
    def schedule(change=None):
        if change is None and not rev.awaiting_ready:
            return
        if transitions is None:
            finalize(s, [(m, rev, change)], now)
        else:
            transitions.append((m, rev, change))

    if req.observed and candidate["observation"] <= req.observed["observation"]:
        return
    old = req.confirmed
    prior = req.observed
    prior_pending = req.pending
    prior_error = req.error
    req.error = None
    req.observed = candidate
    req.confirmed, req.pending, req.confirm_at = settle(
        req, candidate, candidate["checked"]
    )
    changed = old and req.confirmed and fingerprint(old) != fingerprint(req.confirmed)
    if prior_error:
        emit(
            s, rev, now, "recover", f"{req.project} source reachable again", req.project
        )
    if candidate["status"] == "unknown":
        kind = "unknown"
    elif old is None:
        kind = "baseline"
    elif changed:
        kind = "confirmed"
    elif req.pending:
        kind = "pending"
    elif prior_pending:
        kind = "cancelled"
    elif prior and prior["status"] == "unknown":
        kind = "recovered"
    else:
        schedule()
        return
    if (
        kind in ("pending", "unknown")
        and prior
        and fingerprint(prior) == fingerprint(candidate)
    ):
        return
    change = Change(
        revision=rev.id,
        project=req.project,
        observation=candidate["observation"],
        at=now,
        kind=kind,
        before=prior if kind == "cancelled" else old,
        after=candidate,
    )
    s.add(change)
    emit(
        s,
        rev,
        now,
        kind,
        f"{req.project} {candidate['version'] or ''} · {candidate['status']}",
        req.project,
    )
    schedule(change if kind == "confirmed" else None)


def prepare(s, plan, now):
    data = []
    for name, rule in plan.rules.items():
        p = s.get(Project, name)
        if p.last_good is None or p.last_error or now - p.last_good >= 2 * plan.cadence:
            data.append(
                {"project": name, "status": "waiting", "reason": "Needs a fresh check"}
            )
        else:
            data.append(evidence(p, unpack(p), plan.target, rule))
    return data


def capacity(s, owner):
    limit = 3 if s.scalar(select(Member.handle).filter_by(workspace=owner)) else 24
    if (
        s.scalar(
            select(func.count())
            .select_from(Mission)
            .filter_by(owner=owner, archived=False)
        )
        >= limit
    ):
        raise Conflict("Archive a mission before adding another.")


def save(s, owner, plan, now, request_id, mission_id=None, expected=None):
    old_names = set()
    if mission_id is None:
        found = s.scalar(select(Mission).filter_by(owner=owner, request_id=request_id))
        if found:
            r = revision(s, found)
            if found.archived or (found.name, r.target, r.cadence, r.rules) != (
                plan.name,
                plan.target,
                plan.cadence,
                plan.rules,
            ):
                raise Conflict(
                    "This submission key has already been used. Reload the builder."
                )
            return found
        capacity(s, owner)
        m = Mission(owner=owner, name=plan.name, created=now, request_id=request_id)
        s.add(m)
        s.flush()
    else:
        m = owned(s, owner, mission_id)
        if m.revision != expected:
            raise Conflict("The mission has changed. Reload before saving.")
        old = revision(s, m)
        old_names = set(old.rules)
        if (old.rules, old.target, old.cadence) == (
            plan.rules,
            plan.target,
            plan.cadence,
        ):
            m.name = plan.name
            return m
        old.closed_at = now
        old.awaiting_ready = None
        m.revision += 1
        m.name = plan.name
    rev = Revision(
        mission=m.id,
        ordinal=m.revision,
        created=now,
        target=plan.target,
        cadence=plan.cadence,
        rules=plan.rules,
    )
    s.add(rev)
    s.flush()
    for name, rule in plan.rules.items():
        s.add(Requirement(revision=rev.id, project=name, rule=rule))
    s.flush()
    emit(s, rev, now, "start", f"Revision {rev.ordinal} · {len(plan.rules)} projects")
    for req in requirements(s, rev):
        p = s.get(Project, req.project)
        if p.last_good is not None and now - p.last_good < FRESH and not p.last_error:
            apply(s, m, rev, req, evidence(p, unpack(p), rev.target, req.rule), now)
        elif p.last_error:
            req.error = p.last_error
    for name in sorted(old_names | set(plan.rules)):
        p = s.get(Project, name)
        later(s, p, now)
        if name in plan.rules and not m.paused:
            queue(p, now)
    return m


def control(s, m, action, now):
    rev = revision(s, m)
    if action == "archive":
        m.archived = True
    elif action == "restore":
        capacity(s, m.owner)
        m.archived = False
        m.paused = True
    elif action == "pause":
        m.paused = True
    elif action == "resume":
        m.paused = False
    elif action != "check":
        raise ValueError("Invalid action")
    if action == "check" and m.paused:
        raise Conflict("Resume this mission first.")
    queued = 0
    for req in requirements(s, rev):
        p = s.get(Project, req.project)
        if action != "check":
            later(s, p, now)
        if action in ("check", "resume"):
            if queue(p, now, manual=action == "check"):
                queued += 1
            elif (
                p.last_good is not None
                and not p.last_error
                and now - p.last_good < FRESH
            ):
                apply(s, m, rev, req, evidence(p, unpack(p), rev.target, req.rule), now)
                later(s, p, now)
    message = m.name
    if action == "check":
        message = (
            f"{queued} check{'s' if queued != 1 else ''} queued"
            if queued
            else "No new requests needed or eligible. See project status."
        )
    emit(s, rev, now, action, message)
    return queued
