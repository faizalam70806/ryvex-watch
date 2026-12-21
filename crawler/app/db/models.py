"""Relational state. Epoch seconds in UTC throughout. Evidence is immutable JSON."""

from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped
from sqlalchemy.orm import mapped_column as col


def uid():
    return str(uuid4())


class Base(DeclarativeBase):
    pass


class Workspace(Base):
    __tablename__ = "workspaces"
    id: Mapped[str] = col(String(36), primary_key=True, default=uid)
    label: Mapped[str] = col(String(80))


class Registry(Base):
    """Only the writer holds this lock, never during network I/O."""

    __tablename__ = "registry"
    id: Mapped[str] = col(String(16), primary_key=True)
    not_before: Mapped[float] = col(Float, default=0)
    heartbeat: Mapped[float] = col(Float, default=0)
    stopped: Mapped[bool] = col(Boolean, default=False)


class Project(Base):
    """One durable scheduled work item per public project, shared by all watches."""

    __tablename__ = "projects"
    name: Mapped[str] = col(String(64), primary_key=True)
    manual_due: Mapped[float | None] = col(Float)
    due: Mapped[float | None] = col(Float, index=True)
    lease: Mapped[float | None] = col(Float)
    token: Mapped[str | None] = col(String(36))
    attempts: Mapped[int] = col(Integer, default=0)
    backoff: Mapped[float] = col(Float, default=0)
    disabled: Mapped[bool] = col(Boolean, default=False)
    latest: Mapped[int | None] = col(Integer)
    last_good: Mapped[float | None] = col(Float)
    last_error: Mapped[str | None] = col(String(160))
    serial: Mapped[int | None] = col(Integer)
    etag: Mapped[str | None] = col(String(256))
    payload: Mapped[bytes | None] = col(LargeBinary, deferred=True)


class Observation(Base):
    __tablename__ = "observations"
    id: Mapped[int] = col(Integer, primary_key=True)
    project: Mapped[str] = col(ForeignKey("projects.name"), index=True)
    checked: Mapped[float] = col(Float, index=True)
    status: Mapped[int] = col(Integer)
    serial: Mapped[int | None] = col(Integer)
    latency_ms: Mapped[int] = col(Integer)
    error: Mapped[str | None] = col(String(160))
    claim: Mapped[str] = col(String(36), unique=True)


class Mission(Base):
    __tablename__ = "missions"
    id: Mapped[str] = col(String(36), primary_key=True, default=uid)
    owner: Mapped[str] = col(ForeignKey("workspaces.id"), index=True)
    name: Mapped[str] = col(String(48))
    created: Mapped[float] = col(Float)
    revision: Mapped[int] = col(Integer, default=1)
    paused: Mapped[bool] = col(Boolean, default=False)
    archived: Mapped[bool] = col(Boolean, default=False)
    request_id: Mapped[str] = col(String(64))
    __table_args__ = (UniqueConstraint("owner", "request_id"),)


class Revision(Base):
    __tablename__ = "revisions"
    id: Mapped[str] = col(String(36), primary_key=True, default=uid)
    mission: Mapped[str] = col(ForeignKey("missions.id"), index=True)
    ordinal: Mapped[int] = col(Integer)
    created: Mapped[float] = col(Float)
    target: Mapped[str] = col(String(32))
    cadence: Mapped[int] = col(Integer)
    rules: Mapped[dict] = col(JSON)
    closed_at: Mapped[float | None] = col(Float)
    # The triggering Change is part of this revision's immutable history.
    awaiting_ready: Mapped[int | None] = col(Integer)
    __table_args__ = (UniqueConstraint("mission", "ordinal"),)


class Requirement(Base):
    __tablename__ = "requirements"
    revision: Mapped[str] = col(ForeignKey("revisions.id"), primary_key=True)
    project: Mapped[str] = col(ForeignKey("projects.name"), primary_key=True, index=True)
    rule: Mapped[str] = col(String(64))
    confirmed: Mapped[dict | None] = col(JSON(none_as_null=True))
    pending: Mapped[dict | None] = col(JSON(none_as_null=True))
    observed: Mapped[dict | None] = col(JSON(none_as_null=True))
    confirm_at: Mapped[float | None] = col(Float)
    error: Mapped[str | None] = col(String(160))


class Change(Base):
    """Baselines and provisional changes are kept separate from confirmed discoveries."""

    __tablename__ = "changes"
    id: Mapped[int] = col(Integer, primary_key=True)
    revision: Mapped[str] = col(ForeignKey("revisions.id"), index=True)
    project: Mapped[str] = col(ForeignKey("projects.name"))
    observation: Mapped[int] = col(ForeignKey("observations.id"))
    at: Mapped[float] = col(Float)
    kind: Mapped[str] = col(String(24))
    before: Mapped[dict | None] = col(JSON(none_as_null=True))
    after: Mapped[dict] = col(JSON)
    __table_args__ = (UniqueConstraint("revision", "project", "observation"),)


class Event(Base):
    __tablename__ = "events"
    id: Mapped[int] = col(Integer, primary_key=True)
    revision: Mapped[str] = col(ForeignKey("revisions.id"), index=True)
    at: Mapped[float] = col(Float)
    kind: Mapped[str] = col(String(24))
    message: Mapped[str] = col(Text)
    project: Mapped[str | None] = col(String(64))
    __table_args__ = (Index("ix_recent_event", "revision", "id"),)


