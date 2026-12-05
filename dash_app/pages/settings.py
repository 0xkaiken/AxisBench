"""Account & personal settings page (PR-28).

Surfaces the server-verified identity (provider-controlled fields) next to
MaterialScope-owned per-user preferences (theme, locale). Preference edits
apply immediately via the shared ``ui-theme``/``ui-locale`` stores and are
persisted per user through ``/settings`` — they survive logout/login and,
when the deployment's ``MATERIALSCOPE_HOME`` is a durable mounted volume
(see ``backend.persistence``), process restarts.
"""

from __future__ import annotations

import dash
import dash_bootstrap_components as dbc
from dash import Input, Output, State, callback, dcc, html

from dash_app.components.chrome import page_header
from dash_app.components.page_guidance import page_intro
from dash_app.components.settings_plan import plan_and_lab_cards
from dash_app.i18n import SUPPORTED_LOCALES, normalize_locale, t

dash.register_page(__name__, path="/settings", title="Settings - AxisBench")


def _st(loc: str, key: str) -> str:
    return t(loc, f"settings.{key}")


def _account_card(loc: str, account: dict) -> dbc.Card:
    user = (account or {}).get("user") or {}
    name = user.get("name") or _st(loc, "account_unknown")
    email = user.get("email") or ""
    picture = user.get("picture") or ""
    provider = user.get("provider") or "local"

    avatar_children: list = []
    if picture:
        avatar_children.append(
            html.Img(
                src=picture,
                alt="",
                className="settings-avatar",
                referrerPolicy="no-referrer",
            )
        )
    else:
        initial = (name.strip()[:1] or "?").upper()
        avatar_children.append(html.Div(initial, className="settings-avatar settings-avatar--initial"))

    if provider == "google":
        provider_label = _st(loc, "account_provider_google")
    elif provider == "local":
        provider_label = _st(loc, "account_provider_local")
    else:
        provider_label = provider

    body: list = [
        html.H3(_st(loc, "account_title"), className="about-section-title"),
        html.P(_st(loc, "identity_note"), className="text-muted small mb-3"),
        html.Div(
            [
                html.Div(avatar_children, className="settings-avatar-wrap me-3"),
                html.Div(
                    [
                        html.Div(name, className="settings-account-name"),
                        html.Div(email, className="text-muted small") if email else None,
                        html.Div(
                            [
                                html.Span(provider_label, className="settings-provider-badge"),
                                *(
                                    [html.Span(account["admin_title"], id="settings-admin-title",
                                               className="settings-provider-badge settings-admin-badge")]
                                    if (account or {}).get("is_admin") and account.get("admin_title")
                                    else []
                                ),
                            ],
                            className="d-flex flex-wrap gap-2 mt-1",
                        ),
                    ]
                ),
            ],
            className="d-flex align-items-center mb-3",
        ),
    ]
    return dbc.Card(dbc.CardBody(body), className="about-section-card")


def _has_web_session(account: dict) -> bool:
    """Logout is only meaningful for a real web session — the local principal
    has none, and the /auth namespace is not registered in disabled mode. The
    session cookie is a fallback so a failed ``/api/me`` round-trip never
    hides the only way out of the account."""
    user = (account or {}).get("user") or {}
    if (account or {}).get("authenticated") and (user.get("provider") or "local") != "local":
        return True
    try:
        import flask

        from dash_app.auth.session import SESSION_COOKIE

        return bool(flask.request.cookies.get(SESSION_COOKIE))
    except Exception:
        return False


def _session_card(loc: str) -> dbc.Card:
    return dbc.Card(
        dbc.CardBody(
            [
                html.H3(_st(loc, "session_title"), className="about-section-title"),
                html.P(_st(loc, "session_note"), className="text-muted small mb-3"),
                # POST-only endpoint (a GET logout would be a CSRF vector).
                html.Form(
                    dbc.Button(
                        [html.I(className="bi bi-box-arrow-right me-2"), _st(loc, "logout")],
                        color="danger",
                        type="submit",
                        id="settings-logout-btn",
                        className="settings-logout-btn",
                    ),
                    action="/auth/logout",
                    method="post",
                    className="mb-0",
                ),
            ]
        ),
        className="about-section-card settings-session-card",
    )


