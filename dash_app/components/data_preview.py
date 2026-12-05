"""Dash data preview helpers."""

from __future__ import annotations

import math
from typing import Any

import dash_bootstrap_components as dbc
from dash import dash_table, dcc, html
import plotly.graph_objects as go

from core.axis_labels import build_axis_title
from dash_app.theme import apply_figure_theme


def metric_cards(detail: dict[str, Any]) -> dbc.Row:
    dataset = detail.get("dataset") or {}
    metadata = detail.get("metadata") or {}
    return dbc.Row(
        [
            dbc.Col(_metric_card("Data Type", dataset.get("data_type", "N/A")), md=3),
            dbc.Col(_metric_card("Points", str(dataset.get("points", 0))), md=3),
            dbc.Col(_metric_card("Vendor", dataset.get("vendor", "Generic")), md=3),
            dbc.Col(
                _metric_card(
                    "Heating Rate",
                    str(metadata.get("heating_rate") or "—"),
                ),
                md=3,
            ),
        ],
        className="g-3 mb-3",
    )


def dataset_table(
    rows: list[dict[str, Any]],
    columns: list[str],
    *,
    page_size: int = 10,
    table_id: str = "dataset-preview-table",
    formula_columns: tuple[str, ...] = (),
    column_labels: dict[str, str] | None = None,
):
    """A themed DataTable. ``formula_columns`` are drawn with real sub/superscripts.

    ``column_labels`` gives readable header text; the column ids stay the data keys.
    """
    if formula_columns:
        from dash_app.components.formula import formula_html

        rows = [
            {**row, **{column: formula_html(row.get(column)) for column in formula_columns if column in row}}
            for row in rows
        ]
    return html.Div(
        dash_table.DataTable(
            id=table_id,
            data=rows,
            columns=[
                {
                    "name": (column_labels or {}).get(column, column),
                    "id": column,
                    **({"presentation": "markdown"} if column in formula_columns else {}),
                }
                for column in columns
            ],
            markdown_options={"html": True},
            page_size=page_size,
            sort_action="native",
            style_table={"overflowX": "auto"},
            style_cell={"textAlign": "left", "padding": "0.55rem 0.7rem"},
            style_header={"fontWeight": 600},
        ),
        className="ta-datatable",
    )


def metadata_list(detail: dict[str, Any]) -> html.Div:
    metadata = {
        key: value
        for key, value in (detail.get("metadata") or {}).items()
        if value not in (None, "", [])
    }
    if not metadata:
        return html.P("No metadata.", className="text-muted")
    return html.Ul([html.Li(f"{key}: {value}") for key, value in metadata.items()], className="mb-0")


def original_columns_list(detail: dict[str, Any]) -> html.Div:
    original_columns = detail.get("original_columns") or {}
    if not original_columns:
        return html.P("No column mapping stored.", className="text-muted")
    return html.Ul(
        [html.Li(f"{key} ← {value}") for key, value in original_columns.items()],
        className="mb-0",
    )


def quick_plot(rows: list[dict[str, Any]], detail: dict[str, Any], *, ui_theme: str | None = None):
    if not rows:
        return html.P("No data available for plotting.", className="text-muted")
    first = rows[0]
    if "temperature" not in first or "signal" not in first:
        return html.P("No standard temperature/signal axes available.", className="text-muted")

    x = [row.get("temperature") for row in rows]
    y = [row.get("signal") for row in rows]
    dataset = detail.get("dataset") or {}
    units = detail.get("units") or {}
    modality = str(dataset.get("data_type") or "UNKNOWN")
    signal_role = None
    if modality.upper() == "XRD":
        signal_role = "intensity"
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=x, y=y, mode="lines", name=dataset.get("display_name", "Signal")))
    # No figure title: the card already names the dataset, and in this narrow
    # column the plot studio toolbar would sit on top of it.
    fig.update_layout(
        margin=dict(l=48, r=24, t=56, b=48),
        xaxis_title=build_axis_title(modality, "x", detected_unit=units.get("temperature")),
        yaxis_title=build_axis_title(modality, "y", detected_unit=units.get("signal"), signal_kind=signal_role),
        height=360,
    )
    apply_figure_theme(fig, ui_theme)
    from dash_app.components.figure_artifacts import (
        RESULT_GRAPH_STYLE,
        prepare_result_graph_figure,
        result_graph_class,
        result_graph_config,
    )

    # Same plot studio as the analysis results: toolbar, labels, themed export.
    return dcc.Graph(
        figure=prepare_result_graph_figure(fig),
        config=result_graph_config({"toImageButtonOptions": {"filename": "axisbench_quick_view"}}),
        className=result_graph_class(),
        style=RESULT_GRAPH_STYLE,
    )


def stats_table(rows: list[dict[str, Any]], columns: list[str]):
    if not rows:
        return html.P("No statistics available.", className="text-muted")
    numeric_rows: list[dict[str, float]] = []
    for row in rows:
        numeric_row: dict[str, float] = {}
        for column in columns:
            value = row.get(column)
            if isinstance(value, (int, float)) and not isinstance(value, bool) and not math.isnan(value):
                numeric_row[column] = float(value)
        if numeric_row:
            numeric_rows.append(numeric_row)
    if not numeric_rows:
        return html.P("No numeric statistics available.", className="text-muted")
    import pandas as pd

    frame = pd.DataFrame(numeric_rows).describe().round(4).reset_index().rename(columns={"index": "stat"})
    return dataset_table(frame.to_dict(orient="records"), list(frame.columns), page_size=min(8, len(frame)), table_id="dataset-stats-table")


def _metric_card(label: str, value: str) -> dbc.Card:
    return dbc.Card(
        dbc.CardBody(
            [
                html.Small(label, className="text-muted text-uppercase"),
                html.H4(value, className="mb-0"),
            ]
        )
    )
