"""Real ASGI routing against a disposable migrated store. No network."""

import asyncio
import time
from urllib.parse import urlencode

import httpx
import pytest
from conftest import result
from sqlalchemy import select

from app.db.models import Notice, Project, Workspace
from app.domain.catalog import DEFAULT
from app.domain.missions import emit, revision
from app.jobs.worker import claim, finish
from app.sources.pypi import SourceError
from app.web.server import create_app

ORIGIN = "http://127.0.0.1:8180"
PLAN = {"name": "Windows ARM", "target": DEFAULT, "rules": {"numpy": ">=1,<2"}}


@pytest.fixture
def send(store):
    transport = httpx.ASGITransport(app=create_app(store))

    def send(path, method="GET", **params):
        async def request():
            async with httpx.AsyncClient(
                transport=transport, base_url=ORIGIN, headers={"Origin": ORIGIN}
            ) as client:
                return await client.request(method, path, **params)

        return asyncio.run(request())

    return send


def test_only_static_assets_cached(send):
    for path in ["/static/watch.js", "/static/watch.css", "/fonts/JetBrainsMono-Regular.ttf"]:
        response = send(path)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "private, max-age=300"
        assert "set-cookie" not in response.headers
    for path in ["/static/missing", "/missions", "/v1/missions", "/inbox"]:
        assert send(path).headers["cache-control"] == "no-store"


def test_browser_guards(send):
    response = send("/missions")
    assert response.status_code == 200
    assert response.headers["referrer-policy"] == "same-origin"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert "no-store" in response.headers["cache-control"]
    assert send("/", headers={"Host": "other.example"}).status_code == 403
    for origin in ["null", "", ORIGIN + ".example", "https://other.example"]:
        assert send("/v1/missions", "POST", json=PLAN, headers={"Origin": origin}).status_code == 403
    assert "Synthetic replay" in send("/replay").text
    assert send("/v1/me/inbox").json() == []
    assert send("/v1/missions").json() == []
    assert 'data-worker="local"' in send("/").text
    assert 'data-worker="local"' not in send("/demo").text
    assert send("/health").json()["worker"] == "Offline"


@pytest.mark.parametrize(
    "path",
    [
        "/missions/new?project=numpy,pandas",
        "/inbox",
        "/static/watch.js",
        "/static/watch.css",
        "/static/mark.svg",
        "/fonts/SpaceGrotesk-Medium.ttf",
    ],
)
def test_assets(send, path):
    assert send(path).status_code == 200


def test_html_form_and_error_handling(send):
    payload = {
        "projects": ["numpy", "pandas"],
        "target": DEFAULT,
        "name": "<svg> & one",
        "rule-numpy": "==1.0",
        "cadence": "43200",
        "request_id": "form-click",
    }

    def post(path):
        return send(
            path,
            "POST",
            content=urlencode(payload, doseq=True),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )

    assert all(e["status"] == "waiting" for e in post("/v1/previews").json())
    response = post("/missions")
    assert response.status_code == 303
    where = response.headers["Location"]
    assert post("/missions").headers["Location"] == where
    for link in (where, where + "/edit", "/missions", "/missions/new?clone=" + where.split("/")[-1]):
        page = send(link)
        assert page.status_code == 200 and "&lt;svg&gt;" in page.text
    assert send("/v1" + where).json()["rules"] == {"numpy": "==1.0", "pandas": ""}
    assert send("/v1/missions", "POST", content="X" * 16400).status_code == 422
    for fields in [
        {"cadence": True},
        {"rules": {"file:///tmp": ""}},
        {"name": "a\n"},
        {"target": None},
        {"rules": {"numpy": "*"}},
        {"request_id": 123},
        {"rules": {}},
    ]:
        assert send("/v1/missions", "POST", json=PLAN | fields).status_code == 422


