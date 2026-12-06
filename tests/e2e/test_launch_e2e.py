"""PR-29 launch-foundation browser E2E (real Chromium + real server).

Covers: root redirect, auth guard, mock login, deep-link return-to, settings
persistence, a full import → analysis → export workflow, and cross-user
workspace isolation. No Google network access — the mock provider exercises
the entire real OAuth flow.
"""

from __future__ import annotations

import urllib.parse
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


def test_unauthenticated_app_request_redirects_to_login(context, live_server, e2e_artifact):
    """The guard contract: an unauthenticated /app/ GET gets a login redirect
    (not the app shell). The API request context does not follow redirects."""
    resp = context.request.get(f"{live_server}/app/", max_redirects=0)
    assert resp.status in (302, 303, 307, 308)
    location = resp.headers.get("location", "")
    assert location.startswith("/auth/login")
    assert "return_to" in location
    e2e_artifact({"status": resp.status, "location": location})


def test_mock_login_lands_in_app(page, live_server, e2e_artifact):
    login(page, live_server)
    assert page.url.startswith(f"{live_server}/app/")
    page.wait_for_selector(".sidebar-brand", timeout=20000)
    brand = page.locator(".sidebar-brand").inner_text()
    assert "AxisBench" in brand
    e2e_artifact({"path": urllib.parse.urlsplit(page.url).path, "brand": brand}, page=page)


def test_deep_link_return_to_after_login(page, live_server, e2e_artifact):
    """Unauthenticated /app/xrd → login → successful auth → /app/xrd."""
    page.goto(f"{live_server}/app/xrd", wait_until="commit")
    # The middleware redirect chain runs through /auth/login + mock callback
    # and lands back on the deep link, now authenticated.
    page.wait_for_url(f"{live_server}/app/xrd*", timeout=20000, wait_until="commit")
    path = urllib.parse.urlsplit(page.url).path
    assert path == "/app/xrd"
    e2e_artifact({"landed_path": path})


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

    from backend.principal import user_id_for
    from backend.profiles import ProfileStore

    stored = ProfileStore().get(user_id_for("mock", "newcomer"))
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


def test_cross_user_workspace_isolation(browser, live_server, dsc_csv, e2e_artifact):
    """Alice's imported data is invisible to Bob's browser session."""
    ctx_a = browser.new_context(ignore_https_errors=True)
    ctx_b = browser.new_context(ignore_https_errors=True)
    try:
        # --- Alice: log in and import a dataset.
        page_a = ctx_a.new_page()
        login(page_a, live_server, user="alice")
        import_via_wizard(page_a, dsc_csv, modality="DSC")
        alice_table = page_a.locator("#datasets-table").inner_text()
        assert "e2e_dsc" in alice_table

        # --- Bob: fresh session sees an empty workspace, not Alice's data.
        page_b = ctx_b.new_page()
        login(page_b, live_server, user="bob")
        page_b.wait_for_selector("#datasets-table", timeout=25000)
        bob_table = page_b.locator("#datasets-table").inner_text()
        assert "e2e_dsc" not in bob_table
        e2e_artifact(
            {"alice_sees_dataset": "e2e_dsc" in alice_table, "bob_sees_dataset": False},
            page=page_b,
        )
    finally:
        ctx_a.close()
        ctx_b.close()
