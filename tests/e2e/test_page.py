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
        page.click(f"label:has(input[value={view}])")
        expect(page.locator("g.node").first).to_be_visible()
    module(page, "security").locator("rect").first.click()
    title = page.locator("title", has_text="aws_security_group.database")
    page.locator("g.node.resource", has=title).locator("circle").click()
    expect(page.locator("#details")).to_contain_text("Changed attributesingress")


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


def saved(page, button):
    with page.expect_download() as download:
        page.click(button)
    return download.value.path().read_bytes()


def test_change_report(page):
    page.click("#example-diff")
    page.click("#tab-changes")
    rows = page.locator("#report-rows tr")
    expect(rows).to_have_count(12)
    page.select_option("#report-status", "removed")
    expect(rows).to_have_count(3)
    assert b"| removed |" in saved(page, "#report-download")
    page.select_option("#report-status", "")
    page.fill("#report-text", "ingress")
    expect(rows).to_have_count(1)
    rows.locator("button").click()
    expect(page.locator("#details")).to_contain_text("Blast radius")


def test_state_has_no_report(page):
    page.click("#example-state")
    expect(page.locator("#status")).to_contain_text("68 resources")
    expect(page.locator("#tab-changes")).to_be_hidden()


def test_image_export(page):
    page.click("#example-diff")
    expect(page.locator("#export-png")).to_be_enabled()
    for view in ("layers", "matrix"):
        page.click(f"label:has(input[value={view}])")
        svg = saved(page, "#export-svg")
        assert svg.startswith(b"<svg") and b"class=" not in svg and b"fill=" in svg
        png = saved(page, "#export-png")
        assert png.startswith(b"\x89PNG") and len(png) > 5_000


def test_open_another_keeps_the_older_state_for_comparing(page):
    older = "src/tfviz/site/examples/platform.tfstate"
    page.set_input_files("#state-file", older)
    expect(page.locator("#start")).to_be_hidden()
    page.click("#new")
    expect(page.locator("#workspace")).to_be_hidden()
    page.set_input_files("#other-file", "src/tfviz/site/examples/platform-drifted.tfstate")
    expect(page.locator("#status")).to_contain_text("3 added, 6 changed, 3 removed")


def test_provider_upgrade_scenario(page):
    page.click("#example-upgrade")
    expect(page.locator("#status")).to_contain_text("changed")
    page.click("#tab-changes")
    rows = page.locator("#report-rows tr")
    expect(rows).to_have_count(10)
    page.fill("#report-text", "moved to")
    expect(rows).to_have_count(1)
    expect(rows).to_contain_text("aws_s3_bucket_object")


def test_title_returns_to_a_clean_start(page):
    page.click("#example-diff")
    expect(page.locator("#workspace")).to_be_visible()
    page.click("h1 a")
    expect(page.locator("#state-file")).to_be_enabled()
    expect(page.locator("#start")).to_be_visible()
    expect(page.locator("#workspace")).to_be_hidden()
    expect(page.locator("g.node")).to_have_count(0)
