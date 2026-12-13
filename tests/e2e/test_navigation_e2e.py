"""Browser E2E: every /app/ page renders its own heading, and the durable
per-user settings (theme + locale) survive a reload.

Replaces the unit tests that could not see a broken page (the Dash index
shell answers for any path) or a locale that never reaches the UI.
"""

from __future__ import annotations

from e2e_helpers import login
from playwright.sync_api import expect

# route -> (English hero heading, document title)
APP_PAGES: dict[str, tuple[str, str]] = {
    "dsc": ("DSC Analysis", "DSC Analysis - AxisBench"),
    "tga": ("TGA Analysis", "TGA Analysis - AxisBench"),
    "dta": ("DTA Analysis", "DTA Analysis - AxisBench"),
    "ftir": ("FTIR Analysis", "FTIR Analysis - AxisBench"),
    "raman": ("RAMAN Analysis", "RAMAN Analysis - AxisBench"),
    "xrd": ("XRD Analysis", "XRD Analysis - AxisBench"),
    "kinetics": ("Kinetic Analysis", "Kinetic Analysis - AxisBench"),
    "deconvolution": ("Peak Deconvolution", "Peak Deconvolution - AxisBench"),
    "project": ("Project Workspace", "Project - AxisBench"),
    "export": ("Report Center", "Export - AxisBench"),
    "compare": ("Compare Workspace", "Compare - AxisBench"),
    "about": ("About AxisBench", "About - AxisBench"),
}


def test_every_app_page_renders_its_own_heading(page, page_errors, live_server, e2e_artifact):
    login(page, live_server, user="e2e-nav")
    rendered: dict[str, dict[str, str]] = {}
    for slug, (heading, title) in APP_PAGES.items():
        page.goto(f"{live_server}/app/{slug}", wait_until="domcontentloaded")
        hero = page.locator("h2.ta-hero-title").first
        expect(hero).to_have_text(heading, timeout=25000)
        expect(page).to_have_title(title, timeout=10000)
        rendered[slug] = {"heading": hero.inner_text().strip(), "title": page.title()}
    assert page_errors == [], page_errors
    e2e_artifact({"pages": rendered, "page_errors": page_errors}, page=page)


def test_theme_and_locale_persist_across_reload(page, live_server, e2e_artifact):
    login(page, live_server, user="e2e-locale", return_to="/app/settings")
    page.wait_for_selector("#settings-theme-select", timeout=20000)
    page.wait_for_function(
        "sessionStorage.getItem('ui-settings-hydrated') === 'true'", timeout=20000
    )
    expect(page.locator("h2.ta-hero-title")).to_have_text("Account & Settings", timeout=15000)

    page.click("#settings-theme-select")
    page.click("[role='option']:has-text('Dark')")
    page.wait_for_function(
        "document.documentElement.getAttribute('data-theme') === 'dark'", timeout=10000
    )
    page.click("#settings-locale-select")
    page.click("[role='option']:has-text('Türkçe')")
    # The page re-renders in Turkish once the locale store changes.
    expect(page.locator("h2.ta-hero-title")).to_have_text("Hesap ve Ayarlar", timeout=15000)

    page.reload(wait_until="domcontentloaded")
    page.wait_for_function(
        "document.documentElement.getAttribute('data-theme') === 'dark'", timeout=15000
    )
    expect(page.locator("h2.ta-hero-title")).to_have_text("Hesap ve Ayarlar", timeout=20000)

    # Switch with the keyboard without losing the project or reloading Dash.
    started = page.evaluate("performance.timeOrigin")
    page.keyboard.press("Control+k")
    page.get_by_role("dialog").get_by_role("combobox").fill("dsc")
    page.keyboard.press("Enter")
    page.wait_for_url("**/app/dsc")
    expect(page.locator("h2.ta-hero-title").first).to_have_text("DSC analizi", timeout=25000)
    assert page.evaluate("performance.timeOrigin") == started
    assert page.evaluate("document.documentElement.lang") == "tr"
    expect(page.locator(".main-content")).to_be_focused()
    e2e_artifact(
        {
            "theme_after_reload": page.evaluate(
                "document.documentElement.getAttribute('data-theme')"
            ),
            "settings_heading_after_reload": "Hesap ve Ayarlar",
            "keyboard_switch": "settings to DSC without reload",
            "dsc_heading_after_reload": page.locator("h2.ta-hero-title").first.inner_text().strip(),
        },
        page=page,
    )


def test_phone_width_uses_menu_instead_of_sidebar(browser, live_server, e2e_artifact):
    """At phone width the sidebar is an off-canvas menu: pages use the full
    width without horizontal scrolling, and the menu opens, navigates and
    closes. Regression: the fixed 260px sidebar took most of a phone screen."""
    context = browser.new_context(viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True)
    try:
        page = context.new_page()
        login(page, live_server, user="phone")
        page.wait_for_function(
            "getComputedStyle(document.querySelector('.sidebar')).position === 'fixed'", timeout=20000
        )
        expect(page.locator(".mobile-topbar")).to_be_visible()
        sidebar_hidden = page.evaluate("document.querySelector('.sidebar').getBoundingClientRect().right <= 0")

        overflow = {}
        for route in APP_PAGES:
            page.goto(f"{live_server}/app/{route}", wait_until="domcontentloaded")
            expect(page.locator("h1, h2").first).to_be_visible(timeout=20000)
            overflow[route] = page.evaluate("document.documentElement.scrollWidth - innerWidth")

        menu = page.locator(".mobile-nav-toggle")
        menu.focus()
        page.keyboard.press("Tab")
        assert page.evaluate("document.activeElement.getBoundingClientRect().left >= 0")
        menu.press("Enter")
        page.wait_for_function("document.activeElement.closest('.sidebar') !== null", timeout=5000)
        page.keyboard.press("Escape")
        expect(menu).to_be_focused()
        menu.press("Enter")
        page.wait_for_function(
            "document.querySelector('.sidebar').getBoundingClientRect().left >= 0", timeout=5000
        )
        out_dir = e2e_artifact({"step": "menu open"}, page=page)
        page.screenshot(path=str(out_dir / "menu_open.png"))
        page.click(".sidebar a[href$='/settings']")
        page.wait_for_url("**/app/settings", timeout=15000)
        menu_closed = page.evaluate("!document.body.classList.contains('nav-open')")
    finally:
        context.close()

    assert sidebar_hidden
    assert all(extra <= 0 for extra in overflow.values()), overflow
    assert menu_closed
    e2e_artifact({"sidebar_hidden_initially": sidebar_hidden, "horizontal_overflow_px": overflow,
                  "keyboard_focus_returned": True,
                  "menu_closes_after_navigation": menu_closed})


