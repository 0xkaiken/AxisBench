"""Root layout: sidebar navigation + page container."""

from __future__ import annotations

import logging

import dash
import dash_bootstrap_components as dbc
import httpx
from dash import Input, Output, State, callback, dcc, html

from dash_app.components.feedback import feedback_components
from dash_app.components.onboarding import onboarding_components
from dash_app.i18n import SUPPORTED_LOCALES, normalize_locale, t
from dash_app.paths import app_href

logger = logging.getLogger(__name__)

NAV_PRIMARY_DEF: list[tuple[str, str, str]] = [
    ("nav.import", "import", "/"),
    ("nav.project", "project", "/project"),
    ("nav.report", "report", "/export"),
    ("nav.compare", "compare", "/compare"),
]

NAV_ANALYSIS_DEF: list[tuple[str, str, str]] = [
    ("nav.dsc", "dsc", "/dsc"),
    ("nav.tga", "tga", "/tga"),
    ("nav.dta", "dta", "/dta"),
    ("nav.ftir", "ftir", "/ftir"),
    ("nav.raman", "raman", "/raman"),
    ("nav.xrd", "xrd", "/xrd"),
    # Preview modules stay visible under XRD Analysis and are always usable;
    # the Preview badge marks them as lab-preview surface.
    ("nav.kinetics", "kinetics", "/kinetics"),
    ("nav.deconvolution", "deconvolution", "/deconvolution"),
]

NAV_MANAGEMENT_DEF: list[tuple[str, str, str]] = [
    ("nav.settings", "settings", "/settings"),
    ("nav.about", "about", "/about"),
]

# Hrefs that render a small "Preview" badge next to the nav label.
NAV_PREVIEW_HREFS: frozenset[str] = frozenset({"/kinetics", "/deconvolution"})


def nav_glyph(name: str) -> html.Span:
    """Two-layer sidebar icon: a muted frame plus the technique's signal,
    drawn from ``assets/nav-icons/<name>-{base,signal}.svg`` (style.css)."""
    return html.Span(className=f"nav-glyph nav-glyph--{name}", **{"aria-hidden": "true"})


def _sidebar_history(locale: str) -> html.Div:
    loc = normalize_locale(locale)
    return html.Div(
        [
            html.Div(
                t(loc, "sidebar.history_title"),
                className="sidebar-section-label",
            ),
            html.Div(
                id="sidebar-history-panel",
                children=html.Small(t(loc, "sidebar.history_empty"), className="text-muted"),
                className="sidebar-history-list",
            ),
        ],
        className="px-3 pb-2",
    )


def _nav_section(locale: str, title_key: str, defs: list[tuple[str, str, str]]) -> html.Div:
    links = []
    for label_key, glyph, href in defs:
        children = [nav_glyph(glyph), t(locale, label_key)]
        if href in NAV_PREVIEW_HREFS:
            children.append(
                html.Span(t(locale, "nav.preview_badge"), className="sidebar-nav-badge ms-2")
            )
        link = dbc.NavLink(
            children,
            href=app_href(href),
            active="exact",
            disabled=False,
            className="sidebar-nav-link",
        )
        links.append(link)
    return html.Div(
        [
            html.Div(t(locale, title_key), className="sidebar-section-label sidebar-section-label--nav"),
            dbc.Nav(links, vertical=True),
        ],
        className="mb-2",
    )


def _sidebar_controls(locale: str, theme: str) -> html.Div:
    theme = theme if theme in ("light", "dark") else "light"
    next_is_dark = theme == "light"
    tip = t(locale, "ui.theme_use_dark" if next_is_dark else "ui.theme_use_light")
    label_cur = t(locale, "ui.theme_current_light" if theme == "light" else "ui.theme_current_dark")
    return html.Div(
        [
            html.Button(
                [
                    html.I(className="bi bi-search", **{"aria-hidden": "true"}),
                    t(locale, "nav.find_page"),
                    html.Kbd("Ctrl K", **{"aria-hidden": "true"}),
                ],
                type="button",
                className="page-finder-toggle",
                **{
                    "aria-haspopup": "dialog",
                    "aria-keyshortcuts": "Control+K Meta+K",
                    "data-label": t(locale, "nav.find_page"),
                    "data-placeholder": t(locale, "nav.search_hint"),
                    "data-empty": t(locale, "nav.no_match"),
                    "data-keys": t(locale, "nav.find_keys"),
                    "data-close": t(locale, "nav.close"),
                },
            ),
            html.Div(
                t(locale, "ui.theme_hint"),
                className="sidebar-control-group-label",
            ),
            dbc.Button(
                [
                    html.I(className=("bi bi-moon-stars" if next_is_dark else "bi bi-sun")),
                    html.Span(label_cur, className="ms-2 sidebar-theme-btn-text"),
                ],
                id="theme-toggle",
                color="light",
                outline=True,
                size="sm",
                className="sidebar-theme-btn w-100",
                n_clicks=0,
                title=tip,
            ),
            html.Label(
                t(locale, "ui.language"),
                htmlFor="locale-select",
                className="sidebar-control-group-label",
            ),
            html.Div(
                dbc.Select(
                    id="locale-select",
                    options=[
                        {"label": "English", "value": "en"},
                        {"label": "Türkçe", "value": "tr"},
                    ],
                    value=normalize_locale(locale),
                ),
                className="sidebar-locale-wrap",
            ),
        ],
        className="sidebar-controls px-3 pb-2",
    )


