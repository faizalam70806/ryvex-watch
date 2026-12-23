"""Build the public website from recorded checks. Reads files only, never the network."""

import argparse
import hashlib
import json
import math
import shutil
import time
from datetime import UTC, datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from app.domain.catalog import NETWORK, PROJECTS, TARGETS
from edition.check import STALE, read, visible

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "edition"
SITE = "https://faizalam70806.github.io/ryvex/"
REPO = "https://github.com/faizalam70806/ryvex"
FONTS = (
    "Gabarito.woff2",
    "JetBrainsMono-Regular.ttf",
)
# Most Windows computers are x64, so the front page opens there.
FRONT = "cp315-win_amd64"
LABELS = {
    "match": "Wheel available",
    "gap": "No wheel",
    "excluded": "Python excluded",
    "withdrawn": "Withdrawn",
    "unavailable": "No release",
    "unknown": "Needs review",
    "pending": "Confirming",
    "stale": "Out of date",
    "waiting": "Not checked yet",
    "error": "Check failed",
}
STARTERS = {
    "Data analysis": ["numpy", "pandas", "duckdb", "pyarrow"],
    "Web API": ["fastapi", "uvicorn", "pydantic-core", "orjson"],
    "Machine learning": ["numpy", "scipy", "scikit-learn", "matplotlib"],
}
SENTENCES = {
    "ready": "{project} now has a wheel for {target}",
    "lost": "{project} no longer has a matching wheel for {target}",
    "update": "{project} changed for {target}",
}
SHOWN = ("status", "version", "file", "requires", "uploaded", "reason", "serial", "wheelCount")


def moment(at):
    return datetime.fromtimestamp(at, UTC)


def words(at):
    return moment(at).strftime("%-d %b %Y, %H:%M UTC")


def sentence(change):
    return SENTENCES[change["kind"]].format(
        project=change["project"], target=TARGETS[change["target"]].replace(" · ", " on ")
    )


def difference(change):
    def side(e):
        version = f"Version {e['version']}: " if e["version"] else ""
        return version + LABELS[e["status"]].lower()

    return (
        f"{side(change['before'])}. Then {side(change['after'])[0].lower()}{side(change['after'])[1:]}."
    )


def summarize(state, now):
    """Public view of the recorded checks. The browser adds staleness as time passes."""
    projects = {}
    for name in PROJECTS:
        entry = state["projects"].get(name)
        # A package joins the site after its first successful check.
        if not entry or not entry["checked"]:
            continue
        targets = {}
        for target in TARGETS:
            slot = entry["targets"].get(target)
            if not slot or not slot["seen"]:
                continue
            evidence = slot["confirmed"] or slot["seen"]
            targets[target] = {k: evidence[k] for k in SHOWN}
            targets[target]["others"] = evidence["alternatives"]
            targets[target]["shown"] = visible(entry, target, entry["checked"])
            waiting = slot["pending"]
            targets[target]["next"] = waiting and {
                k: waiting[k] for k in ("status", "version", "file", "checked")
            }
        projects[name] = {
            "checked": entry["checked"],
            "error": entry["error"],
            "stopped": entry["stopped"],
            "targets": targets,
        }
    return {
        "built": int(now),
        "stale": STALE,
        "labels": LABELS,
        "targets": TARGETS,
        "projects": projects,
    }


def reach(rows, target):
    """Find where wheels begin. The browser repeats this in versions.js."""
    live = [(v, r[target][0]) for v, r in rows if r[target][0] != "withdrawn"]
    start = None
    for version, status in live:
        if status != "match":
            break
        start = version
    return {"from": start, "newest": next((v for v, status in live if status == "match"), None)}


