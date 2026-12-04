"""Take the documentation screenshots from the example states. Run with `make screenshots`."""

import os
import threading
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from tfviz.__main__ import create_server

OUT = Path(__file__).parent.parent / "docs" / "images"


def main() -> None:
    server = create_server(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/"
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        # BROWSER_CHANNEL=chrome uses an installed Chrome
        browser = playwright.chromium.launch(channel=os.environ.get("BROWSER_CHANNEL"))
        page = browser.new_page(viewport={"width": 1280, "height": 780})

        def start() -> None:
            page.goto(url)
            expect(page.locator("#state-file")).to_be_enabled(timeout=60_000)

        def shot(name: str) -> None:
            page.mouse.move(0, 0)
            page.screenshot(path=OUT / f"{name}.png")

        start()
        shot("start")
        page.click("#example-diff")
        expect(page.locator("g.node").first).to_be_visible()
        shot("map")
        page.click("#tab-changes")
        expect(page.locator("#report-rows tr").first).to_be_visible()
        shot("changes")
        page.get_by_text("module.security.aws_security_group.database").click()
        expect(page.locator("#inspector")).to_be_visible()
        page.wait_for_timeout(1000)  # let the zoom settle
        shot("resource")
        start()
        page.click("#example-upgrade")
        page.click("#tab-changes")
        expect(page.locator("#report-rows tr").first).to_be_visible()
        shot("upgrade")
        browser.close()
    server.shutdown()


if __name__ == "__main__":
    main()
