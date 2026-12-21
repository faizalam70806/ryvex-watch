"""Local review queue. A published rule set is frozen and independently scheduled."""

import re

from sqlalchemy import delete, func, select, text

from app.db.models import Follow, Mission, Publication, Workspace
from app.domain.catalog import Plan
from app.domain.missions import Conflict, control, owned, revision, save

GALLERY = "gallery"


def submission(s, owner, mission_id, title, ordinal, now):
    source = owned(s, owner, mission_id)
    if source.revision != ordinal:
        raise Conflict("Rules changed while reviewing. Reload the preview.")
    if not isinstance(title, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _+.-]{2,47}", title):
        raise ValueError("Use a short public title without links or contact details")
    if title.casefold() == source.name.casefold():
        raise ValueError("Choose a separate public title")
    if (
        s.scalar(
            select(func.count(Publication.id)).where(
                Publication.curator == owner, Publication.state.in_(("pending", "listed"))
            )
        )
        >= 5
    ):
        raise Conflict("Five active submissions allowed per pilot member.")
    if s.scalar(
        select(Publication.id).where(Publication.curator == owner, Publication.created > now - 86400)
    ):
        raise Conflict("One proposal per 24 hours in this pilot.")
    r = revision(s, source)
    if s.scalar(
        select(Publication.id).where(
            Publication.curator == owner,
            Publication.state.in_(("pending", "listed")),
            Publication.title == title,
        )
    ):
        raise Conflict("A copy with that title is already in review or listed.")
    public = Publication(
        curator=owner,
        title=title,
        target=r.target,
        cadence=r.cadence,
        rules=dict(r.rules),
        state="pending",
        created=now,
    )
    s.add(public)
    s.flush()
    return public


def listed(s, key):
    row = s.get(Publication, key)
    if not row or row.state != "listed":
        raise LookupError()
    return row


def decide(s, key, action, now):
    row = s.get(Publication, key)
    if not row or row.state != "pending":
        raise LookupError("Unknown pending submission")
    if action == "reject":
        row.state = "rejected"
        return
    if action != "approve":
        raise ValueError("Invalid review action")
    if any(
        p.rules == row.rules
        for p in s.scalars(select(Publication).filter_by(state="listed", target=row.target))
    ):
        raise Conflict("These target and package rules are already listed.")
    if not s.get(Workspace, GALLERY):
        s.add(Workspace(id=GALLERY, label="Reviewed monitors"))
        s.flush()
    plan = Plan.parse(
        {"name": row.title, "target": row.target, "cadence": row.cadence, "rules": row.rules}
    )
    watch = save(s, GALLERY, plan, now, row.id)
    row.monitor = watch.id
    row.published = now
    row.state = "listed"


def withdraw(s, owner, key, now):
    row = s.get(Publication, key)
    if not row or row.curator != owner or row.state not in ("pending", "listed"):
        raise LookupError()
    if s.info.get("restricted"):
        if not s.scalar(text("SELECT public.ryvex_withdraw(:copy)"), {"copy": key}):
            raise LookupError()
        return
    if row.monitor:
        control(s, owned(s, GALLERY, row.monitor), "archive", now)
    row.state = "withdrawn"
    s.execute(delete(Follow).filter_by(publication=key))


def subscribe(s, owner, key, action, now):
    public = listed(s, key)
    if public.curator == owner:
        raise Conflict("Follow another member’s copy. Your own mission already has an inbox.")
    row = s.get(Follow, (key, owner))
    if action == "follow":
        if not row:
            s.add(Follow(publication=key, owner=owner, created=now))
    elif not row:
        raise LookupError()
    elif action == "unfollow":
        s.delete(row)
    elif action in ("mute", "unmute"):
        row.muted = action == "mute"
    else:
        raise ValueError("Unknown subscription action")


def rules_for_fork(s, key):
    row = listed(s, key)
    return {
        "name": (row.title + " copy")[:48],
        "rules": dict(row.rules),
        "target": row.target,
        "cadence": row.cadence,
    }


def visible_copy(s, key):
    pub = listed(s, key)
    monitor = s.get(Mission, pub.monitor)
    if not monitor or monitor.owner != GALLERY or monitor.archived:
        raise LookupError()
    return pub, monitor
