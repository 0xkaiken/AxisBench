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
from e2e_helpers import answer_survey_modal, import_via_wizard, login, run_analysis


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


def test_logout_revokes_session(page, live_server, e2e_artifact):
    login(page, live_server, return_to="/app/settings")
    page.wait_for_selector("#settings-page-slot", timeout=20000)
    page.wait_for_selector("#settings-logout-btn", timeout=20000)
    signed_in_cookies = page.context.cookies()
    with page.expect_response(lambda r: "/auth/logout" in r.url, timeout=20000):
        page.click("#settings-logout-btn")
    # The root now redirects into the app, so check the revoked session cookie
    # in a fresh context instead of following the browser's redirect chain.
    fresh = page.context.browser.new_context()
    fresh.add_cookies(signed_in_cookies)
    resp = fresh.request.get(f"{live_server}/app/", max_redirects=0)
    assert resp.status in (302, 303, 307, 308)
    location = resp.headers.get("location", "")
    assert location.startswith("/auth/login")
    fresh.close()
    e2e_artifact({"post_logout_status": resp.status, "location": location})


def test_settings_persist_across_reload(page, live_server, e2e_artifact):
    login(page, live_server, return_to="/app/settings")
    page.wait_for_selector("#settings-theme-select", timeout=20000)
    # Wait for the durable-settings hydration callback to settle before
    # interacting — a click racing hydration gets overwritten by it. The
    # hydrated flag is a sessionStorage-backed dcc.Store.
    page.wait_for_function(
        "sessionStorage.getItem('ui-settings-hydrated') === 'true'",
        timeout=20000,
    )
    # Choose the dark theme in the settings page dropdown.
    page.click("#settings-theme-select")
    page.click("[role='option']:has-text('Dark')")
    page.wait_for_function(
        "document.documentElement.getAttribute('data-theme') === 'dark'",
        timeout=10000,
    )
    page.reload(wait_until="domcontentloaded")
    page.wait_for_function(
        "document.documentElement.getAttribute('data-theme') === 'dark'",
        timeout=15000,
    )
    theme = page.evaluate("document.documentElement.getAttribute('data-theme')")
    e2e_artifact({"theme_after_reload": theme}, page=page)


def test_first_sign_in_survey_and_local_timezone(browser, live_server, live_server_home, e2e_artifact):
    """A new user answers the three-dropdown profile dialog once and their
    browser time zone is saved for local report dates."""
    context = browser.new_context(timezone_id="Europe/Istanbul")
    page = context.new_page()
    try:
        login(page, live_server, user="newcomer", answer_survey=False)
        page.wait_for_selector(".onboarding-modal.show #onboarding-submit", timeout=20000)
        page.click("#onboarding-submit")
        page.wait_for_selector("#onboarding-error:not(:empty)", timeout=10000)
        answer_survey_modal(
            page, (("role", "PhD student"), ("sector", "Industry — R&D"), ("material", "Polymers / plastics"))
        )
        page.wait_for_selector(".onboarding-modal.show", state="detached", timeout=10000)

        page.reload(wait_until="domcontentloaded")
        page.wait_for_function(
            "document.getElementById('onboarding-status')?.textContent === 'done'", timeout=20000
        )
        reopened = page.locator(".onboarding-modal.show").count()
    finally:
        context.close()

    from backend.principal import user_id_for
    from backend.profiles import ProfileStore

    user_id = user_id_for("mock", "newcomer")
    stored = ProfileStore().get(user_id)
    survey_required = stored.get("completed_at") is None

    assert reopened == 0
    assert survey_required is False
    assert (stored["role"], stored["sector"], stored["material"]) == ("phd", "industry_rd", "polymers")
    assert stored["timezone"] == "Europe/Istanbul"
    e2e_artifact({"profile": stored, "modal_after_reload": reopened})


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


def test_projects_reopen_in_new_tabs_and_stay_editable(
    browser, live_server, live_server_home, dsc_csv, e2e_artifact
):
    """A new tab reopens the active project, and older projects stay editable
    when the user creates additional workspaces."""
    from backend.plans import PlanStore
    from backend.principal import user_id_for

    user_id = user_id_for("mock", "keeper")
    session_project = "JSON.parse(sessionStorage.getItem('project-id') || 'null')"
    context = browser.new_context()
    try:
        page = context.new_page()
        login(page, live_server, user="keeper")
        import_via_wizard(page, dsc_csv, modality="DSC")
        first = page.evaluate(session_project)

        # A second tab has its own sessionStorage: it must reopen the same project.
        tab = context.new_page()
        tab.goto(f"{live_server}/app/project", wait_until="domcontentloaded")
        tab.wait_for_selector(f"#project-list-panel >> text={dsc_csv.stem}", timeout=25000)
        reopened = tab.evaluate(session_project)

        tab.click("#new-workspace-btn")
        tab.wait_for_selector("#project-confirm-btn", state="visible", timeout=15000)
        tab.click("#project-confirm-btn")
        tab.wait_for_function(f"{session_project} && {session_project} !== {first!r}", timeout=20000)
        second = tab.evaluate(session_project)

        # The first project stays listed and editable; clicking Open switches back to it.
        tab.wait_for_selector("#project-list-panel button:has-text('Open')", timeout=20000)
        has_readonly = "Read-only" in tab.locator("#project-list-panel").inner_text()
        tab.click("#project-list-panel button:has-text('Open')")
        tab.wait_for_function(f"{session_project} === {first!r}", timeout=20000)
        active_after = PlanStore().active_project(user_id)
        e2e_artifact(
            {
                "same_project_in_new_tab": reopened == first,
                "new_project_created": second != first,
                "read_only_label_shown": has_readonly,
                "switched_back_to_first": active_after == first,
            },
            page=tab,
        )
    finally:
        context.close()

    assert reopened == first
    assert second != first
    assert not has_readonly
    assert active_after == first
