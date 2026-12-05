"""Shared lab workspace card for the settings page (self-hosted multi-user mode).

Rendered by ``dash_app.pages.settings``. Local single-user mode has no accounts,
so this module returns an empty list there. Signed-in users on a self-hosted
deployment can create a shared lab, invite members by email, configure shared
report branding, and share or open lab projects.
"""

from __future__ import annotations

import dash
import dash_bootstrap_components as dbc
import httpx
from dash import ALL, Input, Output, State, callback, ctx, dcc, html

from dash_app.i18n import normalize_locale, t


def _st(loc: str, key: str, **kwargs) -> str:
    return t(loc, f"settings.{key}", **kwargs)


def _error_text(loc: str, exc: Exception) -> str:
    detail = str(exc)
    if isinstance(exc, httpx.HTTPStatusError):
        detail = detail.split(": ", 1)[-1]
    return _st(loc, "lab_error", detail=detail)


def _member_row(loc: str, member: dict, is_owner: bool) -> html.Div:
    status = _st(loc, "lab_member_active" if member.get("status") == "active" else "lab_member_invited")
    role = _st(loc, "lab_role_owner") if member.get("role") == "owner" else status
    children = [html.Span(member.get("email", ""), className="lab-member__email"), html.Span(role, className="lab-member__role")]
    if is_owner and member.get("role") != "owner":
        children.append(
            dbc.Button(
                _st(loc, "lab_remove"),
                id={"type": "lab-remove", "email": member.get("email", "")},
                color="link",
                size="sm",
                className="lab-member__remove",
            )
        )
    return html.Div(children, className="lab-member")


def _projects_block(loc: str, projects: list[dict]) -> html.Div:
    if not projects:
        return html.P(_st(loc, "lab_projects_empty"), className="text-muted small")
    rows = []
    for item in projects:
        names = ", ".join(item.get("datasets") or []) or item["project_id"][:8]
        meta = _st(loc, "lab_project_line", datasets=item.get("dataset_count", 0), results=item.get("result_count", 0))
        if item.get("shared_by"):
            meta = f"{meta}. {_st(loc, 'lab_shared_by', name=item['shared_by'])}"
        rows.append(
            html.Div(
                [
                    html.Div([html.Div(names, className="lab-project__name"), html.Div(meta, className="text-muted small")]),
                    dbc.Button(
                        _st(loc, "lab_open"),
                        id={"type": "lab-open", "pid": item["project_id"]},
                        color="secondary",
                        outline=True,
                        size="sm",
                    ),
                ],
                className="lab-project",
            )
        )
    return html.Div(rows)


def lab_card_body(loc: str, plan: dict, projects: list[dict] | None = None) -> list:
    lab = plan.get("lab")
    body: list = [
        html.H3(_st(loc, "lab_title"), className="about-section-title"),
        html.P(_st(loc, "lab_note"), className="text-muted small mb-3"),
    ]
    if lab is None:
        if plan.get("can_create_lab"):
            body += [
                html.Div(_st(loc, "lab_create_label"), className="sidebar-control-group-label"),
                dbc.InputGroup(
                    [
                        dbc.Input(id="lab-create-name", type="text", maxLength=120),
                        dbc.Button(_st(loc, "lab_create"), id="lab-create-btn", color="primary"),
                    ],
                    className="mb-2",
                ),
            ]
        return body

    is_owner = lab.get("role") == "owner"
    role = _st(loc, "lab_role_owner" if is_owner else "lab_role_member")
    body += [
        html.Div([html.Span(lab.get("name", ""), className="plan-badge"), html.Span(role, className="plan-trial")], className="plan-head mb-3"),
    ]
    if is_owner:
        body += [
            html.Div(_st(loc, "lab_invite_label"), className="sidebar-control-group-label"),
            dbc.InputGroup(
                [
                    dbc.Input(id="lab-invite-email", type="email", placeholder="name@university.edu"),
                    dbc.Button(_st(loc, "lab_invite"), id="lab-invite-btn", color="primary"),
                ],
                className="mb-3",
            ),
        ]
    body += [
        html.Div(_st(loc, "lab_members"), className="sidebar-control-group-label"),
        html.Div([_member_row(loc, m, is_owner) for m in lab.get("members") or []], className="lab-members mb-3"),
    ]
    if is_owner:
        branding = lab.get("branding") or {}
        body += [
            html.Div(_st(loc, "lab_branding"), className="sidebar-control-group-label mt-2"),
            html.P(_st(loc, "lab_branding_note"), className="text-muted small"),
            dbc.Label(_st(loc, "lab_brand_name"), html_for="lab-brand-name", className="small"),
            dbc.Input(id="lab-brand-name", value=branding.get("lab_name") or lab.get("name"), className="mb-2"),
            dbc.Label(_st(loc, "lab_brand_institution"), html_for="lab-brand-institution", className="small"),
            dbc.Input(id="lab-brand-institution", value=branding.get("institution") or "", className="mb-2"),
            dbc.Label(_st(loc, "lab_brand_color"), html_for="lab-brand-color", className="small"),
            dbc.Input(id="lab-brand-color", type="color", value=branding.get("accent_color") or "#c9401a", className="mb-2 lab-color"),
            dbc.Label(_st(loc, "lab_brand_footer"), html_for="lab-brand-footer", className="small"),
            dbc.Input(id="lab-brand-footer", value=branding.get("footer_text") or "", className="mb-2"),
            dbc.Button(_st(loc, "lab_brand_save"), id="lab-brand-btn", color="secondary", outline=True, className="mb-3"),
        ]
    body += [
        html.Div(_st(loc, "lab_projects"), className="sidebar-control-group-label mt-2"),
        dbc.Button(_st(loc, "lab_share_current"), id="lab-share-btn", color="primary", size="sm", className="mb-2"),
        _projects_block(loc, projects or []),
    ]
    return body


