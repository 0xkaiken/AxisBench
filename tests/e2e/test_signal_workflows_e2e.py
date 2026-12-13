"""Public sample -> project -> result, with the actual input file as evidence."""

from __future__ import annotations

import csv
import io
import re

import pytest
from e2e_helpers import login
from playwright.sync_api import expect


def test_retry_from_dialog_restores_selected_technique_and_annotations(page, page_errors, live_server, e2e_artifact):
    """The first DSC request is shared by the explorer and the selected tab."""
    page.route("**/landing/examples/dsc.csv", lambda route: route.fulfill(status=503), times=1)
    page.goto(live_server)
    panel = page.get_by_role("tabpanel", name="DSC")
    expect(panel).to_contain_text("Sample unavailable")
    panel.get_by_role("button", name="Measure this sample").click()
    marker = page.get_by_role("slider", name="Marker B")
    expect(marker).to_have_attribute("aria-valuetext", "246 °C / -8.186 mW/mg")
    page.keyboard.press("Escape")
    expect(page.locator("#rec-read-0")).to_contain_text("mW/mg")
    # A different point must be measurable without changing tabs or reloading.
    panel.get_by_role("button", name="Tg 82 °C").click(timeout=5000)
    expect(marker).to_have_attribute("aria-valuetext", "82 °C / -0.975 mW/mg")
    assert not page_errors
    e2e_artifact({"marker_after_retry": marker.get_attribute("aria-valuetext")}, page=page)


def test_keyboard_probe_follows_the_selected_technique_while_csv_loads(page, page_errors, live_server, e2e_artifact):
    """A slow FTIR download used to leave the button pointing to the previous technique."""
    page.set_viewport_size({"width": 375, "height": 812})
    page.emulate_media(reduced_motion="reduce")
    pending = []
    page.route("**/landing/examples/ftir.csv", lambda route: pending.append(route))
    with page.expect_request("**/landing/examples/ftir.csv"):
        page.goto(live_server, wait_until="domcontentloaded")
    menu = page.get_by_role("button", name="Menu", exact=True)
    menu.press("Enter")
    page.keyboard.press("Tab")
    page.keyboard.press("Escape")
    expect(menu).to_be_focused()
    menu.press("Enter")
    page.locator("#mobile-menu").get_by_role("link", name="Techniques").press("Enter")
    page.get_by_role("tab", name="DSC").focus()
    for _ in range(3):
        page.keyboard.press("ArrowRight")
    expect(page.get_by_role("tab", name="FTIR", selected=True)).to_be_focused()
    page.keyboard.press("Tab")
    measure = page.get_by_role("button", name="Measure this sample")
    expect(measure).to_be_focused()
    page.keyboard.press("Enter")
    pending.pop().continue_()
    lab = page.get_by_role("dialog", name="FTIR sample")
    marker = lab.get_by_role("slider", name="Marker B")
    expect(marker).to_have_attribute("aria-valuetext", "1728 cm⁻¹ / 22.341 %T")
    marker.press("ArrowRight")
    # Moving right on this descending acquisition must decrease the wavenumber.
    reading = marker.get_attribute("aria-valuetext")
    assert reading == "1726 cm⁻¹ / 23.405 %T"
    measurement = lab.screenshot()
    page.keyboard.press("Escape")
    expect(measure).to_be_focused()
    assert not page_errors
    out = e2e_artifact({"marker_after_arrow": reading, "focus_returned": True})
    (out / "ftir.png").write_bytes(measurement)


