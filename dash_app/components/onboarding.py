"""Browser time-zone reporting.

On the first page load of a session the browser's IANA time zone is sent to
the backend, which uses it for local calendar dates in exported reports.
"""

from __future__ import annotations

import logging

import dash
from dash import Input, Output, State, callback, dcc

logger = logging.getLogger(__name__)


def onboarding_components() -> list:
    return [
        dcc.Store(id="client-timezone", storage_type="memory"),
        dcc.Store(id="client-timezone-saved", storage_type="memory"),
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


@callback(
    Output("client-timezone-saved", "data"),
    Input("client-timezone", "data"),
    prevent_initial_call=True,
)
def record_timezone(timezone):
    if not timezone:
        raise dash.exceptions.PreventUpdate
    from dash_app.api_client import set_account_timezone

    try:
        set_account_timezone(timezone)
    except Exception:
        logger.info("Time zone not recorded", exc_info=True)
        return None
    return timezone