def _load(loc: str) -> tuple[dict, list[dict]]:
    from dash_app.api_client import account_plan, lab_projects

    plan = account_plan()
    projects: list[dict] = []
    if plan.get("lab"):
        try:
            projects = lab_projects().get("projects") or []
        except Exception:
            projects = []
    return plan, projects


def plan_and_lab_cards(loc: str) -> list:
    """Shared lab card for signed-in self-hosted users; empty in local mode."""
    try:
        plan, projects = _load(loc)
    except Exception:
        return []
    if plan.get("plan") == "local" and not plan.get("lab"):
        return []
    return [
        dbc.Card(
            dbc.CardBody(
                [
                    html.Div(lab_card_body(loc, plan, projects), id="settings-lab-body"),
                    html.Div(id="settings-lab-status", className="small mt-2", role="status"),
                    dcc.Store(id="settings-lab-noop"),
                ]
            ),
            className="about-section-card",
        ),
    ]


# ----------------------------------------------------------------------
# Callbacks
# ----------------------------------------------------------------------


def _rerender(loc: str):
    plan, projects = _load(loc)
    return lab_card_body(loc, plan, projects)


@callback(
    Output("settings-lab-body", "children", allow_duplicate=True),
    Output("settings-lab-status", "children", allow_duplicate=True),
    Input("lab-create-btn", "n_clicks"),
    State("lab-create-name", "value"),
    State("ui-locale", "data"),
    prevent_initial_call=True,
)
def create_lab(n_clicks, name, locale):
    if not n_clicks:
        raise dash.exceptions.PreventUpdate
    loc = normalize_locale(locale)
    from dash_app.api_client import lab_create

    try:
        lab_create(str(name or "").strip())
    except Exception as exc:
        return dash.no_update, _error_text(loc, exc)
    return _rerender(loc), _st(loc, "lab_done")


@callback(
    Output("settings-lab-body", "children", allow_duplicate=True),
    Output("settings-lab-status", "children", allow_duplicate=True),
    Input("lab-invite-btn", "n_clicks"),
    Input("lab-brand-btn", "n_clicks"),
    Input({"type": "lab-remove", "email": ALL}, "n_clicks"),
    State("lab-invite-email", "value"),
    State("lab-brand-name", "value"),
    State("lab-brand-institution", "value"),
    State("lab-brand-color", "value"),
    State("lab-brand-footer", "value"),
    State("ui-locale", "data"),
    prevent_initial_call=True,
)
def lab_owner_action(_invite, _brand, _remove, email, brand_name, institution, color, footer, locale):
    trigger = ctx.triggered_id
    if trigger is None or not (ctx.triggered and ctx.triggered[0].get("value")):
        raise dash.exceptions.PreventUpdate
    loc = normalize_locale(locale)
    from dash_app import api_client

    try:
        if trigger == "lab-invite-btn":
            api_client.lab_add_member(str(email or "").strip())
        elif trigger == "lab-brand-btn":
            api_client.lab_update_branding(
                lab_name=brand_name, institution=institution, accent_color=color, footer_text=footer
            )
        elif isinstance(trigger, dict) and trigger.get("type") == "lab-remove":
            api_client.lab_remove_member(trigger["email"])
        else:
            raise dash.exceptions.PreventUpdate
    except dash.exceptions.PreventUpdate:
        raise
    except Exception as exc:
        return dash.no_update, _error_text(loc, exc)
    return _rerender(loc), _st(loc, "lab_done")


@callback(
    Output("project-id", "data", allow_duplicate=True),
    Output("settings-lab-body", "children", allow_duplicate=True),
    Output("settings-lab-status", "children", allow_duplicate=True),
    Input("lab-share-btn", "n_clicks"),
    Input({"type": "lab-open", "pid": ALL}, "n_clicks"),
    State("project-id", "data"),
    State("ui-locale", "data"),
    prevent_initial_call=True,
)
def lab_member_action(_share, _open, project_id, locale):
    trigger = ctx.triggered_id
    if trigger is None or not (ctx.triggered and ctx.triggered[0].get("value")):
        raise dash.exceptions.PreventUpdate
    loc = normalize_locale(locale)
    from dash_app.api_client import share_project_to_lab

    if trigger == "lab-share-btn":
        if not project_id:
            raise dash.exceptions.PreventUpdate
        try:
            share_project_to_lab(project_id)
        except Exception as exc:
            return dash.no_update, dash.no_update, _error_text(loc, exc)
        return dash.no_update, _rerender(loc), _st(loc, "lab_shared_ok")
    if isinstance(trigger, dict) and trigger.get("type") == "lab-open":
        return trigger["pid"], dash.no_update, _st(loc, "lab_opened")
    raise dash.exceptions.PreventUpdate
