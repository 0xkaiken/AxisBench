"""Feedback button on every page and the form it opens.

A header button opens a modal where the user picks a category, describes
what happened and may attach screenshots, from a file picker or pasted from
the clipboard (``assets/feedback_paste.js``). Attachments are checked here
with the same rules the backend applies, so a bad file is refused when it is
added rather than on send. ``POST /feedback`` stores the report and emails
it; the user, app version and time are added server-side.
"""

from __future__ import annotations

import logging

import dash
import dash_bootstrap_components as dbc
import httpx
from dash import ALL, Input, Output, State, callback, dcc, html

from backend.feedback import (
    FEEDBACK_CATEGORIES,
    MAX_IMAGE_BYTES,
    MAX_IMAGES,
    MAX_MESSAGE_LENGTH,
    MAX_TOTAL_IMAGE_BYTES,
    FeedbackError,
    clean_message,
    decode_image_payload,
    prepare_images,
)
from dash_app.i18n import normalize_locale, t

logger = logging.getLogger(__name__)

_MB = 1024 * 1024


def feedback_components() -> list:
    return [
        # [{"filename", "content" (data: URL), "size"}] in the order added.
        dcc.Store(id="feedback-attachments", storage_type="memory", data=[]),
        # Written by feedback_paste.js: {"items": [{"filename", "content"}], "ts"}.
        dcc.Store(id="feedback-paste", storage_type="memory"),
        dcc.Store(id="feedback-client", storage_type="memory"),
        html.Button(
            [
                html.I(className="bi bi-chat-square-text", **{"aria-hidden": "true"}),
                html.Span(t("en", "feedback.open"), id="feedback-open-label", className="feedback-fab__label"),
            ],
            id="feedback-open",
            type="button",
            className="feedback-fab",
            title=t("en", "feedback.open_title"),
            n_clicks=0,
            **{"aria-haspopup": "dialog", "aria-labelledby": "feedback-open-label"},
        ),
        dbc.Modal(
            id="feedback-modal",
            is_open=False,
            centered=True,
            scrollable=True,
            className="feedback-modal",
            # Built up front so the form's ids exist before the first
            # callback; render_feedback swaps in the user's language.
            children=html.Div(_form("en"), id="feedback-body"),
        ),
    ]


def register_feedback_clientside(app: dash.Dash) -> None:
    # Browser details help reproduce layout bugs; captured when the form opens.
    app.clientside_callback(
        """
        function(isOpen) {
            if (!isOpen) { return window.dash_clientside.no_update; }
            return {
                user_agent: (navigator.userAgent || '').slice(0, 400),
                viewport: window.innerWidth + 'x' + window.innerHeight,
            };
        }
        """,
        Output("feedback-client", "data"),
        Input("feedback-modal", "is_open"),
    )
    # Thumbnails are drawn in the browser so the images are not sent back down.
    app.clientside_callback(
        """
        function(items, _body, removeLabel) {
            items = items || [];
            return items.map(function(item, index) {
                return {
                    namespace: 'dash_html_components', type: 'Div',
                    props: {
                        className: 'feedback-thumb',
                        children: [
                            {namespace: 'dash_html_components', type: 'Img',
                             props: {src: item.content, alt: item.filename, className: 'feedback-thumb__img'}},
                            {namespace: 'dash_html_components', type: 'Button',
                             props: {id: {type: 'feedback-remove', index: index}, n_clicks: 0, type: 'button',
                                     className: 'feedback-thumb__remove', title: removeLabel,
                                     'aria-label': removeLabel + ': ' + item.filename, children: '\\u00d7'}},
                        ],
                    },
                };
            });
        }
        """,
        Output("feedback-previews", "children"),
        Input("feedback-attachments", "data"),
        Input("feedback-body", "children"),
        State("feedback-remove-label", "children"),
    )
    app.clientside_callback(
        """
        function(clicks, items) {
            const ctx = window.dash_clientside.callback_context;
            const trig = ctx.triggered_id;
            if (!trig || !clicks.some(function(n) { return n; })) {
                return window.dash_clientside.no_update;
            }
            return (items || []).filter(function(_item, index) { return index !== trig.index; });
        }
        """,
        Output("feedback-attachments", "data", allow_duplicate=True),
        Input({"type": "feedback-remove", "index": ALL}, "n_clicks"),
        State("feedback-attachments", "data"),
        prevent_initial_call=True,
    )


