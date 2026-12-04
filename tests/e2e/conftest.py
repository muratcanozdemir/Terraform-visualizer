import os
from threading import Thread

import pytest
from playwright.sync_api import expect, sync_playwright

from tfviz.__main__ import create_server
from tfviz.preprocess import SITE_DIR

expect.set_options(timeout=60_000)


@pytest.fixture(scope="session")
def url():
    if not (SITE_DIR / "vendor/pyodide.asm.wasm").exists():
        pytest.fail("Run scripts/vendor.py first.")
    with create_server(0) as server:
        server.RequestHandlerClass.func.log_message = lambda *args: None
        Thread(target=server.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{server.server_port}/"
        server.shutdown()


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as playwright:
        # Set BROWSER_CHANNEL=chrome to use an installed Chrome
        yield playwright.chromium.launch(channel=os.environ.get("BROWSER_CHANNEL"))


@pytest.fixture
def page(browser, url):
    """A loaded page that fails the test on script errors or requests to another origin."""
    context = browser.new_context(viewport={"width": 1280, "height": 1000}, accept_downloads=True)
    page = context.new_page()
    errors: list[str] = []
    foreign: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    context.on(
        "request",
        lambda r: foreign.append(r.url) if not r.url.startswith((url, "blob:", "data:")) else None,
    )
    page.goto(url)
    expect(page.locator("#state-file")).to_be_enabled()
    yield page
    context.close()
    assert not errors
    assert not foreign
