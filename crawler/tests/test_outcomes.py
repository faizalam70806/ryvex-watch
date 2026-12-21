"""Synthetic inbox decisions. Only current verified beta identities qualify for impact."""

import pytest

from app.db.models import Identity, Member, Notice
from app.domain import members, outcomes
from app.domain.outcomes import DAY


def notice(owner, now, key):
    return Notice(owner=owner, kind="ready", dedupe=key, created=now, items=[])


def test_pilot_impact_is_distinct_and_reversible(store):
    now = 100 * DAY
    with store.write() as s:
        for i in range(11):
            handle = "member-" + str(i)
            members.issue(s, handle, now, invitation=True)
            person = s.get(Member, handle)
            person.verified = True
            identity = s.get(Identity, person.workspace)
            identity.subject = str(i).zfill(64)
            who = person.workspace
            first = notice(who, now - 10 * DAY, "first")
            second = notice(who, now - 9 * DAY, "second")
            s.add_all([first, second])
            s.flush()
            if i == 8:
                identity.disabled = True
            if i == 9:
                person.verified = False
            if i <= 3:
                outcomes.respond(s, who, first.id, "retry", now - 8 * DAY)
                outcomes.respond(s, who, first.id, "retry", now)
                assert first.decided == now - 8 * DAY
                outcomes.respond(s, who, second.id, "share", now - 7 * DAY)
            if i == 4:
                outcomes.respond(s, who, first.id, "none", now)
                outcomes.respond(s, who, second.id, "defer", now)
            if i == 5:
                outcomes.respond(s, who, first.id, "defer", now)
                outcomes.respond(s, who, first.id, "clear", now)
            if i == 6:
                first.seen = now
            if i == 7:
                with pytest.raises(ValueError):
                    outcomes.respond(s, who, first.id, "bogus", now)
        s.add(notice("local", now, "operator"))
        stats = outcomes.impact(s, now)
        assert stats["first_ten"]["recipients"] == 9
        assert stats["first_ten"]["assessment"] == "insufficient exposure"
        assert stats["last_28_days"] == {
            "received_notices": 9,
            "reported_decision": 5,
            "reported_retry_defer_or_handoff": 5,
        }
        s.get(Member, "member-9").verified = True
        assert outcomes.impact(s, now)["first_ten"] == {
            "recipients": 10,
            "completed_seven_days": 10,
            "acted_within_seven_days": 4,
            "assessment": "pilot threshold reached",
        }
        assert outcomes.impact(s, now + 29 * DAY)["last_28_days"]["reported_decision"] == 0
        assert "member-" not in str(stats)
