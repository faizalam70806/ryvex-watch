"""Single-use sign-in codes for an operator-managed, loopback-only pilot."""

import hashlib
import re
import secrets

from sqlalchemy import delete, select, text

from app.db.models import Credential, Erasure, Identity, Member, Workspace

CODE_TTL = 15 * 60
SESSION_TTL = 12 * 3600


def digest(token):
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        return None
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def issue(s, handle, now, *, invitation=False):
    if not re.fullmatch(r"[a-z][a-z0-9_-]{2,29}", handle):
        raise ValueError(
            "Use 3–30 lowercase letters, digits, underscores or dashes, starting with a letter."
        )
    row = s.get(Member, handle)
    if not row:
        workspace = Workspace(label=handle)
        s.add(workspace)
        s.flush()
        row = Member(handle=handle, workspace=workspace.id, created=now)
        s.add(row)
        s.flush()
        if invitation:
            s.add(Identity(workspace=workspace.id))
    else:
        if s.get(Erasure, row.workspace):
            raise ValueError("Account deletion pending")
        identity = s.get(Identity, row.workspace)
        if invitation and (not identity or identity.subject or identity.disabled):
            raise ValueError("Choose a new handle for a beta invitation")
        if not invitation and identity:
            raise ValueError("This account requires provider sign-in")
    kind = "invite" if invitation else "code"
    s.execute(delete(Credential).where(Credential.expires <= now))
    s.execute(delete(Credential).filter_by(workspace=row.workspace, kind=kind))
    return mint(s, row.workspace, kind, now + (86400 if invitation else CODE_TTL))


def mint(s, owner, kind, expiry):
    raw = secrets.token_urlsafe(32)
    s.add(Credential(digest=digest(raw), workspace=owner, kind=kind, expires=expiry))
    return raw


def lookup(s, raw, kind, now):
    key = digest(raw)
    row = s.get(Credential, key) if key else None
    if not row or row.kind != kind or row.expires <= now:
        return None
    return row


def redeem(s, code, now):
    if s.info.get("restricted"):
        raw = secrets.token_urlsafe(32)
        ok = s.scalar(
            text("SELECT public.ryvex_exchange(:code,:key)"), {"code": digest(code), "key": digest(raw)}
        )
        return raw if ok else None
    row = lookup(s, code, "code", now)
    if not row:
        return None
    s.delete(row)
    return mint(s, row.workspace, "session", now + SESSION_TTL)


def identify(s, raw, now):
    if s.info.get("restricted"):
        return s.scalar(text("SELECT public.ryvex_actor()"))
    row = lookup(s, raw, "session", now)
    return row.workspace if row else None


def sign_out(s, raw):
    if s.info.get("restricted"):
        s.execute(text("SELECT public.ryvex_signout()"))
        return
    key = digest(raw)
    if key:
        s.execute(delete(Credential).filter_by(digest=key, kind="session"))


def revoke(s, handle):
    member = s.get(Member, handle)
    if not member:
        raise ValueError("Unknown member")
    s.execute(delete(Credential).filter_by(workspace=member.workspace))


def sessions(s, raw, owner, now):
    if s.info.get("restricted"):
        return s.execute(text("SELECT * FROM public.ryvex_sessions()")).mappings().all()
    key = digest(raw)
    return [
        {"expires": row.expires, "current_browser": row.digest == key}
        for row in s.scalars(
            select(Credential)
            .where(
                Credential.workspace == owner, Credential.kind == "session", Credential.expires > now
            )
            .order_by((Credential.digest == key).desc(), Credential.expires.desc())
        )
    ]


def end_sessions(s, raw, owner, keep_current, now):
    if not owner or identify(s, raw, now) != owner:
        raise LookupError()
    if s.info.get("restricted"):
        s.execute(text("SELECT public.ryvex_end_sessions(:keep)"), {"keep": keep_current})
        return
    stmt = delete(Credential).where(Credential.workspace == owner)
    if keep_current:
        stmt = stmt.where(Credential.digest != digest(raw))
    s.execute(stmt)
