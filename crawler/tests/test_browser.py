"""Opt-in real Chromium rehearsal. Only the temporary local test ingress resolves."""

import base64
import hashlib
import os
import time
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from conftest import result
from sqlalchemy import select
from test_beta import AUTH, CALLBACK, FLOW, ORIGIN, SESSION, invitation
from test_edge import HOST, local_edge

from app.db.models import Identity, Member, Notice, Publication
from app.domain import community, corrections, members, trust
from app.domain.catalog import DEFAULT, Plan
from app.domain.missions import save
from app.jobs.worker import claim, finish
from app.sources.pypi import SourceError

BROWSER = os.getenv("RYVEX_TEST_BROWSER")
PRIVATE = "Browser lab private"
PUBLIC = "Shared wheel watch"


def sign_in(browser, store, google, handle, width):
    ctx = browser.new_context(viewport={"width": width, "height": 844}, service_workers="block")
    page = ctx.new_page()
    page.set_default_timeout(6000)
    authorize(page, google, handle, invitation(store, handle))
    return page


def authorize(page, google, handle, invite="", *, cancel=False, denied=False):
    page.goto(ORIGIN + "/login")
    page.locator("input[name=invitation]").fill(invite)

    # Intercept the second hop of the browser's redirect chain. Playwright
    # page.route only handles its initial request, which belongs to Ryvex.
    session = page.context.new_cdp_session(page)
    session.send("Fetch.enable", {"patterns": [{"urlPattern": AUTH + "?*"}]})

    def consent(event):
        request = event["request"]
        assert request["method"] == "GET"
        assert not any(name.lower() == "cookie" for name in request["headers"])
        query = parse_qs(urlsplit(request["url"]).query)
        assert query["redirect_uri"] == [ORIGIN + CALLBACK]
        assert query["scope"] == ["openid"]
        assert not invite or invite not in request["url"]
        flow = next(c for c in page.context.cookies(ORIGIN) if c["name"] == FLOW)
        assert flow["secure"] and flow["httpOnly"] and flow["sameSite"] == "Lax"
        google.verifier = flow["value"]
        google.nonce = query["nonce"][0]
        google.claims = {"sub": "synthetic-" + handle}
        reply = {"error": "access_denied"} if cancel else {"code": "example"}
        uri = ORIGIN + CALLBACK + "?" + urlencode({**reply, "state": query["state"][0]})
        session.send(
            "Fetch.fulfillRequest",
            {
                "requestId": event["requestId"],
                "responseCode": 302,
                "responseHeaders": [
                    {"name": "Location", "value": uri},
                    {"name": "Cache-Control", "value": "no-store"},
                ],
            },
        )

    # The test browser has no external DNS. Only the simulated provider responds.
    session.once("Fetch.requestPaused", consent)
    with page.expect_response(ORIGIN + "/auth/start") as response:
        page.locator(".google-signin").click(no_wait_after=True)
    assert response.value.status == 303
    assert response.value.headers["location"].startswith(AUTH + "?")
    failed = cancel or denied
    page.wait_for_url(ORIGIN + ("/login?retry=1" if failed else "/missions"))
    session.detach()
    cookies = {c["name"] for c in page.context.cookies(ORIGIN)}
    assert FLOW not in cookies and (SESSION in cookies) == (not failed)
    if failed:
        page.get_by_role("alert").wait_for()
        assert not page.locator("input[name=invitation]").input_value()


