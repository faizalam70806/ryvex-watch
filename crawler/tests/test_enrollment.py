"""Synthetic account lifecycle from the operator's point of view."""

import asyncio
import json
import sys
import time

import pytest
from test_beta import browser, invitation

from app import pilot
from app.db.models import Erasure, Identity, Member
from app.domain import members
from app.domain.enrollment import snapshot


def test_enrollment_counts_and_expiry(store):
    with store.write() as s:
        members.issue(s, "local-code", 20)
        members.issue(s, "first", 20, invitation=True)
        members.issue(s, "second", 22, invitation=True)
        assert snapshot(s, 20)["states"]["invited"] == 2
        assert snapshot(s, 86420, unclaimed=True) == {"unclaimed": ["first"]}
        assert snapshot(s, 86420, handle="first") == {"handle": "first", "state": "unclaimed"}
        assert snapshot(s, 86420, handle="second")["expires_utc"] == "1970-01-02T00:00:22+00:00"
        members.revoke(s, "second")
        assert snapshot(s, 86420, unclaimed=True) == {"unclaimed": ["first", "second"]}
        members.issue(s, "first", 86420, invitation=True)
        assert snapshot(s, 86420)["states"]["invited"] == 1
        ident = s.get(Identity, s.get(Member, "first").workspace)
        ident.disabled = True
        assert snapshot(s, 86420, handle="first") == {"handle": "first", "state": "disabled"}
        s.add(Erasure(workspace=ident.workspace, requested=86420))
        assert snapshot(s, 86420) == {
            "total": 2,
            "states": {"deletion_pending": 1, "unclaimed": 1, "disabled": 0, "joined": 0, "invited": 0},
        }
        with pytest.raises(ValueError):
            snapshot(s, 86420, handle="local-code")


def test_operator_enrollment(beta, monkeypatch, capsys):
    owner, _, google, app = beta
    monkeypatch.setattr(pilot, "Store", lambda: owner)

    def report(*args):
        monkeypatch.setattr(sys, "argv", ["pilot", "enrollment", *args])
        pilot.main()
        return json.loads(capsys.readouterr().out)

    assert report()["total"] == 0
    raw = invitation(owner, "newcomer")
    assert report()["states"]["invited"] == 1
    assert set(report("--handle", "newcomer")) == {"handle", "state", "expires_utc"}

    async def accept():
        async with browser(app) as user:
            response = await user.get(await google.begin(user, raw))
            assert response.headers["location"] == "/missions"

    asyncio.run(accept())
    assert report("--handle", "newcomer") == {"handle": "newcomer", "state": "joined"}
    with owner.write() as s:
        members.revoke(s, "newcomer")
        members.issue(s, "pending", time.time(), invitation=True)
        members.revoke(s, "pending")
    totals = report()
    assert totals["total"] == 2 and totals["states"]["joined"] == 1
    assert report("--unclaimed") == {"unclaimed": ["pending"]}
    encoded = json.dumps(totals)
    assert all(
        secret not in encoded
        for secret in ("newcomer", "private-google-subject", raw, members.digest(raw))
    )
