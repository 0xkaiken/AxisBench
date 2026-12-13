"""Native overlays and quantitative views share a single reference-grid result."""

from __future__ import annotations

from html import escape

import dash_bootstrap_components as dbc
import plotly.graph_objects as go
from dash import dcc, html

from core.axis_labels import canonical_unit_label, canonical_unit_token
from core.signal_comparison import Alignment, ComparisonError, Curve, align_curves
from dash_app.compare_curve_utils import axis_titles
from dash_app.components.figure_artifacts import (
    prepare_result_graph_figure,
    result_graph_class,
    result_graph_config,
)
from dash_app.i18n import t
from dash_app.theme import apply_figure_theme

_COLORS = ("#2253b8", "#bc411c", "#137468", "#913d69", "#8b600b", "#385669")


def _number(value: float | None) -> str:
    return f"{value:.6g}" if value is not None else "\u2014"


def _run_label(text: str) -> dict:
    # Plot Studio can wrap the legend without losing the original on resize or export.
    label = escape(text)
    return {"name": label, "meta": {"ms_run_label": label}}


def _axis_labels(curves: list[Curve], loc: str) -> tuple[str, str, bool]:
    first = curves[0]
    x_title, y_title = axis_titles(
        first.analysis_type, x_unit=first.x_unit, y_unit=first.y_unit,
        signal_kind=first.signal_role or "signal", axis_role=first.axis_role,
    )
    same_axis = len({(c.axis_role, canonical_unit_token(c.x_unit)) for c in curves}) == 1
    same_signal = len({(c.signal_role, canonical_unit_token(c.y_unit)) for c in curves}) == 1
    if not same_axis or not first.x_unit:
        x_title = t(loc, "dash.compare.native_axis")
    if not same_signal or not first.y_unit:
        y_title = t(loc, "dash.compare.native_signal")
    return x_title, y_title, not (same_axis and same_signal)


def _comparison_graph(
    curves: list[Curve], aligned: Alignment | None, view: str, zoom: bool, theme: str, loc: str,
) -> html.Div:
    first = curves[0]
    x_title, y_title, mixed = _axis_labels(curves, loc)
    fig = go.Figure()
    if view == "band" and aligned is not None:
        x = aligned.x.tolist()
        fig.add_scatter(
            x=x, y=(aligned.mean - aligned.sd).tolist(), mode="lines",
            line={"width": 0}, showlegend=False, hoverinfo="skip", legendgroup="spread",
        )
        fig.add_scatter(
            x=x, y=(aligned.mean + aligned.sd).tolist(), mode="lines", line={"width": 0},
            fill="tonexty", fillcolor="rgba(45, 128, 195, 0.24)", hoverinfo="skip",
            name=t(loc, "dash.compare.sd"), legendgroup="spread",
        )
        fig.add_scatter(
            x=x, y=aligned.mean.tolist(), mode="lines", line={"width": 2.4, "color": _COLORS[0]},
            name=t(loc, "dash.compare.mean", n=len(curves)), customdata=aligned.sd.tolist(),
            hovertemplate="%{y:.6g} \u00b1 %{customdata:.5g}<extra></extra>",
        )
    elif view == "difference" and aligned is not None:
        unit = canonical_unit_label(first.difference_unit)
        y_title = t(loc, "dash.compare.diff_axis", unit=unit)
        for index, (run, delta) in enumerate(zip(aligned.runs[1:], aligned.differences), start=1):
            fig.add_scatter(
                x=aligned.x.tolist(), y=delta.tolist(), mode="lines",
                line={"color": _COLORS[index % len(_COLORS)], "width": 2.2},
                hovertemplate="%{y:+.6g}<extra></extra>", **_run_label(run.key),
            )
        fig.add_hline(y=0, line_dash="dot", line_width=1, line_color="#858685", layer="below")
    else:
        for i, run in enumerate(curves):
            source = t(loc, f"dash.compare.basis.{run.basis}")
            if mixed:
                source += f", {run.x_unit or '?'}, {run.y_unit or '?'}"
            fig.add_scatter(
                x=run.x, y=run.y, mode="lines", connectgaps=False,
                line={"color": _COLORS[i % len(_COLORS)], "width": 2, "dash": "dot" if i == 0 else "solid"},
                **_run_label(f"{run.key} ({source})"),
            )
    descending = first.analysis_type == "FTIR" and canonical_unit_token(first.x_unit) == "cm^-1"
    apply_figure_theme(fig, theme)
    fig.update_layout(
        xaxis_title=x_title, yaxis_title=y_title, xaxis_autorange="reversed" if descending else True,
        margin={"l": 55, "r": 20, "t": 42, "b": 48}, hovermode="x unified",
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "left", "x": 0},
    )
    if zoom and aligned is not None and view == "overlay":
        bounds = [float(aligned.x.min()), float(aligned.x.max())]
        fig.update_xaxes(range=bounds[::-1] if descending else bounds, autorange=False)
    fig.update_xaxes(automargin=True)
    fig.update_yaxes(automargin=True)
    # Size the canvas, not its host. Dash would otherwise force a 100% height
    # and the wrapping toolbar would push the plot over the metrics.
    graph = dcc.Graph(
        figure=prepare_result_graph_figure(fig),
        config=result_graph_config({"toImageButtonOptions": {"filename": f"axisbench_{first.analysis_type.lower()}_{view}"}}),
        className=result_graph_class(), responsive=True, style={"height": "var(--compare-plot-height)"},
    )
    return html.Div(graph, id="compare-graph", className="comparison-plot ms-figure-host")