def _contrast(fg: str, bg: str) -> float:
    def lum(rgb: str) -> float:
        parts = [float(x) for x in rgb[rgb.index("(") + 1: rgb.index(")")].split(",")[:3]]
        chan = [(c / 255) / 12.92 if c / 255 <= 0.03928 else (((c / 255) + 0.055) / 1.055) ** 2.4 for c in parts]
        return 0.2126 * chan[0] + 0.7152 * chan[1] + 0.0722 * chan[2]

    hi, lo = sorted((lum(fg), lum(bg)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_survey_dropdowns_are_readable_in_both_themes(browser, live_server, e2e_artifact):
    """Regression: the first sign-in survey lives in a modal outside
    .main-content, so in dark mode its dropdown kept a white box with light
    text and purple options on a dark list."""
    context = browser.new_context()
    ratios = {}
    try:
        page = context.new_page()
        login(page, live_server, user="survey-contrast", answer_survey=False)
        page.wait_for_selector(".onboarding-modal.show #onboarding-role", timeout=20000)
        page.wait_for_function(
            "getComputedStyle(document.querySelector('.sidebar')).position === 'fixed'", timeout=20000
        )
        for theme in ("light", "dark"):
            page.evaluate(f"document.documentElement.setAttribute('data-theme', '{theme}')")
            page.click("#onboarding-role")
            page.wait_for_selector("[role='option']", timeout=5000)
            colors = page.evaluate("""() => {
                const cs = (el) => getComputedStyle(el);
                const box = document.querySelector('#onboarding-role');
                const list = document.querySelector("[role='listbox']");
                const opt = document.querySelector("[role='option']");
                return {boxFg: cs(box).color, boxBg: cs(box).backgroundColor,
                        optFg: cs(opt).color, listBg: cs(list).backgroundColor};
            }""")
            ratios[theme] = {
                "box": round(_contrast(colors["boxFg"], colors["boxBg"]), 2),
                "options": round(_contrast(colors["optFg"], colors["listBg"]), 2),
            }
            if theme == "dark":
                out_dir = e2e_artifact({"step": "dark survey"}, page=page)
                page.screenshot(path=str(out_dir / "dark_survey.png"))
            page.keyboard.press("Escape")
    finally:
        context.close()

    for theme, pair in ratios.items():
        assert pair["box"] >= 4.5 and pair["options"] >= 4.5, (theme, pair)
    e2e_artifact({"contrast_ratios": ratios})


def test_desktop_sidebar_collapses_and_stays_collapsed(page, page_errors, live_server, e2e_artifact):
    """The button beside the lockup slides the sidebar off and gives its width
    to the page; the choice survives a reload, and the button left on the page
    brings the sidebar back."""
    sidebar_right = "document.querySelector('.sidebar').getBoundingClientRect().right"
    main_width = "document.querySelector('.main-content').getBoundingClientRect().width"
    login(page, live_server, user="e2e-sidebar", return_to="/app/dsc")
    expect(page.locator(".sidebar-collapse-toggle")).to_be_visible(timeout=20000)
    width_open = page.evaluate(main_width)

    page.click(".sidebar-collapse-toggle")
    page.wait_for_function(f"{sidebar_right} <= 0", timeout=5000)
    page.wait_for_function(f"{main_width} > {width_open} + 200", timeout=5000)
    width_collapsed = page.evaluate(main_width)
    out_dir = e2e_artifact({"step": "collapsed"}, page=page)
    page.screenshot(path=str(out_dir / "sidebar_collapsed.png"))

    page.reload(wait_until="domcontentloaded")
    expect(page.locator("h2.ta-hero-title").first).to_have_text("DSC Analysis", timeout=25000)
    expect(page.locator("#sidebar-expand-toggle")).to_be_visible()
    collapsed_after_reload = page.evaluate(f"{sidebar_right} <= 0")

    page.click("#sidebar-expand-toggle")
    page.wait_for_function("document.querySelector('.sidebar').getBoundingClientRect().left >= 0", timeout=5000)
    expect(page.locator(".sidebar a[href$='/tga']")).to_be_visible()
    page.click(".sidebar a[href$='/tga']")
    page.wait_for_url("**/app/tga", timeout=15000)

    assert collapsed_after_reload
    assert page_errors == [], page_errors
    e2e_artifact(
        {
            "main_width_open_px": width_open,
            "main_width_collapsed_px": width_collapsed,
            "collapsed_after_reload": collapsed_after_reload,
            "navigated_after_reopen": page.url.rsplit("/", 1)[-1],
        },
        page=page,
    )