def test_mission_lifecycle_and_network(send, store):
    data = send("/v1/missions", "POST", json=PLAN).json()
    key = data["id"]
    uri = "/v1/missions/" + key
    net = "/api/scan/numpy/" + DEFAULT
    assert data["other"] == 1 and not data["ready"]
    now = time.time()
    assert finish(store, claim(store, now), now, reply=result("1.0-py3-none-any.whl", "2.0.tar.gz"))
    page = send("/?mission=" + key)
    assert 'data-projects="numpy"' in page.text
    assert send(net + "?mission=" + key, "POST").json()["file"].endswith(".whl")
    assert send(net, "POST").json()["status"] == "gap"
    assert send(net, "POST").json()["source"] == "cache"
    assert send("/api/scan/other/" + DEFAULT, "POST").status_code == 404
    assert send("/api/scan/pandas/" + DEFAULT + "?mission=" + key, "POST").status_code == 409
    assert send(uri + "/check", "POST").json()["queued"] == 0
    assert send(uri + "/pause", "POST").json()["paused"]
    assert send(net + "?mission=" + key, "POST").status_code == 409
    assert send(uri + "/check", "POST").status_code == 409
    assert not send(uri + "/resume", "POST").json()["paused"]
    edit = PLAN | {"revision": 1, "rules": {"numpy": "==3.5"}}
    assert send(uri + "/revisions", "POST", json=edit).json()["revision"] == 2
    assert send(uri + "/revisions", "POST", json=edit).status_code == 409
    assert send(uri + "/events?revision=1").text.startswith("event: reset")
    assert send(net + "?mission=" + key + "&revision=1", "POST").status_code == 409
    assert send(net + "?mission=" + key + "&revision=2", "POST").status_code == 200
    assert send(net + "?mission=" + key + "&revision=bad", "POST").status_code == 422
    assert send(net + "?mission=" + key, "POST").json()["status"] == "unavailable"
    assert send(uri + "?rev=1").json()["ready"]
    assert send(uri + "?rev=3").status_code == 404
    assert send(uri + "/archive", "POST").json()["archived"]
    assert send(uri).status_code == 404
    assert send("/v1/missions?archived=true").json()[0]["id"] == key
    assert send(uri + "/restore", "POST").json()["paused"]
    assert send("/v1/me/inbox").json() == []


@pytest.mark.parametrize("status", [429, 403])
def test_scan_failure_respects_backoff_and_manual_review(send, store, mission, status):
    key = mission().id
    now = time.time()
    job = claim(store, now)
    assert finish(store, job, now, error=SourceError(f"HTTP {status}", status, 120))
    res = send(f"/api/scan/numpy/{DEFAULT}?mission={key}&revision=1", "POST")
    assert res.status_code == 503
    assert res.json()["error"] == f"HTTP {status}"
    if status == 429:
        assert 0 < int(res.headers["retry-after"]) <= 120
        assert res.json()["retry_at"].endswith("+00:00")
    else:
        assert res.json()["manual_review"] is True
        assert "retry-after" not in res.headers
    assert claim(store, now + 119) is None
    assert (claim(store, now + 121) is None) == (status == 403)


def test_activity_page_resumes_after_last_returned_id(send, store, mission):
    m = mission()
    url = f"/v1/missions/{m.id}"
    with store.write() as s:
        rev = revision(s, m)
        for i in range(46):
            emit(s, rev, 1000 + i, "scan", f"Queued check {i}", "numpy")
    path = url + "/activity?revision=1&after="
    first = send(path + "0")
    assert first.headers["cache-control"] == "no-store"
    items = first.json()["events"]
    assert first.json()["more"] and len(items) == 40
    second = send(path + str(items[-1]["id"])).json()
    assert not second["more"]
    items.extend(second["events"])
    ids = [row["id"] for row in items]
    assert ids == sorted(set(ids))
    assert [e["message"] for e in items[-46:]] == [f"Queued check {i}" for i in range(46)]
    assert send(path + str(ids[-1])).json() == {"events": [], "more": False}
    assert send(path + "-1").status_code == 422
    assert send(url + "/activity?revision=2&after=0").status_code == 409
    assert send(url + "/pause", "POST").status_code == 200
    assert send(path + "0").status_code == 409
    assert send(url + "/archive", "POST").status_code == 200
    assert send(path + "0").status_code == 404


def test_other_workspace_never_addressable(send, store, mission):
    with store.write() as s:
        s.add(Workspace(id="second", label="Another"))
    key = mission(owner="second", name="Other mission").id
    with store.write() as s:
        note = Notice(owner="second", kind="ready", items=[], dedupe="private", created=5)
        s.add(note)
    for path in [
        "/?mission=" + key,
        "/inbox?alert=" + str(note.id),
        "/v1/me/inbox?alert=" + str(note.id),
        "/missions/" + key,
        "/missions/" + key + "/edit",
        "/missions/new?clone=" + key,
        "/missions/new?isolate=" + key + "&project=numpy&strategy=latest",
        "/missions/" + key + "?ask=targets",
        "/v1/missions/" + key + "?ask=changes",
        "/v1/missions/" + key,
        "/v1/missions/" + key + "/events",
        "/v1/missions/" + key + "/activity?revision=1&after=0",
    ]:
        assert send(path).status_code == 404
    for path in [
        "/missions/" + key + "/check",
        "/missions/" + key + "/revisions",
        "/api/scan/numpy/" + DEFAULT + "?mission=" + key,
        "/inbox/" + str(note.id) + "/read",
        "/inbox/" + str(note.id) + "/unread",
    ]:
        assert send(path, "POST", json=PLAN).status_code == 404
    assert send("/v1/me/inbox").json() == [] and send("/v1/missions").json() == []
    with store.sessions() as s:
        assert s.scalar(select(Notice)).seen is None
        assert s.get(Project, "numpy").token is None


