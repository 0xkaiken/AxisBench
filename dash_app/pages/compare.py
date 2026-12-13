"""Compare measured runs or explore a read-only pair of teaching signals."""

from __future__ import annotations

import json
from urllib.parse import parse_qs

import dash
import dash_bootstrap_components as dbc
from dash import Input, Output, State, callback, dcc, html
import httpx

from core.example_runs import TECHNIQUES, example_run
from core.modalities import get_modality, stable_analysis_types
from core.processing_schema import get_workflow_templates
from core.signal_comparison import align_curves
from dash_app.api_client import (
    compare_workspace,
    recipe_diff,
    update_compare_workspace,
    workspace_batch_run,
    workspace_datasets,
    workspace_results,
)
from dash_app.compare_curve_utils import load_curves
from dash_app.components.chrome import page_header
from dash_app.components.comparison import comparison_panel
from dash_app.components.data_preview import dataset_table
from dash_app.components.page_guidance import (
    page_intro,
    prereq_or_empty_help,
)
from dash_app.paths import app_href
from utils.i18n import normalize_ui_locale, translate_ui

dash.register_page(__name__, path="/compare", title="Compare - AxisBench")


def _loc(locale_data: str | None) -> str:
    return normalize_ui_locale(locale_data)


def _eligible_dataset(dataset: dict, analysis_type: str) -> bool:
    modality = get_modality(analysis_type)
    if modality is None:
        return False
    return modality.adapter.is_dataset_eligible(str(dataset.get("data_type") or "UNKNOWN"))


def _available_types(datasets: list[dict]) -> list[str]:
    options: list[str] = []
    for token in stable_analysis_types():
        if any(_eligible_dataset(dataset, token) for dataset in datasets):
            options.append(token)
    return options


def _range_input(side: str) -> html.Div:
    return html.Div([
        html.Label(id=f"compare-{side}-label", htmlFor=f"compare-{side}"),
        dbc.Input(id=f"compare-{side}", type="number", step="any", debounce=True),
    ])


layout = html.Div(
    [
        dcc.Store(id="compare-refresh", data=0),
        dcc.Store(id="compare-catalog"),
        dcc.Store(id="compare-snapshot"),
        dcc.Download(id="compare-file"),
        html.Div(id="compare-hero-slot"),
        html.Div(id="compare-guidance-slot", className="mb-2"),
        html.Fieldset([
            html.Div(id="compare-demo-banner"),
            html.Div([
                html.Div([
                    html.Label(id="compare-lbl-analysis-type", htmlFor="compare-analysis-type"),
                    dbc.Select(id="compare-analysis-type"),
                ]),
                html.Div([
                    html.Div([
                        html.Label(id="compare-lbl-selected-runs", htmlFor="compare-selected-runs"),
                        html.Button(id="compare-select-all", className="compare-link", type="button"),
                    ], className="comparison-row"),
                    html.Div(
                        dcc.Dropdown(id="compare-selected-runs", multi=True, className="ta-dropdown"),
                        id="compare-selected-runs-shell",
                    ),
                ], className="compare-project"),
                html.Div(id="compare-demo-caption"),
                html.Div([
                    html.Label(id="compare-reference-label", htmlFor="compare-reference"),
                    dbc.Select(id="compare-reference"),
                ]),
            ], className="comparison-fields"),
            html.Div([
                html.Fieldset([
                    html.Legend(id="compare-lbl-overlay-signal", className="visually-hidden"),
                    dbc.RadioItems(id="compare-signal-mode", value="best", className="signal-segment"),
                ], className="compare-project"),
                html.Div([
                    _range_input("lower"), _range_input("upper"),
                    html.Button(id="compare-reset-range", className="compare-link", type="button"),
                ], className="comparison-range"),
            ], className="comparison-row comparison-options"),
            html.Div([
                html.Fieldset([
                    html.Legend(id="compare-view-label", className="visually-hidden"),
                    dbc.RadioItems(id="compare-view", value="overlay", className="signal-segment"),
                ]),
                dbc.Button(id="compare-download", color="primary", disabled=True),
            ], className="comparison-row comparison-toolbar"),
            html.Div(id="compare-download-status", role="status"),
            dcc.Loading(html.Div(id="compare-overlay-panel"), delay_show=350, type="dot"),
            html.Div([
                html.Label(id="compare-lbl-workspace-notes", htmlFor="compare-notes"),
                html.Div([
                    dbc.Textarea(id="compare-notes", rows=2),
                    dbc.Button(id="save-compare-workspace-btn", color="primary"),
                ], className="comparison-row"),
                html.Div(id="compare-status", role="status"),
            ], className="compare-project comparison-notes"),
        ], id="compare-sheet", className="comparison-sheet", disabled=True),
        html.Div([
            html.Div(id="compare-summary-panel"),
            html.Div(id="compare-saved-result-preview"),
            html.Div([
                html.Section([
                    html.H3(id="compare-h5-batch", className="import-heading"),
                    html.Label(id="compare-lbl-workflow-template", htmlFor="compare-batch-template-select"),
                    dbc.Select(id="compare-batch-template-select"),
                    dbc.Button(id="compare-batch-run-btn", color="secondary", className="mt-3"),
                    html.Div(id="compare-batch-status", role="status"),
                ]),
                html.Section([
                    html.H3(id="compare-h5-recipe-diff", className="import-heading"),
                    html.Label(id="compare-lbl-recipe-left", htmlFor="compare-recipe-left"),
                    dbc.Select(id="compare-recipe-left"),
                    html.Label(id="compare-lbl-recipe-right", htmlFor="compare-recipe-right", className="mt-2"),
                    dbc.Select(id="compare-recipe-right"),
                    dbc.Button(id="compare-recipe-diff-btn", color="secondary", className="mt-3"),
                ]),
            ], className="comparison-tools"),
            dcc.Loading(
                html.Div(id="compare-recipe-diff-output", role="status"),
                type="dot", show_initially=False,
            ),
            html.Div(id="compare-batch-summary-panel"),
        ], className="compare-project comparison-details"),
    ],
    id="compare-page", className="compare-page",
)


