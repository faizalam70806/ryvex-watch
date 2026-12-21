"""Build a standalone teaching exercise from the v0.13 UI and an isolated worker run."""

import csv
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from packaging.version import Version

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1] / "crawler"
sys.path.insert(0, str(ROOT))

import build
from app.db.session import LOCAL, Store
from app.domain.catalog import DEFAULT, Plan
from app.domain.missions import revision, save
from app.jobs.worker import claim, finish
from app.sources.pypi import Reply, SourceError, normalize
from app.web.views import detail, events

NAMES = ("duckdb", "numpy", "pandas", "pyarrow")


def samples():
    with (ROOT.parent / "pypi-sample.csv").open(encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    for name in NAMES:
        target = "cp315-win_amd64" if name == "pyarrow" else DEFAULT
        row = max(
            (r for r in rows if r["project"] == name and r["target"] == target),
            key=lambda r: Version(r["version"]),
        )
        filename = row["matching_wheel_or_status"]
        assert filename.endswith(".whl")
        doc = {
            "name": name,
            "meta": {"_last-serial": int(row["project_serial"])},
            "files": [
                {
                    "yanked": False,
                    "filename": filename,
                    "requires-python": row["requires_python_of_match"],
                }
            ],
        }
        yield name, Reply(200, None, normalize(name, doc))


def record(store):
    data = dict(samples())
    records = {name: [] for name in NAMES}
    with store.write() as s:
        mission = save(
            s, LOCAL, Plan("Recovery lab", DEFAULT, dict.fromkeys(NAMES, "")), 0, "lab"
        )
    for name, stamp in zip((*NAMES, "pyarrow"), (2, 6, 10, 14, 74), strict=True):
        job = claim(store, stamp)
        assert job and job.project == name
        if name == "pyarrow" and not records[name]:
            assert finish(
                store, job, stamp, error=SourceError("Simulated PyPI HTTP 429", 429, 60)
            )
            assert claim(store, stamp + 59) is None
        else:
            assert finish(store, job, stamp, reply=data[name])
        with store.sessions() as s:
            row = next(
                r for r in detail(s, mission, stamp)["rows"] if r["name"] == name
            )
            activity = [
                e
                for e in events(s, revision(s, mission))
                if e["at"] == stamp and e["project"] == name
            ]
            assert activity
            records[name].append(
                {
                    "error": row["error"],
                    "observed": row["observed"],
                    "events": activity,
                    "wait": row["next_due"] - stamp if row["error"] else None,
                }
            )
    assert records["pyarrow"][0]["wait"] == 60
    assert records["pyarrow"][1]["observed"]["status"] == "gap"
    assert all(records[n][0]["observed"]["status"] == "match" for n in NAMES[:-1])
    return records


def render(records):
    page = build.render()
    live = build.read("src/live.js")
    helpers = live[
        live.index("let pending=null;") : live.index("async function readNode")
    ]
    lab = (HERE / "lab.js").read_text(encoding="utf-8")
    lab = lab.replace("/*retry*/", helpers).replace(
        "/*records*/", json.dumps(records).replace("<", "\\u003c")
    )
    css = (HERE / "lab.css").read_text(encoding="utf-8")
    intro = (HERE / "strip.html").read_text(encoding="utf-8")
    changes = [
        (live, lab),
        (
            "<title>Kestrel · Ryvex Crawler Lab</title>",
            """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; font-src data:; connect-src 'none'; base-uri 'none'; form-action 'none'"><title>Ryvex · Recovery lab</title>""",
        ),
        ("</style>", css + "</style>"),
        ("</header>", "</header>" + intro),
        ("Crawler Lab</span>", "Recovery lab</span>"),
        ("Snapshot demo</button>", "Offline demo</button>"),
        (
            '<html lang="en">',
            '<html lang="en" data-mission="lab" data-target="'
            + DEFAULT
            + '" data-projects="'
            + ",".join(NAMES)
            + '">',
        ),
        (
            "if(missionProjects.length<=12)return [name,...layoutNodes[i].slice(1)];\n const row=Math.floor(i/6),col=row%2?5-i%6:i%6;\n return [name,(col-2.5)*3.85+Math.sin(i)*.45,(row-1.5)*3.5+Math.cos(i*7)*.61]",
            "return [name,...[[2.55,1.55],[3.5,-2.35],[-1,-3.3],[-3.7,1.55]][i]]",
        ),
        (
            "if(liveMode)log('INIT','Kestrel · PyPI worker · UTC · 10 min cache');",
            "if(liveMode){resetLab();log('INIT','Offline demo · sampled files · simulated worker')}",
        ),
        (
            "Requesting '+active.name+' · Ryvex worker",
            "Checking '+active.name+' · sample",
        ),
        ("$('source').hidden=liveMode&&!v;", "$('source').hidden=true;"),
        (
            "$('source').href='https://pypi.org/project/'+focus.name+'/'+v+'/#files';",
            "if(focus.done&&!focus.ok&&focus.evidence){$('detail').textContent=focus.evidence.reason;$('file').textContent=focus.evidence.alternatives[0].file+' · x64 sample'}",
        ),
        (
            "const now=new Date(worker?committedAt*1000:Date.now())",
            "const now=new Date((time+(advanced?records.pyarrow[0].wait:0))*1000)",
        ),
        (
            "start(!reduced);",
            "$('speed').value='2';$('speedText').textContent='2×';speed=2;start(!reduced);",
        ),
        ("liveMode?'Restart':'Replay'", "'Replay'"),
    ]
    for old, new in changes:
        assert page.count(old) == 1, old[:48]
        page = page.replace(old, new, 1)
    return page


if __name__ == "__main__":
    with TemporaryDirectory(prefix="ryvex-lab-") as folder:
        store = Store("sqlite:///" + folder + "/lab.sqlite3")
        try:
            store.setup()
            data = record(store)
        finally:
            store.engine.dispose()
    target = HERE.parent / "Ryvex-Recovery-Lab.html"
    target.write_text(render(data), encoding="utf-8")
    print(target.name, target.stat().st_size)