def _preferences_card(loc: str, theme: str, locale: str) -> dbc.Card:
    return dbc.Card(
        dbc.CardBody(
            [
                html.H3(_st(loc, "prefs_title"), className="about-section-title"),
                html.P(_st(loc, "prefs_note"), className="text-muted small mb-3"),
                html.Div(t(loc, "ui.theme_hint"), className="sidebar-control-group-label"),
                dcc.Dropdown(
                    id="settings-theme-select",
                    options=[
                        {"label": t(loc, "ui.theme_current_light"), "value": "light"},
                        {"label": t(loc, "ui.theme_current_dark"), "value": "dark"},
                    ],
                    value=theme if theme in ("light", "dark") else "light",
                    clearable=False,
                    searchable=False,
                    className="ta-dropdown mb-3",
                ),
                html.Div(t(loc, "ui.language"), className="sidebar-control-group-label"),
                dcc.Dropdown(
                    id="settings-locale-select",
                    options=[
                        {"label": "English", "value": "en"},
                        {"label": "Türkçe", "value": "tr"},
                    ],
                    value=normalize_locale(locale),
                    clearable=False,
                    searchable=False,
                    className="ta-dropdown",
                ),
                html.Div(
                    id="settings-save-status",
                    className="text-muted small mt-3",
                ),
            ]
        ),
        className="about-section-card",
    )


OPENALEX_KEY_URL = "https://openalex.org/settings/api"


def _openalex_status_text(loc: str, status: dict) -> str:
    if not status.get("available"):
        return _st(loc, "openalex_unavailable")
    if status.get("configured"):
        return t(loc, "settings.openalex_status_saved", hint=status.get("hint") or "")
    return _st(loc, "openalex_status_none")


def _openalex_card(loc: str, status: dict) -> dbc.Card:
    available = bool(status.get("available"))
    configured = bool(status.get("configured"))
    return dbc.Card(
        dbc.CardBody(
            [
                html.H3(_st(loc, "openalex_title"), className="about-section-title"),
                html.P(_st(loc, "openalex_note"), className="text-muted small mb-2"),
                html.A(
                    [_st(loc, "openalex_get_key"), html.I(className="bi bi-box-arrow-up-right ms-1")],
                    href=OPENALEX_KEY_URL,
                    target="_blank",
                    rel="noopener noreferrer",
                    className="small d-inline-block mb-3",
                ),
                dbc.InputGroup(
                    [
                        dbc.Input(
                            id="settings-openalex-input",
                            type="password",
                            placeholder=_st(loc, "openalex_placeholder"),
                            autoComplete="off",
                            disabled=not available,
                        ),
                        dbc.Button(
                            _st(loc, "openalex_save"),
                            id="settings-openalex-save",
                            color="primary",
                            disabled=not available,
                        ),
                    ],
                    className="mb-2",
                ),
                dbc.Button(
                    _st(loc, "openalex_remove"),
                    id="settings-openalex-remove",
                    color="link",
                    size="sm",
                    className="px-0",
                    style=None if configured else {"display": "none"},
                ),
                html.Div(
                    _openalex_status_text(loc, status),
                    id="settings-openalex-status",
                    className="text-muted small mt-2",
                ),
            ]
        ),
        className="about-section-card",
    )


def _render_settings_page(loc: str, theme: str, locale: str) -> html.Div:
    from dash_app.api_client import current_user, openalex_key_status

    try:
        account = current_user()
    except Exception:
        account = {"authenticated": False, "user": None}
    try:
        openalex_status = openalex_key_status()
    except Exception:
        openalex_status = None
    return html.Div(
        [
            page_header(_st(loc, "page_title"), _st(loc, "page_caption")),
            page_intro("settings", locale=loc),
            html.Div(
                [
                    _account_card(loc, account),
                    _preferences_card(loc, theme, locale),
                    *([_openalex_card(loc, openalex_status)] if openalex_status is not None else []),
                    *plan_and_lab_cards(loc),
                    *([_session_card(loc)] if _has_web_session(account) else []),
                ],
                className="about-page-content",
            ),
        ],
        className="about-page",
    )


