"""Seed and inspect one synthetic lab store from inside either release being compared.

Runs as `python -c SOURCE PHASE` from a release directory with JSON on stdin. It uses only
modules that exist in both releases, so the same checks work before and after an upgrade.
"""

import asyncio
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from sqlalchemy import MetaData, func, select, text
from sqlalchemy.exc import ProgrammingError

import app as package
from app.db.models import Change, Follow, Identity, Member, Mission, Notice, Observation, Publication
from app.db.session import Store
from app.domain import accounts, community, members, outcomes, trust
from app.domain.catalog import DEFAULT, Plan
from app.domain.missions import save
from app.jobs.worker import claim, finish
from app.sources.pypi import Reply, normalize

PEOPLE = ("curator", "reader", "muted", "stranger")
WHEEL = "numpy-1.0-py3-none-any.whl"
LISTING = "Approved lab watch"
# Rows that a backup must drop or reset, and the two additions made by revision 009.
VOLATILE = {"credentials", "login_flows", "request_windows", "alembic_version", "corrections"}
RESET = {"registry": {"heartbeat"}, "projects": {"lease", "token"}, "notices": {"corrected"}}


def require(valid, message):
    if not valid:
        raise RuntimeError(message)


def reply(filename, serial):
    row = {"filename": filename, "yanked": False, "upload-time": "2026-12-19T00:00:00Z"}
    data = {"meta": {"_last-serial": serial}, "name": "numpy", "files": [row]}
    return Reply(200, f"e{serial}", normalize("numpy", data))


def session_kind(state):
    """The hosted beta accepts only its own session type."""
    return "beta" if state.get("beta") else "session"


def seed(store, state):
    """Baseline, new match and confirmation. The follower's alert mixes private and shared items."""
    now = state["now"]
    start = now - 24000
    with store.write() as s:
        require(
            not s.scalar(select(func.count()).select_from(Member))
            and not s.scalar(select(func.count()).select_from(Observation)),
            "Refusing to seed a store that already has members or observations",
        )
        who = {}
        for handle in PEOPLE:
            members.issue(s, handle, start)
            s.flush()
            trust.verify(s, handle, True)
            who[handle] = s.get(Member, handle).workspace
            s.add(Identity(workspace=who[handle], subject=hashlib.sha256(handle.encode()).hexdigest()))

        def watch(handle, name, rule=""):
            return save(s, who[handle], Plan(name, DEFAULT, {"numpy": rule}), start, name)

        source = watch("curator", "Curator private")
        watch("reader", "Reader private")
        watch("stranger", "Stranger private", "==9.9")
        listing = community.submission(s, who["curator"], source.id, LISTING, 1, start)
        community.decide(s, listing.id, "approve", start)
        for handle in ("reader", "muted"):
            community.subscribe(s, who[handle], listing.id, "follow", start)
        key = listing.id
    for at, answer in (
        (start, reply("numpy-1.0.tar.gz", 1)),
        (start + 21600, reply(WHEEL, 2)),
        (start + 23400, Reply(304, "e2", None)),
    ):
        job = claim(store, at)
        require(job and finish(store, job, at, reply=answer), "Scripted check was not accepted")
    with store.write() as s:
        reference = trust.card(s, community.listed(s, key), who["reader"])["changes"][0]["reference"]
        trust.respond(s, key, reference, who["reader"], "wrong", start + 23500)
        community.subscribe(s, who["muted"], key, "mute", start + 23500)
        note = s.scalar(select(Notice).filter_by(owner=who["reader"]))
        require(len(note.items) == 2, "Expected one alert with a private and a shared item")
        note.seen = start + 23500
        private = s.scalar(select(Mission.id).filter_by(owner=who["reader"], name="Reader private"))
        outcomes.respond(s, who["reader"], note.id, "retry", start + 23600)
        (report,) = trust.reports(s)
        tokens = {
            handle: members.mint(s, owner, session_kind(state), now + members.SESSION_TTL)
            for handle, owner in who.items()
        }
        return {
            "people": who,
            "listing": key,
            "response": report["response"],
            "alert": note.id,
            "mission": private,
            "tokens": tokens,
        }


def snapshot(store, state):
    """Hash every surviving row, so that a comparison covers tables nobody thought to list."""
    meta = MetaData()
    meta.reflect(store.engine)
    result = {}
    with store.engine.connect() as conn:
        version = conn.scalar(text("SELECT version_num FROM alembic_version"))
        for name, table in meta.tables.items():
            if name in VOLATILE:
                continue
            columns = [c for c in table.columns if c.name not in RESET.get(name, ())]
            rows = sorted(
                json.dumps(list(row), sort_keys=True, default=repr)
                for row in conn.execute(select(*columns))
            )
            result[name] = [len(rows), hashlib.sha256("\n".join(rows).encode()).hexdigest()]
        extra = {"corrections": 0, "corrected": 0}
        if "corrections" in meta.tables:
            notices = meta.tables["notices"]
            extra = {
                "corrections": conn.scalar(
                    select(func.count()).select_from(meta.tables["corrections"])
                ),
                "corrected": conn.scalar(select(func.count()).where(notices.c.corrected.is_not(None))),
            }
        credentials = conn.scalar(select(func.count()).select_from(meta.tables["credentials"]))
    return {"schema": version, "tables": result, "credentials": credentials, **extra}


