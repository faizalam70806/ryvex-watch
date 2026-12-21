"""A reproducible, offline walkthrough of a reviewed watch. Always uses a fresh store."""

import argparse
from base64 import b64encode
from pathlib import Path
from tempfile import TemporaryDirectory

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from sqlalchemy import func, select

from app.db.models import Follow, Member, Mission, Observation, Publication
from app.db.session import ROOT, Store
from app.domain import community, corrections, members, outcomes, trust
from app.domain.catalog import DEFAULT, TARGETS, Plan
from app.domain.evaluate import BADGES
from app.domain.missions import save
from app.jobs.worker import claim, finish
from app.replay import response
from app.sources.pypi import Reply
from app.web.mailbox import inbox
from app.web.views import detail

BASE = 100
PROJECT = "numpy"


def _scenario(store):
    with store.write() as s:
        for role in ("creator", "reader"):
            members.issue(s, role, BASE)
            trust.verify(s, role, True)
        author, reader = (s.get(Member, role).workspace for role in ("creator", "reader"))
        mission = save(s, author, Plan("Private upgrade", DEFAULT, {PROJECT: ""}), BASE, "synthetic")
        pub = community.submission(s, author, mission.id, "Windows test builds", 1, BASE)
        community.decide(s, pub.id, "approve", BASE)
        community.subscribe(s, reader, pub.id, "follow", BASE)
    steps = []

    def capture(label, at):
        with store.sessions() as s:
            listing = s.get(Publication, pub.id)
            own, _ = inbox(s, author)
            received, _ = inbox(s, reader)
            watch = detail(s, s.get(Mission, mission.id), at)["rows"][0]
            reports = trust.reports(s)
            ledger = corrections.history(s)
            preview = None
            if reports:
                preview = corrections.correct(s, reports[0]["response"], pub.id, "target", at)
            correction = ledger[0] if ledger else None
            steps.append(
                {
                    "label": label,
                    "minutes": (at - BASE) // 60,
                    "status": watch["status"],
                    "serial": watch["observed"]["serial"],
                    "file": watch["observed"]["file"],
                    "observations": s.scalar(select(func.count(Observation.id))),
                    "listing": listing.state,
                    "following": bool(s.get(Follow, (pub.id, reader))),
                    "creator": len(own),
                    "reader": len(received),
                    "decision": outcomes.DECISIONS.get(received[-1]["decision"]) if received else None,
                    "reports": len(reports),
                    "preview": preview["new_correction_notices"] if preview else None,
                    "sent": correction["sent"] if correction else None,
                    "reason": corrections.REASONS[correction["reason"]] if correction else None,
                }
            )

    source = "2.0.tar.gz"
    wheel = "2.0-cp315-cp315-win_arm64.whl"
    for label, elapsed, reply in [
        ("Baseline", 0, response(1, source)),
        ("Arrival", 21600, response(2, source, wheel)),
        ("Alert", 23400, Reply(304, "replay-2", None)),
    ]:
        now = BASE + elapsed
        job = claim(store, now)
        if not job or not finish(store, job, now, reply=reply):
            raise RuntimeError("Synthetic worker did not complete its scheduled check")
        capture(label, now)

    with store.write() as s:
        note = inbox(s, reader)[0][0]
        outcomes.respond(s, reader, note["id"], "retry", BASE + 23460)
        ref = trust.card(s, community.listed(s, pub.id), reader)["changes"][0]["reference"]
        trust.respond(s, pub.id, ref, reader, "wrong", BASE + 23520)
    capture("Review", BASE + 23520)

    # The human review outcome is explicitly scripted. No inference about real PyPI files.
    with store.write() as s:
        (report,) = trust.reports(s)
        corrections.correct(s, report["response"], pub.id, "target", BASE + 23700, apply=True)
    capture("Correction", BASE + 23700)
    return steps


def replay():
    with TemporaryDirectory(prefix="ryvex-community-") as tmp:
        store = Store("sqlite:///" + str(Path(tmp) / "demo.sqlite3"))
        try:
            store.setup()
            return _scenario(store)
        finally:
            store.engine.dispose()


def render():
    """Self-contained file. No identifiers, remote resources, scripts or active forms."""
    web = ROOT / "app" / "web"
    vendor = ROOT / "vendor"

    def encode(path):
        return b64encode(path.read_bytes()).decode("ascii")

    env = Environment(
        loader=FileSystemLoader(web / "templates"),
        autoescape=True,
        lstrip_blocks=True,
        undefined=StrictUndefined,
    )
    return env.get_template("community_replay.html").render(
        steps=replay(),
        project=PROJECT,
        target=TARGETS[DEFAULT],
        badges=BADGES,
        mark=encode(web / "static" / "mark.svg"),
        crawler=encode(web / "static" / "kestrel.svg"),
        medium=encode(vendor / "SpaceGrotesk-Medium.ttf"),
        bold=encode(vendor / "SpaceGrotesk-Bold.ttf"),
        mono=encode(vendor / "JetBrainsMono-Regular.ttf"),
        licenses=(vendor / "NOTICE.txt").read_text(encoding="utf-8"),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New .html file to create")
    args = parser.parse_args()
    if args.output.suffix.lower() != ".html":
        parser.error("Choose a new .html file")
    html = render()
    with args.output.open("xb") as output:
        output.write(html.encode("utf-8"))
    print("Wrote synthetic community replay to", args.output)