@callback(
    Output("compare-hero-slot", "children"),
    Output("compare-guidance-slot", "children"),
    Output("compare-lbl-analysis-type", "children"),
    Output("compare-lbl-selected-runs", "children"),
    Output("compare-lbl-overlay-signal", "children"),
    Output("compare-lbl-workspace-notes", "children"),
    Output("save-compare-workspace-btn", "children"),
    Output("compare-h5-batch", "children"),
    Output("compare-lbl-workflow-template", "children"),
    Output("compare-batch-run-btn", "children"),
    Output("compare-h5-recipe-diff", "children"),
    Output("compare-lbl-recipe-left", "children"),
    Output("compare-lbl-recipe-right", "children"),
    Output("compare-recipe-diff-btn", "children"),
    Output("compare-signal-mode", "options"),
    Output("compare-select-all", "children"),
    Output("compare-reference-label", "children"),
    Output("compare-lower-label", "children"),
    Output("compare-upper-label", "children"),
    Output("compare-reset-range", "children"),
    Output("compare-view-label", "children"),
    Output("compare-view", "options"),
    Output("compare-download", "children"),
    Output("compare-selected-runs", "placeholder"),
    Input("ui-locale", "data"),
    prevent_initial_call=False,
)
def render_compare_locale_chrome(locale_data):
    loc = _loc(locale_data)
    hero = page_header(
        translate_ui(loc, "dash.compare.title"),
        translate_ui(loc, "dash.compare.caption"),
    )
    guidance = page_intro("compare", locale=loc)
    sig_opts = [
        {"label": translate_ui(loc, "dash.compare.overlay_best"), "value": "best"},
        {"label": translate_ui(loc, "dash.compare.overlay_raw"), "value": "raw"},
    ]
    return (
        hero,
        guidance,
        translate_ui(loc, "dash.compare.label_analysis_type"),
        translate_ui(loc, "dash.compare.label_selected_runs"),
        translate_ui(loc, "dash.compare.label_overlay_signal"),
        translate_ui(loc, "dash.compare.label_workspace_notes"),
        translate_ui(loc, "dash.compare.btn_save_workspace"),
        translate_ui(loc, "dash.compare.batch_title"),
        translate_ui(loc, "dash.compare.batch_label_template"),
        translate_ui(loc, "dash.compare.batch_run_btn"),
        translate_ui(loc, "dash.compare.recipe_diff_title"),
        translate_ui(loc, "dash.compare.recipe_diff_left"),
        translate_ui(loc, "dash.compare.recipe_diff_right"),
        translate_ui(loc, "dash.compare.recipe_diff_btn"),
        sig_opts,
        translate_ui(loc, "dash.compare.all"),
        translate_ui(loc, "dash.compare.reference"),
        translate_ui(loc, "dash.compare.lower"),
        translate_ui(loc, "dash.compare.upper"),
        translate_ui(loc, "dash.compare.reset"),
        translate_ui(loc, "dash.compare.view"),
        [{"label": translate_ui(loc, f"dash.compare.{view}"), "value": view} for view in ("overlay", "difference", "band")],
        [html.I(className="bi bi-download me-2"), translate_ui(loc, "dash.compare.download")],
        translate_ui(loc, "dash.compare.choose"),
    )