def view(store, state):
    """Read each member's inbox and evidence report through that release's own HTTP routes."""
    origin = os.environ.get("RYVEX_ORIGIN")
    if origin:
        # Inside the beta web container. Use its listener, restricted role and cookie name.
        target = {
            "base_url": "http://127.0.0.1:8182",
            "headers": {"Host": urlsplit(origin).netloc},
            "trust_env": False,
        }
        cookie = "__Host-ryvex"
    else:
        from app.web.server import create_app

        target = {
            "base_url": "http://127.0.0.1:8180",
            "transport": httpx.ASGITransport(app=create_app(store, members=True)),
        }
        cookie = "ryvex_8180"

    async def read():
        result = {}
        for handle, token in {**state["tokens"], "anonymous": "x" * 43}.items():
            async with httpx.AsyncClient(**target) as client:
                client.headers["Cookie"] = f"{cookie}={token}"
                box = await client.get("/v1/me/inbox")
                row = {"status": box.status_code, "inbox": box.json() if box.status_code == 200 else []}
                page = await client.get("/inbox")
                row["page"] = page.status_code
                row["title_visible"] = LISTING in page.text
                # One private report, requested by everyone. Only its owner may open it.
                report = await client.get(f"/missions/{state['mission']}/report")
                row["report"] = report.status_code
                row["evidence_visible"] = report.status_code == 200 and WHEEL in report.text
                result[handle] = row
        return result

    return asyncio.run(read())


def roles(store, state):
    """Run with a runtime login. Neither may touch the ledger or read other members' notices."""
    from app.db.access import verify_web, verify_worker

    user = store.engine.url.username
    require(user in ("ryvex_web", "ryvex_worker"), "Expected a runtime login")
    web = user == "ryvex_web"
    limited = Store(restricted=True, external=True) if web else Store(scheduler=True)
    try:
        (verify_web if web else verify_worker)(limited)
        refused = []
        for name, statement in {
            "read ledger": "SELECT 1 FROM public.corrections",
            "add ledger entry": "INSERT INTO public.corrections SELECT * FROM public.corrections",
            "edit ledger": "UPDATE public.corrections SET sent=0",
            "delete ledger": "DELETE FROM public.corrections",
            "read credentials": "SELECT 1 FROM public.credentials",
            "read identities": "SELECT 1 FROM public.identities",
        }.items():
            try:
                with limited.engine.begin() as conn:
                    conn.execute(text(statement))
            except ProgrammingError as exc:
                require(exc.orig.sqlstate == "42501", f"Unexpected error for {name}")
                refused.append(name)
        require(len(refused) == 6, f"{user} was only refused {refused}")
        visible = {}
        if web:
            count = text("SELECT count(*), count(DISTINCT owner) FROM public.notices")
            for handle, token in {**state["tokens"], "anonymous": "x" * 43}.items():
                with limited.identity(members.digest(token)), limited.sessions() as s:
                    visible[handle] = list(s.execute(count).one())
        return {"role": user, "refused": refused, "visible": visible}
    finally:
        limited.engine.dispose()


def ledger(store, state):
    """Facts behind a correction. Requires revision 009."""
    from app.domain import corrections

    with store.sessions() as s:
        pub = s.get(Publication, state["listing"])
        return {
            "history": corrections.history(s),
            "listing": pub and pub.state,
            "monitor_archived": pub and s.get(Mission, pub.monitor).archived,
            "follows": s.scalar(select(func.count()).select_from(Follow)),
            "confirmed": s.scalar(select(func.count()).select_from(Change).filter_by(kind="confirmed")),
            "notices": {
                handle: s.scalar(
                    select(func.count()).select_from(Notice).filter_by(owner=owner, kind="correction")
                )
                for handle, owner in state["people"].items()
            },
        }


def mint(store, state):
    """Restores drop every session. Issue new synthetic ones to read the recovered inboxes."""
    now = time.time()
    with store.write() as s:
        return {
            handle: members.mint(s, owner, session_kind(state), now + members.SESSION_TTL)
            for handle, owner in state["people"].items()
            if s.get(Member, handle)
        }


def erase(store, state):
    """Request one member's deletion as that member. A running scheduler purges a beta request."""
    handle = state["erase"]
    token, owner, now = state["tokens"][handle], state["people"][handle], time.time()
    beta = bool(os.environ.get("RYVEX_ORIGIN"))
    acting = Store(restricted=True, external=True) if beta else store
    try:
        with acting.identity(members.digest(token) if beta else None), acting.write() as s:
            accounts.request_erasure(s, token, owner, handle, now)
    finally:
        if beta:
            acting.engine.dispose()
    if not beta:
        require(accounts.purge_next(store), "Expected one queued deletion")
    return {"requested": handle}


PHASES = {f.__name__: f for f in (seed, snapshot, view, roles, ledger, mint, erase)}


def main():
    require(os.environ.get("RYVEX_DATABASE_URL"), "Set RYVEX_DATABASE_URL to the disposable lab store")
    require(
        Path(package.__file__).resolve().parents[1] == Path.cwd().resolve(),
        "Run from the release directory under test",
    )
    store = Store()
    try:
        print(json.dumps(PHASES[sys.argv[1]](store, json.load(sys.stdin))))
    finally:
        store.engine.dispose()


if __name__ == "__main__":
    main()