def test_matrix_reuses_one_observation_and_preserves_rules(send, store):
    key = send("/v1/missions", "POST", json=PLAN).json()["id"]
    now = time.time()
    assert finish(
        store,
        claim(store, now),
        now,
        reply=result("1.0-cp315-cp315-win_amd64.whl", "1.0-cp312-cp312-win_amd64.whl", "2.0.tar.gz"),
    )
    uri = "/missions/" + key + "/compare"
    matrix = send("/v1" + uri).json()
    arm = matrix["rows"][0]["cells"][DEFAULT]
    assert arm["status"] == "gap"
    assert "different Windows CPU" in arm["alternatives"][0]["reason"]
    assert matrix["totals"] == {
        DEFAULT: 0,
        "cp315-win_amd64": 1,
        "cp314-win_arm64": 0,
        "cp314-win_amd64": 0,
    }
    assert "Copy to target" in send(uri).text
    page = send("/missions/new?clone=" + key + "&compare_to=cp315-win_amd64")
    assert 'value="cp315-win_amd64" selected' in page.text
    assert send("/v1/missions/" + key).json()["target"] == DEFAULT
    with store.write() as s:
        p = s.get(Project, "numpy")
        assert p.due > now + 20000
        p.last_good = now - 45000
    matrix = send("/v1" + uri).json()
    assert all(cell["status"] == "stale" for cell in matrix["rows"][0]["cells"].values())


def test_idempotency_key_reuse_is_checked(send):
    args = {"headers": {"Idempotency-Key": "browser-tab"}}
    a = send("/v1/missions", "POST", json=PLAN, **args)
    b = send("/v1/missions", "POST", json=PLAN, **args)
    assert a.json()["id"] == b.json()["id"]
    assert send("/v1/missions", "POST", json=PLAN | {"name": "Another"}, **args).status_code == 409
    assert len(send("/v1/missions").json()) == 1


def test_window_rolls_without_blocking_other_members():
    from app.web.limits import Windows

    limiter = Windows(max_keys=3)
    for path in ("/v1/missions/key/events", "/v1/missions/key/activity"):
        assert limiter.rule("local", "owner", path, "GET") == (("stream", "owner"), 30)
    assert limiter.retry_after("one", 1, 30) == 0
    assert limiter.retry_after("one", 1, 31) == 59
    assert limiter.retry_after("two", 1, 32) == 0
    assert limiter.retry_after("one", 1, 90) == 0
    for index in range(10):
        limiter.retry_after(index, 1, 100)
    assert len(limiter.keys) == 3
    assert limiter.check("local", None, "/logout", "POST") == 0


def test_report_contains_public_evidence_without_private_identity(send, store):
    data = send("/v1/missions", "POST", json=PLAN | {"name": "Private customer ABC"}).json()
    path = "/missions/" + data["id"] + "/report"
    assert "Awaiting scan" in send(path).text
    now = time.time()
    assert finish(store, claim(store, now), now, reply=result("1.0-py3-none-any.whl"))
    response = send(path)
    assert response.headers["content-disposition"].startswith("attachment")
    html = response.text
    for excluded in ["Private customer ABC", data["id"], "<script", "/missions/", "@import"]:
        assert excluded not in html
    assert "numpy-1.0-py3-none-any.whl" in html
    assert "https://pypi.org/project/numpy/1.0/#files" in html


def test_local_status_and_data_use(send, store, mission):
    now = time.time()
    mission(name="Private name", now=now)
    assert finish(store, claim(store, now), now, reply=result("1.0.tar.gz"))
    report = send("/status")
    assert report.status_code == 200
    assert "Project queue" in report.text and "HTTP 200" in report.text and "numpy" in report.text
    assert report.text.count("data-hour=") == 24 and "Source activity" in report.text
    assert "Private name" not in report.text
    assert "one trusted workspace" in send("/privacy").text


def test_status_without_database(send, store, monkeypatch):
    from sqlalchemy.exc import OperationalError

    def down():
        raise OperationalError("synthetic private connection", {}, None)

    monkeypatch.setattr(store, "sessions", down)
    for path in ("/health", "/status"):
        response = send(path)
        assert response.status_code == 503
        assert "synthetic" not in response.text
        assert "unavailable" in response.text
        assert response.headers["retry-after"] == "15"