def test_public_measurement_survives_example_import_and_tga_analysis(page, page_errors, live_server, e2e_artifact):
    login(page, live_server, user="sample-thermogram")
    page.goto(live_server)
    # Pick a point on the steep second step. The explorer, marker and
    # downloaded measurement must all refer to the very same sample.
    trace = page.locator(".rec__row").filter(has_text="TGA")
    readout = trace.locator(".rec__read span")
    expect(readout.first).to_contain_text("°C")
    lane = trace.locator(".rec__lane").bounding_box()
    page.get_by_role("button", name="Inspect TGA", exact=True).wait_for()
    page.mouse.click(lane["x"] + lane["width"] * (340 - 25) / (800 - 25), lane["y"] + lane["height"] / 2)
    temperature, mass = (float(s.split()[0]) for s in readout.all_text_contents())
    lab = page.get_by_role("dialog")
    marker_b = lab.locator("[data-reading='B']")
    expect(marker_b).to_be_visible()
    marker = marker_b.inner_text()
    lab.get_by_label("Marker A", exact=True).press("Home")
    lab.get_by_label("Marker B", exact=True).press("End")
    expect(lab.locator("[data-delta-y]")).to_contain_text("-68.2")
    with page.expect_download() as public:
        lab.get_by_role("link", name="Download CSV").click()
    original = public.value.path().read_bytes()
    rows = list(csv.reader(io.StringIO(original.decode("utf-8-sig"))))
    assert temperature == pytest.approx(340, abs=2)
    csv_mass = {float(x): float(y) for x, y in rows[1:]}[temperature]
    assert mass == pytest.approx(csv_mass, abs=0.005)
    assert marker == f"{temperature:g} °C / {round(csv_mass, 3):g} %"
    assert list(map(float, rows[1])) == pytest.approx([25, 100], abs=0.05)
    assert list(map(float, rows[-1])) == pytest.approx([800, 31.8], abs=0.05)

    lab.get_by_role("link", name="Open in AxisBench").click()
    expect(page.locator("#example-preview .js-plotly-plot")).to_be_visible(timeout=20000)
    with page.expect_download() as preview:
        page.get_by_role("button", name="Download CSV").click()
    assert preview.value.path().read_bytes() == original

    # Visiting and reloading a deep link must never add data without confirmation.
    page.reload()
    page.locator("#example-compare[href$='?example=TGA']").click(timeout=20000)
    page.wait_for_function("""() => {
        const g = document.querySelector('#compare-graph .js-plotly-plot');
        return g?.data?.length === 2 && g.data[0].name.includes('synthetic_tga_a.csv');
    }""")
    # Leave while the narrow plot is settling. Delayed resize attempts used
    # to run against a detached Plotly graph after returning to Import.
    desktop = page.viewport_size
    page.set_viewport_size({"width": 320, "height": 812})
    page.wait_for_function("""() => {
        const g = document.querySelector('#compare-graph .js-plotly-plot');
        return g?.clientWidth < 320 && Math.abs(g._fullLayout.width - g.clientWidth) < 1;
    }""")
    page.locator("#compare-demo-banner a").press("Enter")
    expect(page.locator("#example-technique")).to_have_value("TGA", timeout=20000)
    page.set_viewport_size(desktop)
    page.get_by_role("button", name="Add to project").click(timeout=20000)
    expect(page.locator("#datasets-summary-table td[data-dash-column='key']")).to_have_text(
        ["synthetic_tga_a.csv"], timeout=15000
    )
    page.locator("#modality-select-status .ta-import-next a").click()
    page.locator("#tga-open-run").click()
    page.click("#tga-run-btn:not([disabled])")
    losses = page.locator("#tga-steps-table td[data-dash-column='mass_loss_percent']")
    losses.first.wait_for(state="attached", timeout=60000)
    measured = [float(v) for v in losses.all_text_contents()]
    assert max(measured) == pytest.approx(44, abs=2)
    assert sum(measured) == pytest.approx(68.2, abs=2)
    quality = page.locator("#tga-result-quality").text_content()
    count = re.search(r"Warnings:\s*(\d+)", quality)
    assert count, quality
    warnings = int(count[1])
    banner = page.locator("#tga-run-status").inner_text()

    # Reopening is a read, not a second execution. Switching to another file
    # must also clear the previous file's plot and measured losses.
    plot = page.locator("#tga-result-figure .js-plotly-plot")
    traces = plot.evaluate("g => g.data.map(t => t.name)")
    page.locator(".sidebar a[href='/app/compare']").click()
    page.wait_for_selector("#compare-analysis-type")
    page.locator(".sidebar a[href='/app/tga']").click()
    expect(losses).to_have_count(len(measured), timeout=15000)
    assert [float(v) for v in losses.all_text_contents()] == measured
    assert plot.evaluate("g => g.data.map(t => t.name)") == traces
    assert warnings > 0 and f"warnings: {warnings}." in banner, (warnings, banner)

    page.goto(f"{live_server}/app/?example=TGA")
    page.locator("#example-variant").get_by_text("Run B", exact=True).click()
    page.get_by_role("button", name="Add to project").click()
    page.locator("#modality-select-status .ta-import-next a").click()
    selector = page.locator("#tga-dataset-select")
    expect(selector).to_have_value("synthetic_tga_b.csv", timeout=15000)
    selector.select_option("synthetic_tga_a.csv")
    expect(losses).to_have_count(len(measured), timeout=15000)
    selector.select_option("synthetic_tga_b.csv")
    expect(losses).to_have_count(0)
    expect(plot).to_have_count(0)
    selector.select_option("synthetic_tga_a.csv")
    expect(losses).to_have_count(len(measured), timeout=15000)
    page.reload(wait_until="domcontentloaded")
    expect(selector).to_have_value("synthetic_tga_a.csv", timeout=15000)
    expect(losses).to_have_count(len(measured), timeout=15000)
    assert [float(v) for v in losses.all_text_contents()] == measured
    assert not page_errors
    out = e2e_artifact(
        {"points": len(rows) - 1, "marker": marker, "mass_losses_percent": measured,
         "warnings": warnings, "reopened_traces": traces},
        page=page,
    )
    (out / "synthetic_tga_a.csv").write_bytes(original)