def membership(browser, owner, google, scheduler):
    handle = "returning"
    page = browser.new_page(viewport={"width": 375, "height": 820}, service_workers="block")
    page.set_default_timeout(6000)
    invite = invitation(owner, handle)
    authorize(page, google, handle, invite, cancel=True)
    assert google.exchanges == 0
    fits(page)
    authorize(page, google, handle, invite)
    for width in (320, 375, 1024):
        page.set_viewport_size({"width": width, "height": 845})
        fits(page)
        picker = page.get_by_label("Starter watchlist").bounding_box()
        assert picker and picker["width"] >= min(400, width - 110)
        assert picker["height"] >= 42
    page.set_viewport_size({"width": 375, "height": 820})
    for label, projects in [
        ("Data analysis", {"numpy", "pandas", "duckdb", "pyarrow"}),
        ("Web API", {"fastapi", "uvicorn", "pydantic-core", "orjson"}),
        ("Machine learning", {"numpy", "scipy", "scikit-learn", "matplotlib"}),
    ]:
        fits(page)
        page.get_by_label("Starter watchlist").select_option(label=label)
        page.get_by_role("button", name="Review packages →").click()
        assert (
            set(
                page.locator("[name=projects]:checked").evaluate_all("rows => rows.map(row=>row.value)")
            )
            == projects
        )
        assert page.locator("#name").input_value() == ""
        page.locator('main a[href="/missions"]').first.click()
    page.get_by_role("link", name="Browse shared watches").click()
    page.wait_for_url(ORIGIN + "/discover")
    page.goto(ORIGIN + "/account")
    page.get_by_role("button", name="Sign out here").click()
    page.wait_for_url(ORIGIN + "/login")
    assert SESSION not in {c["name"] for c in page.context.cookies(ORIGIN)}
    authorize(page, google, "unknown", invite, denied=True)
    authorize(page, google, handle)
    page.goto(ORIGIN + "/account")
    assert handle in page.inner_text("main")
    with owner.write() as s:
        s.get(Identity, s.get(Member, handle).workspace).disabled = True
        members.revoke(s, handle)
    page.reload()
    page.wait_for_url(ORIGIN + "/login")
    page.context.clear_cookies()
    authorize(page, google, handle, denied=True)


def fits(page):
    page.evaluate("document.fonts.ready")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), page.url


def blocker_workflow(page, private_url):
    page.set_viewport_size({"width": 375, "height": 812})
    page.goto(private_url)
    page.locator('#ask a[href*="ask=blockers"]').click()
    page.locator(".answer-row").wait_for()
    fits(page)
    page.emulate_media(reduced_motion="reduce")
    page.get_by_text("Start patrol here", exact=False).click()
    page.locator('#activityView[data-connected="true"]').wait_for()
    assert page.locator("#card").is_hidden()
    assert "Kestrel → numpy" in page.locator("#log").inner_text()
    assert page.locator("#phase").inner_text() == "Paused"
    page.locator("#speed").select_option("4")
    page.locator("#play").click()
    page.locator("#phase").get_by_text("Complete", exact=True).wait_for(timeout=14000)
    assert "CACHE" in page.locator("#log").inner_text()
    assert "GAP" in page.locator("#log").inner_text()
    assert page.locator("#gaps").text_content() == "01"
    fits(page)
    page.get_by_role("button", name="Scan numpy", exact=True).click()
    page.locator("#watchOne").click()
    page.locator('#ask a[href*="strategy=exact"]').click()
    assert page.locator('[name="rule-numpy"]').input_value() == "==1.0"
    assert page.locator("[name=projects]:checked").count() == 1
    page.locator("#builder button[type=submit]").click()
    page.get_by_text("Share a copy", exact=True).wait_for()
    assert page.url != private_url
    page.goto(private_url)
    page.get_by_text("Open network", exact=False).click()
    page.locator('#activityView[data-connected="true"]').wait_for()
    page.locator("#speed").select_option("4")
    page.locator("#play").click()
    page.locator("#phase").get_by_text("Complete", exact=True).wait_for(timeout=14000)
    page.locator("#activityView").select_option("worker")
    assert page.locator("#log .entry:visible").count() == 0
    fits(page)


