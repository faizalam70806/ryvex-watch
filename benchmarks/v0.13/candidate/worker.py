"""Durable, time-limited claims. All I/O happens outside database transactions."""

import json
import logging
import time
import zlib
from dataclasses import dataclass

import httpx
from app.db.models import Observation, Project, Registry, Revision, uid
from app.domain.accounts import purge_next
from app.domain.missions import (
    apply,
    demand,
    emit,
    evidence,
    finalize,
    later,
    subscribers,
    unpack,
)
from app.sources.pypi import SourceError, fetch
from sqlalchemy import or_, select

LEASE = 75
RETRIES = (60, 300, 1800, 7200)
logger = logging.getLogger("ryvex.worker")


@dataclass(frozen=True)
class Claim:
    project: str
    token: str
    etag: str | None
    started: float


def claim(store, now):
    with store.write() as s:
        registry = s.get(Registry, "pypi")
        if registry.heartbeat < now - 10:
            registry.heartbeat = now
        if registry.stopped or registry.not_before > now:
            return
        p = s.scalar(
            select(Project)
            .where(
                Project.disabled.is_(False),
                Project.due <= now,
                Project.backoff <= now,
                or_(Project.lease.is_(None), Project.lease <= now),
            )
            .order_by(Project.due, Project.name)
            .limit(1)
        )
        if not p:
            return
        p.token = uid()
        p.lease = now + LEASE
        registry.not_before = now + 1
        for r in s.scalars(demand(p.name, Revision)):
            emit(s, r, now, "scan", f"Checking {p.name} on PyPI", p.name)
        return Claim(p.name, p.token, p.etag, now)


def finish(store, job, now, reply=None, error=None):
    with store.write() as s:
        p = s.get(Project, job.project)
        if p.token != job.token or not p.lease or p.lease <= now:
            return False
        registry = s.get(Registry, "pypi")
        p.token = p.lease = None
        p.manual_due = None
        if reply:
            if reply.code == 304 and p.payload is None:
                error = SourceError("Missing baseline on revalidation")
            elif (
                reply.code == 200
                and p.serial is not None
                and reply.facts["serial"] < p.serial
            ):
                error = SourceError("Registry snapshot older than prior observation")
        obs = Observation(
            project=p.name,
            checked=now,
            claim=job.token,
            latency_ms=max(0, round((now - job.started) * 1000)),
            status=error.code if error else reply.code,
        )
        s.add(obs)
        if error:
            obs.error = p.last_error = str(error)[:160]
            p.attempts += 1
            p.disabled = p.attempts > len(RETRIES) or error.code in (
                401,
                403,
                404,
                410,
                451,
            )
            if error.code in (403, 429, 503) or error.retry:
                registry.not_before = max(
                    registry.not_before, now + max(error.retry, 60)
                )
            p.backoff = now + max(
                error.retry, RETRIES[min(p.attempts - 1, len(RETRIES) - 1)]
            )
            for req, r, _ in subscribers(s, p.name):
                req.error = p.last_error
                req.pending = req.confirm_at = None
                emit(s, r, now, "error", f"{p.name} · {p.last_error}", p.name)
            return True
        facts = reply.facts if reply.code == 200 else unpack(p)
        if reply.code == 200:
            p.payload = zlib.compress(
                json.dumps(facts, separators=(",", ":")).encode(), 3
            )
        obs.serial = p.serial = facts["serial"]
        p.last_good = now
        p.etag = reply.etag
        p.attempts = p.backoff = 0
        p.last_error = None
        s.flush()
        p.latest = obs.id
        grouped = {}
        transitions = []
        for req, r, m in subscribers(s, p.name):
            key = (r.target, req.rule)
            if key not in grouped:
                grouped[key] = evidence(p, facts, *key)
            emit(
                s,
                r,
                now,
                "fetch",
                f"{p.name} · HTTP {reply.code} · {obs.latency_ms} ms",
                p.name,
            )
            apply(s, m, r, req, grouped[key], now, transitions)
        finalize(s, transitions, now)
        later(s, p, now)
        return True


def work_once(store, client):
    job = claim(store, time.time())
    if not job:
        return False
    try:
        reply = fetch(job.project, job.etag, client)
    except SourceError as exc:
        return finish(store, job, time.time(), error=exc)
    return finish(store, job, time.time(), reply=reply)


def run(store, stop):
    next_cleanup = 0
    with httpx.Client(trust_env=False) as client:
        while not stop.is_set():
            if time.monotonic() >= next_cleanup:
                next_cleanup = time.monotonic() + 15
                try:
                    if purge_next(store):
                        next_cleanup = time.monotonic() + 1
                except Exception:
                    logger.exception(
                        "Account cleanup deferred. Scheduling will continue."
                    )
            try:
                busy = work_once(store, client)
            except Exception:
                logger.exception("Worker failed. The claim will expire.")
                busy = False
            stop.wait(0.08 if busy else 0.65)


if __name__ == "__main__":
    import os
    import signal
    from threading import Event

    from app.db.access import verify_worker
    from app.db.session import Store

    worker = Store(
        scheduler=os.environ.get("RYVEX_DATABASE_URL", "").startswith("postgresql")
    )
    if worker.scheduler:
        verify_worker(worker)
    stop = Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    try:
        run(worker, stop)
    finally:
        worker.engine.dispose()