class Notice(Base):
    """One local delivery per observation, recipient workspace and change class."""

    __tablename__ = "notices"
    id: Mapped[int] = col(Integer, primary_key=True)
    owner: Mapped[str] = col(ForeignKey("workspaces.id"), index=True)
    dedupe: Mapped[str] = col(String(150))
    kind: Mapped[str] = col(String(24))
    items: Mapped[list] = col(JSON)
    created: Mapped[float] = col(Float)
    seen: Mapped[float | None] = col(Float)
    decision: Mapped[str | None] = col(String(16))
    decided: Mapped[float | None] = col(Float)
    corrected: Mapped[float | None] = col(Float)
    __table_args__ = (UniqueConstraint("owner", "dedupe"),)


class Member(Base):
    __tablename__ = "members"
    handle: Mapped[str] = col(String(30), primary_key=True)
    verified: Mapped[bool] = col(Boolean, default=False)
    alias: Mapped[str | None] = col(String(32))
    __table_args__ = (Index("ux_members_alias", "alias", unique=True),)
    workspace: Mapped[str] = col(ForeignKey("workspaces.id"), unique=True)
    created: Mapped[float] = col(Float)


class Credential(Base):
    """Only high-entropy one-use codes and browser session digests are stored."""

    __tablename__ = "credentials"
    digest: Mapped[str] = col(String(64), primary_key=True)
    workspace: Mapped[str] = col(ForeignKey("workspaces.id"), index=True)
    kind: Mapped[str] = col(String(12))
    expires: Mapped[float] = col(Float, index=True)


class Publication(Base):
    """An independently reviewed copy. No private source key or lineage."""

    __tablename__ = "publications"
    id: Mapped[str] = col(String(36), primary_key=True, default=uid)
    curator: Mapped[str] = col(ForeignKey("workspaces.id"), index=True)
    title: Mapped[str] = col(String(48))
    target: Mapped[str] = col(String(32))
    cadence: Mapped[int] = col(Integer)
    rules: Mapped[dict] = col(JSON)
    state: Mapped[str] = col(String(12), index=True)
    created: Mapped[float] = col(Float)
    published: Mapped[float | None] = col(Float)
    monitor: Mapped[str | None] = col(ForeignKey("missions.id"), unique=True)


class Correction(Base):
    """Operator record. Removal of the shared copy on account erasure removes this too."""

    __tablename__ = "corrections"
    publication: Mapped[str] = col(ForeignKey("publications.id", ondelete="CASCADE"), primary_key=True)
    change: Mapped[int] = col(ForeignKey("changes.id"))
    reason: Mapped[str] = col(String(16))
    created: Mapped[float] = col(Float)
    affected: Mapped[int] = col(Integer)
    sent: Mapped[int] = col(Integer)


class Follow(Base):
    __tablename__ = "follows"
    publication: Mapped[str] = col(ForeignKey("publications.id"), primary_key=True)
    owner: Mapped[str] = col(ForeignKey("workspaces.id"), primary_key=True, index=True)
    created: Mapped[float] = col(Float)
    muted: Mapped[bool] = col(Boolean, default=False)


class Feedback(Base):
    """One response per verified member per confirmed public change."""

    __tablename__ = "feedback"
    change: Mapped[int] = col(ForeignKey("changes.id"), primary_key=True)
    owner: Mapped[str] = col(ForeignKey("workspaces.id"), primary_key=True)
    id: Mapped[str] = col(String(36), default=uid, unique=True)
    choice: Mapped[str] = col(String(16))
    created: Mapped[float] = col(Float)
    updated: Mapped[float] = col(Float)
    moderation: Mapped[str | None] = col(String(16))
    reviewed: Mapped[float | None] = col(Float)
    __table_args__ = (Index("ix_feedback_member_window", "owner", "created"),)


class Identity(Base):
    """An unclaimed beta invite has no subject yet. Never link a pilot account."""

    __tablename__ = "identities"
    workspace: Mapped[str] = col(ForeignKey("members.workspace"), primary_key=True)
    subject: Mapped[str | None] = col(String(64), unique=True)
    disabled: Mapped[bool] = col(Boolean, default=False)


class LoginFlow(Base):
    """Transient server state. Neither browser verifier nor raw invitations are stored."""

    __tablename__ = "login_flows"
    state: Mapped[str] = col(String(64), primary_key=True)
    browser: Mapped[str] = col(String(64))
    nonce: Mapped[str] = col(String(43))
    invitation: Mapped[str | None] = col(String(64))
    expires: Mapped[float] = col(Float, index=True)


class Erasure(Base):
    __tablename__ = "erasures"
    workspace: Mapped[str] = col(ForeignKey("members.workspace"), primary_key=True)
    requested: Mapped[float] = col(Float)


class RequestWindow(Base):
    __tablename__ = "request_windows"
    scope: Mapped[str] = col(String(36), primary_key=True)
    action: Mapped[str] = col(String(16), primary_key=True)
    hits: Mapped[list] = col(JSON)
    updated: Mapped[float] = col(Float)
