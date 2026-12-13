"""Shared analysis-page primitives for stable modality Dash pages.

Reusable layout blocks, callback helpers, and display components used by
DSC, TGA, and future modality pages.  Modality-specific logic (figures,
specialised cards, extra selectors) stays inside each page module.
"""

from __future__ import annotations

import json
from typing import Any

import dash_bootstrap_components as dbc
from dash import Output, dcc, html
import plotly.graph_objects as go

from core.figure_layout import prepare_for_export
from core.figure_render import render_plotly_figure_png
from dash_app.components.recipe_check import method_download, recipe_check, recorded_library
from utils.i18n import normalize_ui_locale, translate_ui


def _loc(locale_data: str | None) -> str:
    return normalize_ui_locale(locale_data)


def _metric_label(locale_data: str | None, label_key_or_text: str) -> str:
    if label_key_or_text.startswith("dash."):
        return translate_ui(_loc(locale_data), label_key_or_text)
    return label_key_or_text


# ---------------------------------------------------------------------------
# Metric card
# ---------------------------------------------------------------------------

def metric_card(label: str, value: str) -> dbc.Card:
    """Small KPI card used in result summary rows."""
    return dbc.Card(
        dbc.CardBody(
            [html.Small(label, className="text-muted text-uppercase"), html.H4(value, className="mb-0")]
        )
    )


def metrics_row(
    pairs: list[tuple[str, str]],
    *,
    heading: str | None = None,
    locale_data: str | None = None,
) -> html.Div:
    """A single, responsive set of labelled readings under a heading.

    Parameters
    ----------
    pairs : list of (label_key, value) tuples
        *label_key* is either a ``dash.analysis.*`` translation key or a literal label string.
    heading : optional literal heading; if omitted, uses translated Result Summary.
    locale_data : ``ui-locale`` store value for translation.
    """
    loc = _loc(locale_data)
    resolved_heading = heading if heading is not None else translate_ui(loc, "dash.analysis.result_summary")
    readings = [
        html.Div([
            html.Dt(_metric_label(locale_data, label)),
            html.Dd(value, className="reading-text" if len(str(value)) > 11 else ""),
        ])
        for label, value in pairs
    ]
    return html.Div(
        [html.H5(resolved_heading), html.Dl(readings, className="result-readings")],
        className="result-overview",
    )


# ---------------------------------------------------------------------------
# Dataset selection helpers
# ---------------------------------------------------------------------------

def eligible_datasets(datasets: list[dict], eligible_types: set[str]) -> list[dict]:
    """Filter datasets whose ``data_type`` (upper-cased) is in *eligible_types*."""
    return [d for d in datasets if (d.get("data_type") or "").upper() in eligible_types]


def dataset_options(datasets: list[dict]) -> list[dict]:
    """Build ``dbc.Select`` option dicts from a dataset list."""
    return [
        {
            "label": f"{d.get('display_name', d.get('key', '?'))} ({d.get('data_type', '?')})",
            "value": d["key"],
        }
        for d in datasets
    ]


def dataset_selector_block(
    *,
    selector_id: str,
    empty_msg: str,
    eligible: list[dict],
    all_datasets: list[dict],
    eligible_types: set[str],
    active_dataset: str | None = None,
    locale_data: str | None = None,
    persistence: str | None = None,
) -> tuple[html.Div, bool]:
    """Build the dataset selector area and disabled state.

    Returns
    -------
    (children, disabled) : tuple
        *children* is the content for the ``<id>-dataset-selector-area`` div.
        *disabled* is the run button disabled state.
    """
    loc = _loc(locale_data)
    if not eligible:
        type_labels = ", ".join(sorted(eligible_types))
        text = translate_ui(loc, "dash.analysis.no_eligible_prefix", types=type_labels, empty=empty_msg) if all_datasets else empty_msg
        placeholder = dbc.Select(
            id=selector_id,
            options=[],
            value=None,
            disabled=True,
            style={"display": "none"},
            className="ta-dataset-select",
        )
        return html.Div([placeholder, html.P(text, className="text-muted")], className="ta-dataset-selector-block"), True

    options = dataset_options(eligible)
    default_value = None
    if active_dataset:
        eligible_keys = {d["key"] for d in eligible}
        if active_dataset in eligible_keys:
            default_value = active_dataset

    selector = dbc.Select(
        id=selector_id,
        options=options,
        value=default_value or (options[0]["value"] if options else None),
        className="ta-dataset-select",
        persistence=persistence,
        persistence_type="session",
    )
    type_labels = ", ".join(sorted(eligible_types))
    info = html.P(
        translate_ui(
            loc,
            "dash.analysis.eligible_count",
            eligible=len(eligible),
            total=len(all_datasets),
            types=type_labels,
        ),
        className="text-muted small mt-2",
    )
    return html.Div([selector, info if len(eligible) < len(all_datasets) else None], className="ta-dataset-selector-block"), False