def scenario(browser, owner, google, scheduler):
    creator = sign_in(browser, owner, google, "creator", 1360)
    reader = sign_in(browser, owner, google, "subscriber", 365)
    guest = sign_in(browser, owner, google, "third-user", 768)
    creator.goto(ORIGIN + "/missions/new?project=numpy")
    creator.locator("#name").fill(PRIVATE)
    creator.locator("#builder button[type=submit]").click()
    creator.get_by_text("Share a copy", exact=True).wait_for()
    private_url = creator.url
    creator.get_by_text("Share a copy", exact=True).click()
    creator.locator("[name=title]").fill(PUBLIC)
    creator.locator("[name=reviewed]").check()
    creator.locator("button.cta").click()
    creator.wait_for_url(ORIGIN + "/sharing")
    reader.goto(ORIGIN + "/discover")
    assert PUBLIC not in reader.locator("body").inner_text()
    with owner.write() as s:
        copy = s.scalar(select(Publication).filter_by(state="pending"))
        community.decide(s, copy.id, "approve", time.time())
    reader.reload()
    fits(reader)
    reader.locator('a[href="/watch/' + copy.id + '"]').first.click()
    assert PRIVATE not in reader.content()
    with reader.expect_response(ORIGIN + "/watch/" + copy.id + "/follow") as posted:
        reader.get_by_role("button", name="Follow", exact=True).click()
    assert posted.value.status == 303, (posted.value.status, reader.locator("body").inner_text()[:120])
    assert "Unfollow" in reader.locator("body").inner_text(), reader.locator("body").inner_text()[:180]
    reader.get_by_role("button", name="Unfollow", exact=True).wait_for()
    fits(reader)
    response = guest.goto(private_url)
    assert response.status == 404 and PRIVATE not in guest.content()
    base = time.time() + 1
    for stamp, reply in [
        (base, result("1.0.tar.gz")),
        (base + 21600, result("1.0-py3-none-any.whl", serial=2)),
        (base + 23400, result("1.0-py3-none-any.whl", serial=3)),
    ]:
        job = claim(scheduler, stamp)
        assert job and finish(scheduler, job, stamp, reply=reply)
        if stamp == base:
            blocker_workflow(creator, private_url)
    assert not finish(scheduler, job, stamp, reply=reply)
    changes = creator.locator('#log [data-origin="worker"][data-kind="confirmed"]')
    changes.first.wait_for()
    assert changes.count() == 1 and "numpy" in changes.first.inner_text()
    creator.locator('#log [data-kind="ready"]').wait_for()
    events = creator.locator("#log [data-event-id]").evaluate_all(
        "rows => rows.map(row => Number(row.dataset.eventId))"
    )
    assert len(events) >= 3 and events == sorted(set(events))
    assert creator.locator("#log .entry:visible").count() == len(events)
    assert creator.locator("#log [data-origin=patrol]:visible").count() == 0
    creator.locator("#activityView").select_option("patrol")
    assert changes.first.is_hidden()
    assert "CACHE" in creator.locator("#log").inner_text()
    creator.locator("#activityView").select_option("all")
    assert changes.first.is_visible()
    network_url = creator.url
    # A second tab pauses the same mission. Its live network must leave the
    # active patrol view and the saved link must honor the new state.
    other = creator.context.new_page()
    other.goto(private_url)
    other.get_by_role("button", name="Pause", exact=True).click()
    other.get_by_role("button", name="Resume", exact=True).wait_for()
    other.close()
    creator.bring_to_front()
    creator.wait_for_url(private_url)
    creator.goto(network_url)
    assert creator.url == private_url
    creator.set_viewport_size({"width": 1360, "height": 844})
    with owner.sessions() as s:
        assert len(list(s.scalars(select(Notice)))) == 2
    for page in (creator, reader, guest):
        page.goto(ORIGIN + "/inbox")
        fits(page)
        assert page.locator("article.notice").count() == (0 if page is guest else 1)
    assert PRIVATE in creator.locator("body").inner_text()
    assert PRIVATE not in reader.content() and PUBLIC in reader.locator("body").inner_text()
    for page in (creator, reader):
        receipts = page.locator("details.receipt")
        assert receipts.count() == (2 if page is creator else 1)
        for receipt in receipts.all():
            receipt.locator("summary").click()
            facts = receipt.locator(".snapshots").inner_text()
            assert "numpy-1.0-py3-none-any.whl" in facts
            assert "PyPI serial 1" in facts and "PyPI serial 3" in facts
            fits(page)
        assert ("numpy==1.0" in page.locator("body").inner_text()) == (page is creator)
    reader.get_by_role("link", name="Unread", exact=True).click()
    reader.get_by_role("button", name="Mark read").click()
    reader.get_by_text("No unread alerts", exact=True).wait_for()
    reader.get_by_role("link", name="No decision", exact=True).click()
    reader.get_by_role("button", name="Mark unread").click()
    reader.get_by_role("button", name="Mark read").wait_for()
    reader.get_by_role("link", name="All alerts", exact=True).click()
    reader.locator("details.decision summary").click()
    reader.locator('button[value="retry"]').click()
    reader.locator('button[value="retry"][aria-pressed="true"]').wait_for(state="attached")
    reader.goto(ORIGIN + "/watch/" + copy.id)
    assert "numpy-1.0-py3-none-any.whl" in reader.locator("body").inner_text()
    creator.goto(ORIGIN + "/sharing")
    creator.get_by_text("Withdraw", exact=True).click()
    creator.get_by_role("button", name="Confirm withdrawal").click()
    creator.get_by_text("withdrawn", exact=False).first.wait_for()
    assert reader.reload().status == 404
    reader.goto(ORIGIN + "/inbox")
    assert PUBLIC not in reader.content()