def build_sidebar_inner(locale: str, theme: str) -> html.Div:
    loc = normalize_locale(locale)
    sections = [
        _nav_section(loc, "nav.section_primary", NAV_PRIMARY_DEF),
        _nav_section(loc, "nav.section_analysis", NAV_ANALYSIS_DEF),
    ]
    sections.append(_nav_section(loc, "nav.section_management", NAV_MANAGEMENT_DEF))
    return html.Div(
        [
            html.Div(
                [
                    html.Div(
                        [
                            html.Div("AxisBench", className="sidebar-brand"),
                            html.Button(
                                html.Span(t(loc, "nav.collapse_sidebar"), className="visually-hidden"),
                                type="button",
                                className="sidebar-collapse-toggle",
                                title=t(loc, "nav.collapse_sidebar"),
                                **{"aria-expanded": "true", "aria-controls": "sidebar-inner"},
                            ),
                            html.Button(
                                html.I(className="bi bi-x-lg", **{"aria-hidden": "true"}),
                                type="button",
                                className="mobile-nav-close",
                                **{"aria-label": t(loc, "nav.close")},
                            ),
                        ],
                        className="sidebar-brand-row",
                    ),
                    html.Div(t(loc, "dash.sidebar.tagline"), className="sidebar-version"),
                ],
                className="px-3 pt-3 pb-2",
            ),
            _sidebar_controls(loc, theme),
            html.Hr(className="sidebar-hr"),
            html.Div(
                [
                    *sections,
                    html.Hr(className="sidebar-hr my-2"),
                    _sidebar_history(loc),
                ],
                className="px-2",
            ),
            html.Div(
                [
                    html.Hr(className="sidebar-hr"),
                    html.Div(id="sidebar-dataset-badge", className="px-3 pb-2"),
                    html.Div(id="sidebar-account", className="px-3 pb-3"),
                ],
                className="mt-auto",
            ),
        ],
        className="d-flex flex-column h-100",
    )


def _sidebar() -> html.Div:
    return html.Div(
        [
            html.Div(
                id="sidebar-inner",
                children=build_sidebar_inner("en", "light"),
            ),
        ],
        className="sidebar d-flex flex-column",
    )


def _mobile_topbar() -> html.Div:
    """Brand and menu button shown instead of the sidebar on narrow screens
    (``assets/mobile_nav.js`` opens and closes the sidebar)."""
    return html.Div(
        [
            html.Button(
                [html.Span(className="mobile-nav-toggle__bar") for _ in range(3)],
                id="mobile-nav-toggle",
                type="button",
                className="mobile-nav-toggle",
                **{"aria-label": t("en", "nav.menu"), "aria-expanded": "false", "aria-controls": "sidebar-inner"},
            ),
            html.Span("AxisBench", className="mobile-topbar__brand"),
            html.Button(
                html.I(className="bi bi-search", **{"aria-hidden": "true"}),
                type="button",
                id="mobile-find-page",
                className="page-finder-toggle",
                **{"aria-label": t("en", "nav.find_page"), "aria-haspopup": "dialog"},
            ),
        ],
        className="mobile-topbar",
    )


def _sidebar_expand_toggle() -> html.Button:
    """Brings a collapsed desktop sidebar back (``assets/sidebar_collapse.js``).
    It sits outside the sidebar, which is off-screen while collapsed."""
    label = t("en", "nav.expand_sidebar")
    return html.Button(
        html.Span(label, id="sidebar-expand-label", className="visually-hidden"),
        id="sidebar-expand-toggle",
        type="button",
        className="sidebar-expand-toggle",
        title=label,
        **{"aria-expanded": "false", "aria-controls": "sidebar-inner"},
    )


