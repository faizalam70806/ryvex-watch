import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.db.access import provision, verify_web
from app.db.session import Store
from app.domain.catalog import DEFAULT, Plan
from app.domain.missions import save
from app.sources.pypi import Reply, normalize


@pytest.fixture
def store(tmp_path):
    url = os.getenv("RYVEX_TEST_DB")
    if url:
        # Each run receives an isolated PostgreSQL schema, including Alembic.

        schema = "ryvex_test_" + uuid4().hex
        db = create_engine(url)
        with db.begin() as c:
            c.execute(text("CREATE SCHEMA " + schema))
        url += "?options=-csearch_path%3D" + schema
    store = Store(url or "sqlite:///" + str(tmp_path / "watch.sqlite3"))
    store.setup()
    yield store
    store.engine.dispose()
    if url:
        with db.begin() as c:
            c.execute(text("DROP SCHEMA " + schema + " CASCADE"))
        db.dispose()


@pytest.fixture
def mission(store):
    def create(rules=None, target=DEFAULT, name="First patrol", now=100, owner="local", key=None):
        with store.write() as s:
            return save(s, owner, Plan(name, target, rules or {"numpy": ""}), now, key or name)

    return create


def doc(*rows, serial=1, name="numpy"):
    files = []
    for row in rows:
        attrs = {}
        if isinstance(row, tuple):
            row, attrs = row
        files.append(
            {
                "filename": name + "-" + row,
                "yanked": False,
                "upload-time": "2026-12-19T00:00:00Z",
                **attrs,
            }
        )
    return {"meta": {"_last-serial": serial}, "name": name, "files": files}


def result(*rows, serial=1, name="numpy"):
    return Reply(200, "etag" + str(serial), normalize(name, doc(*rows, serial=serial, name=name)))


@pytest.fixture
def local_member_store(tmp_path):
    store = Store("sqlite:///" + str(tmp_path / "members.sqlite3"))
    store.setup()
    try:
        yield store
    finally:
        store.engine.dispose()


@pytest.fixture
def pair():
    if not os.environ.get("RYVEX_TEST_ADMIN_DB"):
        pytest.skip("needs disposable PostgreSQL pilot roles")
    url = make_url(os.environ["RYVEX_TEST_ADMIN_DB"])
    if url.host is not None or url.query or url.password or not os.getenv("PGHOST", "").startswith("/"):
        pytest.fail("Use a local disposable socket cluster via PGHOST without URL options or passwords")
    control_db = create_engine(url, isolation_level="AUTOCOMMIT")
    name = "ryvex_policy_test_" + uuid4().hex
    with control_db.connect() as admin:
        admin.exec_driver_sql("CREATE DATABASE " + name)
    engines = []
    try:
        target = url.set(database=name)
        bootstrap = create_engine(target)
        engines.append(bootstrap)
        with bootstrap.begin() as c:
            c.exec_driver_sql("GRANT USAGE,CREATE ON SCHEMA public TO ryvex_app")
            c.exec_driver_sql("GRANT USAGE ON SCHEMA public TO ryvex_web,ryvex_worker")

        def connection(login):
            return target.set(username=login).render_as_string()

        owner = Store(connection("ryvex_app"))
        web = Store(connection("ryvex_web"), restricted=True)
        engines.extend([owner.engine, web.engine])
        owner.setup()
        provision(owner)
        verify_web(web)
        yield owner, web
    finally:
        for engine in engines:
            engine.dispose()
        with control_db.connect() as admin:
            admin.exec_driver_sql("DROP DATABASE " + name)
        control_db.dispose()


@pytest.fixture
def scheduler(pair):
    from app.db.access import verify_worker

    owner, _ = pair
    url = owner.engine.url.set(username="ryvex_worker")
    worker = Store(url.render_as_string(), scheduler=True)
    try:
        verify_worker(worker)
        yield worker
    finally:
        worker.engine.dispose()


@pytest.fixture
def beta(pair):
    from test_beta import FakeGoogle

    from app.web.server import create_app

    owner, pilot = pair
    beta = Store(pilot.engine.url.render_as_string(hide_password=False), restricted=True, external=True)
    google = FakeGoogle()
    app = create_app(beta, members=True, provider=google.provider)
    try:
        yield owner, beta, google, app
    finally:
        beta.engine.dispose()