def correction_workflow(browser, owner, google, scheduler):
    # Exercise the review gate and correction via the restricted HTTPS web role.
    page = sign_in(browser, owner, google, "reporter", 320)
    base = time.time() - 24000
    with owner.write() as s:
        trust.verify(s, "reporter", True)
        members.issue(s, "editor", base)
        s.flush()
        curator = s.get(Member, "editor").workspace
        private = save(s, curator, Plan(PRIVATE, DEFAULT, {"numpy": ""}), base, "demo")
        pub = community.submission(s, curator, private.id, PUBLIC, 1, base)
        community.decide(s, pub.id, "approve", base)
    listing = ORIGIN + "/watch/" + pub.id
    page.goto(listing)
    page.get_by_role("button", name="Follow", exact=True).click()
    page.get_by_role("button", name="Unfollow", exact=True).wait_for()
    for seconds, reply in [
        (0, result("1.0.tar.gz")),
        (21600, result("1.0-py3-none-any.whl", serial=2)),
        (23400, result("1.0-py3-none-any.whl", serial=3)),
    ]:
        stamp = base + seconds
        assert finish(scheduler, claim(scheduler, stamp), stamp, reply=reply)
    page.goto(ORIGIN + "/inbox")
    page.locator("details.receipt summary").click()
    fits(page)
    page.get_by_role("link", name=PUBLIC, exact=False).click()
    page.get_by_role("button", name="Evidence looks wrong").click()
    page.get_by_text("Evidence reported for review", exact=False).wait_for()
    with owner.write() as s:
        (row,) = trust.reports(s)
        delivery = corrections.correct(s, row["response"], pub.id, "file", time.time(), apply=True)
        assert delivery["new_correction_notices"] == 1
    assert page.goto(listing).status == 404
    page.goto(ORIGIN + "/inbox")
    page.get_by_role("link", name="Corrections", exact=True).click()
    page.get_by_role("heading", name="Evidence correction").wait_for()
    assert page.locator("article.notice").count() == 2
    assert PUBLIC not in page.content() and PRIVATE not in page.content()
    assert "numpy-1.0" not in page.content() and pub.id not in page.content()
    fits(page)
    page.get_by_role("link", name="Original alert", exact=False).click()
    page.get_by_text("Corrected ·", exact=True).wait_for()
    assert page.locator("article.notice").count() == 1
    assert not page.locator("details.decision").count()
    fits(page)


