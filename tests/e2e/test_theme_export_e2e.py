"""Browser E2E: dark-theme result figures stay readable, export in either
theme, and the import quick view / compare overlay get the same plot studio.

Checked failure modes:

* a series drawn in the page's light-palette ink vanishes on the dark plot;
* the "download in light mode" image still has the dark background (or the
  reverse), or the previews never render;
* the quick view or compare hides the last tools when the graph narrows;
* literature result-count and filter controls are missing or hidden.
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

from e2e_helpers import import_via_wizard, login, run_analysis
from playwright.sync_api import expect

_TESTS_DIR = str(Path(__file__).resolve().parents[1])
if _TESTS_DIR not in sys.path:
    sys.path.insert(0, _TESTS_DIR)

from synthetic_samples import sample_for  # noqa: E402

STUDIO_READY = "sel => { const gd = document.querySelector(sel); return gd && gd.__msStudio && gd.__msStudio.base; }"


def _contrast(hex_a: str, hex_b: str) -> float:
    def lum(h):
        h = h.lstrip("#")
        chans = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        chans = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in chans]
        return 0.2126 * chans[0] + 0.7152 * chans[1] + 0.0722 * chans[2]

    hi, lo = sorted((lum(hex_a), lum(hex_b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _corner_rgb(png: bytes) -> tuple[int, int, int]:
    from PIL import Image

    return Image.open(io.BytesIO(png)).convert("RGB").getpixel((3, 3))


def _set_dark(page, live_server) -> None:
    page.goto(f"{live_server}/app/", wait_until="domcontentloaded")
    page.wait_for_selector("#theme-toggle", timeout=20000)
    page.wait_for_function("sessionStorage.getItem('ui-settings-hydrated') === 'true'", timeout=20000)
    page.click("#theme-toggle")
    page.wait_for_function("document.documentElement.getAttribute('data-theme') === 'dark'", timeout=10000)


def _phone_tools(page, selector: str, width: int, filenames=()) -> bytes:
    desktop = page.viewport_size
    page.set_viewport_size({"width": width, "height": 812})
    page.wait_for_function("""sel => {
        const g = document.querySelector(sel);
        return g?.__msStudio?.base && g.clientWidth < innerWidth && Math.abs(g._fullLayout.width - g.clientWidth) < 1;
    }""", arg=selector)
    graph = page.locator(selector)
    graph.evaluate("g => g.__msStudio.layoutBusy")
    if filenames:
        labels = graph.evaluate("""g => {
            const box = g.getBoundingClientRect();
            const axis = g.querySelector('.xtitle').getBoundingClientRect();
            return [...g.querySelectorAll('.legendtext')].map(label => {
                const r = label.getBoundingClientRect();
                return [label.textContent, r.left >= box.left - 1 && r.right <= box.right + 1
                    && r.top >= axis.bottom && r.bottom <= box.bottom + 1];
            });
        }""")
        assert len(labels) == len(filenames)
        for name in filenames:
            assert any(name in text and visible for text, visible in labels), (name, labels)
    bar = graph.get_by_role("toolbar")
    bar.evaluate("e => e.scrollIntoView({block: 'center', behavior: 'instant'})")
    # A click alone would auto-scroll the clipped toolbar, masking the fault.
    hidden = bar.evaluate("""el => [...el.querySelectorAll('button')].filter(b => {
        const r = b.getBoundingClientRect();
        return !b.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2));
    }).map(b => b.dataset.tool)""")
    assert not hidden, (selector, hidden)
    for action in ("format", "export"):
        bar.locator(f"[data-tool='{action}']").click()
        panel = graph.get_by_role("dialog")
        expect(panel).to_be_visible()
        assert panel.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
        panel.get_by_role("button", name="Close", exact=True).click()
    image = graph.locator("..").screenshot()
    page.set_viewport_size(desktop)
    return image


def test_dark_figure_is_readable_and_exports_in_both_themes(page, page_errors, live_server, live_server_home, tmp_path, e2e_artifact):
    login(page, live_server, user="e2e-theme")
    _set_dark(page, live_server)

    # Import quick view carries the studio.
    page.goto(f"{live_server}/app/", wait_until="domcontentloaded")
    sample, _ = sample_for("RAMAN")
    import_via_wizard(page, sample, modality="RAMAN")
    quick_sel = ".ms-result-graph .js-plotly-plot"
    page.wait_for_function(STUDIO_READY, arg=quick_sel, timeout=30000)
    quick_phone = _phone_tools(page, quick_sel, 375)
    # The overlay needs two runs.
    second = tmp_path / "second_raman_bands_532nm_10s_3-accumulations_batch-124_spot-02.csv"
    second.write_bytes(sample.read_bytes())
    page.goto(f"{live_server}/app/", wait_until="domcontentloaded")
    import_via_wizard(page, second, modality="RAMAN")

    # Compare overlay carries the studio.
    page.goto(f"{live_server}/app/compare", wait_until="domcontentloaded")
    page.wait_for_selector("#compare-analysis-type", timeout=20000)
    page.select_option("#compare-analysis-type", "RAMAN")
    compare_sel = "#compare-overlay-panel .js-plotly-plot"
    page.wait_for_timeout(1500)
    for name in ("synthetic_raman_bands", "second_raman_bands"):
        if page.locator(compare_sel).count():
            break
        page.click("#compare-selected-runs")
        option = page.locator(f"[role='option']:has-text('{name}')")
        if option.count():
            option.first.click()
        page.keyboard.press("Escape")
        page.wait_for_timeout(800)
    page.wait_for_function(STUDIO_READY, arg=compare_sel, timeout=30000)
    compare_phone = _phone_tools(page, compare_sel, 320, (sample.name, second.name))

    run_analysis(page, live_server, "raman")
    sel = "#raman-result-figure .js-plotly-plot"
    page.wait_for_function(STUDIO_READY, arg=sel, timeout=30000)
    colors = page.evaluate(
        "sel => { const gd = document.querySelector(sel); return {bg: gd._fullLayout.plot_bgcolor,"
        " lines: gd.data.filter(t => t.line && typeof t.line.color === 'string' && t.visible !== 'legendonly')"
        ".map(t => t.line.color)}; }",
        sel,
    )
    bg = colors["bg"] if colors["bg"].startswith("#") else "#1A1917"
    contrasts = {c: round(_contrast(c, bg), 2) for c in colors["lines"] if c.startswith("#")}
    assert contrasts and min(contrasts.values()) >= 4.5, contrasts

    # Literature: every user gets customizable result count and filters.
    expect(page.locator("#raman-literature-top-k-wrap")).to_be_visible()
    expect(page.locator("#raman-literature-years-wrap")).to_be_visible()

    page.locator(f"{sel} .ms-studio__btn[data-tool='export']").click()
    dialog = page.locator(f"{sel} .ms-studio-panel--export")
    expect(dialog).to_be_visible()
    for tone in ("light", "dark"):
        page.wait_for_function(
            "([sel, tone]) => { const img = document.querySelector(sel + ` .ms-studio-theme[data-theme='${tone}'] img`);"
            " return img && img.src.startsWith('data:image'); }",
            arg=[sel, tone],
            timeout=20000,
        )
    out_dir = e2e_artifact({}) / "downloads"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir.parent / "quick-phone.png").write_bytes(quick_phone)
    (out_dir.parent / "compare-phone.png").write_bytes(compare_phone)
    corners = {}
    for tone in ("light", "dark"):
        dialog.locator(f".ms-studio-theme[data-theme='{tone}']").click()
        with page.expect_download() as download:
            dialog.locator("button:has-text('Download')").click()
        path = out_dir / f"raman_{tone}.png"
        download.value.save_as(str(path))
        corners[tone] = _corner_rgb(path.read_bytes())
    assert sum(corners["light"]) / 3 > 230, corners
    assert sum(corners["dark"]) / 3 < 60, corners

    assert page_errors == [], page_errors
    e2e_artifact(
        {"line_contrast_on_dark": contrasts, "export_corner_rgb": {k: list(v) for k, v in corners.items()}},
        page=page,
    )
