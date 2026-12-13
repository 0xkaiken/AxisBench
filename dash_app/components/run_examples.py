"""The import page's interactive teaching samples and signal thumbnails."""

from __future__ import annotations

import base64
from functools import lru_cache
from urllib.parse import quote

import dash_bootstrap_components as dbc
import numpy as np
import plotly.graph_objects as go
from dash import dcc, html

from core.example_runs import TECHNIQUES, example_run
from dash_app.api_client import dataset_import
from dash_app.components.xrd_wavelength import DEFAULT_XRD_TUBE, wavelength_for_tube
from dash_app.i18n import t
from dash_app.paths import app_href
from dash_app.theme import apply_figure_theme, technique_color


def example_panel() -> html.Section:
    return html.Section(
        [
            html.Div(
                [
                    html.Label(t("en", "dash.examples.title"), id="example-title", htmlFor="example-technique", className="import-heading"),
                    dbc.Select(
                        id="example-technique", options=[{"label": k, "value": k} for k in TECHNIQUES],
                    ),
                ],
                className="example-heading",
            ),
            html.Div(
                [
                    html.Span(t("en", "dash.examples.synthetic"), id="example-source"),
                    dbc.RadioItems(id="example-variant", value="A", className="signal-segment"),
                ],
                className="example-options",
            ),
            html.Div(
                dcc.Graph(
                    id="example-preview", config={"displayModeBar": False, "scrollZoom": False},
                    responsive=True, style={"height": "100%"},
                ),
                className="example-chart",
            ),
            html.P(id="example-caption"),
            html.Div(
                [
                    dbc.Button(id="example-add", color="primary"),
                    dbc.Button(id="example-download", color="secondary", outline=True),
                    html.Div([
                        dcc.Link(id="example-compare", href=""),
                        dcc.Link(id="example-explore", href=app_href("/explore")),
                    ], className="example-links"),
                    dcc.Download(id="example-file"),
                ],
                className="example-actions",
            ),
        ],
        id="example-lab",
        tabIndex=-1,
        **{"aria-labelledby": "example-title"},
    )


@lru_cache(maxsize=len(TECHNIQUES))
def signal_strip(technique: str) -> str:
    """Keep each bucket's extrema so narrow diffraction peaks stay visible."""
    y = example_run(technique).y
    coords = []
    for indices in np.array_split(np.arange(len(y)), 76):
        values = y[indices]
        coords.extend(sorted({indices[values.argmin()], indices[values.argmax()]}))
    points = " ".join(
        f"{x:.1f},{s:.1f}" for x, s in zip(
            140 * np.array(coords) / (len(y) - 1), 38 - 34 * (y[coords] - y.min()) / np.ptp(y)
        )
    )
    chart = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 140 42" preserveAspectRatio="none">'
        f'<polyline points="{points}" fill="none" stroke="black" stroke-width="1.6" '
        'stroke-linejoin="round" vector-effect="non-scaling-stroke"/></svg>'
    )
    return f'url("data:image/svg+xml,{quote(chart)}")'


def example_axis_labels(technique: str, loc: str) -> tuple[str, str]:
    """Localize plot labels without changing the source column names or CSV bytes."""
    axis = {"FTIR": "wavenumber", "RAMAN": "shift", "XRD": "angle"}.get(technique, "temperature")
    return t(loc, f"dash.examples.axis.{axis}"), t(loc, f"dash.examples.signal.{technique.lower()}")


def example_figure(technique: str, variant: str, theme: str, loc: str) -> tuple[go.Figure, str]:
    sample = example_run(technique, variant)
    color = technique_color(technique, theme)
    fig = go.Figure()
    if variant == "B":
        original = example_run(technique)
        fig.add_scatter(
            x=original.x.tolist(), y=original.y.tolist(), mode="lines", name=t(loc, "dash.examples.run", run="A"),
            line={"color": color, "dash": "dot", "width": 1.5}, opacity=0.55,
        )
    fig.add_scatter(
        x=sample.x.tolist(), y=sample.y.tolist(), mode="lines", name=t(loc, "dash.examples.run", run=variant),
        line={"color": color, "width": 2},
    )
    apply_figure_theme(fig, theme)
    axis, signal = example_axis_labels(technique, loc)
    fig.update_layout(
        xaxis_title=axis, yaxis_title=signal,
        xaxis_autorange="reversed" if technique == "FTIR" else True,
        margin={"t": 10, "r": 14, "l": 54, "b": 40},
        font={"family": "Host Grotesk, sans-serif", "size": 12},
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        hovermode="x unified", showlegend=False, dragmode=False,
    )
    fig.update_xaxes(fixedrange=True, title_standoff=5, automargin=True)
    fig.update_yaxes(fixedrange=True, title_standoff=6, automargin=True)
    caption = t(loc, f"dash.examples.{technique.lower()}")
    if variant == "B":
        caption += " " + t(loc, "dash.examples.dotted")
    return fig, caption


def add_example(project_id: str, technique: str, variant: str) -> dict:
    sample = example_run(technique, variant)
    metadata = {"synthetic": True, "sample_name": f"Synthetic {technique} {variant}", "vendor": "AxisBench"}
    if technique == "XRD":
        metadata.update(xrd_wavelength_angstrom=wavelength_for_tube(DEFAULT_XRD_TUBE), xrd_wavelength_source="preset")
    return dataset_import(
        project_id, sample.filename, base64.b64encode(sample.csv).decode("ascii"), technique,
        column_mapping={"temperature": sample.x_label, "signal": sample.y_label},
        metadata=metadata,
        sign_convention="exo_up" if technique in {"DSC", "DTA"} else None,
    )["dataset"]
