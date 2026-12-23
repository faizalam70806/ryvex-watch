"""Trusted terminal controls for the optional member pilot."""

import argparse
import json
import time

from sqlalchemy import select

from app.db.models import Erasure, Identity, Member, Publication
from app.db.session import Store
from app.domain import corrections, enrollment, outcomes, trust
from app.domain.community import decide, withdraw
from app.domain.members import issue, revoke
from app.domain.missions import Conflict


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for command in ("code", "invite", "disable", "enable", "revoke", "verify", "unverify"):
        actions.add_parser(command).add_argument("handle")
    report = actions.add_parser("enrollment", help="Read beta invitation and account states")
    view = report.add_mutually_exclusive_group()
    view.add_argument("--handle", help="Inspect one private handle")
    view.add_argument(
        "--unclaimed", action="store_true", help="List handles with no live invitation or provider link"
    )
    actions.add_parser("pending")
    actions.add_parser("impact")
    actions.add_parser("responses")
    actions.add_parser("corrections", help="Review applied corrections and delivery counts")
    actions.add_parser(
        "reach", help="Count other watches and alerts with the reported result, without changes"
    ).add_argument("response")
    fix = actions.add_parser("correct", help="Preview a correction, withdrawal and inbox notices")
    fix.add_argument("response")
    fix.add_argument("--listing", required=True)
    fix.add_argument("--reason", choices=tuple(corrections.REASONS), required=True)
    fix.add_argument(
        "--apply", action="store_true", help="Withdraw the listing and deliver corrections"
    )
    for command in ("approve", "reject", "withdraw", "dismiss", "invalidate"):
        actions.add_parser(command).add_argument("id")
    args = parser.parse_args()
    db = Store()
    now = time.time()
    output = None
    try:
        if args.action == "enrollment":
            if db.sqlite:
                raise ValueError("Select the dedicated beta PostgreSQL database")
            with db.sessions() as s:
                result = enrollment.snapshot(s, now, handle=args.handle, unclaimed=args.unclaimed)
            print(json.dumps(result, indent=2))
            return
        with db.write() as s:
            if args.action == "code":
                output = "One use within 15 minutes. Keep private.\n" + issue(s, args.handle, now)
            elif args.action == "invite":
                if db.sqlite:
                    raise ValueError("Beta invitations require the dedicated PostgreSQL database")
                output = "One use within 24 hours. Share privately.\n" + issue(
                    s, args.handle, now, invitation=True
                )
            elif args.action in ("disable", "enable"):
                member = s.get(Member, args.handle)
                identity = member and s.get(Identity, member.workspace)
                if not identity or s.get(Erasure, member.workspace):
                    raise ValueError("Unknown beta account")
                identity.disabled = args.action == "disable"
                revoke(s, args.handle)
            elif args.action == "revoke":
                revoke(s, args.handle)
            elif args.action in ("verify", "unverify"):
                trust.verify(s, args.handle, args.action == "verify")
            elif args.action == "correct":
                output = json.dumps(
                    corrections.correct(
                        s, args.response, args.listing, args.reason, now, apply=args.apply
                    ),
                    indent=2,
                )
            elif args.action == "reach":
                output = json.dumps(corrections.reach(s, args.response), indent=2)
            elif args.action == "corrections":
                output = json.dumps(corrections.history(s), indent=2)
            elif args.action == "responses":
                output = json.dumps(trust.reports(s), indent=2)
            elif args.action in ("dismiss", "invalidate"):
                trust.review(s, args.id, args.action, now)
            elif args.action == "impact":
                output = json.dumps(outcomes.impact(s, now), indent=2)
            elif args.action == "pending":
                output = json.dumps(
                    [
                        {
                            "id": p.id,
                            "title": p.title,
                            "rules": p.rules,
                            "target": p.target,
                            "cadence": p.cadence,
                        }
                        for p in s.scalars(select(Publication).filter_by(state="pending"))
                    ],
                    indent=2,
                )
            elif args.action == "withdraw":
                row = s.get(Publication, args.id)
                if not row:
                    raise LookupError("Unknown submission")
                withdraw(s, row.curator, row.id, now)
            else:
                decide(s, args.id, args.action, now)
    except (ValueError, LookupError, Conflict) as exc:
        parser.error(str(exc) or "Unavailable submission")
    print(output if output is not None else "Done.")


if __name__ == "__main__":
    main()
