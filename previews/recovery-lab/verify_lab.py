"""Replay the bundled lab without network access in an isolated Chromium context."""

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

LAB = Path(__file__).resolve().parent.parent / "Ryvex-Recovery-Lab.html"


def exercise(browser, width, height):
    context = browser.new_context(
        viewport={"width": width, "height": height},
        offline=True,
        reduced_motion="reduce" if width < 600 else "no-preference",
    )
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "request",
        lambda r: (
            errors.append(r.url[:90]) if r.url.startswith(("http:", "https:")) else None
        ),
    )
    page.set_default_timeout(12000)
    page.goto(LAB.as_uri())
    try:
        assert not errors, errors
        page.select_option("#speed", "4")
        if width < 600:
            assert page.inner_text("#phase") == "Paused"
            page.click("#play")
        page.locator("#skip").get_by_text("Skip 60 s", exact=True).wait_for(
            timeout=32000
        )
        assert page.inner_text("#scanned") == "03"
        assert page.inner_text("#matched") == "03"
        assert page.inner_text("#gaps") == "00"
        assert page.inner_text("#phase") == "1 failed"
        page.screenshot(path=str(LAB.parent / f"lab-wait-{width}.png"))
        page.click("#skip")
        page.get_by_role("button", name="Retry 1", exact=True).click()
        page.locator("#phase").get_by_text("Complete", exact=True).wait_for()
        assert page.inner_text("#scanned") == "04"
        assert page.inner_text("#matched") == "03"
        assert page.inner_text("#gaps") == "01"
        assert page.locator('#log [data-kind="recover"]').count() == 1
        times = page.locator("#log time").evaluate_all(
            "nodes=>nodes.map(n=>Date.parse(n.dateTime))"
        )
        assert times == sorted(times)
        assert times[-1] - times[0] >= 60000
        page.get_by_role("button", name="Inspect gap", exact=True).click()
        assert "win_amd64" in page.inner_text("#file")
        page.screenshot(path=str(LAB.parent / f"lab-review-{width}.png"))
        page.select_option("#activityView", "worker")
        assert page.locator('#log [data-origin="patrol"]:visible').count() == 0
        assert page.locator('#log [data-origin="worker"]:visible').count() > 0
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.click("#closeCard")
        page.click("#restart")
        assert page.inner_text("#scanned") == "00"
        assert page.locator("#skip").is_hidden()
        assert not errors, errors
        print(
            width,
            "offline retry, terminal filters, evidence and replay passed",
            flush=True,
        )
    except Exception:
        print(
            "Errors",
            errors[:3],
            "text",
            page.locator("body").inner_text()[:220],
            flush=True,
        )
        raise
    finally:
        context.close()


if __name__ == "__main__":
    with sync_playwright() as p:
        b = p.chromium.launch(
            headless=True,
            executable_path=sys.argv[1],
            chromium_sandbox=True,
            args=[
                "--disable-background-networking",
                "--host-resolver-rules=MAP * ~NOTFOUND",
            ],
        )
        try:
            for width, height in [(1280, 820), (375, 812), (320, 700)]:
                exercise(b, width, height)
        finally:
            b.close()