def outage(browser, owner, google, scheduler):
    page = sign_in(browser, owner, google, "resilience", 375)
    page.goto(ORIGIN + "/missions/new?project=numpy,pandas")
    page.locator("#name").fill("Retry rehearsal")
    page.locator("#builder button[type=submit]").click()
    page.get_by_text("Share a copy", exact=True).wait_for()
    private_url = page.url
    base = time.time() + 1
    first = claim(scheduler, base)
    assert first.project == "numpy"
    assert finish(scheduler, first, base, reply=result("1.0-py3-none-any.whl"))
    second = claim(scheduler, base + 2)
    assert second.project == "pandas"
    assert finish(scheduler, second, base + 2, error=SourceError("PyPI HTTP 429", 429, 60))
    page.locator('#results [data-state="error"]').wait_for()
    assert "1 of 2 matched" in page.locator(".summary").inner_text()
    page.emulate_media(reduced_motion="reduce")
    page.clock.install()
    page.add_init_script("Object.defineProperty(window,'EventSource',{value:undefined})")
    scans = []

    def observe(request):
        url = urlsplit(request.url)
        if url.path.startswith("/api/scan/"):
            scans.append((url.path.split("/")[3], parse_qs(url.query).get("revision")))

    page.on("request", observe)
    page.get_by_text("Open network", exact=False).click()
    page.locator('#activityView[title*="Polling"]').wait_for()
    page.locator("#speed").select_option("4")
    page.locator("#play").click()
    page.get_by_role("button", name="Details", exact=True).wait_for(timeout=22000)
    assert page.locator("#phase").inner_text() == "1 failed"
    assert page.locator("#matched").inner_text() == "01"
    assert page.locator("#gaps").inner_text() == "00"
    page.locator("#play").click()
    assert page.locator("#rescan").is_disabled()
    assert "Retry after" in page.locator("#file").inner_text()
    fits(page)
    assert scans == [("numpy", ["1"]), ("pandas", ["1"])]
    assert claim(scheduler, base + 58) is None
    retry = claim(scheduler, base + 63)
    assert retry.project == "pandas"
    assert finish(scheduler, retry, base + 63, reply=result("1.0.tar.gz", name="pandas"))
    # Advance the browser's monotonic retry timer without a real minute-long sleep.
    page.clock.fast_forward(90000)
    page.locator('#log [data-kind="fetch"]').wait_for()
    page.clock.fast_forward(35000)
    page.get_by_role("button", name="Retry 1", exact=True).click()
    page.locator("#phase").get_by_text("Complete", exact=True).wait_for(timeout=14000)
    assert scans == [("numpy", ["1"]), ("pandas", ["1"]), ("pandas", ["1"])]
    assert page.locator("#matched").inner_text() == "01"
    assert page.locator("#gaps").inner_text() == "01"
    assert "Retrying 1 failed check" in page.locator("#log").inner_text()
    assert "HTTP 429" in page.locator("#log").inner_text()
    assert page.locator('#log [data-kind="fetch"]').count() == 1
    page.goto(private_url)
    page.locator("#connection").get_by_text("Polling · UTC", exact=True).wait_for()
    assert page.locator('#results [data-state="gap"]').count() == 1
    later = base + 21601
    job = claim(scheduler, later)
    assert job.project == "numpy"
    assert finish(scheduler, job, later, error=SourceError("Synthetic timeout"))
    page.clock.fast_forward(61000)
    page.clock.fast_forward(500)
    page.locator("#events").get_by_text("numpy · Synthetic timeout", exact=True).wait_for()
    assert page.locator('#results [data-state="error"]').count() == 1
    with owner.sessions() as s:
        assert not list(s.scalars(select(Notice)))


@pytest.mark.parametrize("workflow", [membership, scenario, correction_workflow, outage])
@pytest.mark.skipif(not BROWSER or os.getenv("RYVEX_EDGE_TEST") != "1", reason="opt-in Chromium check")
def test_browser_workflow(beta, scheduler, tmp_path, workflow):
    from cryptography import x509
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    from playwright.sync_api import sync_playwright

    owner, _, google, app = beta
    listener = {}
    with local_edge(tmp_path, app, listener), sync_playwright() as p:
        cert = x509.load_pem_x509_certificate(listener["cert"].read_bytes())
        data = cert.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
        pin = base64.b64encode(hashlib.sha256(data).digest()).decode()
        browser = p.chromium.launch(
            executable_path=BROWSER,
            headless=True,
            chromium_sandbox=True,
            args=[
                "--no-proxy-server",
                "--disable-background-networking",
                "--ignore-certificate-errors-spki-list=" + pin,
                f"--host-resolver-rules=MAP {HOST}:443 127.0.0.1:{listener['port']}, MAP * ~NOTFOUND",
            ],
        )
        try:
            workflow(browser, owner, google, scheduler)
        finally:
            browser.close()