# ---------------------------------------------------------------------------
# Layout building blocks
# ---------------------------------------------------------------------------

def dataset_selection_card(selector_area_id: str, *, card_title_id: str) -> dbc.Card:
    """Card with a placeholder div for the dataset selector."""
    selector_placeholder = []
    if selector_area_id.endswith("-dataset-selector-area"):
        selector_id = selector_area_id[: -len("-selector-area")] + "-select"
        selector_placeholder.append(
            dbc.Select(
                id=selector_id,
                options=[],
                value=None,
                disabled=True,
                style={"display": "none"},
                className="ta-dataset-select",
            )
        )
    return dbc.Card(
        dbc.CardBody(
            [
                html.Label(id=card_title_id, htmlFor=selector_placeholder[0].id if selector_placeholder else None,
                           className="analysis-field-label"),
                html.Div(selector_placeholder, id=selector_area_id),
            ]
        ),
        className="mb-4",
    )


def workflow_template_card(
    select_id: str,
    description_id: str,
    options: list[dict],
    default_value: str,
    *,
    card_title_id: str,
) -> dbc.Card:
    """Card with a workflow-template ``dbc.Select`` and description."""
    return dbc.Card(
        dbc.CardBody(
            [
                html.Label(id=card_title_id, htmlFor=select_id, className="analysis-field-label"),
                dbc.Select(id=select_id, options=options, value=default_value),
                html.P("", className="text-muted small mt-2", id=description_id),
            ]
        ),
        className="mb-4",
    )


def execute_card(status_id: str, button_id: str, *, card_title_id: str) -> dbc.Card:
    """Card with run-status area and execute button (label filled via locale callback)."""
    return dbc.Card(
        dbc.CardBody(
            [
                html.H5(id=card_title_id, children="", className="mb-3"),
                html.Div(id=status_id, role="status"),
                html.Div(
                    [
                        dbc.Spinner(size="sm", spinner_class_name="run-progress-spinner"),
                        html.Span(id=f"{status_id}-running-label", className="run-progress-label"),
                    ],
                    id=f"{status_id}-running",
                    className="run-progress",
                    role="status",
                    style={"display": "none"},
                ),
                dbc.Button("", id=button_id, color="primary", className="w-100", disabled=True),
            ]
        ),
        className="mb-4",
    )


def run_progress_running(status_id: str, button_id: str) -> list[tuple[Any, Any, Any]]:
    """``running=`` spec for a run callback built on :func:`execute_card`.

    While the run is in flight the button is disabled, the previous run's status
    message is hidden and the progress line is shown, so a long library match
    never looks like a frozen page.
    """
    return [
        (Output(button_id, "disabled"), True, False),
        (Output(status_id, "style"), {"display": "none"}, {"display": "block"}),
        (Output(f"{status_id}-running", "style"), {"display": "flex"}, {"display": "none"}),
    ]


