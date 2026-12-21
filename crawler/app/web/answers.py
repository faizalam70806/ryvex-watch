"""Deterministic answers for one already authorized, current mission revision."""

from sqlalchemy import select

from app.db.models import Change
from app.domain.catalog import TARGETS, constraint
from app.domain.evaluate import BADGES
from app.domain.missions import Conflict, revision

from . import views

QUESTIONS = {
    "blockers": "What’s blocking me?",
    "changes": "What changed?",
    "targets": "Which target fits?",
}
GAPS = {"gap", "withdrawn", "excluded", "unavailable"}


def strategies(row):
    """Only stable, observed gaps can become a draft. Preserve existing constraints."""
    observed = row["observed"]
    if row["status"] not in GAPS or row["checking"] or not observed:
        return {}
    options = {}
    version = observed.get("version")
    if version:
        try:
            options["exact"] = constraint("==" + version)
        except ValueError:
            # PyPI supports some version strings beyond the limited builder grammar.
            pass
    if row["rule"] and row["rule"] != options.get("exact"):
        options["range"] = row["rule"]
    options["latest"] = ""
    return options


def draft(record, name, strategy, rev, observation):
    row = next((r for r in record["rows"] if r["name"] == name), None)
    if not row:
        raise LookupError()
    if (
        rev != record["revision"]
        or not row["observed"]
        or row["observed"]["observation"] != observation
        or strategy not in strategies(row)
    ):
        raise Conflict("The observation or rule changed. Reopen the blocker before creating a watch.")
    rule = strategies(row)[strategy]
    return {
        "name": (name + " · " + (rule or "Latest stable"))[:48],
        "rules": {name: rule},
        "target": record["target"],
        "cadence": record["cadence"],
    }


def blockers(record):
    rows = []
    for row in record["rows"]:
        state = row["status"]
        if state == "match":
            continue
        observed = row["observed"]
        if state in GAPS or state == "unknown":
            explanation = observed["reason"]
        elif state == "pending":
            explanation = "A second successful check is needed before this change counts."
        elif state == "error":
            explanation = "The check failed. Earlier evidence may be out of date."
        elif state == "stale":
            explanation = "The last observation is too old to establish a match."
        else:
            explanation = "No reliable baseline yet."
        rows.append(
            {
                "project": row["name"],
                "status": state,
                "reason": explanation,
                "version": observed["version"] if observed else None,
                "serial": observed["serial"] if observed else None,
                "checked": observed["checked"] if observed else None,
                "observation": observed["observation"] if observed else None,
                "rule": row["rule"],
                "strategies": strategies(row),
                "confirm_at": row["confirm_at"] if state == "pending" else None,
            }
        )
    matched, total = record["matched"], record["total"]
    if record["ready"]:
        headline = (
            f"All {total} projects have matching wheels."
            if total != 1
            else "The project has a matching wheel."
        )
    else:
        headline = f"{matched} of {total} matched. "
        gaps = record["gaps"]
        if gaps:
            headline += f"{gaps} gap" + ("s." if gaps != 1 else ".")
        if record["other"]:
            headline += f" {record['other']} unresolved."
    return {"headline": headline.replace("  ", " "), "rows": rows}


def changes(s, m, record):
    rev = revision(s, m, record["revision"])
    history = s.scalars(
        select(Change).filter_by(revision=rev.id, kind="confirmed").order_by(Change.id.desc()).limit(6)
    )
    rows = [{"project": c.project, "at": c.at, "before": c.before, "after": c.after} for c in history]
    if rows:
        last = rows[0]
        headline = f"Latest change · {last['project']} · {BADGES[last['before']['status']]} → {BADGES[last['after']['status']]}"
    else:
        headline = "No confirmed changes in this revision."
    return {
        "headline": headline,
        "rows": rows[:5],
        "more": len(rows) > 5,
        "pending": sum(r["status"] == "pending" for r in record["rows"]),
    }


def targets(s, m, record, now):
    matrix = views.compare(s, m, now)
    current = matrix["target"]
    rows = []
    for key in TARGETS:
        lifted = []
        lost = []
        unresolved = []
        for item in matrix["rows"]:
            base = item["cells"][current]["status"]
            candidate = item["cells"][key]
            status = candidate["status"]
            if status == "match" and base in GAPS:
                lifted.append(
                    {
                        "project": item["name"],
                        "file": candidate["file"],
                        "serial": item["serial"],
                        "checked": item["checked"],
                    }
                )
            elif status in GAPS and base == "match":
                lost.append(item["name"])
            elif status not in GAPS and status != "match":
                unresolved.append(item["name"])
        rows.append(
            {
                "target": key,
                "matched": matrix["totals"][key],
                "gains": lifted,
                "losses": lost,
                "unresolved": unresolved,
            }
        )
    complete = sum(row["matched"] == record["total"] for row in rows)
    return {
        "headline": f"{complete} of {len(rows)} targets match every project in the cached preview.",
        "rows": rows,
    }


def answer(s, m, record, question, now):
    if question not in QUESTIONS:
        raise ValueError("Choose blockers, changes or targets.")
    if record["revision"] != record["active_revision"]:
        raise Conflict("Open the current mission to ask Kestrel.")
    if question == "blockers":
        result = blockers(record)
    elif question == "changes":
        result = changes(s, m, record)
    else:
        result = targets(s, m, record, now)
    return {
        "question": question,
        "target": record["target"],
        "total": record["total"],
        "revision": record["revision"],
        "paused": record["paused"],
        **result,
    }