def web(projects):
    """Lay the results out as a spider's web: a thread per package and a ring per target.

    Newer Python sits further out, x64 outside ARM64. Returns geometry only.
    """
    rings = dict(
        zip(
            sorted(TARGETS, key=lambda t: (t[:5], t[-5:] == "amd64")), (148, 202, 256, 310), strict=True
        )
    )
    step = math.tau / len(projects)

    def at(radius, turn):
        return f"{radius * math.sin(turn):.1f} {-radius * math.cos(turn):.1f}"

    # Threads sag towards the middle, so each ring curves in between two packages.
    drawn = {}
    for target, radius in rings.items():
        path = f"M{at(radius, 0)}"
        for i in range(len(projects)):
            path += f"Q{at(radius * 0.9, (i + 0.5) * step)} {at(radius, (i + 1) * step)}"
        drawn[target] = path + "Z"
    threads = []
    for i, name in enumerate(projects):
        turn = i * step
        degrees = math.degrees(turn)
        left = turn > math.pi
        x, y = at(332, turn).split()
        threads.append(
            {
                "name": name,
                "turn": round(degrees, 2),
                "end": at(318, turn).split(),
                "knots": {t: at(r, turn).split() for t, r in rings.items()},
                "label": f"translate({x} {y}) rotate({degrees + (90 if left else -90):.2f})",
                "left": left,
            }
        )
    return {"rings": drawn, "threads": threads}


def fingerprint(*texts):
    """Give each version of a file its own address, so a cache cannot mix old and new."""
    return hashlib.sha256("\0".join(texts).encode()).hexdigest()[:10]


PATROL_NAV = (
    '<nav class="watch-nav" aria-label="Main"><a href="../">Packages</a>'
    '<a href="./" aria-current="page">Patrol</a><a href="../changes/">Changes</a>'
    '<a href="../about/">How it works</a></nav>'
)


def patrol(summary, last):
    """The Three.js patrol, carrying the latest settled results."""
    records = {}
    for name in NETWORK:
        records[name] = {}
        for target in TARGETS:
            found = summary["projects"].get(name, {}).get("targets", {}).get(target)
            matched = found and found["shown"] == "match"
            records[name][target] = [
                (found or {}).get("version") or "",
                found["file"] if matched else "NO_MATCH",
                (found or {}).get("serial") or 0,
            ]
    when = words(last)

    def source(path, *changes):
        text = (ROOT / path).read_text(encoding="utf-8")
        for old, new in changes:
            if old not in text:
                raise ValueError(f"{path} no longer contains the text to replace: {old[:40]}")
            text = text.replace(old, new)
        return text

    script = '(()=>{\n"use strict";\nconst catalogue=' + json.dumps(records) + ";\n"
    script += source("src/live.js")
    script += source(
        "src/app.js",
        ("PyPI snapshot · 19 Dec 2026 UTC", "PyPI results from " + when),
        ("'UTC':'Demo'", "'UTC':'Replay'"),
    )
    for part in ("spider", "network", "loop"):
        script += source(f"src/{part}.js")
    page = source(
        "src/layout.html",
        ("<style>/*css*/</style>", '<link rel="stylesheet" href="../assets/patrol.css?v=VERSION">'),
        (
            "<script>/*js*/</script>",
            '<script src="three.min.js"></script><script src="patrol.js?v=VERSION"></script>',
        ),
        ("<!--license-->", "<!-- Third-party notices: ../assets/NOTICE.txt -->"),
        ('href="icon.svg"', 'href="../assets/icon.svg"'),
        ("<title>Kestrel · Ryvex Crawler Lab</title>", "<title>Kestrel patrol, Ryvex</title>"),
        ('<div class="brand">', '<a class="brand" href="../" aria-label="Ryvex home">'),
        ("</svg>Ryvex</div>", "</svg>Ryvex</a>"),
        ("<!--watch-nav-->", PATROL_NAV),
        ('<html lang="en">', f'<html lang="en" data-target="{FRONT}">'),
        ("<i></i>Snapshot demo", "<i></i>Recorded results"),
        (
            "A simulated patrol through a real PyPI snapshot from <b>19 Dec 2026 UTC</b>.",
            f"A replay of real PyPI checks recorded on <b>{when}</b>.",
        ),
        ("No live requests or installations.", "The movement is an animation. Nothing is installed."),
        ("no match in the snapshot", "no settled match in the recorded checks"),
    )
    style = source("src/style.css", *((f"url({font})", f"url(fonts/{font})") for font in FONTS))
    return page, script, style


