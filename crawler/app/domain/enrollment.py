"""Owner-only snapshots of beta enrollment. Never read a raw credential or subject."""

from datetime import UTC, datetime

from sqlalchemy import case, func, select

from app.db.models import Credential, Erasure, Identity, Member

STATES = ("invited", "unclaimed", "joined", "disabled", "deletion_pending")


def snapshot(session, now, *, handle=None, unclaimed=False):
    """A single statement gives a consistent view even while a callback commits."""
    live = (
        select(Credential.workspace, func.max(Credential.expires).label("expiry"))
        .where(Credential.kind == "invite", Credential.expires > now)
        .group_by(Credential.workspace)
        .subquery()
    )
    state = case(
        (Erasure.workspace.is_not(None), "deletion_pending"),
        (Identity.disabled, "disabled"),
        (Identity.subject.is_not(None), "joined"),
        (live.c.expiry.is_not(None), "invited"),
        else_="unclaimed",
    ).label("state")
    rows = (
        select(Member.handle, state, live.c.expiry)
        .join(Identity, Identity.workspace == Member.workspace)
        .outerjoin(Erasure, Erasure.workspace == Member.workspace)
        .outerjoin(live, live.c.workspace == Member.workspace)
        .subquery()
    )
    if handle is not None:
        result = session.execute(select(rows).where(rows.c.handle == handle)).one_or_none()
        if result is None:
            raise ValueError("Unknown beta handle")
        detail = {"handle": result.handle, "state": result.state}
        if result.state == "invited":
            detail["expires_utc"] = datetime.fromtimestamp(result.expiry, UTC).isoformat(
                timespec="seconds"
            )
        return detail
    if unclaimed:
        return {
            "unclaimed": list(
                session.scalars(
                    select(rows.c.handle).where(rows.c.state == "unclaimed").order_by(rows.c.handle)
                )
            )
        }
    counts = dict.fromkeys(STATES, 0)
    counts.update(session.execute(select(rows.c.state, func.count()).group_by(rows.c.state)).all())
    return {"total": sum(counts.values()), "states": counts}