def run_failure_alert(exc: Exception, *, locale_data: str | None = None) -> dbc.Alert:
    """Danger alert for a run whose API call raised, worded for the user."""
    import httpx

    loc = _loc(locale_data)
    if isinstance(exc, httpx.TimeoutException):
        from dash_app import api_client

        message = translate_ui(loc, "dash.analysis.run_timed_out", seconds=int(api_client._TIMEOUT))
    elif isinstance(exc, httpx.TransportError):
        message = translate_ui(loc, "dash.analysis.run_unreachable")
    else:
        message = translate_ui(loc, "dash.analysis.analysis_failed", error=str(exc))
    return dbc.Alert(message, color="danger")


def result_placeholder_card(div_id: str) -> dbc.Card:
    """Generic card wrapping a result display div."""
    return dbc.Card(dbc.CardBody(html.Div(id=div_id, tabIndex=-1)), className="mb-4")


def analysis_page_stores(slug: str) -> list[dcc.Store]:
    """Only a new execution may trigger automatic capture, not a restored view."""
    return [
        dcc.Store(id=f"{slug}-refresh", data=0),
        dcc.Store(id=f"{slug}-latest-result-id"),
        dcc.Store(id=f"{slug}-new-result-id"),
    ]


def _extract_graph_figure_payload(node: Any) -> Any:
    """Return the first Plotly figure payload in visual component order.

    Traversal is deterministic: inspect the current component before its
    descendants, and visit children left-to-right / top-to-bottom as Dash
    renders them. This keeps primary result graphs ahead of later debug graphs.
    """
    stack: list[Any] = [node]

    def _push_children(children: Any) -> None:
        if children is None:
            return
        if isinstance(children, (list, tuple)):
            for child in reversed(children):
                stack.append(child)
            return
        stack.append(children)

    while stack:
        current = stack.pop()
        if current is None:
            continue
        if isinstance(current, (list, tuple)):
            _push_children(current)
            continue
        if isinstance(current, dict):
            props = current.get("props")
            if isinstance(props, dict):
                figure_payload = props.get("figure")
                if figure_payload is not None:
                    return figure_payload
                _push_children(props.get("children"))
            if not isinstance(props, dict) or "children" not in props:
                _push_children(current.get("children"))
            continue
        if hasattr(current, "figure"):
            figure_payload = getattr(current, "figure")
            if figure_payload is not None:
                return figure_payload
        _push_children(getattr(current, "children", None))
    return None


def render_theme_variant_pngs(fig: go.Figure, *, width: int, height: int) -> dict[str, bytes]:
    """``fig`` drawn in the other UI theme, as ``{theme: PNG}``; empty when that is not possible.

    Reports choose their figure theme independently of the theme the app was in
    at capture time, so both are stored. Best effort: without a variant the
    report uses the on-screen PNG.
    """
    try:
        from dash_app.components.figure_artifacts import figure_in_other_theme

        themed = figure_in_other_theme(fig)
        if themed is None:
            return {}
        theme, twin = themed
        png_bytes, render_meta = render_plotly_figure_png(twin, width=width, height=height, scale=2)
    except Exception:
        return {}
    # The matplotlib fallback ignores the theme, so only a Kaleido render counts.
    return {theme: png_bytes} if png_bytes and render_meta is None else {}


def _register_figure_with_variants(
    project_id: str,
    result_id: str,
    png_bytes: bytes,
    *,
    label: str,
    replace: bool,
    theme_variants: dict[str, bytes],
) -> dict[str, Any]:
    from dash_app.api_client import register_result_figure

    if theme_variants:
        return register_result_figure(
            project_id, result_id, png_bytes, label=label, replace=replace, theme_variants=theme_variants
        )
    return register_result_figure(project_id, result_id, png_bytes, label=label, replace=replace)