layout = html.Div(html.Div(id="settings-page-slot"))


@callback(
    Output("settings-page-slot", "children"),
    Input("ui-locale", "data"),
    State("ui-theme", "data"),
)
def render_settings_page(locale_data, theme_data):
    loc = normalize_locale(locale_data)
    theme = theme_data if theme_data in ("light", "dark") else "light"
    return _render_settings_page(loc, theme, normalize_locale(locale_data))


@callback(
    Output("ui-theme", "data", allow_duplicate=True),
    Output("settings-save-status", "children"),
    Input("settings-theme-select", "value"),
    State("ui-theme", "data"),
    State("ui-locale", "data"),
    prevent_initial_call=True,
)
def apply_theme_preference(value, current_theme, locale_data):
    theme = value if value in ("light", "dark") else "light"
    # dcc.Dropdown re-emits its mounted value as a change; ignore echoes that
    # match the store or a remount would stomp the user's newer selection and
    # persist the stale value.
    if theme == (current_theme if current_theme in ("light", "dark") else "light"):
        raise dash.exceptions.PreventUpdate
    loc = normalize_locale(locale_data)
    ok = _persist({"theme": theme})
    return theme, _st(loc, "saved" if ok else "save_failed")


@callback(
    Output("ui-locale", "data", allow_duplicate=True),
    Output("settings-save-status", "children", allow_duplicate=True),
    Input("settings-locale-select", "value"),
    State("ui-locale", "data"),
    prevent_initial_call=True,
)
def apply_locale_preference(value, current_locale):
    token = str(value or "").lower().split("-", 1)[0]
    locale = token if token in SUPPORTED_LOCALES else "en"
    if locale == normalize_locale(current_locale):
        raise dash.exceptions.PreventUpdate
    ok = _persist({"locale": locale})
    return locale, _st(locale, "saved" if ok else "save_failed")


@callback(
    Output("settings-openalex-status", "children"),
    Output("settings-openalex-input", "value"),
    Output("settings-openalex-remove", "style"),
    Input("settings-openalex-save", "n_clicks"),
    Input("settings-openalex-remove", "n_clicks"),
    State("settings-openalex-input", "value"),
    State("ui-locale", "data"),
    prevent_initial_call=True,
)
def update_openalex_key(_save_clicks, _remove_clicks, key_value, locale_data):
    action = "remove" if dash.ctx.triggered_id == "settings-openalex-remove" else "save"
    return _apply_openalex_action(action, key_value, normalize_locale(locale_data))


def _apply_openalex_action(action: str, key_value, loc: str):
    """(status message, input value, remove-button style) for save or remove."""
    import httpx

    from dash_app.api_client import delete_openalex_key, save_openalex_key

    shown, hidden = None, {"display": "none"}
    if action == "remove":
        try:
            delete_openalex_key()
        except Exception:
            return _st(loc, "openalex_failed"), dash.no_update, dash.no_update
        return _st(loc, "openalex_removed"), "", hidden

    api_key = str(key_value or "").strip()
    if not api_key:
        return _st(loc, "openalex_empty"), dash.no_update, dash.no_update
    try:
        status = save_openalex_key(api_key)
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        message_key = {400: "openalex_invalid", 502: "openalex_unreachable", 503: "openalex_unavailable"}.get(
            code, "openalex_failed"
        )
        return _st(loc, message_key), dash.no_update, dash.no_update
    except Exception:
        return _st(loc, "openalex_failed"), dash.no_update, dash.no_update
    budget = status.get("daily_budget_usd")
    if budget is None:
        return _openalex_status_text(loc, status), "", shown
    return (
        t(loc, "settings.openalex_saved_budget", hint=status.get("hint") or "", budget=f"{budget:g}"),
        "",
        shown,
    )


def _persist(updates: dict) -> bool:
    """Best-effort durable write; UI applies regardless of API outcome."""
    from dash_app.api_client import update_user_settings

    try:
        update_user_settings(**updates)
    except Exception:
        return False
    return True
