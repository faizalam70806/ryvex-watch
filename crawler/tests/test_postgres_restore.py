"""Exercise the documented recovery path using only synthetic, disposable pilot databases."""

import os
import shutil
import subprocess
import time
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url

from app.db.access import provision, verify_web, verify_worker
from app.db.models import Credential, Identity, LoginFlow, Member, Mission, Notice, RequestWindow
from app.db.session import Store
from app.domain import members
from app.domain.catalog import DEFAULT, Plan
from app.domain.missions import save


def test_pilot_restore_preserves_rules_and_excludes_access(pair, tmp_path):
    if not all(shutil.which(tool) for tool in ("pg_dump", "pg_restore")):
        pytest.skip("needs PostgreSQL client utilities")
    original, _ = pair
    now = time.time()
    with original.write() as s:
        members.issue(s, "restore-test", now, invitation=True)
        member = s.get(Member, "restore-test")
        key = member.workspace
        s.get(Identity, key).subject = "a" * 64
        members.mint(s, key, "beta", now + 3600)
        s.add(LoginFlow(state="s" * 64, browser="b" * 64, nonce="n" * 43, expires=now + 120))
        s.add(RequestWindow(scope=key, action="write", hits=[now], updated=now))
        s.add(
            Notice(
                owner=key,
                created=now,
                dedupe="synthetic",
                kind="ready",
                items=[],
                decision="defer",
                decided=now,
            )
        )
        save(s, key, Plan("Synthetic project", DEFAULT, {"numpy": ">=1"}), now, "restore")
    database = original.engine.url.database
    assert database.startswith("ryvex_policy_test_")
    backup = tmp_path / "pilot.dump"
    subprocess.run(
        [
            "pg_dump",
            "--format=custom",
            "--no-acl",
            "--no-owner",
            "-U",
            "ryvex_app",
            "--exclude-table-data=public.credentials",
            "--exclude-table-data=public.login_flows",
            "--exclude-table-data=public.request_windows",
            "-f",
            str(backup),
            database,
        ],
        check=True,
    )

    admin = make_url(os.environ["RYVEX_TEST_ADMIN_DB"])
    name = "ryvex_restore_test_" + uuid4().hex
    db = create_engine(admin, isolation_level="AUTOCOMMIT")
    with db.connect() as c:
        c.exec_driver_sql("CREATE DATABASE " + name)
    target = admin.set(database=name)
    init = create_engine(target)
    owner = Store(target.set(username="ryvex_app").render_as_string())
    worker = Store(target.set(username="ryvex_worker").render_as_string(), scheduler=True)
    web = Store(target.set(username="ryvex_web").render_as_string(), restricted=True, external=True)
    try:
        with init.begin() as c:
            c.exec_driver_sql("GRANT USAGE,CREATE ON SCHEMA public TO ryvex_app")
            c.exec_driver_sql("GRANT USAGE ON SCHEMA public TO ryvex_web,ryvex_worker")
        subprocess.run(
            [
                "pg_restore",
                "--exit-on-error",
                "--no-owner",
                "--no-acl",
                "--single-transaction",
                "-U",
                "ryvex_app",
                "-d",
                name,
                str(backup),
            ],
            check=True,
        )
        owner.setup()
        provision(owner)
        verify_worker(worker)
        verify_web(web)
        with owner.sessions() as s:
            assert s.scalar(select(Identity.workspace)) == key
            assert s.scalar(select(Mission.name)) == "Synthetic project"
            assert s.scalar(select(Notice.decision)) == "defer"
            for model in (Credential, LoginFlow, RequestWindow):
                assert not s.scalar(select(model))
        with web.sessions() as s:
            assert not s.scalar(select(Mission))
            assert s.scalar(text("SELECT public.ryvex_actor()")) is None
        with owner.write() as s:
            fresh = members.mint(s, key, "beta", now + 3600)
        with web.identity(members.digest(fresh)), web.sessions() as s:
            assert s.scalar(select(Mission.owner)) == key
    finally:
        for engine in [owner.engine, web.engine, worker.engine, init]:
            engine.dispose()
        with db.connect() as c:
            c.exec_driver_sql("DROP DATABASE " + name)
        db.dispose()