def test_older_decisions_are_editable(send, store):
    from test_outcomes import notice

    with store.write() as s:
        s.add_all(notice("local", 100 + i, str(i)) for i in range(101))
    rows = send("/v1/me/inbox").json()
    assert len(rows) == 100
    cursor = "?before=" + str(rows[-1]["id"])
    assert cursor in send("/inbox").text
    old = send("/v1/me/inbox" + cursor).json()
    assert len(old) == 1
    key = old[0]["id"]
    url = f"/inbox/{key}/decision" + cursor
    assert (
        send(url, "POST", data={"choice": "retry"}).headers["location"]
        == "/inbox" + cursor + f"#notice-{key}"
    )
    assert "Retried the build" in send("/inbox" + cursor).text
    assert send(url, "POST", data={"choice": "bogus"}).status_code == 422
    assert send(url, "POST", data={"choice": "clear"}).status_code == 303
    with store.sessions() as s:
        found = s.scalar(select(Notice).filter_by(id=key))
        assert found.seen is None and found.decision is None and found.decided is None


def test_questions_and_single_package_draft(send, store):
    key = send("/v1/missions", "POST", json=PLAN).json()["id"]
    uri = "/v1/missions/" + key + "?ask="
    assert send(uri + "unsupported").status_code == 422
    assert send(uri + "blockers").json()["rows"][0]["status"] == "waiting"
    now = time.time()
    assert finish(store, claim(store, now), now, reply=result("1.0-cp315-cp315-win_amd64.whl"))
    row = send(uri + "blockers").json()["rows"][0]
    assert row["status"] == "gap" and row["version"] == "1.0"
    assert row["strategies"] == {"exact": "==1.0", "latest": "", "range": "<2,>=1"}
    page = send("/missions/" + key + "?ask=blockers")
    assert "Watch this blocker" in page.text
    assert "Only 1.0" in page.text
    draft = (
        f"/missions/new?isolate={key}&rev=1&project=numpy&observation={row['observation']}&strategy="
    )
    assert 'value="==1.0"' in send(draft + "exact").text
    assert 'value="&lt;2,&gt;=1"' in send(draft + "range").text
    assert 'value="numpy" checked' in send(draft + "latest").text
    assert send(draft + "made-up").status_code == 409
    assert send(draft.replace("rev=1", "rev=2") + "exact").status_code == 409
    assert send(draft.replace("numpy", "pandas") + "exact").status_code == 404
    assert len(send("/v1/missions").json()) == 1
    assert send(uri + "changes").json()["rows"] == []
    matrix = send(uri + "targets").json()
    other = next(item for item in matrix["rows"] if item["target"] == "cp315-win_amd64")
    assert other["matched"] == 1 and other["gains"][0]["serial"] == row["serial"]
    assert other["gains"][0]["file"] == "numpy-1.0-cp315-cp315-win_amd64.whl"
    assert "numpy-1.0-cp315" in send("/missions/" + key + "?ask=targets").text
    assert not claim(store, now + 2)
    assert finish(
        store, claim(store, now + 21600), now + 21600, reply=result("1.0-py3-none-any.whl", serial=2)
    )
    assert send(draft + "exact").status_code == 409
    current = send(uri + "blockers").json()["rows"][0]
    assert current["status"] == "pending" and not current["strategies"]
    assert send(uri + "changes").json()["pending"] == 1
    assert finish(
        store, claim(store, now + 23400), now + 23400, reply=result("1.0-py3-none-any.whl", serial=3)
    )
    assert not send(uri + "blockers").json()["rows"]
    event = send(uri + "changes").json()["rows"][0]
    assert event["before"]["status"] == "gap" and event["after"]["status"] == "match"
    assert "Confirmed · Matched" in send("/missions/" + key + "?ask=changes").text
    new = PLAN | {"revision": 1, "rules": {"numpy": "==1.0"}}
    assert send("/v1/missions/" + key + "/revisions", "POST", json=new).status_code == 200
    assert send(uri + "changes&rev=1").status_code == 409
    assert not send(uri + "changes").json()["rows"]