@callback(
    Output("compare-catalog", "data"),
    Output("compare-analysis-type", "options"),
    Output("compare-analysis-type", "value"),
    Output("compare-notes", "value"),
    Output("compare-view", "value"),
    Output("compare-signal-mode", "value"),
    Output("compare-page", "className"),
    Output("compare-sheet", "disabled"),
    Input("project-id", "data"),
    Input("compare-refresh", "data"),
    Input("workspace-refresh", "data"),
    Input("url", "search"),
)
def load_compare_workspace(project_id, _refresh, _global_refresh, search):
    if not project_id:
        return None, [], None, "", "overlay", "best", "compare-page", True
    payload = workspace_datasets(project_id)
    datasets = payload.get("datasets", [])
    available_types = _available_types(datasets)
    requested = parse_qs((search or "").lstrip("?")).get("example", [""])[0].upper()
    if requested in TECHNIQUES or not available_types:
        technique = requested if requested in TECHNIQUES else "TGA"
        catalog = {"demo": True, "has_runs": bool(available_types)}
        return catalog, list(TECHNIQUES), technique, "", "overlay", "raw", "compare-page is-demo", False

    workspace = compare_workspace(project_id).get("compare_workspace", {})
    analysis_type = workspace.get("analysis_type")
    if analysis_type not in available_types or not workspace.get("saved_at"):
        active = next((d for d in datasets if d["key"] == payload.get("active_dataset")), {})
        analysis_type = active.get("data_type") or datasets[-1]["data_type"]
        if analysis_type not in available_types:
            analysis_type = available_types[0]
    options = workspace.get("options") or {}
    catalog = {
        "datasets": datasets, "workspace": workspace, "demo": False,
        "results": workspace_results(project_id).get("results", []),
    }
    return (
        catalog, available_types, analysis_type, workspace.get("notes", ""),
        options.get("view", "overlay"), options.get("signal_mode", "best"), "compare-page", False,
    )


@callback(
    Output("compare-demo-banner", "children"),
    Output("compare-demo-caption", "children"),
    Input("compare-catalog", "data"),
    Input("compare-analysis-type", "value"),
    Input("ui-locale", "data"),
)
def show_demo_notice(catalog, technique, locale):
    if not (catalog or {}).get("demo") or technique not in TECHNIQUES:
        return None, None
    loc = _loc(locale)
    back = catalog.get("has_runs")
    banner = [
        html.Strong(translate_ui(loc, "dash.compare.demo")),
        dcc.Link(
            translate_ui(loc, "dash.compare.back" if back else "nav.import"),
            href=app_href("/compare" if back else f"/?example={technique}"),
        ),
    ]
    return banner, translate_ui(loc, f"dash.examples.{technique.lower()}")


@callback(
    Output("compare-selected-runs", "options"),
    Output("compare-selected-runs", "value"),
    Input("compare-analysis-type", "value"),
    Input("compare-catalog", "data"),
    Input("compare-select-all", "n_clicks"),
)
def update_compare_eligible_runs(analysis_type, catalog, _all):
    if not catalog or not analysis_type:
        return [], []
    if catalog["demo"]:
        keys = [example_run(analysis_type, variant).filename for variant in ("A", "B")]
        return [{"label": k, "value": k} for k in keys], keys
    eligible = [d for d in catalog["datasets"] if _eligible_dataset(d, analysis_type)]
    choices = [{"label": d["display_name"] or d["key"], "value": d["key"]} for d in eligible]
    allowed = [d["key"] for d in eligible]
    workspace = catalog["workspace"]
    if dash.ctx.triggered_id == "compare-select-all" or (not workspace.get("saved_at") and len(allowed) == 2):
        return choices, allowed
    return choices, [k for k in workspace["selected_datasets"] if k in allowed]


