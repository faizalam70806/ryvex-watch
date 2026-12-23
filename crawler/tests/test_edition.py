"""The free public edition. Synthetic replies only, with no network or accounts."""

import json
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree

import pytest
from conftest import doc
from packaging.specifiers import SpecifierSet

from app.domain.catalog import DEFAULT, PROJECTS, constraint
from app.sources.pypi import Reply, SourceError, normalize
from edition import check, export, site
from edition.announce import BOT, announce, message
from edition.check import read, run, visible

ROOT = Path(__file__).resolve().parent.parent
OLD = "1.0-cp315-cp315-win_arm64.whl"
NEW = "2.0-cp315-cp315-win_arm64.whl"
SOURCE = "2.0.tar.gz"
HOUR = 3600


class Lab:
    """Replays registry answers for numpy. Every other project has one steady wheel."""

    def __init__(self, folder, monkeypatch):
        self.folder, self.now, self.answer, self.asked = folder, 1_800_000_000, None, []
        monkeypatch.setattr(check, "fetch", self.fetch)

    def fetch(self, name, etag, client):
        self.asked.append((name, etag))
        if name != "numpy":
            return (
                Reply(304, "same", None) if etag else self.reply(1, "1.0-py3-none-any.whl", name=name)
            )
        if isinstance(self.answer, SourceError):
            raise self.answer
        return self.answer

    @staticmethod
    def reply(serial, *files, name="numpy"):
        data = doc(*files, serial=serial, name=name.replace("-", "_"))
        return Reply(200, f"etag-{serial}", normalize(name, data))

    def step(self, answer, later=0):
        self.now += later
        self.answer = answer
        self.asked = []
        run(self.folder, None, clock=lambda: self.now, pause=lambda _: None)
        return self.state["projects"]["numpy"]

    @property
    def state(self):
        return read(self.folder / "state.json", None)

    @property
    def changes(self):
        return read(self.folder / "changes.json", None)

    def shown(self, target=DEFAULT):
        return visible(self.state["projects"]["numpy"], target, self.now)


@pytest.fixture
def lab(tmp_path, monkeypatch):
    return Lab(tmp_path / "data", monkeypatch)


def test_new_wheel_needs_two_checks(lab):
    lab.step(lab.reply(1, OLD, SOURCE))
    assert lab.shown() == "gap" and lab.changes == []
    lab.step(lab.reply(2, OLD, SOURCE, NEW), HOUR)
    assert lab.shown() == "pending" and lab.changes == []
    # A second look too soon is not made, and a timeout restarts confirmation.
    lab.step(None, 60)
    assert "numpy" not in [name for name, _ in lab.asked]
    lab.step(SourceError("Synthetic timeout"), HOUR)
    assert lab.shown() == "error" and lab.changes == []
    lab.step(Reply(304, "etag-2", None), HOUR)
    assert lab.shown() == "pending" and lab.changes == []
    lab.step(Reply(304, "etag-2", None), HOUR)
    assert lab.shown() == "match"
    (change,) = lab.changes
    assert change["kind"] == "ready" and change["after"]["file"].endswith(NEW)
    lab.step(Reply(304, "etag-2", None), HOUR)
    assert len(lab.changes) == 1


def test_missing_wheel_waits_a_day_and_withdrawal_does_not(lab):
    lab.step(lab.reply(1, OLD))
    lab.step(lab.reply(2, OLD, SOURCE), HOUR)
    lab.step(Reply(304, "etag-2", None), 3 * HOUR)
    assert lab.shown() == "pending" and lab.changes == []
    lab.step(Reply(304, "etag-2", None), 22 * HOUR)
    assert lab.shown() == "gap" and lab.changes[0]["kind"] == "lost"
    lab.step(lab.reply(3, (OLD, {"yanked": "bad"}), ("2.0.tar.gz", {"yanked": ""})), HOUR)
    assert lab.shown() == "withdrawn"