def test_questions_stale_and_failed_never_pin(send, store):
    key = send("/v1/missions", "POST", json=PLAN).json()["id"]
    now = time.time()
    assert finish(store, claim(store, now), now, reply=result("1.0.tar.gz"))
    with store.write() as s:
        from app.db.models import Requirement

        req = s.scalar(select(Requirement))
        req.observed = req.observed | {"checked": now - 43210}
    url = "/v1/missions/" + key + "?ask=blockers"
    row = send(url).json()["rows"][0]
    assert row["status"] == "stale" and not row["strategies"]
    with store.write() as s:
        s.scalar(select(Requirement)).error = "Unavailable"
    row = send(url).json()["rows"][0]
    assert row["status"] == "error" and not row["strategies"]


def test_inbox_views_are_scoped_before_pagination(send, store):
    from test_outcomes import notice

    with store.write() as s:
        entries = [notice("local", 100 + i, str(i)) for i in range(202)]
        for item in entries[101:]:
            item.seen = 999
            item.decision = "retry"
            item.decided = 990
        s.add_all(entries)
    for view in ("unread", "unanswered"):
        url = "/v1/me/inbox?view=" + view
        first = send(url).json()
        assert len(first) == 100 and first[0]["id"] == entries[100].id
        suffix = f"&before={first[-1]['id']}"
        assert send(url + suffix).json()[0]["id"] == entries[0].id
        assert f"?view={view}&amp;before=" in send("/inbox?view=" + view).text
    note = entries[0]
    path = f"/inbox/{note.id}"
    single = f"?alert={note.id}"
    api = "/v1/me/inbox"
    assert send(api + single).json()[0]["seen"] is None
    for invalid in ("?view=invalid", "?view=//outside", "?before=20&alert=3", "?alert=-1"):
        assert send(api + invalid).status_code == 422
        assert send(path + "/read" + invalid, "POST").status_code == 422
    assert send(api + single).json()[0]["seen"] is None
    suffix = f"?view=unread&before={entries[1].id}"
    assert send(path + "/read" + suffix, "POST").headers["location"] == "/inbox" + suffix
    assert send(api + suffix).json() == []
    seen = send(api + single).json()[0]["seen"]
    assert seen and send(path + "/read" + single, "POST").status_code == 303
    assert send(api + single).json()[0]["seen"] == seen
    assert send(path + "/unread" + single, "POST").headers["location"] == "/inbox" + single
    suffix = suffix.replace("unread", "unanswered")
    posted = send(path + "/decision" + suffix, "POST", data={"choice": "none"})
    assert posted.headers["location"] == "/inbox" + suffix
    assert send(api + suffix).json() == []
    assert send(api + single).json()[0]["seen"] is None
    assert send(api + "?view=corrections").json() == []


def test_receipt_is_pinned_to_confirmed_change(send, store, mission):
    from test_pilot import GAP, OK, UNCHANGED

    from app.domain.catalog import Plan
    from app.domain.missions import save

    original = mission()
    for at, reply in [(100, result(GAP)), (21700, result(OK, serial=2)), (23500, UNCHANGED)]:
        assert finish(store, claim(store, at), at, reply=reply)
    row = send("/v1/me/inbox").json()[0]
    proof = row["items"][0]["evidence"]
    assert proof["confirmed"] == 23500 and proof["after"]["serial"] == 2
    assert proof["before"]["serial"] == 1 and proof["after"]["file"] == "numpy-" + OK
    with store.write() as s:
        save(s, "local", Plan("New rule", DEFAULT, {"numpy": ">=2"}), 23600, "edit", original.id, 1)
    assert finish(store, claim(store, 46000), 46000, reply=result("2.0-py3-none-any.whl", serial=3))
    assert send(f"/v1/me/inbox?alert={row['id']}").json() == [row]
    html = send(f"/inbox?alert={row['id']}").text
    assert "numpy-" + OK in html and "PyPI serial 2" in html and "PyPI serial 3" not in html
    assert "New rule" not in html and "?rev=1" in html
    with store.write() as s:
        record = s.get(Notice, row["id"])
        record.items = [dict(record.items[0], revision=2)]
    assert send(f"/v1/me/inbox?alert={row['id']}").json()[0]["items"][0]["evidence"] is None


def test_downloadable_community_replay_does_not_write_to_inbox(send):
    assert "/replay/community" in send("/replay").text
    inline = send("/replay/community")
    download = send("/replay/community?download=true")
    assert inline.status_code == download.status_code == 200
    assert inline.content == download.content
    assert download.headers["content-disposition"].startswith("attachment;")
    assert "content-disposition" not in inline.headers
    assert "Synthetic replay" in inline.text and "Private upgrade" not in inline.text
    assert "<script" not in inline.text and 'src="http' not in inline.text
    assert "The shared result is withdrawn" in inline.text
    assert send("/v1/me/inbox").json() == []
    assert send("/v1/missions").json() == []