@callback(
    Output("compare-reference", "options"),
    Output("compare-reference", "value"),
    Input("compare-selected-runs", "value"),
    State("compare-reference", "value"),
    State("compare-catalog", "data"),
)
def choose_reference(keys, current, catalog):
    if not keys:
        return [], None
    options = (catalog or {}).get("workspace", {}).get("options", {})
    preferred = current if current in keys else options.get("reference_key")
    return keys, preferred if preferred in keys else keys[0]


@callback(
    Output("compare-lower", "value"),
    Output("compare-upper", "value"),
    Input("compare-analysis-type", "value"),
    Input("compare-catalog", "data"),
    Input("compare-reset-range", "n_clicks"),
)
def restore_interval(technique, catalog, _reset):
    workspace = (catalog or {}).get("workspace", {})
    if dash.ctx.triggered_id == "compare-reset-range" or technique != workspace.get("analysis_type"):
        return None, None
    options = workspace.get("options") or {}
    return options.get("lower"), options.get("upper")


@callback(
    Output("compare-batch-template-select", "options"),
    Output("compare-batch-template-select", "value"),
    Input("compare-analysis-type", "value"),
    Input("project-id", "data"),
    Input("compare-refresh", "data"),
    prevent_initial_call=False,
)
def load_batch_templates(analysis_type, project_id, _refresh):
    if not project_id or not analysis_type:
        return [], None
    templates = get_workflow_templates(analysis_type)
    options = [{"label": entry.get("label", entry["id"]), "value": entry["id"]} for entry in templates]
    default_value = options[0]["value"] if options else None
    return options, default_value


@callback(
    Output("compare-status", "children"),
    Output("compare-refresh", "data", allow_duplicate=True),
    Input("save-compare-workspace-btn", "n_clicks"),
    State("project-id", "data"),
    State("compare-analysis-type", "value"),
    State("compare-selected-runs", "value"),
    State("compare-notes", "value"),
    State("compare-reference", "value"),
    State("compare-signal-mode", "value"),
    State("compare-view", "value"),
    State("compare-lower", "value"),
    State("compare-upper", "value"),
    State("compare-catalog", "data"),
    State("compare-refresh", "data"),
    State("ui-locale", "data"),
    prevent_initial_call=True,
)
def save_compare_workspace(
    n_clicks, project_id, analysis_type, selected_runs, notes, reference, mode, view, lower, upper,
    catalog, refresh_value, locale_data,
):
    if not n_clicks or not project_id or not analysis_type or not catalog or catalog["demo"]:
        raise dash.exceptions.PreventUpdate
    loc = _loc(locale_data)
    if lower is not None and upper is not None and lower >= upper:
        return dbc.Alert(translate_ui(loc, "dash.compare.issue.range"), color="warning"), dash.no_update

    try:
        update_compare_workspace(
            project_id,
            analysis_type=analysis_type,
            selected_datasets=selected_runs or [],
            notes=notes or "",
            options={"reference_key": reference, "signal_mode": mode, "view": view, "lower": lower, "upper": upper},
        )
    except Exception as exc:
        return dbc.Alert(translate_ui(loc, "dash.compare.save_fail", error=exc), color="danger"), dash.no_update
    return dbc.Alert(translate_ui(loc, "dash.compare.save_ok"), color="success"), int(refresh_value or 0) + 1