def test_pasted_columns_plot_and_import_the_selected_channel(page, page_errors, live_server, e2e_artifact):
    """A ragged paste or a remapped channel must never silently save the first guess."""
    login(page, live_server, user="paste-columns")
    page.locator(".modality-btn:has-text('TGA')").click()
    page.locator("#paste-panel summary").click(timeout=5000)
    table = "Temperature (°C)\tMass (%)\tSecond (%)\n" + "\n".join(
        f"{n}\t100,0\t{98 if n < 60 else 78},5" for n in range(30, 90)
    )
    paste = page.locator("#paste-text")
    paste.fill(table + "\n91\t100")
    page.click("#paste-queue")
    expect(page.locator("#paste-error")).to_contain_text("62")
    expect(page.locator("#step2-next-btn")).to_be_disabled()
    paste.fill(table)
    page.click("#paste-queue")
    page.click("#step2-next-btn")
    page.click("#step3-next-btn")
    page.select_option("#mapping-signal-select", "Temperature (°C)")
    expect(page.locator("#step4-next-btn")).to_be_disabled()
    page.select_option("#mapping-signal-select", "Second (%)")
    page.wait_for_function(
        "() => document.querySelector('#mapping-trace .js-plotly-plot')?.data?.[0]?.y?.[59] === 78.5"
    )
    page.click("#step4-next-btn")
    page.click("#step5-next-btn")
    page.click("#import-mapped-btn")
    expect(page.locator("#datasets-summary-table td[data-dash-column='points']")).to_have_text("60", timeout=15000)
    page.reload(wait_until="domcontentloaded")
    trace = page.locator("#dataset-detail-panel .js-plotly-plot")
    trace.wait_for(timeout=20000)
    samples = trace.evaluate("g => [0,29,30,59].map(i => [g.data[0].x[i], g.data[0].y[i]])")
    assert samples == [[30, 98.5], [59, 98.5], [60, 78.5], [89, 78.5]]
    assert not page_errors
    e2e_artifact({"points": 60, "saved_samples": samples}, page=page)