def test_age_and_older_snapshots_are_never_ready(lab):
    entry = lab.step(lab.reply(5, OLD))
    assert visible(entry, DEFAULT, lab.now + check.STALE - 1) == "match"
    assert visible(entry, DEFAULT, lab.now + check.STALE) == "stale"
    entry = lab.step(lab.reply(4, OLD), HOUR)
    assert entry["serial"] == 5 and lab.shown() == "error"


def test_refusals_stop_and_rate_limits_pause_everything(lab):
    lab.step(lab.reply(1, OLD))
    lab.step(SourceError("PyPI HTTP 429", 429, 7200), HOUR)
    asked = [name for name, _ in lab.asked]
    assert asked[-1] == "numpy" and len(asked) < len(PROJECTS)
    lab.step(None, HOUR)
    assert lab.asked == []
    lab.step(SourceError("PyPI HTTP 404", 404), 2 * HOUR)
    lab.step(None, HOUR)
    assert "numpy" not in [name for name, _ in lab.asked] and lab.shown() == "error"
    # Nobody has to restart it. One more request a day later is enough to recover.
    entry = lab.step(lab.reply(1, OLD), 24 * HOUR)
    assert lab.shown() == "match" and not entry["stopped"]


def test_changed_rules_request_the_full_index(lab, monkeypatch):
    lab.step(lab.reply(1, OLD))
    monkeypatch.setattr(check, "POLICY", 99)
    lab.step(lab.reply(1, OLD), HOUR)
    assert ("numpy", None) in lab.asked