@pytest.mark.skipif(not BROWSER, reason="opt-in Chromium check")
def test_local_status_refresh(store, mission, tmp_path):
    """Exercise real loopback status updates without polling the live crawler."""
    import socket
    from threading import Thread

    import uvicorn
    from playwright.sync_api import sync_playwright
    from test_edge import wait_ready

    from app.web.server import create_app

    now = time.time()
    mission(now=now - 22000, name="Synthetic status check")
    first = claim(store, now - 22000)
    assert finish(store, first, now - 21999, reply=result("1.0.tar.gz"))
    second = claim(store, now - 3)
    assert finish(store, second, now - 2, error=SourceError("Simulated rate limit", 429, 120))
    with socket.socket() as sock, sync_playwright() as runtime:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(
            uvicorn.Config(
                create_app(store, port=port),
                access_log=False,
                log_level="error",
                ws="none",
                proxy_headers=False,
            )
        )
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            wait_ready(lambda: server.started)
            browser = runtime.chromium.launch(
                executable_path=BROWSER,
                headless=True,
                chromium_sandbox=True,
                args=[
                    "--no-proxy-server",
                    "--disable-background-networking",
                    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
                ],
            )
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            page.set_default_timeout(6000)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.clock.install()
            url = f"http://127.0.0.1:{port}/status"
            page.goto(url)
            assert "HTTP 429" in page.inner_text(".queue-row:not(.queue-heading)")
            assert "Synthetic status check" not in page.content()
            page.locator(".hour").first.focus()
            page.keyboard.press("End")
            page.get_by_role("button", name="Previous hour").click()
            assert "0 failed" in page.inner_text(".hour-detail")
            page.get_by_role("button", name="Next hour").click()
            assert page.get_by_role("button", name="Next hour").is_disabled()
            assert "1 failed" in page.inner_text(".hour-detail")
            fits(page)
            page.screenshot(path=tmp_path / "status.png", full_page=True)
            page.set_viewport_size({"width": 375, "height": 812})
            fits(page)
            page.screenshot(path=tmp_path / "phone.png", full_page=True)
            page.route(url, lambda route: route.fulfill(status=503, body="Temporary outage"), times=1)
            page.clock.fast_forward(16000)
            page.locator("#status-warning").wait_for()
            assert page.inner_text(".service-health h2") == "Unknown"
            assert "HTTP 429" in page.inner_text(".queue-row:not(.queue-heading)")
            page.click("#auto-status")
            page.clock.fast_forward(31000)
            assert page.locator("#status-warning").is_visible()
            page.click("#auto-status")
            page.locator("#status-warning").wait_for(state="hidden")
            assert page.inner_text(".service-health h2") != "Unknown"
            assert "1 failed" in page.inner_text(".hour-detail")
            assert not errors
            browser.close()
        finally:
            server.should_exit = True
            thread.join(5)
            assert not thread.is_alive()


@pytest.mark.skipif(not BROWSER, reason="opt-in Chromium check")
def test_downloaded_community_replay_is_offline(tmp_path):
    from playwright.sync_api import sync_playwright

    from app.community_replay import render

    offline = tmp_path / "replay.html"
    offline.write_text(render(), encoding="utf-8")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=BROWSER,
            headless=True,
            chromium_sandbox=True,
            args=["--disable-background-networking", "--host-resolver-rules=MAP * ~NOTFOUND"],
        )
        try:
            page = browser.new_page(offline=True, java_script_enabled=False)
            errors = []
            requests = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
            page.on("request", lambda req: requests.append(req.url.split(":")[0]))
            page.goto(offline.as_uri())
            page.set_default_timeout(3000)
            assert page.get_by_role("radio", name="02 Arrival", exact=True).count() == 1
            for width in (1280, 375, 320):
                page.set_viewport_size({"width": width, "height": 850})
                for step in range(1, 6):
                    panel = page.locator(f"#stage{step}")
                    assert panel.is_visible() and page.locator(".stage:visible").count() == 1
                    assert page.locator(".brand").bounding_box()["height"] < 35
                    fits(page)
                    if step == 3:
                        assert "numpy-2.0" in panel.inner_text()
                        page.screenshot(path=tmp_path / f"replay-{width}.png", full_page=True)
                    panel.locator(".actions label").last.click()
                assert page.locator("#stage1").is_visible()
            page.locator("#s1").focus()
            page.keyboard.press("ArrowRight")
            assert page.locator("#stage2").is_visible()
            page.keyboard.press("ArrowLeft")
            assert page.locator("#stage1").is_visible()
            assert not errors and set(requests) == {"file"}
        finally:
            browser.close()
