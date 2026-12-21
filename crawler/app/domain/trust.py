"""Opt-in reputation based on observed outcomes. A response never changes package facts."""

import re
from datetime import UTC, datetime
from uuid import UUID, uuid5

from sqlalchemy import func, select, text
from sqlalchemy.orm import aliased

from app.db.models import Change, Feedback, Follow, Member, Publication, Revision

from .community import listed
from .missions import Conflict

CHOICES = {"useful": "Useful", "build_failed": "My build failed", "wrong": "Evidence looks wrong"}


def verify(s, handle, allowed):
    account = s.get(Member, handle)
    if not account:
        raise LookupError("Unknown member")
    account.verified = allowed
    if not allowed:
        account.alias = None


def alias(s, owner, label):
    account = s.scalar(select(Member).filter_by(workspace=owner, verified=True))
    if not account:
        raise LookupError("Verified membership required")
    if not isinstance(label, str) or (
        label and (not re.fullmatch("[a-z][a-z0-9_-]{2,29}", label) or label == account.handle)
    ):
        raise ValueError(
            "Use a separate public alias of 3–30 lowercase characters, starting with a letter"
        )
    if s.info.get("restricted"):
        taken = label and s.scalar(text("SELECT public.ryvex_alias_taken(:label)"), {"label": label})
    else:
        taken = label and s.scalar(
            select(Member).filter(Member.alias == label, Member.workspace != owner)
        )
    if taken:
        raise Conflict("That alias is taken")
    account.alias = label or None


def token(pub, change_id):
    # Public reference only. Authorization still requires a current listed copy and membership.
    return str(uuid5(UUID(pub.id), str(change_id)))


def recent(s, pub):
    return list(
        s.scalars(
            select(Change)
            .join(Revision, Revision.id == Change.revision)
            .where(Revision.mission == pub.monitor, Change.kind == "confirmed")
            .order_by(Change.id.desc())
            .limit(80)
        )
    )


def respond(s, key, reference, owner, choice, now):
    pub = listed(s, key)
    if (
        owner == pub.curator
        or not s.get(Follow, (key, owner))
        or not s.scalar(select(Member).filter_by(workspace=owner, verified=True))
    ):
        raise LookupError("Verified follower required")
    if not isinstance(choice, str) or choice not in (*CHOICES, "clear"):
        raise ValueError("Choose a response")
    change = next((c for c in recent(s, pub) if token(pub, c.id) == reference), None)
    if not change:
        raise LookupError("Unknown discovery")
    row = s.get(Feedback, (change.id, owner))
    if row:
        if row.moderation:
            raise Conflict("This response has been reviewed.")
        if row.choice != choice:
            row.choice = choice
            row.updated = now
        return
    if choice == "clear":
        return
    if (
        s.scalar(
            select(func.count(Feedback.id)).where(
                Feedback.owner == owner, Feedback.created >= now - 86400
            )
        )
        >= 5
    ):
        raise Conflict("Five responses per day. Try again later.")
    s.add(Feedback(change=change.id, owner=owner, choice=choice, created=now, updated=now))


def review(s, identifier, action, now):
    row = s.scalar(select(Feedback).filter_by(id=identifier))
    if not row or row.moderation:
        raise LookupError("No open response")
    if action not in ("dismiss", "invalidate"):
        raise ValueError("Invalid decision")
    if action == "dismiss" and row.choice != "wrong":
        raise ValueError("Only evidence reports can be dismissed")
    row.moderation = action
    row.reviewed = now


def reports(s):
    stmt = (
        select(Feedback, Publication, Change)
        .join(Change, Change.id == Feedback.change)
        .join(Revision, Revision.id == Change.revision)
        .join(Publication, Publication.monitor == Revision.mission)
        .where(Feedback.moderation.is_(None), Publication.state == "listed", Feedback.choice != "clear")
        .order_by(Feedback.updated.desc())
    )
    return [
        {
            "response": f.id,
            "choice": f.choice,
            "listing": p.id,
            "project": c.project,
            "target": p.target,
            "version": c.after["version"],
            "file": c.after["file"],
            "serial": c.after["serial"],
        }
        for f, p, c in s.execute(stmt)
    ]


def card(s, pub, owner):
    if s.info.get("restricted"):
        public_alias = s.scalar(
            text("SELECT alias FROM public.ryvex_curators WHERE id=:id"), {"id": pub.id}
        )
    else:
        curator = s.scalar(select(Member).filter_by(workspace=pub.curator, verified=True))
        public_alias = curator.alias if curator else None
    voter = s.scalar(select(Member).filter_by(workspace=owner, verified=True)) if owner else None
    entries = recent(s, pub)
    responses = {}
    flagged = set()
    if entries:
        if s.info.get("restricted"):
            flagged.update(
                s.scalars(
                    text("SELECT change FROM public.ryvex_flags WHERE change=ANY(:ids)"),
                    {"ids": [c.id for c in entries]},
                )
            )
        for row in s.scalars(select(Feedback).where(Feedback.change.in_([c.id for c in entries]))):
            if row.owner == owner:
                responses[row.change] = row
            if row.choice == "wrong" and not row.moderation:
                flagged.add(row.change)
    return {
        "alias": public_alias,
        "can_rate": bool(voter and owner != pub.curator),
        "changes": [
            {
                "reference": token(pub, c.id),
                "at": c.at,
                "project": c.project,
                "before": c.before,
                "after": c.after,
                "flagged": c.id in flagged,
                "response": responses.get(c.id),
            }
            for c in entries
        ],
    }


def leaderboard(s, now):
    """UTC calendar month. Count each independent person once per curator."""
    if s.info.get("restricted"):
        return list(
            s.execute(text("SELECT * FROM public.ryvex_ranking ORDER BY rank,alias")).mappings()
        )
    start = (
        datetime.fromtimestamp(now, UTC)
        .replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        .timestamp()
    )
    respondent = aliased(Member)
    stmt = (
        select(Member.alias, respondent.workspace, Change.id, Feedback.choice)
        .select_from(Publication)
        .join(Member, Member.workspace == Publication.curator)
        .join(Revision, Revision.mission == Publication.monitor)
        .join(Change, Change.revision == Revision.id)
        .join(Feedback, Feedback.change == Change.id)
        .join(respondent, respondent.workspace == Feedback.owner)
        .where(
            Publication.state == "listed",
            Member.verified.is_(True),
            Member.alias.is_not(None),
            respondent.verified.is_(True),
            Feedback.owner != Publication.curator,
            Change.kind == "confirmed",
            Change.at >= start,
            Change.at <= now,
            Feedback.updated <= now,
            Feedback.choice != "clear",
            Feedback.moderation.is_(None),
        )
    )
    scores = {}
    for name, person, change, choice in s.execute(stmt):
        item = scores.setdefault(name, {"respondents": set(), "helpful": set(), "changes": set()})
        item["respondents"].add(person)
        if choice == "useful":
            item["helpful"].add(person)
            item["changes"].add(change)
    result = [
        {
            "alias": name,
            "score": len(item["helpful"]),
            "total": len(item["respondents"]),
            "discoveries": len(item["changes"]),
        }
        for name, item in scores.items()
        if len(item["helpful"]) >= 5 and len(item["changes"]) >= 2
    ]
    if len(result) < 3:
        return []
    result.sort(key=lambda row: (-row["score"], row["alias"]))
    for i, row in enumerate(result):
        row["rank"] = (
            i + 1 if not i or result[i - 1]["score"] != row["score"] else result[i - 1]["rank"]
        )
    return result
