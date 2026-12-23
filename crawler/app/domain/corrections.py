"""Reviewed retractions. Only the trusted pilot CLI can apply them."""

from sqlalchemy import or_, select

from app.db.models import (
    Change,
    Correction,
    Feedback,
    Follow,
    Mission,
    Notice,
    Publication,
    Registry,
    Requirement,
    Revision,
)

from . import community
from .missions import chunks
from .outcomes import ALERT_KINDS

REASONS = {
    "version": "The selected release did not match the version rule.",
    "file": "The file availability was reported incorrectly.",
    "target": "The compatibility result for this target was incorrect.",
}


def archived_item(item):
    """One projection for the inbox and account download, even under PostgreSQL RLS."""
    archived = {
        "archived": True,
        "name": "Withdrawn copy",
        "project": item["project"],
        "target": item["target"],
    }
    correction = item.get("correction")
    if correction and correction["reason"] in REASONS:
        archived["correction"] = {
            "reason": correction["reason"],
            "at": correction["at"],
            "original": correction["original"],
            "delivered": correction["delivered"],
        }
    return archived


def correct(s, response, listing, reason, now, *, apply=False):
    """Preview or perform the entire correction under the existing writer lock."""
    if reason not in REASONS:
        raise ValueError("Choose a known correction reason")
    match = s.execute(
        select(Feedback, Change, Publication)
        .join(Change, Change.id == Feedback.change)
        .join(Revision, Revision.id == Change.revision)
        .join(Publication, Publication.monitor == Revision.mission)
        .where(
            Feedback.id == response,
            Feedback.choice == "wrong",
            Feedback.moderation.is_(None),
            Change.kind == "confirmed",
            Publication.id == listing,
            Publication.state == "listed",
        )
    ).one_or_none()
    if not match:
        raise LookupError("Expected an open evidence report for this listed copy")
    report, change, pub = match
    followers = dict(
        s.execute(select(Follow.owner, Follow.muted).where(Follow.publication == listing)).all()
    )
    keys = [f"{change.observation}/{kind}/{pub.target}" for kind in ALERT_KINDS]
    candidates = select(Notice).where(Notice.dedupe.in_(keys), Notice.kind.in_(ALERT_KINDS))
    affected = sent = 0
    for note in s.scalars(candidates):
        # A shared observation may have produced unrelated private and public changes.
        index = next(
            (
                i
                for i, item in enumerate(note.items)
                if item.get("public") and item["mission"] == listing and item["change"] == change.id
            ),
            None,
        )
        if index is None:
            continue
        affected += 1
        notify = followers.get(note.owner) is False
        if notify:
            sent += 1
        if not apply:
            continue
        replacement = {
            "public": True,
            "mission": listing,
            "project": change.project,
            "target": pub.target,
            "change": change.id,
            "correction": {
                "reason": reason,
                "at": now,
                "original": note.id,
                "delivered": note.created,
            },
        }
        items = list(note.items)
        items[index] = replacement
        note.items = items
        # The decision covers the entire grouped alert, even after a later curator erasure.
        note.corrected = now
        if notify:
            s.add(
                Notice(
                    owner=note.owner,
                    dedupe=f"correction/{change.id}",
                    kind="correction",
                    items=[replacement],
                    created=now,
                )
            )
    if apply:
        report.moderation = "corrected"
        report.reviewed = now
        community.withdraw(s, pub.curator, listing, now)
        s.add(
            Correction(
                publication=listing,
                change=change.id,
                reason=reason,
                created=now,
                affected=affected,
                sent=sent,
            )
        )
    return {
        "applied": apply,
        "listing": listing,
        "project": change.project,
        "target": pub.target,
        "serial": change.after["serial"],
        "reason": reason,
        "message": REASONS[reason],
        "withdraw_listing": True,
        "subscriptions_ended": len(followers),
        "original_alerts": affected,
        "new_correction_notices": sent,
    }


def same_result(evidence, reported):
    return bool(evidence) and all(
        evidence.get(key) == reported.get(key) for key in ("status", "version", "file")
    )


def reach(s, response):
    """Read-only. Where else did the reported result appear? Private watches are only counted."""
    match = s.execute(
        select(Change, Revision.target)
        .join(Feedback, Feedback.change == Change.id)
        .join(Revision, Revision.id == Change.revision)
        .where(
            Feedback.id == response,
            Feedback.choice == "wrong",
            or_(Feedback.moderation.is_(None), Feedback.moderation == "corrected"),
            Change.kind == "confirmed",
        )
    ).one_or_none()
    if not match:
        raise LookupError("Expected an open or corrected evidence report")
    reported, target = match

    # A first check is a silent baseline. Read current state as well as confirmed changes.
    current = {"private": set(), "shared": set()}
    listings = {}
    stmt = (
        select(Mission.id, Mission.owner, Publication.id, Requirement.confirmed)
        .join(Revision, (Revision.mission == Mission.id) & (Revision.ordinal == Mission.revision))
        .join(Requirement, Requirement.revision == Revision.id)
        .outerjoin(Publication, Publication.monitor == Mission.id)
        .where(
            Requirement.project == reported.project,
            Revision.target == target,
            Mission.archived.is_(False),
        )
    )
    for mission, owner, listing, evidence in s.execute(stmt):
        if same_result(evidence, reported.after):
            shared = owner == community.GALLERY
            current["shared" if shared else "private"].add(mission)
            if shared:
                listings[mission] = listing

    changes = {
        change.id: change.observation
        for change in s.scalars(
            select(Change)
            .join(Revision, Revision.id == Change.revision)
            .where(
                Change.project == reported.project,
                Change.kind == "confirmed",
                Revision.target == target,
            )
        )
        if same_result(change.after, reported.after)
    }
    keys = sorted({f"{obs}/{kind}/{target}" for obs in changes.values() for kind in ALERT_KINDS})
    delivered = {"private": set(), "shared": set()}
    marked = set()
    for batch in chunks(keys):
        for note in s.scalars(select(Notice).where(Notice.dedupe.in_(batch))):
            for item in note.items:
                if item.get("change") not in changes:
                    continue
                if "correction" in item:
                    marked.add(note.id)
                else:
                    delivered["shared" if item.get("public") else "private"].add(note.id)
    return {
        "project": reported.project,
        "target": target,
        "status": reported.after["status"],
        "version": reported.after["version"],
        "file": reported.after["file"],
        "serial": reported.after["serial"],
        "active_private_watches": len(current["private"]),
        "active_listings": sorted(listings.values()),
        "unmarked_alerts_from_private_watches": len(delivered["private"]),
        "unmarked_alerts_from_listings": len(delivered["shared"]),
        "alerts_already_corrected": len(marked),
        "scheduling_suspended": s.get(Registry, "pypi").stopped,
    }


def history(s):
    query = (
        select(
            Correction.publication.label("listing"),
            Change.project,
            Publication.target,
            Correction.reason,
            Correction.created,
            Correction.affected,
            Correction.sent,
        )
        .join(Change, Change.id == Correction.change)
        .join(Publication, Publication.id == Correction.publication)
        .order_by(Correction.created.desc(), Correction.publication)
    )
    return [dict(row) for row in s.execute(query).mappings()]
