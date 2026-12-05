"""Personal project list on the Project page (self-hosted account mode)."""

from __future__ import annotations

import logging

import dash
import dash_bootstrap_components as dbc
from dash import ALL, Input, Output, callback, ctx, html

from dash_app.i18n import t

logger = logging.getLogger(__name__)


def project_list(loc: str, project_id: str | None):
    """The "Your projects" card on the Project page; ``None`` when there is
    nothing to list (local mode has no multi-project account list)."""
    from dash_app.api_client import my_workspaces

    try:
        listing = my_workspaces()
    except Exception as exc:
        return _card([html.P(t(loc, "projects.load_error", detail=exc), className="text-danger small")])
    projects = listing.get("projects") or []
    if not projects:
        return None
    body: list = [
        html.H5(t(loc, "projects.title"), className="mb-2"),
        html.P(t(loc, "projects.note"), className="text-muted small mb-3"),
    ]
    for item in projects:
        pid = item["project_id"]
        name = ", ".join(item.get("datasets") or []) or t(loc, "projects.empty_name")
        badges = []
        if pid == project_id:
            badges.append(dbc.Badge(t(loc, "projects.current"), color="primary", className="me-1"))
        actions = []
        if pid != project_id:
            actions.append(
                dbc.Button(
                    t(loc, "projects.open"),
                    id={"type": "project-open", "pid": pid},
                    color="secondary",
                    outline=True,
                    size="sm",
                    className="me-1",
                )
            )
        body.append(
            html.Div(
                [
                    html.Div(
                        [
                            html.Div(name, className="lab-project__name"),
                            html.Div(badges, className="mt-1") if badges else None,
                            html.Div(
                                t(
                                    loc,
                                    "projects.meta",
                                    datasets=item.get("dataset_count", 0),
                                    results=item.get("result_count", 0),
                                ),
                                className="text-muted small",
                            ),
                        ]
                    ),
                    html.Div(actions, className="d-flex flex-shrink-0"),
                ],
                className="lab-project",
            )
        )
    return _card(body)


def _card(body: list) -> dbc.Card:
    return dbc.Card(dbc.CardBody(body), className="mb-4")


@callback(
    Output("project-id", "data", allow_duplicate=True),
    Input({"type": "project-open", "pid": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def open_project(_clicks):
    trigger = ctx.triggered_id
    if not isinstance(trigger, dict) or not (ctx.triggered and ctx.triggered[0].get("value")):
        raise dash.exceptions.PreventUpdate
    from dash_app.api_client import workspace_activate

    try:
        workspace_activate(trigger["pid"])
    except Exception:
        logger.warning("Could not record active project", exc_info=True)
    return trigger["pid"]