def build_layout() -> html.Div:
    return html.Div(
        [
            html.A(t("en", "nav.skip"), id="skip-workbench", href="#workbench-main"),
            dcc.Store(id="project-id", storage_type="session"),
            dcc.Store(id="workspace-data", storage_type="memory"),
            dcc.Store(id="workspace-refresh", storage_type="memory", data=0),
            dcc.Store(id="ui-theme", data="light", storage_type="session"),
            dcc.Store(id="ui-locale", data="en", storage_type="session"),
            dcc.Store(id="ui-settings-hydrated", data=False, storage_type="session"),
            html.Div(id="_clientside-theme-holder", style={"display": "none"}),
            dcc.Location(id="url", refresh="callback-nav"),
            *onboarding_components(),
            *feedback_components(),
            html.Div(
                [
                    _mobile_topbar(),
                    html.Div(className="mobile-nav-backdrop", **{"aria-hidden": "true"}),
                    html.Div(_sidebar(), className="sidebar-container"),
                    _sidebar_expand_toggle(),
                    html.Main(
                        [dash.page_container],
                        id="workbench-main",
                        tabIndex=-1,
                        className="main-content",
                    ),
                ],
                className="app-wrapper",
            ),
        ]
    )


def register_clientside_theme(app: dash.Dash) -> None:
    app.clientside_callback(
        """
        function(theme, locale) {
            const t = (theme === 'dark') ? 'dark' : 'light';
            document.documentElement.setAttribute('data-theme', t);
            document.documentElement.lang = locale === 'tr' ? 'tr' : 'en';
            return '';
        }
        """,
        Output("_clientside-theme-holder", "children"),
        Input("ui-theme", "data"),
        Input("ui-locale", "data"),
    )


@callback(
    Output("sidebar-inner", "children"),
    Input("ui-locale", "data"),
    Input("ui-theme", "data"),
)
def render_sidebar(locale: str | None, theme: str | None) -> html.Div:
    th = theme if theme in ("light", "dark") else "light"
    return build_sidebar_inner(normalize_locale(locale), th)


@callback(
    Output("sidebar-expand-toggle", "title"),
    Output("sidebar-expand-label", "children"),
    Output("mobile-nav-toggle", "aria-label"),
    Output("mobile-find-page", "aria-label"),
    Output("skip-workbench", "children"),
    Input("ui-locale", "data"),
)
def localize_navigation(locale: str | None) -> tuple[str, ...]:
    loc = normalize_locale(locale)
    label = t(loc, "nav.expand_sidebar")
    return label, label, t(loc, "nav.menu"), t(loc, "nav.find_page"), t(loc, "nav.skip")


@callback(
    Output("ui-theme", "data"),
    Input("theme-toggle", "n_clicks"),
    State("ui-theme", "data"),
    prevent_initial_call=True,
)
def toggle_ui_theme(n_clicks: int | None, current: str | None) -> str:
    if not n_clicks:
        raise dash.exceptions.PreventUpdate
    cur = current if current in ("light", "dark") else "light"
    new_theme = "dark" if cur == "light" else "light"
    _persist_settings_best_effort(theme=new_theme)
    return new_theme


@callback(
    Output("ui-locale", "data"),
    Input("locale-select", "value"),
    State("ui-locale", "data"),
    prevent_initial_call=True,
)
def persist_ui_locale(value: str | None, current: str | None) -> str:
    if not value:
        raise dash.exceptions.PreventUpdate
    v = str(value).lower().split("-", 1)[0]
    new_locale = v if v in SUPPORTED_LOCALES else "en"
    # The dropdown re-emits its mounted value; suppress no-change writes so
    # locale listeners are not re-rendered by mount echoes.
    if new_locale == normalize_locale(current):
        raise dash.exceptions.PreventUpdate
    _persist_settings_best_effort(locale=new_locale)
    return new_locale


def _persist_settings_best_effort(**updates) -> None:
    """Write preference changes to the durable per-user store (PR-28).

    The backend resolves the owner from the verified request principal —
    authenticated users persist per-account; local/service contexts write
    the local namespace. Persistence failure never blocks the UI change.
    """
    try:
        from dash_app.api_client import update_user_settings

        update_user_settings(**updates)
    except Exception:
        logger.info("User settings persistence skipped/failed", exc_info=True)