def _error_text(loc: str, code: str) -> str:
    params = {
        "message_too_long": {"max": MAX_MESSAGE_LENGTH},
        "too_many_images": {"count": MAX_IMAGES},
        "image_too_large": {"size": MAX_IMAGE_BYTES // _MB},
        "images_too_large": {"size": MAX_TOTAL_IMAGE_BYTES // _MB},
    }.get(code, {})
    key = f"feedback.error.{code}"
    text = t(loc, key, **params)
    return text if text != key else t(loc, "feedback.error.send_failed")


def _form(loc: str) -> list:
    categories = [{"label": t(loc, f"feedback.category.{code}"), "value": code} for code in FEEDBACK_CATEGORIES]
    return [
        dbc.ModalHeader(dbc.ModalTitle(t(loc, "feedback.title"))),
        dbc.ModalBody(
            [
                html.P(t(loc, "feedback.intro"), className="text-muted mb-3"),
                html.Div(t(loc, "feedback.category_label"), className="form-label", id="feedback-category-label"),
                html.Div(
                    dbc.RadioItems(
                        id="feedback-category",
                        options=categories,
                        value=None,
                        inline=True,
                        className="feedback-categories mb-3",
                        inputClassName="btn-check",
                        labelClassName="btn btn-sm feedback-chip",
                        labelCheckedClassName="active",
                    ),
                    role="radiogroup",
                    **{"aria-labelledby": "feedback-category-label"},
                ),
                html.Label(t(loc, "feedback.message_label"), htmlFor="feedback-message", className="form-label"),
                dbc.Textarea(
                    id="feedback-message",
                    placeholder=t(loc, "feedback.message_placeholder"),
                    maxLength=MAX_MESSAGE_LENGTH,
                    rows=5,
                    className="mb-3",
                ),
                html.Div(t(loc, "feedback.attach_label"), className="form-label"),
                dcc.Upload(
                    id="feedback-upload",
                    children=html.Div(
                        [
                            html.I(className="bi bi-image me-2", **{"aria-hidden": "true"}),
                            t(loc, "feedback.attach_drop"),
                        ]
                    ),
                    accept="image/png,image/jpeg,image/webp",
                    multiple=True,
                    className="feedback-upload",
                ),
                html.Div(
                    t(loc, "feedback.attach_limits", count=MAX_IMAGES, size=MAX_IMAGE_BYTES // _MB),
                    className="small text-muted mt-1",
                ),
                html.Div(id="feedback-attach-error", className="text-danger small mt-1"),
                html.Div(id="feedback-previews", className="feedback-previews"),
                html.Span(t(loc, "feedback.attach_remove"), id="feedback-remove-label", hidden=True),
                dbc.Checkbox(
                    id="feedback-include-context",
                    label=t(loc, "feedback.context_label"),
                    value=False,
                    className="mt-3",
                ),
                html.P(t(loc, "feedback.privacy_note"), className="small text-muted mt-2 mb-0"),
                html.Div(id="feedback-status", className="mt-3", role="status"),
            ]
        ),
        dbc.ModalFooter(
            [
                dbc.Button(t(loc, "feedback.cancel"), id="feedback-cancel", color="secondary", outline=True, n_clicks=0),
                dbc.Button(t(loc, "feedback.submit"), id="feedback-submit", color="primary", n_clicks=0),
            ]
        ),
    ]


@callback(
    Output("feedback-body", "children"),
    Output("feedback-open-label", "children"),
    Output("feedback-open", "title"),
    Input("ui-locale", "data"),
)
def render_feedback(locale):
    loc = normalize_locale(locale)
    return _form(loc), t(loc, "feedback.open"), t(loc, "feedback.open_title")


@callback(
    Output("feedback-modal", "is_open"),
    Input("feedback-open", "n_clicks"),
    Input("feedback-cancel", "n_clicks"),
    State("feedback-modal", "is_open"),
    prevent_initial_call=True,
)
def toggle_feedback(open_clicks, cancel_clicks, is_open):
    if dash.ctx.triggered_id == "feedback-open" and open_clicks:
        return True
    if dash.ctx.triggered_id == "feedback-cancel" and cancel_clicks:
        return False
    raise dash.exceptions.PreventUpdate


def merge_attachments(current: list[dict] | None, new: list[tuple[str, str]], loc: str) -> tuple[list[dict], str]:
    """Append ``(filename, data URL)`` pairs to ``current``; on any invalid file keep ``current`` and say why."""
    current = list(current or [])
    try:
        decoded = [(name, decode_image_payload(content)) for name, content in new]
        existing = [(item["filename"], decode_image_payload(item["content"])) for item in current]
        prepare_images(existing + decoded)
    except FeedbackError as exc:
        return current, _error_text(loc, exc.code)
    for (name, content), (_name, data) in zip(new, decoded):
        current.append({"filename": name or "screenshot.png", "content": content, "size": len(data)})
    return current, ""


@callback(
    Output("feedback-attachments", "data"),
    Output("feedback-attach-error", "children"),
    Output("feedback-upload", "contents"),
    Input("feedback-upload", "contents"),
    Input("feedback-paste", "data"),
    State("feedback-upload", "filename"),
    State("feedback-attachments", "data"),
    State("ui-locale", "data"),
    prevent_initial_call=True,
)
def add_feedback_attachments(contents, pasted, filenames, current, locale):
    loc = normalize_locale(locale)
    if dash.ctx.triggered_id == "feedback-upload":
        if not contents:
            raise dash.exceptions.PreventUpdate
        names = filenames or [""] * len(contents)
        new = list(zip(names, contents))
    else:
        new = [(item.get("filename") or "", item.get("content") or "") for item in (pasted or {}).get("items") or []]
        if not new:
            raise dash.exceptions.PreventUpdate
    items, error = merge_attachments(current, new, loc)
    # Clearing the upload lets the same file be picked again after removing it.
    return items, error, None


def build_feedback_payload(
    *,
    category: str | None,
    message: str | None,
    attachments: list[dict] | None,
    include_context: bool,
    pathname: str | None,
    project_id: str | None,
    locale: str,
    client: dict | None,
) -> dict:
    """Request body for ``POST /feedback``; raises ``FeedbackError`` for what the user must fix."""
    if category not in FEEDBACK_CATEGORIES:
        raise FeedbackError("category", "Pick a category.")
    payload = {
        "category": category,
        "message": clean_message(message),
        "page_path": pathname,
        "locale": locale,
        "include_context": bool(include_context and project_id),
        "client": client or None,
        "images": [{"filename": item["filename"], "content": item["content"]} for item in attachments or []],
    }
    if payload["include_context"]:
        payload["project_id"] = project_id
    return payload


@callback(
    Output("feedback-status", "children"),
    Output("feedback-message", "value"),
    Output("feedback-category", "value"),
    Output("feedback-include-context", "value"),
    Output("feedback-attachments", "data", allow_duplicate=True),
    Input("feedback-submit", "n_clicks"),
    State("feedback-category", "value"),
    State("feedback-message", "value"),
    State("feedback-attachments", "data"),
    State("feedback-include-context", "value"),
    State("url", "pathname"),
    State("project-id", "data"),
    State("ui-locale", "data"),
    State("feedback-client", "data"),
    prevent_initial_call=True,
    running=[(Output("feedback-submit", "disabled"), True, False)],
)
def submit_feedback(n_clicks, category, message, attachments, include_context, pathname, project_id, locale, client):
    if not n_clicks:
        raise dash.exceptions.PreventUpdate
    loc = normalize_locale(locale)
    keep = (dash.no_update,) * 4

    def _alert(text: str, color: str):
        return dbc.Alert(text, color=color, className="mb-0 py-2")

    try:
        payload = build_feedback_payload(
            category=category,
            message=message,
            attachments=attachments,
            include_context=include_context,
            pathname=pathname,
            project_id=project_id,
            locale=loc,
            client=client,
        )
    except FeedbackError as exc:
        return (_alert(_error_text(loc, exc.code), "warning"), *keep)
    from dash_app.api_client import submit_feedback as post_feedback

    try:
        post_feedback(payload)
    except httpx.HTTPStatusError as exc:
        code = "send_failed"
        if exc.response.status_code == 429:
            code = "rate_limited"
        else:
            try:
                detail = exc.response.json().get("detail")
                code = detail.get("code") or code if isinstance(detail, dict) else code
            except ValueError:
                pass
        logger.info("Feedback refused: %s", exc)
        return (_alert(_error_text(loc, code), "danger"), *keep)
    except Exception:
        logger.warning("Feedback not sent", exc_info=True)
        return (_alert(_error_text(loc, "send_failed"), "danger"), *keep)
    return _alert(t(loc, "feedback.sent"), "success"), "", None, False, []
