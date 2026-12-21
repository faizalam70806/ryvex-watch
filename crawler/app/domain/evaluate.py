"""Pure, deterministic decisions shared by preview, checks and replay."""

from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.utils import InvalidWheelFilename, parse_wheel_filename
from packaging.version import Version

from .catalog import tag_set

POLICY = 1
POSITIVE_DELAY = 1800
NEGATIVE_DELAY = 86400
BADGES = {
    "match": "Matched",
    "gap": "No wheel",
    "excluded": "Python excluded",
    "withdrawn": "Withdrawn",
    "unavailable": "Out of range",
    "unknown": "Needs review",
    "pending": "Confirming",
    "stale": "Stale",
    "waiting": "Awaiting scan",
    "error": "Check failed",
}


def evaluate(facts, target, rule=""):
    tags, runtime = tag_set(target)
    spec = SpecifierSet(rule)
    releases = facts["versions"]
    candidates = sorted((v for v in releases if spec.contains(v)), key=Version, reverse=True)
    selected = next((v for v in candidates if releases[v]["available"]), None)
    result = {
        "version": selected,
        "file": None,
        "requires": None,
        "uploaded": None,
        "serial": facts["serial"],
        "wheelCount": 0,
        "target": target,
        "rule": rule,
        "policy": POLICY,
        "alternatives": [],
    }

    def outcome(status, reason):
        return dict(result, status=status, reason=reason)

    if not selected:
        if candidates:
            result["version"] = candidates[0]
            return outcome("withdrawn", "All recorded files in range have been withdrawn.")
        return outcome("unavailable", "No stable release satisfies this rule.")
    release = releases[selected]
    result["wheelCount"] = len(release["wheels"])
    valid = []
    malformed = False
    excluded = 0
    others = []
    for f, requires, uploaded in release["wheels"]:
        try:
            supported = parse_wheel_filename(f)[3]
            priority = min((tags[t] for t in supported if t in tags), default=None)
            if priority is None:
                cp, platform = target.split("-")
                other_windows = [t for t in supported if t.platform.startswith("win")]
                same_platform = [t for t in other_windows if t.platform == platform]
                if same_platform:
                    others.append((1, f, "Different interpreter or ABI on this CPU"))
                elif any(t.interpreter == cp and t.abi in (cp, "abi3", "none") for t in other_windows):
                    others.append((2, f, "Same Python version, different Windows CPU"))
                elif other_windows:
                    others.append((3, f, "Different Windows CPU or ABI"))
                else:
                    others.append((4, f, "Different interpreter or platform"))
                continue
            if not SpecifierSet(requires or "").contains(runtime):
                excluded += 1
                others.append((0, f, f"Requires Python {requires}"))
                continue
            valid.append((priority, f, requires, uploaded))
        except (InvalidWheelFilename, InvalidSpecifier, TypeError, AttributeError):
            malformed = True
            others.append((0, f, "Invalid file metadata"))
    if valid:
        _, result["file"], result["requires"], result["uploaded"] = min(valid, key=lambda m: m[:2])
        return outcome(
            "match",
            "Wheel tags and declared Python constraints match."
            if result["requires"]
            else "Wheel tags match. Python constraint undeclared.",
        )
    result["alternatives"] = [{"file": f, "reason": why} for _, f, why in sorted(others)[:3]]
    if malformed:
        return outcome("unknown", "Incomplete metadata could change this result.")
    if excluded:
        return outcome(
            "excluded", "Matching tags exist but their Python constraints exclude the target."
        )
    if release["withdrawn"]:
        result["withdrawn"] = release["withdrawn"]
    return outcome(
        "gap",
        "No matching wheel recorded for this target."
        if result["wheelCount"]
        else "Only a source archive is available.",
    )


def fingerprint(evidence):
    return tuple(evidence.get(k) for k in ("status", "version", "file", "requires", "policy"))


def settle(previous, candidate, now):
    """Return confirmed evidence, pending evidence, and the next due confirmation.

    A baseline is evidence only. Failures are handled by the caller. Time alone
    cannot confirm a result. Two distinct successful observation IDs are required.
    """
    current = previous.confirmed if previous else None
    pending = previous.pending if previous else None
    if candidate["status"] == "unknown":
        return current, None, None
    if current is None:
        return candidate, None, None
    if fingerprint(current) == fingerprint(candidate):
        return candidate, None, None
    if candidate["status"] == "withdrawn":
        return candidate, None, None
    delay = POSITIVE_DELAY if candidate["status"] == "match" else NEGATIVE_DELAY
    if pending and fingerprint(pending) == fingerprint(candidate):
        due = pending["checked"] + delay
        if candidate["observation"] != pending["observation"] and now >= due:
            return candidate, None, None
        return current, pending, due
    return current, candidate, candidate["checked"] + delay