def build(data, output, now=None):
    data, output = Path(data), Path(output)
    now = now or time.time()
    state = read(data / "state.json", None)
    if not state or not any(p["checked"] for p in state["projects"].values()):
        raise ValueError("Record at least one successful check before building the site")
    # A run that skipped or failed every request must not look like a fresh check.
    last = max(p["checked"] for p in state["projects"].values() if p["checked"])
    changes = read(data / "changes.json", [])
    topics = read(HERE / "alerts.json", {})
    summary = summarize(state, now)
    code = [p.read_text(encoding="utf-8") for p in sorted((HERE / "web").glob("*.[cj]s*"))]
    output.mkdir(parents=True)
    env = Environment(
        loader=FileSystemLoader(HERE / "templates"),
        autoescape=True,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters.update(words=words, iso=lambda at: moment(at).isoformat(), sentence=sentence)
    env.filters.update(difference=difference, runtime=lambda t: TARGETS[t].replace(" · ", " on "))
    env.filters.update(short=lambda t: TARGETS[t].replace("Python ", "").replace(".0 · Windows", ""))
    env.globals.update(
        site=SITE,
        repo=REPO,
        labels=LABELS,
        targets=TARGETS,
        starters=STARTERS,
        topics=topics,
        state=state,
        last=last,
        version=fingerprint(*code),
        summary=summary,
        projects=summary["projects"],
        web=web(summary["projects"]),
        front=FRONT,
        # The most common computer first, then the newest Python.
        ordered=sorted(TARGETS, key=lambda t: (t[:5], t[-5:] == "amd64"), reverse=True),
    )

    def page(path, template, **values):
        target = output / path
        target.parent.mkdir(parents=True, exist_ok=True)
        depth = path.count("/")
        root = SITE if path == "404.html" else "../" * depth or "./"
        address = SITE + path.removesuffix("index.html")
        body = env.get_template(template).render(root=root, address=address, **values)
        target.write_text(body.rstrip() + "\n", encoding="utf-8", newline="\n")

    page("index.html", "home.html")
    page("changes/index.html", "changes.html", changes=changes[:100])
    page("about/index.html", "about.html")
    page("404.html", "missing.html")
    for name in summary["projects"]:
        mine = [c for c in changes if c["project"] == name]
        rows = read(data / "releases" / f"{name}.json", [])
        spans = {target: reach(rows, target) for target in TARGETS}
        page(f"packages/{name}/index.html", "package.html", name=name, changes=mine[:20], spans=spans)
        for target in TARGETS:
            page(
                f"feeds/{target}/{name}.xml",
                "feed.xml",
                title=f"{name} for {TARGETS[target]}",
                changes=[c for c in mine if c["target"] == target][:30],
                baseline=(name, target),
            )
    for target in TARGETS:
        # A package-wide feed carries only gains and losses, never routine releases.
        page(
            f"feeds/{target}.xml",
            "feed.xml",
            title=f"All packages for {TARGETS[target]}",
            changes=[c for c in changes if c["target"] == target and c["kind"] != "update"][:50],
            baseline=None,
        )
    addresses = ["", "changes/", "about/", "patrol/", *(f"packages/{n}/" for n in summary["projects"])]
    (output / "sitemap.xml").write_text(
        env.get_template("sitemap.xml").render(addresses=addresses), encoding="utf-8"
    )
    (output / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    shutil.copytree(data / "releases", output / "releases")

    assets = output / "assets"
    (assets / "fonts").mkdir(parents=True)
    for font in FONTS:
        shutil.copyfile(ROOT / "vendor" / font, assets / "fonts" / font)
    shutil.copyfile(ROOT / "vendor/NOTICE.txt", assets / "NOTICE.txt")
    for file in sorted((HERE / "web").iterdir()):
        shutil.copyfile(file, assets / file.name)
    view, script, style = patrol(summary, last)
    (output / "patrol").mkdir()
    view = view.replace("VERSION", fingerprint(script, style))
    (output / "patrol/index.html").write_text(view, encoding="utf-8")
    (output / "patrol/patrol.js").write_text(script + "\n})();\n", encoding="utf-8")
    (assets / "patrol.css").write_text(style, encoding="utf-8")
    shutil.copyfile(ROOT / "vendor/three.r128.min.js", output / "patrol/three.min.js")
    (output / ".nojekyll").touch()
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="Folder written by edition.check")
    parser.add_argument("output", type=Path, help="New folder for the website")
    args = parser.parse_args()
    result = build(args.data, args.output)
    print(f"Built {len(result['projects'])} package pages in {args.output}")
