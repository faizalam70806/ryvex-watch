"""Tenant-scoped inbox with historical, confirmed evidence. No registry calls."""

import time
from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from app.db.models import Change, Mission, Notice, Publication, Revision
from app.domain import corrections, outcomes
from app.domain.community import GALLERY
from app.domain.missions import chunks

VIEWS = {
    "all": "All alerts",
    "unread": "Unread",
    "unanswered": "No decision",
    "corrections": "Corrections",
}
PAGE = 100
FIELDS = ("status", "version", "file", "requires", "reason", "serial", "checked", "policy", "rule")


def query_string(view="all", before=0, alert=0):
    if view not in VIEWS or (alert and (before or view != "all")):
        raise ValueError("Choose an inbox view or a single alert.")
    params = {}
    if view != "all":
        params["view"] = view
    if before:
        params["before"] = before
    if alert:
        params["alert"] = alert
    return "?" + urlencode(params) if params else ""


def _evidence(s, owner, ids):
    rows = {}
    for batch in chunks(list(ids)):
        stmt = (
            select(
                Change,
                Revision.mission,
                Revision.ordinal,
                Revision.target,
                Mission.owner,
                Publication.id,
            )
            .join(Revision, Revision.id == Change.revision)
            .join(Mission, Mission.id == Revision.mission)
            .outerjoin(
                Publication, (Publication.monitor == Mission.id) & (Publication.state == "listed")
            )
            .where(
                Change.id.in_(batch),
                Change.kind == "confirmed",
                (Mission.owner == owner) | ((Mission.owner == GALLERY) & Publication.id.is_not(None)),
            )
        )
        for change, mission, ordinal, target, actor, listing in s.execute(stmt):
            key = (
                actor == GALLERY,
                listing if actor == GALLERY else mission,
                ordinal,
                target,
                change.project,
                change.id,
            )
            rows[key] = {
                "confirmed": change.at,
                "before": {k: (change.before or {}).get(k) for k in FIELDS},
                "after": {k: change.after.get(k) for k in FIELDS},
            }
    return rows


def _project(s, owner, notes):
    # Batch all lookups. An item may outlive a revision, a listing or a subscription.
    items = [item for note in notes for item in note.items]
    private = {}
    for batch in chunks(list({item["mission"] for item in items if not item.get("public")})):
        private.update(
            s.execute(
                select(Mission.id, Mission.archived).where(
                    Mission.owner == owner, Mission.id.in_(batch)
                )
            ).all()
        )
    public = set()
    for batch in chunks(list({item["mission"] for item in items if item.get("public")})):
        public.update(
            s.scalars(
                select(Publication.id).where(Publication.state == "listed", Publication.id.in_(batch))
            )
        )
    evidence = _evidence(
        s,
        owner,
        {
            item["change"]
            for item in items
            if item.get("change") and item["mission"] in (public if item.get("public") else private)
        },
    )
    rows = []
    for note in notes:
        visible = []
        for item in note.items:
            shared = bool(item.get("public"))
            key = item["mission"]
            if shared and (key not in public or "correction" in item):
                visible.append(corrections.archived_item(item))
                continue
            if not shared and key not in private:
                continue
            ref = (
                shared,
                key,
                item.get("revision"),
                item["target"],
                item["project"],
                item.get("change"),
            )
            visible.append(
                dict(item, archived=False if shared else private[key], evidence=evidence.get(ref))
            )
        rows.append(
            {
                "id": note.id,
                "kind": note.kind,
                "created": note.created,
                "seen": note.seen,
                "decision": note.decision,
                "decided": note.decided,
                "corrected": note.corrected,
                "items": visible,
            }
        )
    return rows


def inbox(s, owner, before=0, view="all", alert=0):
    stmt = select(Notice).where(Notice.owner == owner)
    if alert:
        stmt = stmt.where(Notice.id == alert)
    if before:
        stmt = stmt.where(Notice.id < before)
    if view == "unread":
        stmt = stmt.where(Notice.seen.is_(None))
    elif view == "unanswered":
        stmt = stmt.where(
            Notice.kind.in_(outcomes.ALERT_KINDS), Notice.corrected.is_(None), Notice.decision.is_(None)
        )
    elif view == "corrections":
        stmt = stmt.where((Notice.kind == "correction") | Notice.corrected.is_not(None))
    notes = list(s.scalars(stmt.order_by(Notice.id.desc()).limit(PAGE + 1)))
    if alert and not notes:
        raise LookupError()
    older = notes[PAGE - 1].id if len(notes) > PAGE else None
    return _project(s, owner, notes[:PAGE]), older


def register_inbox(app, store, page, payload, integer):
    @app.get("/inbox")
    @app.get("/v1/me/inbox")
    def mailbox(request: Request, before: int = 0, view: str = "all", alert: int = 0):
        suffix = query_string(view, integer(before), integer(alert))
        with store.sessions() as s:
            rows, older = inbox(s, request.state.owner, before, view, alert)
        if request.url.path.startswith("/v1/"):
            return rows
        return page(
            request,
            "inbox",
            rows=rows,
            before=before,
            alert=alert,
            view=view,
            views=VIEWS,
            suffix=suffix,
            query=query_string,
            older=older,
            decisions=outcomes.DECISIONS,
            reasons=corrections.REASONS,
        )

    @app.post("/inbox/{key}/decision")
    async def decision(request: Request, key: int, before: int = 0, view: str = "all", alert: int = 0):
        suffix = query_string(view, integer(before), integer(alert))
        data = await payload(request)
        choice = data.get("choice")
        with store.write() as s:
            outcomes.respond(s, request.state.owner, integer(key), choice, time.time())
        anchor = "" if view == "unanswered" and choice != "clear" else f"#notice-{key}"
        return RedirectResponse("/inbox" + suffix + anchor, 303)

    @app.post("/inbox/{key}/unread")
    @app.post("/inbox/{key}/read")
    def mark(request: Request, key: int, before: int = 0, view: str = "all", alert: int = 0):
        suffix = query_string(view, integer(before), integer(alert))
        with store.write() as s:
            note = s.get(Notice, integer(key))
            if not note or note.owner != request.state.owner:
                raise LookupError()
            if request.url.path.endswith("/unread"):
                note.seen = None
            elif note.seen is None:
                note.seen = time.time()
        return RedirectResponse("/inbox" + suffix, 303)
