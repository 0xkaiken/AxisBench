"""Operator admin panel for self-hosted deployments: users, sign-up metrics and audit log.

Only admins (``backend.admin.is_admin``) get data from the backend; everyone
else sees the same "page not found" text as any unknown URL.
"""

from __future__ import annotations

from datetime import datetime

import dash
import dash_bootstrap_components as dbc
from dash import Input, Output, callback, html

from dash_app.components.chrome import page_header
from dash_app.i18n import normalize_locale, t

dash.register_page(__name__, path="/admin", title="Admin - AxisBench")


def _at(loc: str, key: str, **kwargs) -> str:
    return t(loc, f"admin.{key}", **kwargs)


def _day(value: str | None) -> str:
    if not value:
        return "—"
    try:
        return datetime.fromisoformat(value).strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return value


def _survey_label(loc: str, field: str, code: str | None) -> str:
    if not code or code == "unanswered":
        return _at(loc, "unanswered")
    return t(loc, f"onboarding.{field}.{code}")


def _tile(label: str, value) -> html.Div:
    return html.Div(
        [html.Div(str(value), className="admin-tile__value"), html.Div(label, className="admin-tile__label")],
        className="admin-tile",
    )


def _metrics_card(loc: str, metrics: dict) -> dbc.Card:
    tiles = html.Div(
        [
            _tile(_at(loc, "total_users"), metrics["total_users"]),
            _tile(_at(loc, "signups_7d"), metrics["signups_7d"]),
            _tile(_at(loc, "signups_30d"), metrics["signups_30d"]),
            _tile(_at(loc, "active_7d"), metrics["active_7d"]),
            _tile(_at(loc, "active_30d"), metrics["active_30d"]),
        ],
        className="admin-tiles",
    )

    def breakdown(title: str, counts: dict, label) -> html.Div:
        items = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
        return html.Div(
            [
                html.Div(title, className="plan-offer__label"),
                html.Ul([html.Li(f"{label(k)}: {v}") for k, v in items] or [html.Li("—")]),
            ]
        )

    cols = [
        breakdown(
            _at(loc, f"by_{field}"),
            metrics["survey"][field],
            lambda c, f=field: _survey_label(loc, f, c),
        )
        for field in ("role", "sector", "material")
    ]
    return dbc.Card(
        dbc.CardBody(
            [
                html.H3(_at(loc, "metrics_title"), className="about-section-title"),
                tiles,
                html.Div(cols, className="plan-offer__cols admin-breakdown"),
            ]
        ),
        className="about-section-card",
    )


def _users_card(loc: str, users: list[dict]) -> dbc.Card:
    head = html.Thead(
        html.Tr(
            [
                html.Th(_at(loc, "col_user")),
                html.Th(_at(loc, "col_signed_up")),
                html.Th(_at(loc, "col_last_login")),
                html.Th(_at(loc, "col_survey")),
                html.Th(_at(loc, "col_ai")),
            ]
        )
    )
    rows = []
    for u in users:
        survey = " / ".join(_survey_label(loc, f, u.get(f)) for f in ("role", "sector", "material"))
        rows.append(
            html.Tr(
                [
                    html.Td([
                        html.Div(u.get("name") or "—", className="fw-semibold"),
                        html.Div(u.get("email") or "", className="text-muted small"),
                    ]),
                    html.Td(_day(u["created_at"])),
                    html.Td(_day(u["last_login_at"])),
                    html.Td(survey, className="small"),
                    html.Td(f"${u['ai_spent_usd']:.2f}"),
                ],
                **{"data-email": u.get("email") or ""},
            )
        )
    return dbc.Card(
        dbc.CardBody(
            [
                html.H3(_at(loc, "users_title"), className="about-section-title"),
                html.P(_at(loc, "users_note"), className="text-muted small mb-3"),
                dbc.Table(
                    [head, html.Tbody(rows)],
                    responsive=True,
                    hover=True,
                    size="sm",
                    className="admin-table mb-0",
                ),
            ]
        ),
        className="about-section-card",
    )


def _audit_card(loc: str, audit: list[dict], users: list[dict]) -> dbc.Card:
    emails = {u["user_id"]: u.get("email") or u["user_id"] for u in users}
    items = [
        html.Li(
            f"{_day(a['created_at'])} · {a['actor_email']} · {a['action']} · "
            f"{emails.get(a['target_user_id'], a['target_user_id'])}"
            + (f" ({a['detail']})" if a.get("detail") else "")
        )
        for a in audit
    ]
    return dbc.Card(
        dbc.CardBody(
            [
                html.H3(_at(loc, "audit_title"), className="about-section-title"),
                html.Ul(items, className="admin-audit small mb-0")
                if items
                else html.P(_at(loc, "audit_empty"), className="text-muted small mb-0"),
            ]
        ),
        className="about-section-card",
    )


def _not_found(loc: str) -> html.Div:
    return html.Div(page_header(_at(loc, "not_found")), className="about-page")


layout = html.Div(html.Div(id="admin-page-slot"))


@callback(
    Output("admin-page-slot", "children"),
    Input("ui-locale", "data"),
)
def render_admin_page(locale_data):
    loc = normalize_locale(locale_data)
    from dash_app.api_client import admin_overview

    try:
        data = admin_overview()
    except Exception:
        return _not_found(loc)
    users = data["users"]
    return html.Div(
        [
            page_header(_at(loc, "page_title"), _at(loc, "page_caption")),
            html.Div(
                [
                    _metrics_card(loc, data["metrics"]),
                    _users_card(loc, users),
                    _audit_card(loc, data["audit"], users),
                ],
                className="about-page-content admin-page-content",
            ),
        ],
        className="about-page",
    )
