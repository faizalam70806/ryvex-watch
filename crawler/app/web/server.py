"""Local control plane with an explicit, separate HTTPS beta factory."""

import asyncio
import json
import math
import os
import threading
import time
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeout
from starlette.concurrency import run_in_threadpool

from app.db.access import verify_web
from app.db.models import Notice, Observation, Project, Registry, Workspace
from app.db.session import LOCAL, ROOT, Store
from app.domain import members as auth
from app.domain import outcomes
from app.domain.catalog import CADENCES, DEFAULT, PROJECTS, TARGETS, Plan
from app.domain.community import rules_for_fork
from app.domain.evaluate import BADGES
from app.domain.missions import (
    FRESH,
    Conflict,
    control,
    evidence,
    owned,
    prepare,
    queue,
    revision,
    save,
    unpack,
)
from app.jobs.worker import run
from app.replay import replay

from . import answers, views
from .limits import Windows
from .pilot import install_routes

HERE = Path(__file__).parent
templates = Environment(loader=FileSystemLoader(HERE / "templates"), autoescape=select_autoescape())
templates.filters.update(stamp=views.stamp, iso=views.iso)
templates.globals.update(targets=TARGETS, projects=PROJECTS, cadences=CADENCES, badges=BADGES)


def problem(message, status):
    return JSONResponse({"error": message}, status_code=status)


def scan_unavailable(project, registry, now):
    if project.disabled:
        return JSONResponse(
            {"error": project.last_error or "Project checks stopped", "manual_review": True},
            status_code=503,
        )
    retry_at = max(project.backoff, registry.not_before)
    return JSONResponse(
        {"error": project.last_error or "Awaiting retry", "retry_at": views.iso(math.ceil(retry_at))},
        status_code=503,
        headers={"Retry-After": str(max(1, math.ceil(retry_at - now)))},
    )


def integer(value, default=None):
    if value is None:
        return default
    if (
        not str(value).isascii()
        or not str(value).isdigit()
        or len(str(value)) > 10
        or int(value) > 2147483647
    ):
        raise ValueError("Invalid record number")
    return int(value)


async def payload(request):
    data = bytearray()
    async for piece in request.stream():
        data.extend(piece)
        if len(data) > 16384:
            raise ValueError("Request too large")
    kind = request.headers.get("content-type", "").split(";")[0]
    if kind == "application/x-www-form-urlencoded":
        f = parse_qs(data.decode(), keep_blank_values=True, max_num_fields=80)
        result = {key: vs[-1] for key, vs in f.items()}
        result["rules"] = {name: result.get("rule-" + name, "") for name in f.get("projects", [])}
        if "cadence" in result:
            result["cadence"] = integer(result["cadence"])
        return result
    if not data:
        return {}
    if kind != "application/json":
        raise ValueError("JSON required")
    try:
        obj = json.loads(data)
    except (RecursionError, ValueError) as exc:
        raise ValueError("Invalid JSON") from exc
    if not isinstance(obj, dict):
        raise ValueError("Object required")  # noqa: TRY004
    return obj


