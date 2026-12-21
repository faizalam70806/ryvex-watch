"""Member account pages. Never register on the trusted local operator edition."""

import time

from fastapi import Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import func, select

from app.db.models import Follow, Mission, Publication
from app.domain import accounts, members


def register_account(app, store, page, payload, cookie):
    def forget(response=None):
        if response is None:
            response = RedirectResponse("/login", 303)
        response.delete_cookie(
            cookie, secure=store.external, httponly=True, samesite="lax" if store.external else "strict"
        )
        return response

    @app.get("/account")
    def account(request: Request):
        owner = request.state.owner
        with store.sessions() as s:
            member = accounts.person(s, owner)
            sessions = members.sessions(s, request.cookies.get(cookie), owner, time.time())
            if not any(item["current_browser"] for item in sessions):
                return forget()
            counts = {
                "Active missions": s.scalar(
                    select(func.count(Mission.id)).filter_by(owner=owner, archived=False, paused=False)
                ),
                "Shared copies": s.scalar(
                    select(func.count(Publication.id)).filter_by(curator=owner, state="listed")
                ),
                "Following": s.scalar(select(func.count(Follow.publication)).filter_by(owner=owner)),
            }
        return page(request, "account", member=member, sessions=sessions, counts=counts)

    @app.post("/account/sessions/{action}")
    def revoke(request: Request, action: str):
        if action not in ("others", "all"):
            raise LookupError()
        with store.write() as s:
            members.end_sessions(
                s, request.cookies.get(cookie), request.state.owner, action == "others", time.time()
            )
        return forget() if action == "all" else RedirectResponse("/account", 303)

    @app.post("/account/export")
    def download(request: Request):
        with store.sessions() as s:
            data = accounts.export(s, request.state.owner, time.time())
        return JSONResponse(
            data, headers={"Content-Disposition": 'attachment; filename="ryvex-private.json"'}
        )

    @app.post("/account/delete")
    async def remove(request: Request):
        data = await payload(request)
        if data.get("understood") != "delete":
            raise ValueError("Confirm that you understand what will be deleted.")
        with store.write() as s:
            accounts.request_erasure(
                s, request.cookies.get(cookie), request.state.owner, data.get("handle"), time.time()
            )
        request.state.owner = None
        return forget(page(request, "closed"))
