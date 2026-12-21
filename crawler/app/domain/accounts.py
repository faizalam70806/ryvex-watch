"""Private account controls. Deletion queues only a freshly signed-in member's own workspace."""

from sqlalchemy import delete, or_, select, text

from app.db.models import (
    Change,
    Credential,
    Erasure,
    Event,
    Feedback,
    Follow,
    Identity,
    Member,
    Mission,
    Notice,
    Publication,
    RequestWindow,
    Requirement,
    Revision,
    Workspace,
)
from app.domain import community, members
from app.domain.missions import Conflict, control


def person(s, owner):
    member = s.scalar(select(Member).filter_by(workspace=owner))
    if not member or owner in ("local", community.GALLERY):
        raise LookupError()
    return member


def request_erasure(s, raw, owner, confirmation, now):
    m = person(s, owner)
    if confirmation != m.handle:
        raise ValueError("Type your private handle to confirm.")
    if members.identify(s, raw, now) != owner:
        raise LookupError()
    active = members.sessions(s, raw, owner, now)
    if not any(
        row["current_browser"] and row["expires"] > now + members.SESSION_TTL - 600 for row in active
    ):
        raise Conflict("Sign out and sign in again before deleting this workspace.")
    for pub in list(
        s.scalars(
            select(Publication)
            .filter_by(curator=owner)
            .where(Publication.state.in_(("pending", "listed")))
        )
    ):
        community.withdraw(s, owner, pub.id, now)
    for mission in list(
        s.scalars(select(Mission).filter_by(owner=owner, paused=False, archived=False))
    ):
        control(s, mission, "pause", now)
    s.flush()
    if s.info.get("restricted"):
        if not s.scalar(
            text("SELECT public.ryvex_request_erasure(:confirmation)"), {"confirmation": confirmation}
        ):
            raise Conflict("Sign in again before deleting this workspace.")
        return
    m.alias = None
    m.verified = False
    s.execute(delete(Follow).where(Follow.owner == owner))
    members.revoke(s, m.handle)
    s.add(Erasure(workspace=owner, requested=now))


def purge_next(store):
    """Trusted worker. Drain one request atomically, with shared observations retained."""
    if store.scheduler:
        with store.engine.begin() as conn:
            return conn.scalar(text("SELECT public.ryvex_purge_next()"))
    with store.write() as s:
        owner = s.scalar(select(Erasure.workspace).order_by(Erasure.requested).limit(1))
        if not owner:
            return False
        person(s, owner)
        listed = list(s.scalars(select(Publication).filter_by(curator=owner)))
        monitors = {p.monitor for p in listed if p.monitor}
        publications = {p.id for p in listed}
        if any(p.state in ("listed", "pending") for p in listed):
            raise RuntimeError("Refusing to delete a live publication")
        for key in monitors:
            monitor = s.get(Mission, key)
            if not monitor or monitor.owner != community.GALLERY or not monitor.archived:
                raise RuntimeError("Unexpected published monitor")
        if s.scalar(select(Mission.id).filter_by(owner=owner, paused=False, archived=False)):
            raise RuntimeError("Refusing to delete an active mission")
        # Strip only references to the removed gallery copies from grouped notices.
        s.execute(delete(Notice).where(Notice.owner == owner))
        if publications:
            for notice in s.scalars(select(Notice).execution_options(yield_per=100)):
                keep = [
                    item
                    for item in notice.items
                    if not (item.get("public") and item["mission"] in publications)
                ]
                if not keep:
                    s.delete(notice)
                elif len(keep) != len(notice.items):
                    notice.items = keep
        missions = select(Mission.id).where(or_(Mission.owner == owner, Mission.id.in_(monitors)))
        revisions = select(Revision.id).where(Revision.mission.in_(missions))
        changes = select(Change.id).where(Change.revision.in_(revisions))

        def remove(model, condition):
            s.execute(delete(model).where(condition).execution_options(synchronize_session=False))

        remove(Feedback, or_(Feedback.owner == owner, Feedback.change.in_(changes)))
        remove(Follow, or_(Follow.owner == owner, Follow.publication.in_(publications)))
        remove(Publication, Publication.curator == owner)
        for model in (Event, Change, Requirement):
            remove(model, model.revision.in_(revisions))
        remove(Revision, Revision.mission.in_(missions))
        remove(Mission, or_(Mission.owner == owner, Mission.id.in_(monitors)))
        remove(RequestWindow, RequestWindow.scope == owner)
        for model in (Credential, Identity, Erasure, Member):
            remove(model, model.workspace == owner)
        remove(Workspace, Workspace.id == owner)
        return True


def export(s, owner, now):
    """Explicit fields only. Credentials, provider bindings and other accounts are excluded."""
    member = person(s, owner)
    missions = select(Mission.id).where(Mission.owner == owner)
    revisions = select(Revision.id).where(Revision.mission.in_(missions))

    def records(model, condition, columns):
        stmt = select(*(getattr(model, field) for field in columns.split())).where(condition)
        return [dict(row) for row in s.execute(stmt).mappings()]

    notes = records(Notice, Notice.owner == owner, "id kind created seen items decision decided")
    listed = set(s.scalars(select(Publication.id).filter_by(state="listed")))
    for note in notes:
        note["items"] = [
            item
            if not item.get("public") or item["mission"] in listed
            else {
                "archived": True,
                "name": "Withdrawn copy",
                "project": item["project"],
                "target": item["target"],
            }
            for item in note["items"]
        ]

    return {
        "format": "ryvex-account-v1",
        "exported_utc_seconds": now,
        "member": {
            "handle": member.handle,
            "alias": member.alias,
            "verified": member.verified,
            "created": member.created,
        },
        "missions": records(
            Mission, Mission.owner == owner, "id name created revision paused archived"
        ),
        "revisions": records(
            Revision,
            Revision.mission.in_(missions),
            "id mission ordinal created target cadence rules closed_at",
        ),
        "requirements": records(
            Requirement,
            Requirement.revision.in_(revisions),
            "revision project rule confirmed pending observed confirm_at error",
        ),
        "changes": records(
            Change, Change.revision.in_(revisions), "id revision project at kind before after"
        ),
        "events": records(Event, Event.revision.in_(revisions), "id revision at kind project message"),
        "submissions": records(
            Publication,
            Publication.curator == owner,
            "id title target cadence rules state created published",
        ),
        "following": records(Follow, Follow.owner == owner, "publication muted created"),
        "feedback": records(
            Feedback, Feedback.owner == owner, "id choice created updated moderation reviewed"
        ),
        "inbox": notes,
    }