def capture_result_figure_from_layout(
    *,
    result_id: str | None,
    project_id: str | None,
    figure_children: Any,
    captured: dict | None,
    analysis_type: str,
) -> dict[str, dict[str, str]]:
    """Capture and register a rendered result figure for a saved analysis result.

    This helper centralizes the Dash-side figure persistence pipeline used by all
    stable modality pages. It extracts the first ``dcc.Graph`` figure from the
    result-figure container, renders it to PNG via kaleido, and registers it in
    the backend result artifact store.
    """
    captured_state = dict(captured or {})
    if not result_id or not project_id:
        return captured_state

    prior = captured_state.get(result_id)
    # Only lock after a successful registration; "skipped" may mean the graph was not hydrated yet.
    if isinstance(prior, dict) and prior.get("status") == "ok":
        return captured_state

    figure_payload = _extract_graph_figure_payload(figure_children)
    if figure_payload is None:
        # Figure area may not be hydrated yet; keep waiting.
        return captured_state

    try:
        fig = figure_payload if isinstance(figure_payload, go.Figure) else go.Figure(figure_payload)
    except Exception as exc:
        captured_state[result_id] = {"status": "skipped", "reason": f"invalid_figure_payload: {exc}"}
        return captured_state

    fig, export_w, export_h = prepare_for_export(fig)
    png_bytes, render_meta = render_plotly_figure_png(fig, width=export_w, height=export_h, scale=2)
    if not png_bytes:
        captured_state[result_id] = {"status": "skipped", "reason": str(render_meta or "render_failed")}
        return captured_state

    from dash_app.api_client import workspace_result_detail

    try:
        detail = workspace_result_detail(project_id, result_id)
    except Exception as exc:
        captured_state[result_id] = {"status": "skipped", "reason": f"detail_load_failed: {exc}"}
        return captured_state

    result_meta = (detail or {}).get("result") or {}
    dataset_key = str(result_meta.get("dataset_key") or "").strip() or str(result_id)
    label = f"{str(analysis_type or 'ANALYSIS').upper()} Analysis - {dataset_key}"

    try:
        response = _register_figure_with_variants(
            project_id,
            result_id,
            png_bytes,
            label=label,
            replace=True,
            theme_variants=render_theme_variant_pngs(fig, width=export_w, height=export_h),
        )
    except Exception as exc:
        captured_state[result_id] = {"status": "skipped", "label": label, "reason": f"register_failed: {exc}"}
        return captured_state

    persisted_label = str((response or {}).get("figure_key") or label)
    item = {"status": "ok", "label": persisted_label}
    if render_meta:
        item["render_mode"] = str(render_meta)
    captured_state[result_id] = item
    return captured_state


def register_result_figure_from_layout_children(
    *,
    figure_children: Any,
    project_id: str | None,
    result_id: str | None,
    label: str,
    replace: bool,
) -> dict[str, Any]:
    """Render the first nested ``dcc.Graph`` to PNG and register it for a result.

    Unlike :func:`capture_result_figure_from_layout`, this does not consult a
    dedupe store: callers use it for explicit user actions (extra snapshots,
    refreshing the primary report figure after overlay edits).

    Returns
    -------
    dict
        ``{"status": "ok", "figure_key": str}``, ``{"status": "skipped", "reason": str}``,
        or ``{"status": "error", "reason": str}``.
    """
    if not result_id or not project_id:
        return {"status": "skipped", "reason": "missing_project_or_result"}
    clean_label = str(label or "").strip()
    if not clean_label:
        return {"status": "skipped", "reason": "empty_label"}

    figure_payload = _extract_graph_figure_payload(figure_children)
    if figure_payload is None:
        return {"status": "skipped", "reason": "no_graph_in_layout"}

    try:
        fig = figure_payload if isinstance(figure_payload, go.Figure) else go.Figure(figure_payload)
    except Exception as exc:
        return {"status": "skipped", "reason": f"invalid_figure_payload: {exc}"}

    fig, export_w, export_h = prepare_for_export(fig)
    png_bytes, render_meta = render_plotly_figure_png(fig, width=export_w, height=export_h, scale=2)
    if not png_bytes:
        return {"status": "skipped", "reason": str(render_meta or "render_failed")}

    try:
        response = _register_figure_with_variants(
            project_id,
            result_id,
            png_bytes,
            label=clean_label,
            replace=bool(replace),
            theme_variants=render_theme_variant_pngs(fig, width=export_w, height=export_h),
        )
    except Exception as exc:
        return {"status": "error", "reason": str(exc)}

    persisted = str((response or {}).get("figure_key") or clean_label)
    out: dict[str, Any] = {"status": "ok", "figure_key": persisted}
    if render_meta:
        out["render_mode"] = str(render_meta)
    return out


