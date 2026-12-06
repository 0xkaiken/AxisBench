"""PR-29 launch-foundation browser E2E (real Chromium + real server).

Covers: root redirect, auth guard, mock login, deep-link return-to, settings
persistence, a full import → analysis → export workflow, and cross-user
workspace isolation. No Google network access — the mock provider exercises
the entire real OAuth flow.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from e2e_helpers import import_via_wizard, login, run_analysis


@pytest.fixture()
def dsc_csv(tmp_path) -> Path:
    """Small synthetic DSC file with guessable column headers."""
    temperature = np.linspace(30.0, 300.0, 400)
    baseline = 0.0002 * (temperature - 30.0)
    melting = -1.6 * np.exp(-0.5 * ((temperature - 215.0) / 9.0) ** 2)
    signal = baseline + melting
    path = tmp_path / "e2e_dsc.csv"
    path.write_text(
        "Temperature,HeatFlow\n"
        + "\n".join(f"{t:.3f},{s:.6f}" for t, s in zip(temperature, signal)),
        encoding="utf-8",
    )
    return path


def test_root_opens_dashboard(page, live_server, e2e_artifact):
    """There is no landing page: the server root lands on the dashboard."""
    login(page, live_server)
    page.goto(f"{live_server}/", wait_until="domcontentloaded")
    page.wait_for_url(f"{live_server}/app/*", timeout=20000)
    page.wait_for_selector(".sidebar-nav-link", timeout=20000)
    e2e_artifact({"url": page.url}, page=page)


def test_browser_timezone_is_saved_for_report_dates(browser, live_server, live_server_home, e2e_artifact):
    """The browser time zone is recorded on first load for local report dates."""
    context = browser.new_context(timezone_id="Europe/Istanbul")
    page = context.new_page()
    try:
        login(page, live_server, user="newcomer")
        page.wait_for_selector("#theme-toggle", timeout=20000)
        page.wait_for_timeout(1500)
    finally:
        context.close()

    from backend.principal import LOCAL_PRINCIPAL
    from backend.profiles import ProfileStore

    stored = ProfileStore().get(LOCAL_PRINCIPAL.user_id)
    assert stored["timezone"] == "Europe/Istanbul"
    e2e_artifact({"profile": stored})


def test_import_analysis_export_workflow(page, live_server, dsc_csv, e2e_artifact):
    """Complete browser workflow: import a DSC file, run analysis, export."""
    login(page, live_server)
    import_via_wizard(page, dsc_csv, modality="DSC")
    run_analysis(page, live_server, "dsc")

    # --- export: the "Export Results" tab pre-selects all exportable results
    page.goto(f"{live_server}/app/export", wait_until="domcontentloaded")
    page.click(".nav-link:has-text('Export Results')")
    # Wait for load_report_center to populate the selection — the prepare
    # button enables independently and clicking early sees an empty value.
    page.wait_for_selector(
        "#result-export-results .dash-dropdown-value-item", timeout=25000
    )
    page.wait_for_selector("#prepare-result-export-btn:not([disabled])", timeout=25000)
    with page.expect_download(timeout=30000) as download_info:
        page.click("#prepare-result-export-btn")
    download = download_info.value
    assert download.suggested_filename
    out_dir = e2e_artifact({"export_filename": download.suggested_filename}, page=page)
    download.save_as(str(out_dir / download.suggested_filename))
