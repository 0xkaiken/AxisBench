"""Browser E2E: an admin can inspect the user overview in the admin panel,
and a regular user cannot see the panel at all."""

from __future__ import annotations

from e2e_helpers import login
from playwright.sync_api import expect

MEMBER_EMAIL = "e2e-member@example.test"


def test_admin_views_users_overview_and_members_cannot_see_the_panel(
    browser, page, page_errors, live_server, live_server_home, e2e_artifact
):
    from backend.admin import AdminStore
    from backend.users import UserStore

    member_ctx = browser.new_context()
    try:
        member = member_ctx.new_page()
        login(member, live_server, user="e2e-member")
        member.goto(f"{live_server}/app/admin", wait_until="domcontentloaded")
        expect(member.locator("h2.ta-hero-title").first).to_have_text("Page not found", timeout=25000)
        expect(member.locator("#sidebar-admin-link")).to_have_count(0)
        expect(member.locator(".admin-table")).to_have_count(0)
    finally:
        member_ctx.close()

    login(page, live_server, user="e2e-admin", return_to="/app/settings")
    expect(page.locator("#settings-admin-title")).to_have_text("CEO", timeout=25000)
    page.click("#sidebar-admin-link")
    row = page.locator(f"tr[data-email='{MEMBER_EMAIL}']")
    expect(row).to_be_visible(timeout=25000)
    expect(page.locator("tr[data-email='e2e-admin@example.test']")).to_be_visible(timeout=25000)

    member_id = next(u["user_id"] for u in AdminStore().users() if u["email"] == MEMBER_EMAIL)
    assert page_errors == [], page_errors
    e2e_artifact(
        {
            "registered_users": sorted(
                u["email"]
                for u in AdminStore().users()
                if u["email"] in (MEMBER_EMAIL, "e2e-admin@example.test")
            ),
        },
        page=page,
    )
    assert UserStore().get(member_id) is not None
