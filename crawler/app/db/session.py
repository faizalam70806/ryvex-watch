import os
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.orm import sessionmaker

from app.domain.catalog import PROJECTS

from .models import Base, Project, Registry, Workspace

ROOT = Path(__file__).resolve().parents[2]
LOCAL = "local"


class Store:
    def __init__(self, url=None, *, restricted=False, external=False, scheduler=False):
        if not url:
            url = os.environ.get("RYVEX_DATABASE_URL")
        if not url:
            folder = ROOT / "var"
            folder.mkdir(exist_ok=True, mode=0o700)
            url = "sqlite:///" + str(folder / "watch.sqlite3")
        self.sqlite = url.startswith("sqlite")
        self.restricted = restricted
        self.external = external
        self.scheduler = scheduler
        if scheduler and (restricted or self.sqlite):
            raise ValueError("Dedicated worker role requires a separate PostgreSQL connection")
        if external and not restricted:
            raise ValueError("External identity requires restricted PostgreSQL")
        if restricted and not url.startswith("postgresql+psycopg://"):
            raise ValueError("Restricted web connections require PostgreSQL and psycopg")
        self._identity = ContextVar("ryvex_session_digest", default="")
        self.engine = create_engine(
            url,
            pool_pre_ping=True,
            hide_parameters=True,
            **({"connect_args": {"timeout": 20, "check_same_thread": False}} if self.sqlite else {}),
        )
        if self.sqlite:

            @event.listens_for(self.engine, "connect")
            def configure(conn, record):
                conn.execute("PRAGMA foreign_keys=ON")
                conn.execute("PRAGMA busy_timeout=20000")

        self.sessions = sessionmaker(
            bind=self.engine, expire_on_commit=False, info={"restricted": restricted}
        )
        if restricted:

            @event.listens_for(self.sessions, "after_begin")
            def bind_identity(session, transaction, conn):
                if not transaction.nested:
                    conn.execute(
                        text(
                            "SELECT set_config('ryvex.session_digest',:key,true), "
                            "set_config('ryvex.session_kind',:kind,true)"
                        ),
                        {"key": self._identity.get(), "kind": "beta" if self.external else "session"},
                    )

    @contextmanager
    def identity(self, digest):
        token = self._identity.set(digest or "")
        try:
            yield
        finally:
            self._identity.reset(token)

    def setup(self, migrate=True):
        if self.restricted or self.scheduler:
            raise RuntimeError("Run migrations separately as ryvex_app")
        if self.sqlite:
            with self.engine.connect() as conn:
                conn.exec_driver_sql("PRAGMA journal_mode=WAL")
        if migrate:
            config = Config()
            config.set_main_option("script_location", str(ROOT / "migrations"))
            with self.engine.begin() as conn:
                config.attributes["connection"] = conn
                command.upgrade(config, "head")
        else:
            Base.metadata.create_all(self.engine)
        with self.write() as s:
            if s.get(Registry, "pypi") is None:
                s.add(Registry(id="pypi"))
            if not s.get(Workspace, LOCAL):
                s.add(Workspace(id=LOCAL, label="My workspace"))
            existing = set(s.scalars(select(Project.name)))
            s.add_all(Project(name=n) for n in PROJECTS if n not in existing)

    @contextmanager
    def write(self):
        with self.sessions.begin() as s:
            if self.sqlite:
                s.connection().exec_driver_sql("BEGIN IMMEDIATE")
            elif self.restricted:
                s.execute(text("SELECT public.ryvex_writer_lock()"))
            else:
                s.execute(select(Registry.id).where(Registry.id == "pypi").with_for_update())
            yield s
