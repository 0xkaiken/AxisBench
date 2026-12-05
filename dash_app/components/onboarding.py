"""First sign-in profile modal and browser time-zone reporting.

On the first page load of a session the browser's IANA time zone is sent to
the backend (used for local calendar dates in exported reports), and a
signed-in user who has not completed their profile gets a short modal with
three dropdowns: role, sector and main material family. Local/desktop mode
never sees the modal.
"""

from __future__ import annotations

import logging

import dash
import dash_bootstrap_components as dbc
from dash import Input, Output, State, callback, dcc, html

from dash_app.i18n import normalize_locale, t
from dash_app.paths import app_href

logger = logging.getLogger(__name__)

FIELDS = ("role", "sector", "material")


def onboarding_components() -> list:
    return [
        dcc.Store(id="client-timezone", storage_type="memory"),
        dcc.Store(id="onboarding-options", storage_type="memory"),
        # "survey" while the questions are open, "welcome" for the one-time
        # three-step tour shown right after they are answered.
        dcc.Store(id="onboarding-stage", storage_type="memory", data="survey"),
        # "required" or "done" once the survey check has run (E2E hook).
        html.Div(id="onboarding-status", hidden=True),
        dbc.Modal(
            id="onboarding-modal",
            is_open=False,
            backdrop="static",
            keyboard=False,
            centered=True,
            className="onboarding-modal",
            children=html.Div(id="onboarding-body"),
        ),
    ]


def register_onboarding_clientside(app: dash.Dash) -> None:
    app.clientside_callback(
        """
        function(_pathname, current) {
            if (current) { return window.dash_clientside.no_update; }
            try { return Intl.DateTimeFormat().resolvedOptions().timeZone || ''; }
            catch (e) { return ''; }
        }
        """,
        Output("client-timezone", "data"),
        Input("url", "pathname"),
        State("client-timezone", "data"),
    )


def _options(loc: str, field: str, codes: list[str]) -> list[dict]:
    return [{"label": t(loc, f"onboarding.{field}.{code}"), "value": code} for code in codes]


@callback(
    Output("onboarding-modal", "is_open"),
    Output("onboarding-options", "data"),
    Output("onboarding-status", "children"),
    Input("client-timezone", "data"),
    prevent_initial_call=True,
)
def check_onboarding(timezone):
    from dash_app.api_client import account_profile, set_account_timezone

    if timezone:
        try:
            set_account_timezone(timezone)
        except Exception:
            logger.info("Time zone not recorded", exc_info=True)
    try:
        state = account_profile()
    except Exception:
        logger.info("Profile survey state unavailable", exc_info=True)
        return False, dash.no_update, "done"
    required = bool(state.get("survey_required"))
    return required, state.get("options"), "required" if required else "done"


def _welcome_body(loc: str) -> list:
    steps = [
        html.Li(
            [
                html.Strong(t(loc, f"onboarding.welcome_step{index}_title"), className="d-block"),
                html.Span(t(loc, f"onboarding.welcome_step{index}_body"), className="text-muted"),
            ],
            className="mb-2",
        )
        for index in (1, 2, 3)
    ]
    return [
        dbc.ModalHeader(dbc.ModalTitle(t(loc, "onboarding.welcome_title")), close_button=False),
        dbc.ModalBody(
            [
                html.P(t(loc, "onboarding.welcome_intro"), className="mb-2"),
                html.Ol(steps, className="ps-3 mb-3"),
                html.P(t(loc, "onboarding.welcome_hint"), className="small text-muted mb-0"),
            ]
        ),
        dbc.ModalFooter(
            [
                dbc.Button(
                    t(loc, "onboarding.welcome_later"),
                    id="onboarding-welcome-later",
                    color="secondary",
                    outline=True,
                    n_clicks=0,
                ),
                dbc.Button(
                    t(loc, "onboarding.welcome_start"),
                    id="onboarding-welcome-start",
                    href=app_href("/"),
                    color="primary",
                    n_clicks=0,
                ),
            ]
        ),
    ]


@callback(
    Output("onboarding-body", "children"),
    Input("onboarding-options", "data"),
    Input("onboarding-stage", "data"),
    Input("ui-locale", "data"),
)
def render_onboarding(options, stage, locale):
    loc = normalize_locale(locale)
    if stage == "welcome":
        return _welcome_body(loc)
    if not options:
        return None
    fields = []
    for field in FIELDS:
        fields.append(
            html.Div(
                [
                    html.Label(t(loc, f"onboarding.{field}_label"), htmlFor=f"onboarding-{field}",
                               className="form-label"),
                    dcc.Dropdown(
                        id=f"onboarding-{field}",
                        options=_options(loc, field, options.get(field) or []),
                        placeholder=t(loc, "onboarding.select"),
                        clearable=False,
                        searchable=False,
                        className="ta-dropdown",
                    ),
                ],
                className="mb-3",
            )
        )
    return [
        dbc.ModalHeader(dbc.ModalTitle(t(loc, "onboarding.title")), close_button=False),
        dbc.ModalBody(
            [
                html.P(t(loc, "onboarding.intro_short"), className="text-muted mb-3"),
                *fields,
                html.Div(id="onboarding-error", className="text-danger small"),
            ]
        ),
        dbc.ModalFooter(
            dbc.Button(t(loc, "onboarding.submit"), id="onboarding-submit", color="primary", n_clicks=0)
        ),
    ]


@callback(
    Output("onboarding-stage", "data"),
    Output("onboarding-error", "children"),
    Output("onboarding-status", "children", allow_duplicate=True),
    Input("onboarding-submit", "n_clicks"),
    State("onboarding-role", "value"),
    State("onboarding-sector", "value"),
    State("onboarding-material", "value"),
    State("ui-locale", "data"),
    prevent_initial_call=True,
)
def submit_onboarding(n_clicks, role, sector, material, locale):
    if not n_clicks:
        raise dash.exceptions.PreventUpdate
    loc = normalize_locale(locale)
    if not (role and sector and material):
        return dash.no_update, t(loc, "onboarding.missing"), dash.no_update
    from dash_app.api_client import complete_profile_survey

    try:
        complete_profile_survey(role, sector, material)
    except Exception:
        logger.warning("Profile survey not saved", exc_info=True)
        return dash.no_update, t(loc, "onboarding.save_failed"), dash.no_update
    # The modal stays open and turns into the three-step welcome.
    return "welcome", "", "done"


@callback(
    Output("onboarding-modal", "is_open", allow_duplicate=True),
    Input("onboarding-welcome-start", "n_clicks"),
    Input("onboarding-welcome-later", "n_clicks"),
    prevent_initial_call=True,
)
def close_welcome(start_clicks, later_clicks):
    if not (start_clicks or later_clicks):
        raise dash.exceptions.PreventUpdate
    return False
