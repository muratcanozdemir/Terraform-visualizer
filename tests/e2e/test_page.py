from playwright.sync_api import expect


def module(page, name):
    return page.locator("g.node.module", has=page.locator("title", has_text=f"module.{name}"))


def test_drill_down_and_back(page):
    page.click("#example-state")
    expect(page.locator("#status")).to_contain_text("68 resources")
    module(page, "data").locator("rect").first.click()
    expect(page.locator("#breadcrumbs")).to_contain_text("data")
    expect(module(page, "data.module.postgres")).to_have_count(1)
    page.click("#breadcrumbs button >> text=root")
    expect(module(page, "network")).to_have_count(1)


def test_diff_views_and_changed_attributes(page):
    page.click("#example-diff")
    expect(page.locator("#status")).to_contain_text("3 added, 6 changed, 3 removed")
    for view in ("graph", "matrix", "layers"):
        page.select_option("#view", view)
        expect(page.locator("g.node").first).to_be_visible()
    module(page, "security").locator("rect").first.click()
    title = page.locator("title", has_text="aws_security_group.database")
    page.locator("g.node.resource", has=title).locator("circle").click()
    expect(page.locator("#details")).to_contain_text("Changed attributes: ingress")


def test_search_jumps_to_a_resource(page):
    page.click("#example-state")
    expect(page.locator("#status")).to_contain_text("68 resources")
    page.fill("#search", "aws_rds_cluster.main")
    expect(page.locator("#matches option")).to_have_count(1)
    page.fill("#search", page.locator("#matches option").get_attribute("value"))
    expect(page.locator("#details")).to_contain_text("Upstream")


def test_bad_file_is_explained(page):
    bad = {"name": "bad.json", "mimeType": "application/json", "buffer": b"nope"}
    page.set_input_files("#state-file", files=[bad])
    expect(page.locator("#status")).to_contain_text("Not valid JSON")
    expect(page.locator("g.node")).to_have_count(0)


def test_worker_cannot_reach_another_origin(page):
    outcome = page.workers[0].evaluate(
        "fetch('http://127.0.0.1:9/', {mode: 'no-cors'}).then(() => 'sent', () => 'blocked')"
    )
    assert outcome == "blocked"