@callback(
    Output("ui-theme", "data", allow_duplicate=True),
    Output("ui-locale", "data", allow_duplicate=True),
    Output("ui-settings-hydrated", "data"),
    # Hydrate on mount, not on every page switch. Locale listeners would
    # otherwise wait for a redundant server callback on every navigation.
    Input("ui-settings-hydrated", "id"),
    State("ui-settings-hydrated", "data"),
    State("ui-theme", "data"),
    State("ui-locale", "data"),
    prevent_initial_call="initial_duplicate",
)
def hydrate_user_settings(_store_id, hydrated, current_theme, current_locale):
    """Seed session theme/locale from the owner's durable settings (PR-28).

    Runs once per session: the first navigation fetches the persisted
    preferences and applies them as session defaults. In-session changes
    afterwards are respected and themselves persisted back to the API.
    Writes that match the current store are suppressed — even identical
    ``dcc.Store`` writes propagate and re-render every listener.
    """
    if hydrated:
        raise dash.exceptions.PreventUpdate
    try:
        from dash_app.api_client import get_user_settings

        settings = get_user_settings()
    except Exception:
        logger.info("User settings unavailable; keeping session defaults", exc_info=True)
        return dash.no_update, dash.no_update, True
    theme = settings.get("theme")
    locale = normalize_locale(settings.get("locale"))
    return (
        theme if theme in ("light", "dark") and theme != current_theme else dash.no_update,
        locale if locale != normalize_locale(current_locale) else dash.no_update,
        True,
    )


@callback(
    Output("sidebar-account", "children"),
    Input("ui-locale", "data"),
    Input("sidebar-inner", "children"),
)
def render_sidebar_account(locale, _sidebar):
    """Lightweight authenticated-account presentation in the shell (PR-28).

    Also runs after every ``render_sidebar``: that callback rebuilds the whole
    sidebar, including an empty ``#sidebar-account``, and would otherwise wipe
    this section whenever it finishes second."""
    loc = normalize_locale(locale)
    from dash_app.api_client import current_user

    try:
        account = current_user()
    except Exception:
        account = {"authenticated": False, "user": None}
    user = (account or {}).get("user") or {}
    name = user.get("name") or t(loc, "sidebar.account_local")
    return html.Div(
        [
            html.Div(t(loc, "sidebar.account_label"), className="sidebar-section-label"),
            dbc.NavLink(
                [nav_glyph("account"), name],
                href=app_href("/settings"),
                className="sidebar-nav-link sidebar-account-link",
            ),
            *(
                [
                    dbc.NavLink(
                        [nav_glyph("admin"), t(loc, "nav.admin")],
                        href=app_href("/admin"),
                        active="exact",
                        id="sidebar-admin-link",
                        className="sidebar-nav-link",
                    )
                ]
                if (account or {}).get("is_admin")
                else []
            ),
        ]
    )


@callback(
    Output("project-id", "data"),
    Input("project-id", "data"),
    prevent_initial_call=False,
)
def ensure_project(current_id):
    """Reopen the account's editable project in a new tab or session (only
    creating one when the account has none); validate stale ids after a
    server restart."""
    from dash_app.api_client import my_workspaces, workspace_new, workspace_summary

    if current_id:
        try:
            resp = workspace_summary(current_id)
            if resp.get("project_id"):
                return dash.no_update
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code != 404:
                logger.exception("Workspace validation failed; retaining the current session")
                return dash.no_update
            # Only a confirmed missing workspace (e.g. restart) warrants replacement.
        except Exception:
            logger.exception("Workspace validation failed; retaining the current session")
            return dash.no_update

    try:
        active = my_workspaces().get("active_project_id")
        if active and active != current_id:
            return active
    except Exception:
        logger.warning("Project list unavailable; starting a new workspace", exc_info=True)

    try:
        result = workspace_new()
        return result.get("project_id")
    except Exception:
        logger.exception("Workspace initialization failed")
        return None


@callback(
    Output("sidebar-history-panel", "children"),
    Input("project-id", "data"),
    Input("workspace-refresh", "data"),
    Input("ui-locale", "data"),
    prevent_initial_call=False,
)
def refresh_sidebar_history(project_id, _refresh, locale):
    loc = normalize_locale(locale)
    if not project_id:
        return html.Small(t(loc, "sidebar.history_empty"), className="text-muted")

    from dash_app.api_client import workspace_context

    try:
        context = workspace_context(project_id)
    except Exception:
        return html.Small(t(loc, "sidebar.history_empty"), className="text-muted")

    history = context.get("recent_history") or []
    if not history:
        return html.Small(t(loc, "sidebar.history_empty"), className="text-muted")

    items = []
    for item in history:
        ts = item.get("timestamp", "--")
        action = item.get("action", "?")
        detail = item.get("details", "")
        label = f"{action}"
        if detail:
            label += f": {detail}"
        items.append(
            html.Li(
                [html.Small(ts, className="d-block text-muted sidebar-history-ts"), html.Span(label)],
                className="sidebar-history-item",
            )
        )
    return html.Ul(items, className="sidebar-history-list mb-0")