@callback(
    Output("compare-batch-status", "children"),
    Output("compare-refresh", "data", allow_duplicate=True),
    Output("workspace-refresh", "data", allow_duplicate=True),
    Input("compare-batch-run-btn", "n_clicks"),
    State("project-id", "data"),
    State("compare-analysis-type", "value"),
    State("compare-selected-runs", "value"),
    State("compare-batch-template-select", "value"),
    State("compare-catalog", "data"),
    State("compare-refresh", "data"),
    State("workspace-refresh", "data"),
    State("ui-locale", "data"),
    running=[(Output("compare-batch-run-btn", "disabled"), True, False)],
    prevent_initial_call=True,
)
def run_compare_batch(
    n_clicks, project_id, analysis_type, selected_runs, template_id, catalog, compare_refresh, workspace_refresh, locale_data
):
    loc = _loc(locale_data)
    if not n_clicks or not project_id or not analysis_type or not catalog or catalog["demo"]:
        raise dash.exceptions.PreventUpdate
    selected_runs = selected_runs or []
    if len(selected_runs) < 1:
        return dbc.Alert(translate_ui(loc, "dash.compare.batch_need_selection"), color="warning"), dash.no_update, dash.no_update

    try:
        result = workspace_batch_run(
            project_id,
            analysis_type=analysis_type,
            workflow_template_id=template_id,
            dataset_keys=selected_runs,
        )
    except Exception as exc:
        return dbc.Alert(translate_ui(loc, "dash.compare.batch_fail", error=exc), color="danger"), dash.no_update, dash.no_update

    outcomes = result.get("outcomes") or {}
    msg = translate_ui(
        loc,
        "dash.compare.batch_complete",
        saved=outcomes.get("saved", 0),
        blocked=outcomes.get("blocked", 0),
        failed=outcomes.get("failed", 0),
    )
    alert = dbc.Alert(msg, color="success")
    return (
        alert,
        int(compare_refresh or 0) + 1,
        int(workspace_refresh or 0) + 1,
    )


@callback(
    Output("compare-overlay-panel", "children"),
    Output("compare-snapshot", "data"),
    Output("compare-download", "disabled"),
    Input("project-id", "data"),
    Input("compare-catalog", "data"),
    Input("compare-analysis-type", "value"),
    Input("compare-selected-runs", "value"),
    Input("compare-signal-mode", "value"),
    Input("compare-reference", "value"),
    Input("compare-view", "value"),
    Input("compare-lower", "value"),
    Input("compare-upper", "value"),
    Input("ui-theme", "data"),
    Input("ui-locale", "data"),
)
def render_compare_workspace(
    project_id, catalog, analysis_type, selected_runs, signal_mode, reference, view, lower, upper, ui_theme, locale_data,
):
    loc = _loc(locale_data)
    if not project_id or not catalog:
        empty = prereq_or_empty_help(
            translate_ui(loc, "dash.compare.prereq_workspace_body"),
            title=translate_ui(loc, "dash.compare.prereq_workspace_title"),
            locale=loc,
        )
        return empty, None, True
    if not analysis_type or len(selected_runs or []) < 2 or reference not in selected_runs:
        links = html.Div([
            html.P(translate_ui(loc, "dash.compare.prereq_overlay_runs_body")),
            dcc.Link(translate_ui(loc, "nav.import"), href=app_href("/")),
            dcc.Link(translate_ui(loc, "dash.examples.compare"), href=app_href(f"/compare?example={analysis_type}")),
        ], className="comparison-empty")
        return links, None, True
    try:
        curves = load_curves(project_id, analysis_type, selected_runs, signal_mode, catalog["demo"])
    except (httpx.HTTPError, ValueError, KeyError):
        return dbc.Alert(translate_ui(loc, "dash.compare.overlay_build_fail"), color="warning"), None, True
    panel, snapshot = comparison_panel(curves, reference, view, lower, upper, ui_theme, loc)
    return panel, snapshot, not snapshot


@callback(
    Output("compare-file", "data"),
    Output("compare-download-status", "children"),
    Input("compare-download", "n_clicks"),
    Input("compare-snapshot", "data"),
    State("project-id", "data"),
    State("compare-catalog", "data"),
    State("compare-analysis-type", "value"),
    State("compare-selected-runs", "value"),
    State("compare-signal-mode", "value"),
    State("compare-reference", "value"),
    State("compare-lower", "value"),
    State("compare-upper", "value"),
    State("ui-locale", "data"),
    prevent_initial_call=True,
)
def export_aligned(clicks, snapshot, project, catalog, technique, keys, mode, reference, lower, upper, locale):
    if dash.ctx.triggered_id != "compare-download" or not clicks or not snapshot:
        return dash.no_update, None
    try:
        curves = load_curves(project, technique, keys, mode, catalog["demo"])
        aligned = align_curves(curves, reference, lower, upper)
        if aligned.fingerprint() == snapshot:
            return dcc.send_bytes(aligned.csv_bytes(), f"axisbench_{technique.lower()}_aligned.csv"), None
    except (httpx.HTTPError, ValueError, KeyError):
        pass
    return dash.no_update, dbc.Alert(translate_ui(_loc(locale), "dash.compare.stale"), color="warning")


