"""Explicit, reversible actions on real inbox records. No open tracking or synthetic signals."""

from sqlalchemy import select

from app.db.models import Identity, Member, Notice

ALERT_KINDS = ("ready", "regression", "withdrawn")
DECISIONS = {
    "retry": "Retried the build",
    "defer": "Deferred the upgrade",
    "share": "Shared the evidence",
    "none": "Took no action",
}
ACTED = {"retry", "defer", "share"}
DAY = 86400


def respond(s, owner, identifier, choice, now):
    note = s.get(Notice, identifier)
    if not note or note.owner != owner:
        raise LookupError()
    if not isinstance(choice, str) or choice not in (*DECISIONS, "clear"):
        raise ValueError("Choose a decision or clear your response.")
    if note.kind not in ALERT_KINDS or (note.corrected is not None and choice != "clear"):
        raise ValueError("This alert no longer accepts decisions.")
    selected = choice if choice != "clear" else None
    if note.decision != selected:
        note.decision = selected
        note.decided = now if selected else None


def impact(s, now):
    """Owner CLI only. Recompute from current eligible accounts and retained notices."""
    query = (
        select(Notice.owner, Notice.created, Notice.decision, Notice.decided)
        .join(Member, Member.workspace == Notice.owner)
        .join(Identity, Identity.workspace == Notice.owner)
        .where(
            Member.verified.is_(True),
            Identity.disabled.is_(False),
            Identity.subject.is_not(None),
            Notice.created <= now,
            Notice.kind.in_(ALERT_KINDS),
            Notice.corrected.is_(None),
        )
        .order_by(Notice.created, Notice.id)
    )
    first = {}
    recent = set()
    acted = set()
    day_seven = set()
    responses = set()
    for actor, created, choice, at in s.execute(query):
        first.setdefault(actor, created)
        if created >= now - 28 * DAY:
            recent.add(actor)
        if choice not in DECISIONS or at is None or not created <= at <= now:
            continue
        if at >= now - 28 * DAY:
            responses.add(actor)
            if choice in ACTED:
                acted.add(actor)
        if choice in ACTED and at <= first[actor] + 7 * DAY:
            day_seven.add(actor)
    cohort = list(first)[:10]
    observed = sum(first[who] + 7 * DAY <= now for who in cohort)
    changed = len(day_seven.intersection(cohort))
    return {
        "audience": "currently verified, enabled, linked beta workspaces",
        "last_28_days": {
            "received_notices": len(recent),
            "reported_decision": len(responses),
            "reported_retry_defer_or_handoff": len(acted),
        },
        "first_ten": {
            "recipients": len(cohort),
            "completed_seven_days": observed,
            "acted_within_seven_days": changed,
            "assessment": "insufficient exposure"
            if observed < 10
            else "pilot threshold reached"
            if changed >= 4
            else "below pilot threshold",
        },
    }