# ---------------------------------------------------------------------------
# Execute callback helpers
# ---------------------------------------------------------------------------


def finalized_validation_warning_issue_counts(validation: dict[str, Any] | None) -> tuple[int, int]:
    """Prefer the final lists; the Run API only returns a ValidationSummary."""
    v = validation if isinstance(validation, dict) else {}

    def count(name: str) -> int:
        items = v.get(f"{name}s")
        if isinstance(items, list):
            return len(items)
        total = v.get(f"{name}_count")
        return total if isinstance(total, int) and total > 0 else 0

    return count("warning"), count("issue")


def interpret_run_result(result: dict[str, Any], *, locale_data: str | None = None) -> tuple[Any, bool, str | None]:
    """Interpret an ``analysis_run`` API response.

    Returns
    -------
    (status_alert, saved, result_id)
        *status_alert* : a ``dbc.Alert`` to show the user.
        *saved* : True when the result was persisted.
        *result_id* : the saved result id (None if not saved).
    """
    loc = _loc(locale_data)
    status = result.get("execution_status", "unknown")
    result_id = result.get("result_id")
    failure = result.get("failure_reason")
    validation = result.get("validation", {}) if isinstance(result.get("validation"), dict) else {}

    if status == "saved" and result_id:
        warn_n, _issue_n = finalized_validation_warning_issue_counts(validation)
        alert = dbc.Alert(
            translate_ui(
                loc,
                "dash.analysis.interpret_saved",
                rid=result_id,
                vstatus=validation.get("status", translate_ui(loc, "dash.analysis.na")),
                warnings=warn_n,
            ),
            color="success",
        )
        return alert, True, result_id

    if status == "blocked":
        alert = dbc.Alert(
            translate_ui(loc, "dash.analysis.interpret_blocked", reason=failure or translate_ui(loc, "dash.analysis.na")),
            color="warning",
        )
        return alert, False, None

    alert = dbc.Alert(
        translate_ui(loc, "dash.analysis.interpret_failed", reason=failure or translate_ui(loc, "dash.analysis.na")),
        color="danger",
    )
    return alert, False, None


# ---------------------------------------------------------------------------
# Processing details
# ---------------------------------------------------------------------------

def _method_label(token: str, loc: str) -> str:
    key = f"dash.method.{token}"
    translated = translate_ui(loc, key)
    return token.replace("_", " ") if translated == key else translated


def _step_summary(step: str, config: dict, loc: str) -> str:
    """Describe recorded settings, not the current controls or inferred defaults."""
    if config.get("enabled") is False:
        return _method_label("disabled", loc)
    if config.get("applied") is False:
        return _method_label("not_applied", loc)
    method = config.get("method") or config.get("metric") or config.get("target")
    if method:
        label = _method_label(str(method), loc)
        if step == "smoothing":
            if method in {"off", "none"}:
                return _method_label("disabled", loc)
            if method == "gaussian":
                # TGA can keep a separate point window for its DTG filter.
                if config.get("sigma_celsius") is not None:
                    return f"{label}, \u03c3 = {config['sigma_celsius']} \u00b0C"
                if config.get("sigma") is not None:
                    return translate_ui(loc, "dash.method.sigma", method=label, n=config["sigma"])
                return label
            # A physical window takes precedence over a fallback point count.
            if config.get("window_celsius") is not None:
                return f"{label}, {config['window_celsius']} \u00b0C"
            if config.get("window_deg") is not None:
                return f"{label}, {config['window_deg']}\u00b0"
            if config.get("window_length") is not None:
                return translate_ui(loc, "dash.method.window", method=label, n=config["window_length"])
        return label
    if step == "peak_detection":
        if config.get("direction"):
            return _method_label(str(config["direction"]), loc)
        directions = [name for name in ("endothermic", "exothermic") if config.get(f"detect_{name}")]
        if directions:
            return " + ".join(_method_label(name, loc) for name in directions)
        if config.get("prominence") is not None:
            return translate_ui(loc, "dash.method.prominence", value=config["prominence"])
    if config.get("enabled") is True:
        return _method_label("requested", loc)
    return translate_ui(loc, "dash.method.count", n=len(config))


