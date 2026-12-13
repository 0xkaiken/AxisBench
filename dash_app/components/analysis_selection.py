"""Bind each stable analysis page to the selected measurement, not the last button click."""

from __future__ import annotations

import hashlib

import dash_bootstrap_components as dbc
import numpy as np
from dash import Input, Output, State, callback, clientside_callback, ctx, dcc, html, set_props
from dash.exceptions import PreventUpdate

from dash_app import api_client
from dash_app.compare_curve_utils import axis_titles
from dash_app.components.analysis_page import capture_result_figure_from_layout, dataset_selector_block, eligible_datasets
from dash_app.components.data_preview import mapping_plot
from dash_app.components.run_examples import example_figure
from dash_app.i18n import t
from dash_app.import_preview import preview_pairs
from dash_app.paths import app_href
from utils.i18n import normalize_ui_locale


def analysis_result_column(slug: str, sections: list) -> dbc.Col:
    """Keep callback targets mounted but expose only one pre-run surface."""
    return dbc.Col(
        dcc.Loading(
            [
                html.Div(id=f"{slug}-start", className="analysis-start"),
                html.Div(sections, id=f"{slug}-result-panels", hidden=True),
            ],
            # The selector updates before the result, and XRD draws its graph
            # separately. Hide old downloads and report actions through both.
            target_components={
                f"{slug}-start": "children",
                f"{slug}-result-processing": "children",
                f"{slug}-result-figure": "children",
            },
            type="dot",
            show_initially=False,
            style={"alignSelf": "flex-start", "marginTop": "1rem"},
        ),
        md=8,
        className="ms-results-surface",
    )


def _result_index(slug: str, loc: str) -> html.Div:
    table = "match-table" if slug in {"ftir", "raman"} else "table"
    targets = (("quality", "quality"), ("figure", "figure"), ("table", table), ("method", "processing"))
    return html.Div([
        html.P(t(loc, "dash.analysis.saved_view")),
        html.Nav(
            [html.A(t(loc, f"dash.analysis.jump.{label}"), href=f"#{slug}-result-{target}") for label, target in targets],
            **{"aria-label": t(loc, "dash.analysis.jump.title")},
        ),
    ], className="analysis-saved")


def _sample(technique: str, theme: str, loc: str) -> html.Section:
    figure, caption = example_figure(technique, "B", theme, loc)
    return html.Section(
        [
            html.H3(t(loc, "dash.analysis.sample", technique=technique)),
            html.P(caption),
            dcc.Graph(
                figure=figure, responsive=True, config={"displayModeBar": False, "scrollZoom": False},
                style={"height": "245px"},
            ),
            html.Div(
                [
                    dcc.Link(t(loc, "dash.analysis.import"), href=app_href("/"), className="btn btn-primary"),
                    dcc.Link(t(loc, "dash.examples.title"), href=app_href(f"/?example={technique}")),
                ],
                className="example-actions",
            ),
        ],
        className="analysis-preview analysis-preview--sample",
    )


def _measurement(project_id: str, technique: str, key: str, theme: str, loc: str) -> html.Section:
    """Preview the import in acquisition order, never a previous run's processed curve."""
    slug = technique.lower()
    curve, = api_client.compare_curves(project_id, technique, [key], "raw")
    data = preview_pairs(np.column_stack((curve["x"], curve["y"])).astype(float, copy=False))
    x, y = axis_titles(
        technique, x_unit=curve["x_unit"], y_unit=curve["y_unit"],
        axis_role=curve["axis_role"], signal_kind=curve["signal_role"] or "signal",
    )
    if not curve["x_unit"] or curve["issue"] in {"scale", "role", "technique"}:
        x = t(loc, "dash.compare.native_axis")
    if not curve["y_unit"] or curve["issue"] == "technique":
        y = t(loc, "dash.compare.native_signal")
    return html.Section(
        [
            html.H3(t(loc, "dash.analysis.imported_signal")),
            html.P(key, className="analysis-preview-file"),
            mapping_plot(data, x, y, technique, theme, loc, graph_id=f"{slug}-import-trace")
            if data else html.P(t(loc, "dash.analysis.empty_figure")),
            html.Div(
                [
                    html.P(t(loc, "dash.analysis.before_run")),
                    dbc.Button(t(loc, "dash.analysis.open_run"), id=f"{slug}-open-run", color="primary"),
                ],
                className="analysis-preview-next",
            ),
        ],
        className="analysis-preview",
    )