def test_release_rows_remember_when_a_result_was_first_seen(lab):
    lab.step(lab.reply(1, OLD, SOURCE))
    path = lab.folder / "releases/numpy.json"
    rows = dict(read(path, None))
    assert list(rows) == ["2.0", "1.0"] and rows["1.0"][DEFAULT] == ["match", "numpy-" + OLD]
    lab.step(lab.reply(2, OLD, SOURCE, NEW), HOUR)
    seen = lab.now
    lab.step(lab.reply(3, OLD, SOURCE, NEW), HOUR)
    rows = dict(read(path, None))
    assert rows["2.0"][DEFAULT] == ["match", "numpy-" + NEW, seen] and len(rows["1.0"][DEFAULT]) == 2


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js is not installed")
def test_browser_version_rules_agree_with_packaging():
    pick = random.Random(7)

    def number():
        return ".".join(str(pick.randint(0, 3)) for _ in range(pick.randint(1, 4)))

    versions = [number() + pick.choice(["", "", "", ".post0", ".post2"]) for _ in range(150)]
    versions += ["1!0.1", "1.0", "1.0.0", "10.2"]
    rules = [pick.choice(["==", ">=", "<=", ">", "<"]) + number() for _ in range(120)]
    rules += [
        f"{pick.choice(['>', '>='])}{number()},{pick.choice(['<', '<='])}{number()}" for _ in range(160)
    ]
    rules += [
        "",
        " >=1 , <2 ",
        "~=1.2",
        "!=1",
        ">1,>2",
        "<4,==3",
        "==1.*",
        ">=1,<2,<3",
        "1.0",
        ">=1," + " " * 70,
    ]
    script = """
const {parseRule,allows}=require(process.argv[1]);
const {rules,versions}=JSON.parse(require('fs').readFileSync(0,'utf8'));
console.log(JSON.stringify(rules.map(r=>{try{const p=parseRule(r);return versions.map(v=>allows(p,v))}catch{return null}})));
"""
    found = subprocess.run(
        ["node", "-e", script, str(ROOT / "edition/web/versions.js")],
        input=json.dumps({"rules": rules, "versions": versions}),
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    for rule, answers in zip(rules, json.loads(found.stdout), strict=True):
        try:
            spec = SpecifierSet(constraint(rule))
        except ValueError:
            assert answers is None, rule
            continue
        assert answers == [spec.contains(v) for v in versions], rule


def node(script, value):
    found = subprocess.run(
        ["node", "-e", script, str(ROOT / "edition/web/versions.js")],
        input=json.dumps(value),
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    return json.loads(found.stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js is not installed")
def test_browser_and_builder_find_the_same_first_wheel():
    pick = random.Random(11)
    tables = [
        [[f"{9 - i}.0", {"t": [pick.choice(["match", "gap", "withdrawn"]), None]}] for i in range(n)]
        for n in range(7)
        for _ in range(40)
    ]
    script = """
const {reach}=require(process.argv[1]);
console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0,'utf8')).map(t=>reach(t,'t'))));
"""
    assert node(script, tables) == [site.reach(t, "t") for t in tables]
    rows = [["3.0", {"t": ["match"]}], ["2.9", {"t": ["withdrawn"]}], ["2.8", {"t": ["match"]}]]
    assert site.reach(rows + [["2.7", {"t": ["gap"]}]], "t") == {"from": "2.8", "newest": "3.0"}
    assert site.reach([["3.0", {"t": ["gap"]}], *rows], "t") == {"from": None, "newest": "3.0"}


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js is not installed")
def test_requirements_files_are_read_in_the_browser():
    script = """
const {readRequirements}=require(process.argv[1]);
const {text,known}=JSON.parse(require('fs').readFileSync(0,'utf8'));
console.log(JSON.stringify(readRequirements(text,known)));
"""
    text = """# numpy==9
numpy==1.26.4  # pinned
Scikit_Learn~=1.5.1
uvicorn[standard]==0.30.*
pandas>=2,<3; python_version < "3.13"
orjson==3.10+local
duckdb==1.0.0 --hash=sha256:ab \\
    --hash=sha256:cd
lxml @ file:///private/lxml.whl
scipy!=1.2
requests==2.0rc1
cryptography    42.0.1
psycopg[binary]>=3.1
pydantic==2.11
flask>=3
-r base.txt
-e git+https://example.org/secret.git
https://example.org/other.whl
just some words
dependencies = ["matplotlib>=3", "django"]
"""
    read = node(script, {"text": text, "known": list(PROJECTS)})
    assert read["found"] == {
        "numpy": "==1.26.4",
        "scikit-learn": ">=1.5.1,<1.6",
        "uvicorn": ">=0.30,<0.31",
        "pandas": ">=2,<3",
        "orjson": "==3.10",
        "duckdb": "==1.0.0",
        "lxml": "",
        "scipy": "",
        "requests": "",
        "cryptography": "==42.0.1",
        "psycopg-binary": ">=3.1",
        "pydantic-core": "",
        "matplotlib": ">=3",
    }
    assert read["others"] == ["flask", "django"] and read["loose"] == ["scipy", "requests"]
    assert read["inside"] == [["pydantic", "pydantic-core"]]
    for rule in read["found"].values():
        constraint(rule)


def test_package_pages_name_the_first_version_that_works(built):
    text = (built / "packages/numpy/index.html").read_text(encoding="utf-8")
    assert "Use version <b>1.0</b> or newer. The latest is 2.0." in text
    assert "data-copy='pip install \"numpy>=1.0\"'" in text


@pytest.fixture
def built(lab, tmp_path):
    lab.step(lab.reply(1, OLD, SOURCE))
    lab.step(lab.reply(2, OLD, SOURCE, NEW), HOUR)
    lab.step(Reply(304, "etag-2", None), HOUR)
    out = tmp_path / "site"
    site.build(lab.folder, out, lab.now)
    return out


def test_site_links_resolve_and_load_nothing_from_elsewhere(built):
    pages = list(built.rglob("*.html"))
    assert len(pages) == len(PROJECTS) + 5
    for page in pages:
        text = page.read_text(encoding="utf-8")
        assert not re.search(r"<script(?![^>]*(src=|application/json))", text)
        # The content policy would silently drop these.
        assert "patrol" in page.parts or not re.search(r"<style|\sstyle=|\son[a-z]+=", text)
        for link in re.findall(r'(?:href|src)="([^"]+)"', text):
            if link.startswith(site.SITE):
                target = built / link.removeprefix(site.SITE)
            elif re.match(r"https://(pypi\.org|github\.com|docs\.github\.com)/", link):
                assert 'src="' + link not in text
                continue
            else:
                target = page.parent / link
            target = Path(str(target).split("#")[0].split("?")[0])
            assert (target / "index.html" if target.is_dir() else target).exists(), (page, link)
    home = (built / "index.html").read_text(encoding="utf-8")
    assert home.count("<li data-project=") == len(PROJECTS)


def test_the_web_draws_every_recorded_result(built):
    home = ElementTree.fromstring(
        re.search(
            r"<svg.*?</svg>", (built / "index.html").read_text(encoding="utf-8"), re.DOTALL
        ).group()
    )
    summary = read(built / "summary.json", None)
    threads = [g for g in home.iter() if g.get("data-project")]
    assert [g.get("data-project") for g in threads] == list(PROJECTS)
    spots = set()
    for g in threads:
        for knot in (c for c in g.iter() if c.get("data-target")):
            found = summary["projects"][g.get("data-project")]["targets"][knot.get("data-target")]
            assert found["shown"] in knot.get("class").split()
            assert ("on" in knot.get("class").split()) == (knot.get("data-target") == site.FRONT)
            spots.add((knot.get("cx"), knot.get("cy")))
    assert len(spots) == len(PROJECTS) * 4


def test_scripts_and_styles_carry_their_version(built):
    pages = [p.read_text(encoding="utf-8") for p in built.rglob("*.html")]
    for text in pages:
        for link in re.findall(r'(?:src|href)="([^"]+\.(?:js|css)[^"]*)"', text):
            assert re.search(r"\?v=[0-9a-f]{10}$", link) or link == "three.min.js"
    assert "VERSION" not in (built / "patrol/index.html").read_text(encoding="utf-8")


def test_feeds_and_history_describe_the_change(built):
    space = {"a": "http://www.w3.org/2005/Atom"}
    for feed in built.rglob("feeds/**/*.xml"):
        root = ElementTree.parse(feed).getroot()
        assert root.find("a:updated", space) is not None and root.findall("a:entry", space)
    one = ElementTree.parse(built / f"feeds/{DEFAULT}/numpy.xml").getroot()
    title = one.find("a:entry/a:title", space).text
    assert title == "numpy now has a wheel for Python 3.15.0 on Windows ARM64"
    assert title in (built / "changes/index.html").read_text(encoding="utf-8")
    ElementTree.parse(built / "sitemap.xml")


def test_patrol_carries_recorded_results(built):
    script = (built / "patrol/patrol.js").read_text(encoding="utf-8")
    records = json.loads(re.search(r"const catalogue=(\{.*\});\n", script).group(1))
    assert records["numpy"][DEFAULT] == ["2.0", "numpy-" + NEW, 2]
    text = script + (built / "patrol/index.html").read_text(encoding="utf-8")
    assert "19 Dec 2026" not in text and "15 Jan 2027" in text


def test_patrol_shares_the_site_menu_and_colours(built):
    patrol = (built / "patrol/index.html").read_text(encoding="utf-8")
    home = (built / "index.html").read_text(encoding="utf-8")
    links = [
        re.findall(r"<a href=[^>]*>([^<]+)</a>", re.search(r"<nav.*?</nav>", t, re.DOTALL).group())
        for t in (patrol, home)
    ]
    assert links[0] == links[1] and '<a href="./" aria-current="page">Patrol</a>' in patrol
    assert f'data-target="{site.FRONT}"' in patrol
    styles = [
        (built / "assets" / name).read_text(encoding="utf-8") for name in ("patrol.css", "site.css")
    ]
    for name in ("sun", "ink", "blue", "red"):
        assert len({re.search(rf"--{name}:(#[0-9a-f]+)", css).group(1) for css in styles}) == 1


def test_unsettled_results_stay_out_of_the_public_answer(lab, tmp_path):
    lab.step(lab.reply(1, OLD, SOURCE))
    lab.step(lab.reply(2, OLD, SOURCE, NEW), HOUR)
    summary = site.build(lab.folder, tmp_path / "site", lab.now)
    found = summary["projects"]["numpy"]["targets"][DEFAULT]
    assert (
        found["shown"] == "pending" and found["status"] == "gap" and found["next"]["status"] == "match"
    )
    script = (tmp_path / "site/patrol/patrol.js").read_text(encoding="utf-8")
    assert (
        json.loads(re.search(r"const catalogue=(\{.*\});\n", script).group(1))["numpy"][DEFAULT][1]
        == "NO_MATCH"
    )


def test_a_failed_run_does_not_look_like_a_fresh_check(lab, tmp_path, monkeypatch):
    lab.step(lab.reply(1, OLD))
    checked = lab.now

    def offline(*_):
        raise SourceError("Registry connection failed")

    monkeypatch.setattr(check, "fetch", offline)
    lab.step(None, HOUR)
    summary = site.build(lab.folder, tmp_path / "site", lab.now)
    home = (tmp_path / "site/index.html").read_text(encoding="utf-8")
    assert f'data-ago="{checked}"' in home and str(lab.now) not in home
    assert summary["projects"]["numpy"]["targets"][DEFAULT]["shown"] == "error"


def test_a_new_package_that_fails_first_does_not_stop_the_site(lab, tmp_path):
    lab.step(SourceError("Registry connection failed"))
    summary = site.build(lab.folder, tmp_path / "site", lab.now)
    assert "numpy" not in summary["projects"] and len(summary["projects"]) == len(PROJECTS) - 1


def test_site_refuses_to_publish_without_evidence(tmp_path, lab):
    with pytest.raises(ValueError):
        site.build(tmp_path, tmp_path / "site")


class GitHub:
    def __init__(self):
        self.comments = []

    def get(self, path, params):
        return Answer(self.comments)

    def post(self, path, json):
        self.comments.append({"user": {"login": BOT}, "body": json["body"]})
        return Answer(None)


class Answer:
    def __init__(self, value):
        self.json = lambda: value

    def raise_for_status(self):
        pass


def test_alerts_post_once_and_skip_routine_updates(lab):
    lab.step(lab.reply(1, OLD, SOURCE))
    lab.step(lab.reply(2, OLD, SOURCE, NEW), HOUR)
    lab.step(Reply(304, "etag-2", None), HOUR)
    lab.step(lab.reply(3, OLD, NEW, NEW.replace("2.0", "2.1")), HOUR)
    lab.step(Reply(304, "etag-3", None), HOUR)
    assert [c["kind"] for c in lab.changes] == ["update", "ready"]
    github, topics = GitHub(), {DEFAULT: 1}
    # A visitor cannot suppress an alert by quoting its marker.
    github.comments.append({"user": {"login": "visitor"}, "body": message(lab.changes)})
    assert announce(lab.changes, topics, github, lab.now) == 1
    assert announce(lab.changes, topics, github, lab.now) == 0
    assert "numpy now has a wheel" in github.comments[-1]["body"]
    assert announce(lab.changes, topics, GitHub(), lab.now + 8 * 86400) == 0


def test_alert_text_leaves_out_unusual_file_names(lab):
    change = {
        "id": "numpy-x-1", "at": 1, "project": "numpy", "target": DEFAULT, "kind": "ready",
        "before": {"status": "gap", "version": "1.0"},
        "after": {"status": "match", "version": "1.0", "file": "numpy` @someone.whl"},
    }  # fmt: skip
    assert "@someone" not in message([change])


def test_export_is_complete_and_leaves_private_code_behind(lab, tmp_path):
    lab.step(lab.reply(1, OLD))
    out = tmp_path / "public"
    names = export.export(out)
    assert not any(
        re.search(r"app/(db|jobs|ops|pilot|recovery)|migrations|tests|docs", n) for n in names
    )
    subprocess.run(
        [sys.executable, "-m", "edition.site", str(lab.folder), "_site"],
        cwd=out,
        check=True,
        timeout=60,
    )
    assert (out / "_site/index.html").exists() and (out / ".github/workflows/patrol.yml").exists()
    subprocess.run([sys.executable, "-c", "import edition.announce"], cwd=out, check=True, timeout=30)
    with pytest.raises(ValueError):
        export.export(ROOT / "edition")