def processing_details_section(
    processing: dict,
    *,
    recipe: dict | None = None,
    result_id: str | None = None,
    extra_lines: list[html.P] | None = None,
    locale_data: str | None = None,
) -> html.Div:
    """Show the effective processing record separately from the replay recipe."""
    loc = _loc(locale_data)
    rows = [
        html.Div([html.Dt(_method_label(step, loc)), html.Dd(_step_summary(step, config, loc))])
        for section in ("signal_pipeline", "analysis_steps")
        for step, config in (processing.get(section) or {}).items()
        if isinstance(config, dict) and config
    ]
    return html.Div([
        html.Div([
            html.H5(translate_ui(loc, "dash.analysis.processing_title")),
            method_download(recipe, loc) if recipe else None,
        ], className="method-heading"),
        html.P(translate_ui(
            loc, "dash.analysis.processing_workflow",
            label=processing.get("workflow_template_label") or translate_ui(loc, "dash.analysis.na"),
            version=processing.get("workflow_template_version", "?"),
        )),
        html.Dl(rows) if rows else None,
        *(extra_lines or []),
        recorded_library(processing, recipe, loc),
        recipe_check(result_id, processing, loc) if recipe and result_id else None,
        html.Details([
            html.Summary(translate_ui(loc, "dash.method.recorded")),
            html.Pre(json.dumps(processing, indent=2, ensure_ascii=False), className="ta-code-block p-2 rounded"),
        ]),
    ], className="method-record")


# ---------------------------------------------------------------------------
# Empty state helpers
# ---------------------------------------------------------------------------

def empty_result_msg(*, text: str | None = None, locale_data: str | None = None) -> html.P:
    if text is not None:
        return html.P(text, className="text-muted")
    return html.P(translate_ui(_loc(locale_data), "dash.analysis.empty_run_result"), className="text-muted")


def no_data_figure_msg(*, text: str | None = None, locale_data: str | None = None) -> html.P:
    if text is not None:
        return html.P(text, className="text-muted")
    return html.P(translate_ui(_loc(locale_data), "dash.analysis.empty_figure"), className="text-muted")


# ---------------------------------------------------------------------------
# Sample name resolution
# ---------------------------------------------------------------------------

def resolve_sample_name(
    summary: dict,
    result_meta: dict,
    *,
    fallback_display_name: str | None = None,
    locale_data: str | None = None,
) -> str:
    """Resolve the best available sample name for display.

    Fallback chain (first non-empty value wins):
      1. ``summary["sample_name"]`` -- set from dataset metadata during analysis
      2. ``fallback_display_name`` -- typically from the dataset list's display_name
      3. ``result_meta["dataset_key"]`` -- the raw key, with extension stripped
      4. Translated ``dash.analysis.na`` -- last resort
    """
    loc = _loc(locale_data)
    name = str(summary.get("sample_name") or "").strip()
    # Older imports stored the wizard's placeholder as if it were a sample name.
    if name and name != "Unknown":
        return name

    if fallback_display_name and str(fallback_display_name).strip():
        return str(fallback_display_name).strip()

    dataset_key = result_meta.get("dataset_key") or ""
    if dataset_key:
        for ext in (".csv", ".txt", ".dat", ".xls", ".xlsx"):
            if dataset_key.lower().endswith(ext):
                dataset_key = dataset_key[: -len(ext)]
                break
        if dataset_key.strip():
            return dataset_key.strip()

    return name or translate_ui(loc, "dash.analysis.na")
