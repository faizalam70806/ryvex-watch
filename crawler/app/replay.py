"""Run a synthetic, isolated exercise using the real migration, worker and inbox.

No HTTP client or live database is used. Only the response boundary and clock
are simulated. Optional output is a local RFC 5322 file, never an SMTP request.
"""

import argparse
import json
from email.message import EmailMessage
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import func, select

from app.db.models import Notice, Observation, Project
from app.db.session import LOCAL, Store
from app.domain.catalog import DEFAULT, Plan
from app.domain.missions import control, owned, revision, save
from app.jobs.worker import claim, finish
from app.sources.pypi import Reply, SourceError, normalize
from app.web.views import detail, history


def response(serial, *files):
    data = {
        "meta": {"_last-serial": serial},
        "name": "numpy",
        "files": [
            {"filename": "numpy-" + name, "yanked": False, "requires-python": ">=3.10"}
            for name in files
        ],
    }
    return Reply(200, f"replay-{serial}", normalize("numpy", data))


def simulate(store):
    with store.write() as s:
        missions = [
            save(s, LOCAL, Plan(label, DEFAULT, {"numpy": ""}), 100, label)
            for label in ("Replay lab A", "Replay lab B")
        ]
    steps = []

    def step(now, action, value):
        job = claim(store, now)
        if not job:
            raise RuntimeError("Missing scheduled check")
        kwargs = {"error": value} if isinstance(value, SourceError) else {"reply": value}
        if not finish(store, job, now, **kwargs) or finish(store, job, now, **kwargs):
            raise RuntimeError("Duplicate completion accepted or a valid check lost")
        with store.sessions() as s:
            profile = detail(s, missions[0], now)
            steps.append(
                {
                    "seconds": now - 100,
                    "action": action,
                    "status": profile["rows"][0]["status"],
                    "all_matched": profile["ready"],
                    "inbox": s.scalar(select(func.count(Notice.id))),
                }
            )

    def check(now):
        with store.write() as s:
            for m in missions:
                control(s, owned(s, LOCAL, m.id), "check", now)

    source = "2.0.tar.gz"
    old = "1.0-cp315-cp315-win_arm64.whl"
    new = "2.0-cp315-cp315-win_arm64.whl"
    unchanged = Reply(304, "replay-2", None)
    step(100, "Newer source-only release", response(1, old, source))
    check(700)
    step(700, "Delayed Windows wheel", response(2, old, source, new))
    step(2500, "Timeout while confirming", SourceError("Synthetic timeout"))
    step(2560, "Source recovers", unchanged)
    store.engine.dispose()
    step(4360, "Revalidated after restart", unchanged)
    check(4960)
    step(4960, "Overlapping manual checks", unchanged)
    with store.sessions() as s:
        stale = detail(s, missions[0], 4960 + 43200)
        note = s.scalars(select(Notice)).one()
        observed = s.scalar(select(func.count(Observation.id)))
        changes = history(s, revision(s, missions[0]))[::-1]
        return {
            "label": "SYNTHETIC REPLAY · offline · no email sent",
            "missions": len(missions),
            "observations": observed,
            "timeline": steps,
            "after_two_missed_checks": stale["rows"][0]["status"],
            "transitions": [
                {"kind": c["kind"], "version": c["after"]["version"], "file": c["after"]["file"]}
                for c in changes
            ],
            "delivery": {
                "kind": note.kind,
                "covered": [i["name"] for i in note.items],
                "file": stale["rows"][0]["confirmed"]["file"],
                "target": DEFAULT,
            },
            "last_serial": s.get(Project, "numpy").serial,
        }


def replay():
    with TemporaryDirectory(prefix="ryvex-replay-") as folder:
        store = Store("sqlite:///" + str(Path(folder) / "demo.sqlite3"))
        try:
            store.setup()
            return simulate(store)
        finally:
            store.engine.dispose()


def make_message(report):
    summary = report["delivery"]
    email = EmailMessage()
    email["Subject"] = "[SYNTHETIC REPLAY] Last blocker cleared"
    email["From"] = "kestrel@ryvex.invalid"
    email["To"] = "local-inbox@ryvex.invalid"
    email.set_content(
        "\n".join(
            [
                report["label"],
                "",
                *summary["covered"],
                "",
                summary["file"],
                summary["target"],
                "Fixture only. No runtime guarantee.",
            ]
        )
    )
    return email


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mail-file", type=Path, help="Create a new .eml file for inspection")
    args = parser.parse_args()
    report = replay()
    if args.mail_file:
        with args.mail_file.open("xb") as f:
            f.write(make_message(report).as_bytes())
    print(json.dumps(report, indent=2, ensure_ascii=False))
