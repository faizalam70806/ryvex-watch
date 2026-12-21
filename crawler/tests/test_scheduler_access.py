import time

import pytest
from conftest import result
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

from app.db.access import verify_worker
from app.db.models import (
    Credential,
    Erasure,
    Event,
    Feedback,
    Identity,
    LoginFlow,
    Member,
    Mission,
    Project,
    Registry,
    Workspace,
)
from app.db.session import Store
from app.domain import accounts, members
from app.domain.catalog import DEFAULT, Plan
from app.domain.missions import save
from app.jobs.worker import claim, finish
from app.sources.pypi import SourceError
from app.web.server import create_app


def test_worker_separation(pair, scheduler):
    owner, web = pair
    for model in [Credential, Erasure, Feedback, Identity, LoginFlow, Member, Workspace]:
        with pytest.raises(DBAPIError), scheduler.sessions() as s:
            s.scalar(select(model))
    for statement in [
        update(Registry).values(stopped=True),
        update(Mission).values(paused=True),
        select(Event.message),
        text("SELECT public.ryvex_actor()"),
    ]:
        with pytest.raises(DBAPIError), scheduler.write() as s:
            s.execute(statement)
    with pytest.raises(DBAPIError), web.sessions() as s:
        s.scalar(text("SELECT public.ryvex_purge_next()"))
    admin = Store(owner.engine.url.render_as_string(), scheduler=True)
    try:
        with pytest.raises(RuntimeError, match="elevated"):
            verify_worker(admin)
        with pytest.raises(RuntimeError, match="migrations"):
            scheduler.setup()
        with pytest.raises(RuntimeError, match="cannot serve"):
            create_app(scheduler)
    finally:
        admin.engine.dispose()


def test_worker_backoff_recovery_and_cleanup(pair, scheduler):
    owner, _ = pair
    now = time.time()
    with owner.write() as s:
        members.issue(s, "example", now)
        person = s.get(Member, "example")
        mission = save(s, person.workspace, Plan("Private", DEFAULT, {"numpy": ""}), now, "once")
    job = claim(scheduler, now)
    assert finish(scheduler, job, now + 1, error=SourceError("Temporary", 503))
    assert not claim(scheduler, now + 10)
    assert finish(scheduler, claim(scheduler, now + 70), now + 71, reply=result("1.0.tar.gz"))
    with owner.sessions() as s:
        assert not s.get(Project, "numpy").last_error
        assert "recover" in set(s.scalars(select(Event.kind)))
    assert not accounts.purge_next(scheduler)
    # A malformed queue entry cannot remove a live schedule.
    with owner.write() as s:
        s.add(Erasure(workspace=person.workspace, requested=now))
    with pytest.raises(DBAPIError):
        accounts.purge_next(scheduler)
    with owner.sessions() as s:
        assert s.get(Workspace, person.workspace) and s.get(Mission, mission.id)