@callback(
    Output("compare-summary-panel", "children"),
    Output("compare-saved-result-preview", "children"),
    Output("compare-batch-summary-panel", "children"),
    Input("compare-catalog", "data"),
    Input("compare-analysis-type", "value"),
    Input("compare-selected-runs", "value"),
    Input("ui-locale", "data"),
)
def render_compare_details(catalog, analysis_type, selected_runs, locale_data):
    if not catalog or catalog["demo"]:
        return None, None, None
    loc = _loc(locale_data)
    datasets = {item["key"]: item for item in catalog["datasets"]}
    selected_runs = selected_runs or []
    results = catalog["results"]
    result_keys = {item["dataset_key"] for item in results if item["analysis_type"] == analysis_type}
    cmp = catalog["workspace"]

    yes = translate_ui(loc, "dash.compare.summary_yes")
    no = translate_ui(loc, "dash.compare.summary_no")
    summary_rows = []
    for dataset_key in selected_runs:
        dataset = datasets.get(dataset_key) or {}
        summary_rows.append(
            {
                "run": dataset_key,
                "sample_name": dataset.get("sample_name"),
                "vendor": dataset.get("vendor"),
                "heating_rate": dataset.get("heating_rate"),
                "points": dataset.get("points"),
                "saved_result": yes if dataset_key in result_keys else no,
            }
        )
    summary = html.Div(
        [
            html.H5(translate_ui(loc, "dash.compare.summary_title"), className="mb-3"),
            dataset_table(
                summary_rows,
                ["run", "sample_name", "vendor", "heating_rate", "points", "saved_result"],
                table_id="compare-summary-table",
                column_labels={
                    col: translate_ui(loc, f"dash.compare.{col}")
                    for col in ("run", "sample_name", "vendor", "heating_rate", "points", "saved_result")
                },
            ),
        ]
    ) if summary_rows else None

    preview_rows = [
        {
            "id": item.get("id"),
            "dataset_key": item.get("dataset_key"),
            "status": item.get("status"),
            "saved_at_utc": item.get("saved_at_utc"),
        }
        for item in results
        if item.get("analysis_type") == analysis_type and item.get("dataset_key") in selected_runs
    ]
    preview = html.Div(
        [
            html.H5(translate_ui(loc, "dash.compare.saved_preview_title"), className="mb-3"),
            dataset_table(
                preview_rows,
                ["id", "dataset_key", "status", "saved_at_utc"],
                table_id="compare-result-preview-table",
                column_labels={
                    col: translate_ui(loc, f"dash.compare.{col}") for col in ("id", "dataset_key", "status", "saved_at_utc")
                },
            ),
        ]
    ) if preview_rows else None

    batch_children: list = [html.H5(translate_ui(loc, "dash.compare.batch_panel_title"), className="mb-3")]
    feedback = cmp.get("batch_last_feedback") or {}
    if feedback:
        batch_children.append(
            html.P(
                translate_ui(
                    loc,
                    "dash.compare.batch_outcomes",
                    saved=feedback.get("saved", 0),
                    blocked=feedback.get("blocked", 0),
                    failed=feedback.get("failed", 0),
                ),
                className="small",
            )
        )
    if cmp.get("batch_template_id"):
        batch_children.append(
            html.P(
                translate_ui(
                    loc,
                    "dash.compare.batch_template_line",
                    name=cmp.get("batch_template_label") or cmp.get("batch_template_id"),
                ),
                className="small text-muted",
            )
        )
    batch_summary = cmp.get("batch_summary") or []
    if batch_summary:
        cols = [k for k in batch_summary[0].keys()][:8]
        batch_children.append(dataset_table(batch_summary, cols, table_id="compare-batch-summary-table"))
    return summary, preview, html.Div(batch_children) if feedback or batch_summary else None


# ---------------------------------------------------------------------------
# Recipe run-diff (PR-22)
# ---------------------------------------------------------------------------


