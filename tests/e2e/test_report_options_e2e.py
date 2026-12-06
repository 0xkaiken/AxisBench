"""Browser E2E: the report follows the choices made in Report Center.

Checked failure modes:

* a figure captured while the app was dark is embedded dark although the
  report asks for light figures (or the dark report gets a light figure);
* the title block still prints a UTC timestamp and the app version, or ignores
  the chosen date order;
* a report carries an unwanted product watermark;
* the date and figure-theme choices are forgotten on the next visit.
"""

from __future__ import annotations

import io
import re
import sys
from pathlib import Path

from e2e_helpers import import_via_wizard, login, run_analysis
from playwright.sync_api import expect

_TESTS_DIR = str(Path(__file__).resolve().parents[1])
if _TESTS_DIR not in sys.path:
    sys.path.insert(0, _TESTS_DIR)

from synthetic_samples import sample_for  # noqa: E402


def _set_dark(page, live_server) -> None:
    page.goto(f"{live_server}/app/", wait_until="domcontentloaded")
    page.wait_for_selector("#theme-toggle", timeout=20000)
    page.wait_for_function("sessionStorage.getItem('ui-settings-hydrated') === 'true'", timeout=20000)
    page.click("#theme-toggle")
    page.wait_for_function("document.documentElement.getAttribute('data-theme') === 'dark'", timeout=10000)


def _open_report_tab(page, live_server) -> None:
    page.goto(f"{live_server}/app/export", wait_until="domcontentloaded")
    page.click(".nav-link:has-text('Generate Report')")
    page.wait_for_selector("#report-export-format", state="visible", timeout=25000)
    page.wait_for_selector("#prepare-report-export-btn:not([disabled])", timeout=25000)
    # The saved result is preselected for the report.
    page.wait_for_selector("#report-export-results-shell .dash-dropdown-value-item", timeout=25000)


def _download_report(page, path: Path) -> dict:
    """Download the PDF report and return its text, document author and figure tones."""
    import pypdf

    from core.figure_render import png_tone

    with page.expect_download(timeout=60000) as download:
        page.click("#prepare-report-export-btn")
    download.value.save_as(str(path))
    reader = pypdf.PdfReader(io.BytesIO(path.read_bytes()))
    text = "\n".join(p.extract_text() or "" for p in reader.pages)
    return {
        "text": text,
        "title_block": text.split("Abstract")[0],
        "author": str((reader.metadata or {}).get("/Author") or ""),
        "figure_tones": [png_tone(image.data) for p in reader.pages for image in p.images],
    }


def test_report_follows_chosen_date_order_and_figure_theme(
    page, page_errors, live_server, live_server_home, e2e_artifact
):
    login(page, live_server, user="e2e-report")
    _set_dark(page, live_server)

    page.goto(f"{live_server}/app/", wait_until="domcontentloaded")
    sample, _ = sample_for("DSC")
    import_via_wizard(page, sample, modality="DSC")
    run_analysis(page, live_server, "dsc")
    page.wait_for_selector("#dsc-result-figure .js-plotly-plot", timeout=30000)

    out_dir = e2e_artifact({}) / "downloads"
    out_dir.mkdir(parents=True, exist_ok=True)

    # --- Dark figures, United States date order, clean report without watermark.
    _open_report_tab(page, live_server)
    expect(page.locator("#report-date-format")).to_have_value("dmy")
    expect(page.locator("#report-figure-theme")).to_have_value("light")
    page.select_option("#report-export-format", "pdf")
    page.select_option("#report-date-format", "mdy")
    page.select_option("#report-figure-theme", "dark")
    dark = {}
    # The page registers its figure after the run; until then the report has the run's plain snapshot.
    for _ in range(8):
        dark = _download_report(page, out_dir / "report_dark_mdy.pdf")
        if dark["figure_tones"] == ["dark"]:
            break
        page.wait_for_timeout(2500)
    assert dark["figure_tones"] == ["dark"], dark["figure_tones"]
    assert re.search(r"^\s*\d{2}/\d{2}/\d{4}\s*$", dark["title_block"], flags=re.MULTILINE), dark["title_block"]
    assert "UTC" not in dark["title_block"] and "version" not in dark["title_block"].lower()
    assert "AxisBench" not in dark["text"] and "AxisBench" not in dark["author"]
    assert "Scientific Report" in dark["title_block"]

    # --- The choices are remembered; the app is still dark but the report asks for light figures.
    _open_report_tab(page, live_server)
    expect(page.locator("#report-date-format")).to_have_value("mdy")
    expect(page.locator("#report-figure-theme")).to_have_value("dark")
    page.select_option("#report-export-format", "pdf")
    page.select_option("#report-date-format", "dmy")
    page.select_option("#report-figure-theme", "light")
    # The saved theme is reapplied after the page loads; wait for it instead of reading it once.
    page.wait_for_function("document.documentElement.getAttribute('data-theme') === 'dark'", timeout=10000)
    light = _download_report(page, out_dir / "report_light_dmy.pdf")
    assert light["figure_tones"] == ["light"], light["figure_tones"]
    assert re.search(r"^\s*\d{2}\.\d{2}\.\d{4}\s*$", light["title_block"], flags=re.MULTILINE), light["title_block"]
    assert "AxisBench" not in light["text"]
    expect(page.locator("#export-status .alert-warning")).to_have_count(0)

    assert page_errors == [], page_errors
    e2e_artifact(
        {
            "report_dark_mdy": {k: dark[k] for k in ("title_block", "author", "figure_tones")},
            "report_light_dmy": {k: light[k] for k in ("title_block", "author", "figure_tones")},
            "names_product": "AxisBench" in dark["text"] or "AxisBench" in light["text"],
        },
        page=page,
    )