def create_app(store=None, background=False, initialize=False, port=8180, members=False, provider=None):
    if store is None:
        pg_members = members and os.environ.get("RYVEX_DATABASE_URL", "").startswith("postgresql")
        store = Store(restricted=pg_members)
    if not store.sqlite and not store.restricted and (initialize or background):
        raise RuntimeError("Use separate PostgreSQL member and worker commands")
    if store.scheduler:
        raise RuntimeError("The crawler role cannot serve HTTP requests")
    if store.external != (provider is not None):
        raise RuntimeError("Beta sign-in requires the dedicated external PostgreSQL store")
    if members and not store.sqlite and not store.restricted:
        raise RuntimeError("PostgreSQL members require a restricted web store")
    if store.restricted:
        if not members or background:
            raise RuntimeError("Use --members --web-only and a separate PostgreSQL worker")
        verify_web(store)
    origin = provider.settings.origin if provider else f"http://127.0.0.1:{port}"
    cookie = "__Host-ryvex" if provider else f"ryvex_{port}"

    @asynccontextmanager
    async def lifespan(app):
        if initialize and not store.restricted:
            store.setup()
        stop = threading.Event()
        if background:
            thread = threading.Thread(target=run, args=(store, stop), daemon=True)
            thread.start()
        try:
            yield
        finally:
            stop.set()
            if background:
                thread.join(timeout=3)
            store.engine.dispose()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.store = store
    limits = Windows()
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")

    app.mount("/fonts", StaticFiles(directory=ROOT / "vendor"), name="fonts")

    @app.middleware("http")
    async def same_origin(request, call_next):
        if request.headers.get("host") != urlsplit(origin).netloc:
            return problem("Unexpected host", 403)
        if request.method not in ("GET", "HEAD") and request.headers.get("origin") != origin:
            return problem("Same-origin request required", 403)
        with store.identity(auth.digest(request.cookies.get(cookie)) if store.restricted else None):
            try:
                return await dispatch(request, call_next)
            except (OperationalError, PoolTimeout):
                headers = {
                    "Cache-Control": "no-store",
                    "Retry-After": "15",
                    "Referrer-Policy": "no-referrer",
                }
                if request.url.path == "/status":
                    return HTMLResponse(
                        templates.get_template("unavailable.html").render(),
                        status_code=503,
                        headers=headers,
                    )
                return JSONResponse(
                    {
                        "database": "unavailable",
                        "worker": "Unknown",
                        "error": "Service temporarily unavailable",
                    },
                    status_code=503,
                    headers=headers,
                )

    def authorize(request):
        path = request.url.path
        owner = LOCAL
        if members:
            raw = request.cookies.get(cookie)
            with store.sessions() as s:
                owner = auth.identify(s, raw, time.time())
        if (
            request.query_params.get("ask") == "targets"
            and request.method == "GET"
            and path.startswith(("/missions/", "/v1/missions/"))
            and not path.endswith(("/events", "/activity"))
        ):
            path = "/compare"
        return owner, limits.check(
            request.client.host if request.client else "local", owner, path, request.method, store
        )

    async def dispatch(request, call_next):
        path = request.url.path
        # These two StaticFiles mounts have no personalized responses. Avoid a
        # database checkout per font, icon and stylesheet on each navigation.
        asset = request.method in ("GET", "HEAD") and path.startswith(("/static/", "/fonts/"))
        if asset:
            owner, delay = None, None
        else:
            owner, delay = (
                await run_in_threadpool(authorize, request) if members else authorize(request)
            )
        request.state.owner = owner
        private = not (
            (provider and path in ("/auth/start", "/auth/callback"))
            or path
            in (
                "/login",
                "/favicon.ico",
                "/health",
                "/status",
                "/privacy",
                "/discover",
                "/demo",
                "/replay",
            )
            or path.startswith(("/static/", "/fonts/"))
            or (request.method == "GET" and path.startswith("/watch/"))
        )
        if delay:
            response = problem(f"Too many requests. Try again in {delay} seconds.", 429)
            response.headers["Retry-After"] = str(delay)
        elif members and not owner and private:
            if request.method == "GET" and not path.startswith(("/api/", "/v1/")):
                response = RedirectResponse("/login", 303)
            else:
                response = problem("Sign in required", 401)
        else:
            response = await call_next(request)
        script_policy = "'self' 'unsafe-inline'" if path in ("/", "/demo") else "'self'"
        response.headers.update(
            {
                "Cache-Control": "private, max-age=300"
                if asset and response.status_code in (200, 304)
                else "no-store",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "same-origin",
                "Cross-Origin-Resource-Policy": "same-origin",
                "Content-Security-Policy": f"default-src 'none'; style-src 'self' 'unsafe-inline'; script-src {script_policy}; connect-src 'self'; font-src 'self' data:; img-src 'self' data:; frame-ancestors 'none'; form-action 'self'; base-uri 'none'",
            }
        )
        if provider:
            # no-referrer on the form document makes Chromium submit Origin: null.
            # Suppress referrers on the redirect endpoints that carry OAuth state.
            if path in ("/auth/start", "/auth/callback"):
                response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["Strict-Transport-Security"] = "max-age=86400"
            if path in ("/login", "/auth/start"):
                response.headers["Content-Security-Policy"] = response.headers[
                    "Content-Security-Policy"
                ].replace("form-action 'self';", "form-action 'self' https://accounts.google.com;")
        return response

    def page(request, tpl, **kwargs):
        with store.sessions() as s:
            ctx = {
                "unread": views.unread(s, request.state.owner) if request.state.owner else 0,
                "members": members,
                "beta": store.external,
                "signed_in": bool(request.state.owner),
                "handle": account.label
                if members
                and request.state.owner
                and (account := s.get(Workspace, request.state.owner))
                else None,
                "worker": views.registry_status(s, time.time()),
                "path": request.url.path,
            }
        return HTMLResponse(templates.get_template(tpl + ".html").render(**ctx, **kwargs))

    async def handle_error(request, exc):
        status = 409 if isinstance(exc, Conflict) else 404 if isinstance(exc, LookupError) else 422
        msg = "Mission or record not found" if status == 404 else str(exc)
        if request.url.path.startswith(("/v1/", "/api/")):
            return problem(msg, status)
        return HTMLResponse(
            templates.get_template("error.html").render(message=msg), status_code=status
        )

    for err in (ValueError, Conflict, LookupError):
        app.add_exception_handler(err, handle_error)

    @app.get("/favicon.ico")
    def favicon():
        return RedirectResponse("/static/mark.svg")

    @app.get("/status")
    def status(request: Request):
        now = time.time()
        with store.sessions() as s:
            peer = s.get(Registry, "pypi")
            report = {
                "heartbeat": peer.heartbeat or None,
                "checked": now,
                "retry": peer.not_before if peer.not_before > now + 2 else None,
                "signal": views.registry_status(s, now),
            }
            if not members:
                from app.ops import metrics

                report["local"] = metrics(s, now)
                report["schedule"] = views.scheduled_projects(s, now)
                report["hours"] = views.request_history(s, now)
                report["peak"] = max(1, max(h["total"] for h in report["hours"]))
        return page(request, "status", report=report)

    @app.get("/privacy")
    def privacy(request: Request):
        return page(request, "privacy")

    @app.get("/health")
    def health():
        with store.sessions() as s:
            return {"worker": views.registry_status(s, time.time()), "database": "online"}

    @app.get("/")
    @app.get("/demo")
    def spider(request: Request, mission: str | None = None):
        text = (ROOT / "Kestrel.html").read_text(encoding="utf-8")
        if request.url.path == "/demo":
            return HTMLResponse(text)
        with store.sessions() as s:
            flag = 'data-worker="local" data-watch="1"'
            if mission:
                m = owned(s, request.state.owner, mission)
                if m.paused:
                    return RedirectResponse("/missions/" + m.id, 303)
                r = revision(s, m)
                latest = views.events(s, r, limit=1)
                cursor = latest[0]["id"] if latest else 0
                flag += f' data-revision="{r.ordinal}" data-cursor="{cursor}"'
                # Only validated project identifiers and target codes enter markup.
                flag += f' data-mission="{m.id}" data-target="{r.target}" data-projects="{",".join(r.rules)}"'
            count = views.unread(s, request.state.owner)
        text = text.replace('<html lang="en">', f'<html lang="en" {flag}>', 1)
        text = text.replace(
            "<!--watch-nav-->",
            templates.get_template("network_nav.html").render(unread=count, mission=mission),
        )
        return HTMLResponse(text)

    @app.post("/api/scan/{name}/{target}")
    async def scan(request: Request, name: str, target: str):
        if name not in PROJECTS or target not in TARGETS:
            raise LookupError()
        mission = request.query_params.get("mission")
        rule = ""
        with store.write() as s:
            if mission:
                m = owned(s, request.state.owner, mission)
                r = revision(s, m)
                expected = integer(request.query_params.get("revision"), r.ordinal)
                if expected != r.ordinal or r.target != target or name not in r.rules:
                    raise Conflict("Reload the updated mission")
                if m.paused:
                    raise Conflict("Resume the saved mission first")
                rule = r.rules[name]
            p = s.get(Project, name)
            old = p.latest
            queue(p, time.time(), manual=True)
        for _ in range(90):
            with store.sessions() as s:
                p = s.get(Project, name)
                if (
                    members
                    and auth.identify(s, request.cookies.get(cookie), time.time())
                    != request.state.owner
                ):
                    return problem("Session ended", 401)
                if mission:
                    current = owned(s, request.state.owner, mission)
                    if current.paused or current.revision != r.ordinal:
                        raise Conflict("Reload the updated mission")
                now = time.time()
                if p.disabled or p.backoff > now:
                    return scan_unavailable(p, s.get(Registry, "pypi"), now)
                if p.latest and time.time() - p.last_good < FRESH and not p.last_error:
                    e = evidence(p, unpack(p), target, rule)
                    if e["status"] == "unknown":
                        return problem(e["reason"], 502)
                    status = "cache" if old == p.latest else str(s.get(Observation, p.latest).status)
                    return dict(e, checked=views.iso(p.last_good), source=status)
                if s.get(Registry, "pypi").stopped:
                    return problem("Checks suspended", 503)
            await asyncio.sleep(0.2)
        return problem("Still queued. Check the worker.", 503)

    @app.get("/missions")
    @app.get("/v1/missions")
    def index(request: Request, archived: bool = False):
        with store.sessions() as s:
            rows = views.listing(s, request.state.owner, time.time(), archived)
        if request.url.path.startswith("/v1/"):
            return rows
        return page(request, "index", rows=rows, archived=archived)

    @app.get("/missions/new")
    @app.get("/missions/{key}/edit")
    def builder(
        request: Request,
        key: str | None = None,
        project: str = "",
        target: str = DEFAULT,
        clone: str = "",
        fork: str = "",
        compare_to: str = "",
        isolate: str = "",
        strategy: str = "",
        rev: int | None = None,
        observation: int | None = None,
    ):
        if target not in TARGETS:
            raise ValueError("Unsupported target")
        data = {
            "name": "",
            "rules": {n: "" for n in project.split(",") if n in PROJECTS},
            "target": target,
            "cadence": 21600,
        }
        if isolate:
            if key or clone or fork or compare_to:
                raise ValueError("Use one copy source")
            with store.sessions() as s:
                original = owned(s, request.state.owner, isolate)
                record = views.detail(s, original, time.time())
                data = answers.draft(record, project, strategy, rev, observation)
        elif strategy or observation is not None:
            raise ValueError("Select a saved blocker first")
        if fork:
            if key or clone:
                raise ValueError("Use one copy source")
            with store.sessions() as s:
                data = rules_for_fork(s, fork)
        if key or clone:
            with store.sessions() as s:
                data = views.summary(s, owned(s, request.state.owner, key or clone), time.time())
                if clone:
                    data["name"] = (data["name"] + " copy")[:48]
                    if compare_to:
                        if compare_to not in TARGETS:
                            raise ValueError("Unsupported target")
                        data["target"] = compare_to
        return page(request, "builder", record=data, key=key, request_id=str(uuid4()), isolated=isolate)

    @app.get("/missions/{key}/compare")
    @app.get("/v1/missions/{key}/compare")
    def comparison(request: Request, key: str):
        with store.sessions() as s:
            result = views.compare(s, owned(s, request.state.owner, key), time.time())
        if request.url.path.startswith("/v1/"):
            return result
        return page(request, "compare", comparison=result)

    @app.get("/missions/{key}/report")
    def report(request: Request, key: str):
        with store.sessions() as s:
            matrix = views.compare(s, owned(s, request.state.owner, key), time.time())
        # Only the names of approved packages, explicit rules and public evidence
        # are rendered. No mission identifier, private title, user or activity.
        html = templates.get_template("report.html").render(
            rows=matrix["rows"], totals=matrix["totals"], generated=time.time()
        )
        return HTMLResponse(
            html, headers={"Content-Disposition": 'attachment; filename="ryvex-wheels.html"'}
        )

    @app.post("/v1/previews")
    async def preview(request: Request):
        plan = Plan.parse(await payload(request))
        with store.sessions() as s:
            return prepare(s, plan, time.time())

    @app.post("/missions")
    @app.post("/missions/{key}/revisions")
    @app.post("/v1/missions")
    @app.post("/v1/missions/{key}/revisions")
    async def create(request: Request, key: str | None = None):
        data = await payload(request)
        plan = Plan.parse(data)
        request_id = request.headers.get("idempotency-key") or data.get("request_id") or str(uuid4())
        if not isinstance(request_id, str) or len(request_id) > 64 or not request_id.isprintable():
            raise ValueError("Invalid submission key")
        with store.write() as s:
            m = save(
                s,
                request.state.owner,
                plan,
                time.time(),
                request_id,
                key,
                integer(data.get("revision")),
            )
            result = views.summary(s, m, time.time())
        if request.url.path.startswith("/v1/"):
            return result
        return RedirectResponse(f"/missions/{m.id}", 303)

    @app.get("/missions/{key}")
    @app.get("/v1/missions/{key}")
    def profile(request: Request, key: str, rev: int | None = None, ask: str | None = None):
        rev = integer(rev)
        with store.sessions() as s:
            m = owned(s, request.state.owner, key)
            now = time.time()
            info = views.detail(s, m, now, rev)
            reply = answers.answer(s, m, info, ask, now) if ask is not None else None
            if reply and request.url.path.startswith("/v1/"):
                return reply
            r = revision(s, m, rev)
            changes = views.history(s, r)
            log = views.events(s, r, limit=30)
        if request.url.path.startswith("/v1/"):
            return dict(info, history=changes, events=log)
        return page(
            request,
            "profile",
            record=info,
            history=changes,
            events=log,
            questions=answers.QUESTIONS,
            reply=reply,
        )

    @app.post("/missions/{key}/{action}")
    @app.post("/v1/missions/{key}/{action}")
    def command(request: Request, key: str, action: str):
        with store.write() as s:
            m = owned(s, request.state.owner, key, archived=action == "restore")
            queued = control(s, m, action, time.time())
        if request.url.path.startswith("/v1/"):
            return {"id": m.id, "queued": queued, "paused": m.paused, "archived": m.archived}
        return RedirectResponse("/missions" if m.archived else "/missions/" + m.id, 303)

    @app.get("/v1/missions/{key}/activity")
    def activity(request: Request, key: str, after: int):
        """One bounded page for clients without a working event stream."""
        with store.sessions() as s:
            m = owned(s, request.state.owner, key)
            if m.paused or m.revision != integer(request.query_params.get("revision")):
                raise Conflict("Reload the updated mission")
            events = views.events(s, revision(s, m), after=integer(after), limit=41)
            return {"events": events[:40], "more": len(events) > 40}

    @app.get("/v1/missions/{key}/events")
    def stream(request: Request, key: str, after: int = 0):
        owner = request.state.owner
        cursor = integer(request.headers.get("last-event-id"), integer(after))
        with store.sessions() as s:
            ordinal = integer(request.query_params.get("revision"), owned(s, owner, key).revision)

        def read_batch(position):
            # Keep blocking SQL away from the event loop. The threadpool carries
            # the request's session context into each short-lived transaction.
            with store.sessions() as s:
                try:
                    if members and auth.identify(s, request.cookies.get(cookie), time.time()) != owner:
                        return None
                    m = owned(s, owner, key)
                    if m.revision != ordinal:
                        return None
                    return views.events(s, revision(s, m), after=position)
                except LookupError:
                    return None

        async def feed():
            nonlocal cursor
            for i in range(300):
                try:
                    batch = await run_in_threadpool(read_batch, cursor)
                except (OperationalError, PoolTimeout):
                    # End cleanly. EventSource will retry from Last-Event-ID.
                    return
                if batch is None:
                    yield "event: reset\ndata: {}\n\n"
                    break
                for event in batch:
                    cursor = event["id"]
                    yield f"id: {cursor}\ndata: {json.dumps(event)}\n\n"
                if i % 15 == 0:
                    yield ": keepalive\n\n"
                await asyncio.sleep(1)

        return StreamingResponse(
            feed(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
        )

    # A replay is fixed and isolated. Keep it off the live scheduler.
    cached_replay = lru_cache(maxsize=1)(replay)

    @app.get("/replay")
    def demonstration(request: Request):
        return page(request, "replay", report=cached_replay())

    @app.get("/inbox")
    @app.get("/v1/me/inbox")
    def mailbox(request: Request, before: int = 0):
        before = integer(before)
        with store.sessions() as s:
            rows = views.inbox(s, request.state.owner, before, 101)
        if request.url.path.startswith("/v1/"):
            return rows[:100]
        return page(
            request,
            "inbox",
            rows=rows[:100],
            before=before,
            older=rows[99]["id"] if len(rows) > 100 else None,
            decisions=outcomes.DECISIONS,
        )

    @app.post("/inbox/{key}/decision")
    async def decision(request: Request, key: int, before: int = 0):
        before = integer(before)
        data = await payload(request)
        with store.write() as s:
            outcomes.respond(s, request.state.owner, integer(key), data.get("choice"), time.time())
        return RedirectResponse(
            ("/inbox?before=" + str(before) if before else "/inbox") + "#notice-" + str(key), 303
        )

    @app.post("/inbox/{key}/read")
    def mark_read(request: Request, key: int, before: int = 0):
        before = integer(before)
        key = integer(key)
        with store.write() as s:
            note = s.get(Notice, key)
            if not note or note.owner != request.state.owner:
                raise LookupError()
            note.seen = time.time()
        return RedirectResponse("/inbox?before=" + str(before) if before else "/inbox", 303)

    install_routes(app, store, page, payload, integer, members, cookie)
    if members:
        from .account import register_account

        register_account(app, store, page, payload, cookie)
    if provider:
        from .oidc import register

        register(app, store, provider, page, payload)
        app.router.redirect_slashes = False
    return app