def _recipe_result_options(results: list[dict], analysis_type: str | None) -> list[dict[str, str]]:
    """Result options carrying a recorded recipe, filtered by analysis type."""
    normalized = str(analysis_type or "").upper()
    options: list[dict[str, str]] = []
    for item in results:
        result_id = str(item.get("id") or "")
        if not result_id or not item.get("has_recipe"):
            continue
        if normalized and str(item.get("analysis_type") or "").upper() != normalized:
            continue
        label = result_id
        dataset_key = str(item.get("dataset_key") or "").strip()
        if dataset_key:
            label = f"{result_id} · {dataset_key}"
        options.append({"label": label, "value": result_id})
    return options


@callback(
    Output("compare-recipe-left", "options"),
    Output("compare-recipe-left", "value"),
    Output("compare-recipe-right", "options"),
    Output("compare-recipe-right", "value"),
    Input("compare-catalog", "data"),
    Input("compare-analysis-type", "value"),
)
def load_recipe_diff_options(catalog, analysis_type):
    options = _recipe_result_options((catalog or {}).get("results", []), analysis_type)
    return options, None, options, None


def _format_diff_value(value) -> str:
    if value is None:
        return "—"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    return str(value)


def _recipe_identity_line(identity: dict, label: str, loc: str) -> html.P:
    template = str(identity.get("workflow_template_id") or "—")
    version = identity.get("workflow_template_version")
    app_version = str(identity.get("app_version") or "—")
    digest = str(identity.get("dataset_content_hash") or "")
    digest = f"{digest[:12]}…" if digest else "—"
    return html.P(
        translate_ui(
            loc,
            "dash.compare.recipe_diff_identity",
            label=label,
            template=template,
            version=version if version is not None else "—",
            app=app_version,
            digest=digest,
        ),
        className="small text-muted mb-1",
    )


@callback(
    Output("compare-recipe-diff-output", "children"),
    Input("compare-recipe-diff-btn", "n_clicks"),
    Input("project-id", "data"),
    Input("compare-recipe-left", "value"),
    Input("compare-recipe-right", "value"),
    Input("ui-locale", "data"),
    prevent_initial_call=True,
)
def run_recipe_diff(n_clicks, project_id, left_id, right_id, locale_data):
    loc = _loc(locale_data)
    # The diff belongs to the ordered pair at click time. Changes also
    # invalidate an outstanding response for the previous pair.
    if not n_clicks or not project_id or dash.ctx.triggered_id != "compare-recipe-diff-btn":
        return None
    if not left_id or not right_id:
        return dbc.Alert(translate_ui(loc, "dash.compare.recipe_diff_pick_two"), color="warning")
    if left_id == right_id:
        return dbc.Alert(translate_ui(loc, "dash.compare.recipe_diff_same"), color="warning")

    try:
        payload = recipe_diff(project_id, left_id, right_id)
    except Exception as exc:
        return dbc.Alert(translate_ui(loc, "dash.compare.recipe_diff_fail", error=exc), color="danger")

    left_identity = payload.get("left_recipe") or {}
    right_identity = payload.get("right_recipe") or {}
    same_dataset_hash = bool(
        left_identity.get("dataset_content_hash")
        and left_identity.get("dataset_content_hash") == right_identity.get("dataset_content_hash")
    )
    children: list = [
        _recipe_identity_line(left_identity, translate_ui(loc, "dash.compare.recipe_diff_left"), loc),
        _recipe_identity_line(right_identity, translate_ui(loc, "dash.compare.recipe_diff_right"), loc),
        html.P(
            translate_ui(
                loc,
                "dash.compare.recipe_diff_dataset_match"
                if same_dataset_hash
                else "dash.compare.recipe_diff_dataset_mismatch",
            ),
            className=f"small {'text-muted' if same_dataset_hash else 'text-warning'}",
        ),
    ]

    differences = payload.get("differences") or []
    if not differences:
        children.append(dbc.Alert(translate_ui(loc, "dash.compare.recipe_diff_identical"), color="success"))
    else:
        rows = [
            {
                "path": item.get("path"),
                "left": _format_diff_value(item.get("left")),
                "right": _format_diff_value(item.get("right")),
                "status": item.get("status"),
            }
            for item in differences
        ]
        children.extend(
            [
                html.P(
                    translate_ui(loc, "dash.compare.recipe_diff_count", count=len(differences)),
                    className="small",
                ),
                dataset_table(
                    rows,
                    ["path", "left", "right", "status"],
                    table_id="compare-recipe-diff-table",
                    page_size=10,
                ),
            ]
        )
    return html.Div(children)
