"""Use only a disposable local key and isolated per-test PostgreSQL databases."""

import json
import os
import subprocess
import time
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url

from app.db.access import provision, verify_web, verify_worker
from app.db.models import (
    Credential,
    Follow,
    Identity,
    LoginFlow,
    Member,
    Mission,
    Notice,
    Project,
    Publication,
    Registry,
    RequestWindow,
)
from app.db.session import Store
from app.domain import accounts, community, members
from app.domain.catalog import DEFAULT, Plan
from app.domain.missions import save
from app.reconcile import load_private, reconcile, record, write_private
from app.recovery import backup, restore, validate_database


def test_restore_database_name_restricted(monkeypatch):
    monkeypatch.setenv("PGHOST", "/example")
    for name in (
        "ryvex",
        "ryvex_restore_",
        "postgres",
        "ryvex_restore_x dbname=postgres",
        "ryvex_restore_x;",
    ):
        with pytest.raises(ValueError):
            validate_database(name, restore=True)
    validate_database("ryvex_restore_rehearsal", restore=True)


@pytest.mark.skipif(os.getenv("RYVEX_EDGE_TEST") != "1", reason="run verify_postgres.py --staging")
def test_encrypted_beta_recovery(pair, scheduler, tmp_path):
    source, _ = pair
    database = source.engine.url.database
    when = time.time()
    with source.write() as s:
        members.issue(s, "beta-restore", when, invitation=True)
        uid = s.get(Member, "beta-restore").workspace
        s.get(Identity, uid).subject = "a" * 64
        session = members.mint(s, uid, "beta", when + 3600)
        s.add(LoginFlow(state="t" * 64, browser="v" * 64, nonce="n" * 43, expires=when + 120))
        s.add(RequestWindow(scope=uid, action="export", hits=[when], updated=when))
        s.add(
            Notice(
                owner=uid,
                kind="ready",
                items=[],
                dedupe="test",
                created=when,
                decision="retry",
                decided=when,
            )
        )
        save(s, uid, Plan("Private recovery", DEFAULT, {"numpy": ""}), when, "once")
        members.issue(s, "gone-after-backup", when, invitation=True)
        victim = s.get(Member, "gone-after-backup").workspace
        s.get(Identity, victim).subject = "b" * 64
        old_session = members.mint(s, victim, "beta", when + members.SESSION_TTL)
        watch = save(s, victim, Plan("Deleted private", DEFAULT, {"pandas": ""}), when, "once")
        copy = community.submission(s, victim, watch.id, "Published copy", 1, when)
        community.decide(s, copy.id, "approve", when)
        community.subscribe(s, uid, copy.id, "follow", when)
        project = s.get(Project, "numpy")
        project.token, project.lease = "old-lease", when + 75
        s.get(Registry, "pypi").heartbeat = when

    secret = tmp_path / "disposable.identity"
    archive = tmp_path / "snapshot.age"
    subprocess.run(["age-keygen", "-o", str(secret)], capture_output=True, check=True)
    recipient = subprocess.check_output(["age-keygen", "-y", str(secret)], text=True).strip()
    backup(database, recipient, archive)
    browser = Store(pair[1].engine.url.render_as_string(), restricted=True, external=True)
    try:
        with browser.identity(members.digest(old_session)), browser.write() as s:
            accounts.request_erasure(s, old_session, victim, "gone-after-backup", when + 1)
    finally:
        browser.engine.dispose()
    assert accounts.purge_next(scheduler)
    receipt = tmp_path / "post-deletion.age"
    assert record(database, receipt, recipient) == {"recorded": True}
    with pytest.raises(FileExistsError):
        record(database, receipt, recipient)
    assert uid.encode() not in receipt.read_bytes()
    later_state = json.loads(
        subprocess.check_output(["age", "--decrypt", "--identity", str(secret), str(receipt)])
    )
    assert later_state["database"] == database and later_state["captured"] >= when
    assert set(later_state["inventory"]["members"]) == {uid}
    assert not later_state["inventory"]["copies"]
    assert "beta-restore" not in json.dumps(later_state)
    assert archive.read_bytes().startswith(b"age-encryption.org/v1")
    assert not archive.stat().st_mode & 0o077
    with pytest.raises(FileExistsError):
        backup(database, recipient, archive)
    with pytest.raises(ValueError):
        restore(database, secret, archive)

    name = "ryvex_restore_test_" + uuid4().hex
    admin = make_url(os.environ["RYVEX_TEST_ADMIN_DB"])
    db = create_engine(admin, isolation_level="AUTOCOMMIT")
    target = admin.set(database=name)
    init = create_engine(target)
    owner = Store(target.set(username="ryvex_app").render_as_string())
    worker = Store(target.set(username="ryvex_worker").render_as_string(), scheduler=True)
    web = Store(target.set(username="ryvex_web").render_as_string(), restricted=True, external=True)
    with db.connect() as c:
        c.exec_driver_sql("CREATE DATABASE " + name)
    try:
        # Granting access before the hold is in place must fail.
        with pytest.raises(RuntimeError, match="isolated database"):
            restore(name, secret, archive)
        with db.connect() as c:
            c.exec_driver_sql(f"REVOKE ALL ON DATABASE {name} FROM PUBLIC")
            c.exec_driver_sql(f"GRANT CONNECT ON DATABASE {name} TO ryvex_app")
        with init.begin() as c:
            c.exec_driver_sql("GRANT USAGE,CREATE ON SCHEMA public TO ryvex_app")
        init.dispose()
        broken = tmp_path / "partial.age"
        broken.write_bytes(archive.read_bytes()[:-10])
        with pytest.raises(subprocess.CalledProcessError):
            restore(name, secret, broken)
        restore(name, secret, archive)
        with pytest.raises(RuntimeError, match="isolated database"):
            restore(name, secret, archive)
        owner.setup()
        provision(owner)
        with owner.sessions() as s:
            registry = s.get(Registry, "pypi")
            assert registry.stopped and registry.heartbeat == 0
            assert s.get(Identity, uid).disabled
            assert s.get(Project, "numpy").token is None and s.get(Project, "numpy").lease is None
            for model in (Credential, LoginFlow, RequestWindow):
                assert s.scalar(select(model)) is None
            assert s.scalar(select(Mission.name).filter_by(owner=uid)) == "Private recovery"
            assert s.get(Member, "gone-after-backup")
            assert s.scalar(select(Notice.decision)) == "retry"
        owner.engine.dispose()
        review = tmp_path / "offline.review.json"
        reconcile(name, review, "prepare")
        assert not review.stat().st_mode & 0o077
        for secret_text in ("gone-after-backup", "Private recovery", session, "a" * 64):
            assert secret_text not in review.read_text()
        with pytest.raises(ValueError, match="Review every"):
            reconcile(name, review, "preview")
        data = load_private(review)
        decisions = data["decisions"]
        decisions["members"] = {uid: "retain", victim: "erase"}
        decisions["watches"] = {
            key: ("pause" if info[0] == victim else "retain")
            for key, info in data["inventory"]["watches"].items()
        }
        decisions["copies"][copy.id] = "withdraw"
        decisions["follows"][uid + "/" + copy.id] = "remove"
        plan = tmp_path / "decided.review.json"
        write_private(plan, data)
        preview = reconcile(name, plan, "preview")
        assert preview["preview"]["members"]["erase"] == 1
        with pytest.raises(ValueError, match="confirm"):
            reconcile(name, plan, "apply", "wrong")
        assert reconcile(name, plan, "apply", preview["confirmation"])["access"] == "disabled"
        with pytest.raises(ValueError, match="inventory changed"):
            reconcile(name, plan, "apply", preview["confirmation"])
        with owner.sessions() as s:
            assert s.get(Member, "gone-after-backup") is None
            assert s.get(Identity, victim) is None
            assert s.get(Publication, copy.id) is None
            assert s.scalar(select(Follow)) is None
            assert list(s.scalars(select(Mission.name))) == ["Private recovery"]
            assert s.get(Identity, uid).disabled and s.get(Registry, "pypi").stopped
            assert s.scalar(select(Notice.decision)) == "retry"
            assert s.get(Project, "pandas").due is None
        owner.engine.dispose()
        with db.connect() as c:
            c.exec_driver_sql(f"GRANT CONNECT ON DATABASE {name} TO ryvex_web,ryvex_worker")
        with pytest.raises(RuntimeError, match="runtime connections blocked"):
            reconcile(name, plan, "preview")
        verify_worker(worker)
        verify_web(web)
        with web.identity(members.digest(session)), web.sessions() as s:
            assert s.scalar(select(Mission.id)) is None
        with source.sessions() as s:
            assert not s.get(Identity, uid).disabled
            assert not s.get(Registry, "pypi").stopped
    finally:
        for engine in (owner.engine, worker.engine, web.engine, init, db):
            engine.dispose()
        with db.connect() as c:
            c.exec_driver_sql("DROP DATABASE " + name)
        db.dispose()


@pytest.mark.skipif(os.getenv("RYVEX_EDGE_TEST") != "1", reason="needs age")
def test_partial_dump_is_never_published(tmp_path):
    import sys

    from app.db.archive import write_dump

    secret = tmp_path / "disposable.identity"
    subprocess.run(["age-keygen", "-o", str(secret)], capture_output=True, check=True)
    recipient = subprocess.check_output(["age-keygen", "-y", str(secret)], text=True).strip()
    archive = tmp_path / "partial.age"
    prefix = [sys.executable, "-c", "import sys;sys.stdout.buffer.write(b'PGDMP');sys.exit(4)"]
    with pytest.raises(RuntimeError, match="export failed"):
        write_dump("ryvex", recipient, archive, prefix=prefix)
    assert not archive.exists() and not list(tmp_path.glob("*.age"))