def register_analysis_selection(technique: str, eligible_types: set[str]) -> None:
    slug = technique.lower()
    selector = f"{slug}-dataset-select"

    @callback(
        Output(f"{slug}-dataset-selector-area", "children"),
        Output(f"{slug}-run-btn", "disabled"),
        Input("project-id", "data"),
        Input("ui-locale", "data"),
    )
    def load_datasets(project_id, locale):
        loc = normalize_ui_locale(locale)
        if not project_id:
            return html.P(t(loc, "dash.analysis.workspace_inactive"), className="text-muted"), True
        try:
            payload = api_client.workspace_datasets(project_id)
        except Exception as exc:
            return dbc.Alert(t(loc, "dash.analysis.error_loading_datasets", error=str(exc)), color="danger"), True
        datasets = payload.get("datasets") or []
        eligible = eligible_datasets(datasets, eligible_types)
        # A removal, import or explicit change of the active run invalidates
        # the tab's remembered selection, even if filenames are reused.
        keys = [project_id, payload.get("active_dataset") or "", *(d["key"] for d in eligible)]
        return dataset_selector_block(
            selector_id=selector,
            empty_msg=t(loc, f"dash.analysis.{slug}.empty_import"),
            eligible=eligible,
            all_datasets=datasets,
            eligible_types=eligible_types,
            active_dataset=payload.get("active_dataset"),
            locale_data=loc,
            persistence=hashlib.sha256("\0".join(keys).encode()).hexdigest(),
        )

    @callback(
        Output(f"{slug}-latest-result-id", "data"),
        Output(f"{slug}-start", "children"),
        Output(f"{slug}-result-panels", "hidden"),
        Input(selector, "value", allow_optional=True),
        Input(f"{slug}-new-result-id", "data"),
        Input("ui-theme", "data"),
        Input("ui-locale", "data"),
        State("project-id", "data"),
        # Wait for the real selector, not the empty one in the page skeleton.
        prevent_initial_call=True,
    )
    def select_result(key, _new_id, theme, locale, project_id):
        loc = normalize_ui_locale(locale)
        if ctx.triggered_id == selector:
            set_props(f"{slug}-run-status", {"children": None})
            set_props(f"{slug}-figure-artifact-status", {"children": None})
        if not project_id:
            return None, None, True
        if not key:
            return None, _sample(technique, theme, loc), True
        try:
            records = api_client.workspace_results(project_id)["results"]
            # The workspace holds one working curve per technique and file.
            # Recipe replay can leave multiple records; only the newest owns it.
            current = max(
                (r for r in records if r["analysis_type"] == technique and r["dataset_key"] == key
                 and r["status"] == "stable" and r["id"]),
                key=lambda r: (r.get("saved_at_utc") or "", r["id"]),
                default=None,
            )
            if current:
                return current["id"], _result_index(slug, loc), False
            return None, _measurement(project_id, technique, key, theme, loc), True
        except Exception as exc:
            return None, dbc.Alert(t(loc, "dash.analysis.error_loading_result", error=str(exc)), color="danger"), True

    clientside_callback(
        f"""function(n) {{
            if (!n) return window.dash_clientside.no_update;
            requestAnimationFrame(() => {{
                const button = document.getElementById("{slug}-run-btn");
                if (button) {{
                    button.focus({{preventScroll: true}});
                    button.scrollIntoView({{block: "nearest"}});
                }}
            }});
            return "{slug}-tab-run";
        }}""",
        Output(f"{slug}-left-tabs", "active_tab", allow_duplicate=True),
        Input(f"{slug}-open-run", "n_clicks", allow_optional=True),
        prevent_initial_call=True,
    )

    if technique == "DTA":
        # DTA renders its own result-only figure, excluding debug traces.
        return

    @callback(
        Output(f"{slug}-figure-captured", "data"),
        Input(f"{slug}-new-result-id", "data"),
        Input(f"{slug}-result-figure", "children"),
        State(f"{slug}-latest-result-id", "data"),
        State("project-id", "data"),
        prevent_initial_call=True,
    )
    def capture_new_result(new_id, figure, selected_id, project_id):
        # Dash waits for the downstream graph before dispatching this callback.
        # Redrawing a saved result (navigation, theme, plot edits) is read-only.
        if not new_id or new_id != selected_id or f"{slug}-new-result-id.data" not in ctx.triggered_prop_ids:
            raise PreventUpdate
        return capture_result_figure_from_layout(
            result_id=new_id, project_id=project_id, figure_children=figure, captured={}, analysis_type=technique,
        )