def _metrics(aligned: Alignment, loc: str) -> html.Section:
    ref = aligned.runs[0]
    unit = canonical_unit_label(ref.difference_unit)
    x_unit = canonical_unit_label(ref.x_unit)
    cols = ("bias", "mae", "rmse", "max_abs", "at", "r")
    labels = {k: t(loc, f"dash.compare.metric.{k}", unit=x_unit) for k in cols}
    rows = aligned.metrics()
    worst = max(rows, key=lambda row: row["max_abs"])
    detail = t(
        loc, "dash.compare.largest", distance=_number(worst["max_abs"]), unit=unit,
        x=_number(worst["at"]), axis=x_unit,
    )
    if len(rows) > 1:
        detail += f" ({worst['run']})"
    table = html.Table([
        html.Thead(html.Tr([
            html.Th(t(loc, "dash.compare.run"), scope="col"),
            *(html.Th(labels[key], scope="col") for key in cols),
        ])),
        html.Tbody([
            html.Tr([
                html.Th(row["run"], scope="row"),
                *(html.Td(_number(row[key]), **{"data-label": labels[key]}) for key in cols),
            ]) for row in rows
        ]),
    ], id="compare-metrics-table")
    notes = [t(loc, "dash.compare.method", unit=unit), t(loc, "dash.compare.spread_note")]
    if unit == "pp":
        notes.append(t(loc, "dash.compare.pp_note"))
    if any(row["r"] is None for row in rows):
        notes.append(t(loc, "dash.compare.no_r"))
    return html.Section(
        [
            html.H3(t(loc, "dash.compare.distances", unit=unit), className="import-heading"),
            html.P(detail, className="comparison-insight"),
            table,
            html.Details([
                html.Summary(t(loc, "dash.compare.method_title")),
                *(html.P(note) for note in notes),
            ]),
        ],
        className="comparison-metrics",
    )


def comparison_panel(curves, reference, view, lower, upper, theme, loc):
    try:
        aligned = align_curves(curves, reference, lower, upper)
    except ComparisonError as exc:
        message = t(loc, f"dash.compare.issue.{exc.code}")
        notice = dbc.Alert([
            html.Strong(t(loc, "dash.compare.withheld")),
            " ", message, f" ({exc.key})" if exc.key else "",
        ], color="warning")
        return [notice, _comparison_graph(curves, None, "overlay", False, theme, loc)], None

    ref = aligned.runs[0]
    record = html.Div([
        html.Span(t(loc, "dash.compare.relative_to", reference=ref.key)),
        html.Span(t(loc, f"dash.compare.basis.{ref.basis}")),
        html.Span(t(loc, "dash.compare.grid", n=len(aligned.x))),
        html.Span(f"{aligned.x.min():.6g} \u2013 {aligned.x.max():.6g} {canonical_unit_label(ref.x_unit)}"),
    ], className="comparison-record", role="status")
    zoom = lower is not None or upper is not None
    graph = _comparison_graph(list(aligned.runs), aligned, view, zoom, theme, loc)
    return [record, graph, _metrics(aligned, loc)], aligned.fingerprint()
