"""Read public material only through an explicitly approved copy."""

import time

from fastapi import Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from app.db.models import Change, Follow, Member, Publication, Revision
from app.domain import community, trust
from app.domain import members as auth
from app.domain.catalog import TARGETS
from app.domain.missions import owned

from . import views


def directory(s, owner, now, query, target, scope):
    statement = select(Publication).filter_by(state="listed").order_by(Publication.published.desc())
    if target:
        if target not in TARGETS:
            raise ValueError("Unknown target")
        statement = statement.where(Publication.target == target)
    following = (
        {row.publication: row for row in s.scalars(select(Follow).filter_by(owner=owner))}
        if owner
        else {}
    )
    matches = []
    for row in s.scalars(statement):
        if scope == "following" and row.id not in following:
            continue
        if query and query.casefold() not in " ".join([row.title, *row.rules.keys()]).casefold():
            continue
        _, monitor = community.visible_copy(s, row.id)
        summary = views.summary(s, monitor, now)
        if scope == "blocked" and not summary["gaps"]:
            continue
        if scope == "ready" and not summary["ready"]:
            continue
        matches.append(
            {
                "id": row.id,
                "name": row.title,
                "target": row.target,
                "rules": row.rules,
                "matched": summary["matched"],
                "total": summary["total"],
                "gaps": summary["gaps"],
                "ready": summary["ready"],
                "follow": following.get(row.id),
            }
        )
    # Do not expose global event IDs, user identifiers or private source links.
    ids = [row["id"] for row in matches]
    changes = []
    if ids:
        stmt = (
            select(Publication, Change)
            .join(Revision, Revision.mission == Publication.monitor)
            .join(Change, Change.revision == Revision.id)
            .where(Publication.id.in_(ids), Publication.state == "listed", Change.kind == "confirmed")
            .order_by(Change.id.desc())
            .limit(60)
        )
        grouped = {}
        for pub, event in s.execute(stmt):
            key = (
                event.observation,
                pub.target,
                event.before["status"],
                event.after["status"],
                event.before["version"],
                event.after["version"],
                event.after["file"],
            )
            if key not in grouped:
                grouped[key] = {
                    "at": event.at,
                    "target": pub.target,
                    "project": event.project,
                    "before": event.before,
                    "after": event.after,
                    "copies": [],
                }
            grouped[key]["copies"].append({"id": pub.id, "name": pub.title})
        changes = list(grouped.values())[:15]
    return matches, changes


def install_routes(app, store, page, payload, integer, members, cookie):
    if members and not store.external:

        @app.get("/login")
        def login(request: Request):
            return page(request, "login")

        @app.post("/login")
        async def enter(request: Request):
            form = await payload(request)
            with store.write() as s:
                token = auth.redeem(s, form.get("code"), time.time())
                if token:
                    auth.sign_out(s, request.cookies.get(cookie))
            if not token:
                response = page(request, "login", failed=True)
                response.status_code = 401
                return response
            response = RedirectResponse("/missions", 303)
            response.set_cookie(
                cookie, token, httponly=True, samesite="strict", max_age=auth.SESSION_TTL
            )
            return response

    if members:

        @app.post("/logout")
        def leave(request: Request):
            with store.write() as s:
                auth.sign_out(s, request.cookies.get(cookie))
            response = RedirectResponse("/login", 303)
            response.delete_cookie(
                cookie,
                httponly=True,
                secure=store.external,
                samesite="lax" if store.external else "strict",
            )
            return response

    @app.get("/discover")
    def discovery(request: Request, q: str = "", target: str = "", scope: str = ""):
        if scope not in ("", "blocked", "ready", "following") or len(q) > 80:
            raise ValueError("Choose a directory filter")
        with store.sessions() as s:
            rows, events = directory(s, request.state.owner, time.time(), q.strip(), target, scope)
            board = trust.leaderboard(s, time.time())
        return page(
            request, "discover", board=board, rows=rows, changes=events, q=q, target=target, scope=scope
        )

    @app.get("/watch/{key}")
    def watch(request: Request, key: str):
        with store.sessions() as s:
            pub, monitor = community.visible_copy(s, key)
            details = views.detail(s, monitor, time.time())
            following = s.get(Follow, (key, request.state.owner)) if request.state.owner else None
            outcomes = trust.card(s, pub, request.state.owner)
            copy = {
                k: details[k]
                for k in ("name", "target", "cadence", "matched", "gaps", "total", "oldest", "next_due")
            }
            copy.update(id=pub.id, published=pub.published, own=pub.curator == request.state.owner)
            rows = [
                {
                    "name": row["name"],
                    "rule": row["rule"],
                    "status": row["status"],
                    "observed": row["observed"],
                }
                for row in details["rows"]
            ]
        return page(
            request,
            "watch",
            copy=copy,
            rows=rows,
            following=following,
            **outcomes,
            choices=trust.CHOICES,
        )

    @app.post("/watch/{key}/{action}")
    def subscribe(request: Request, key: str, action: str):
        with store.write() as s:
            community.subscribe(s, request.state.owner, key, action, time.time())
        return RedirectResponse("/watch/" + key, 303)

    @app.get("/share/{key}")
    def share(request: Request, key: str):
        with store.sessions() as s:
            m = owned(s, request.state.owner, key)
            record = views.summary(s, m, time.time())
        return page(request, "share", record=record)

    @app.post("/share/{key}")
    async def submit(request: Request, key: str):
        form = await payload(request)
        if form.get("reviewed") != "yes":
            raise ValueError("Review the separate copy first")
        with store.write() as s:
            community.submission(
                s,
                request.state.owner,
                key,
                form.get("title"),
                integer(form.get("revision")),
                time.time(),
            )
        return RedirectResponse("/sharing", 303)

    @app.get("/sharing")
    def sharing(request: Request):
        with store.sessions() as s:
            rows = list(
                s.scalars(
                    select(Publication)
                    .filter_by(curator=request.state.owner)
                    .order_by(Publication.created.desc())
                    .limit(60)
                )
            )
            member = s.scalar(select(Member).filter_by(workspace=request.state.owner, verified=True))
        return page(request, "sharing", rows=rows, member=member)

    @app.post("/sharing/alias")
    async def public_alias(request: Request):
        form = await payload(request)
        with store.write() as s:
            trust.alias(s, request.state.owner, form.get("alias"))
        return RedirectResponse("/sharing", 303)

    @app.post("/watch/{key}/feedback/{reference}")
    async def feedback(request: Request, key: str, reference: str):
        form = await payload(request)
        with store.write() as s:
            trust.respond(s, key, reference, request.state.owner, form.get("choice"), time.time())
        return RedirectResponse("/watch/" + key + "#change-" + reference, 303)

    @app.post("/sharing/{key}/withdraw")
    def withdraw(request: Request, key: str):
        with store.write() as s:
            community.withdraw(s, request.state.owner, key, time.time())
        return RedirectResponse("/sharing", 303)