def test_saved_reference_drives_chart_band_and_aligned_export(page, page_errors, live_server, e2e_artifact):
    """Changing reference flips the mass difference; spread and export refer to the same interval."""
    login(page, live_server, user="compare-thermograms", return_to="/app/?example=TGA")
    for variant in ("a", "b"):
        page.locator("#example-variant").get_by_text(f"Run {variant.upper()}", exact=True).click()
        page.get_by_role("button", name="Add to project").click()
        expect(page.locator("#datasets-summary-table")).to_contain_text(f"synthetic_tga_{variant}.csv", timeout=15000)
    page.locator(".run-shelf-counts a").click()
    expect(page.locator("#compare-analysis-type")).to_have_value("TGA", timeout=15000)
    page.locator("#compare-select-all").click(timeout=10000)
    page.locator("#compare-view").get_by_text("Difference", exact=True).click()
    plot = "#compare-overlay-panel .js-plotly-plot"
    page.wait_for_function(
        """s => { const t = document.querySelector(s)?.data?.[0];
                  return t && Math.abs(t.y[t.x.indexOf(340)] - 15.330173) < 1e-5; }""", arg=plot,
    )
    page.select_option("#compare-reference", "synthetic_tga_b.csv")
    page.fill("#compare-lower", "320")
    page.fill("#compare-upper", "360")
    page.locator("#compare-upper").press("Tab")
    page.fill("#compare-notes", "Main mass-loss interval")
    page.click("#save-compare-workspace-btn")
    page.wait_for_selector("#compare-status .alert-success")
    page.reload(wait_until="domcontentloaded")
    expect(page.locator("#compare-notes")).to_have_value("Main mass-loss interval", timeout=20000)
    page.wait_for_function(
        """s => { const t = document.querySelector(s)?.data?.[0];
                  return t?.x?.length === 81 && Math.abs(t.y[40] + 15.330173) < 1e-5; }""", arg=plot,
    )
    page.locator("#compare-view").get_by_text("Mean ± SD", exact=True).click()
    page.wait_for_function("""s => {
        const g = document.querySelector(s);
        return g?.data?.some(t => t.fill === 'tonexty') && g.querySelector('.js-fill')
            && g.clientHeight > 300 && g.getBoundingClientRect().bottom
                <= document.querySelector('.comparison-metrics').getBoundingClientRect().top + 1;
    }""", arg=plot)
    curves = page.locator(plot).evaluate("g => g.data.map(t => t.y[40])")
    with page.expect_download() as export:
        page.click("#compare-download")
    content = export.value.path().read_bytes()
    rows = list(csv.reader(io.StringIO(content.decode("utf-8-sig"))))
    assert "reference" in rows[0][1] and "synthetic_tga_b.csv" in rows[0][1]
    assert "synthetic_tga_a.csv" in rows[0][2] and "pp" in rows[0][3]
    assert len(rows) == 82 and [float(rows[i][0]) for i in (1, -1)] == [320, 360]
    x, ref, other, delta, mean, sd = map(float, rows[41])
    assert [x, delta, sd] == pytest.approx([340, -15.330173, 10.839], abs=0.002)
    assert curves == pytest.approx([mean - sd, mean + sd, mean])
    # The bounds are a filled region, not two additional measured traces.
    strokes = page.locator(plot).evaluate("""g => {
        const layer = g.querySelector('.scatterlayer');
        return layer.querySelector('.js-fill')?.getBoundingClientRect().height > 0
            && [...layer.querySelectorAll('.js-line')].filter(p => parseFloat(getComputedStyle(p).strokeWidth) > 0).length;
    }""")
    assert strokes == 1
    assert ref > other and not page_errors
    out = e2e_artifact({"samples": len(rows) - 1, "center": rows[41], "band": curves, "visible_lines": strokes}, page=page)
    (out / "aligned.csv").write_bytes(content)

    # A settled screenshot misses the old desktop SVG painting over the
    # metrics between the phone layout taking effect and Plotly redrawing.
    page.locator(plot).evaluate("""g => {
        window.addEventListener('resize', () => {
            const host = g.getBoundingClientRect();
            const svg = g.querySelector('.main-svg').getBoundingClientRect();
            window.firstPlotOverflow = [svg.right - host.right, svg.bottom - host.bottom];
        }, {once: true});
    }""")
    page.set_viewport_size({"width": 375, "height": 812})
    overflow = page.wait_for_function("window.firstPlotOverflow").json_value()
    assert max(overflow) <= 1, overflow
    page.wait_for_function("""s => {
        const g = document.querySelector(s), host = g.getBoundingClientRect();
        const band = g.querySelector('.js-fill')?.getBoundingClientRect();
        return band?.width > host.width / 2 && band.right <= host.right + 1 && band.bottom <= host.bottom + 1;
    }""", arg=plot)
    assert page.locator(plot).evaluate("""g => g.clientHeight > 300 && g.getBoundingClientRect().bottom
        <= document.querySelector('.comparison-metrics').getBoundingClientRect().top + 1""")
    page.locator(plot).scroll_into_view_if_needed()
    assert not page_errors
    page.screenshot(path=out / "phone.png")
