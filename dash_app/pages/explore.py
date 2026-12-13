"""Read-only trace explorer. The browser draws and measures the downloadable CSV."""

from __future__ import annotations

import dash
from dash import ClientsideFunction, Input, Output, callback, clientside_callback, dcc, html

from core.example_runs import TECHNIQUES, example_run
from dash_app.components.chrome import page_header
from dash_app.components.run_examples import example_axis_labels
from dash_app.i18n import normalize_locale, t
from dash_app.paths import app_href

dash.register_page(__name__, path="/explore", title="Trace Explorer - AxisBench")

layout = html.Div([
    html.Div(id="explore-header"),
    dcc.Store(id="explore-config"),
    html.Div(id="trace-explorer"),
], className="explore-page")


@callback(
    Output("explore-header", "children"),
    Output("explore-config", "data"),
    Input("ui-locale", "data"),
)
def configure_explorer(locale):
    loc = normalize_locale(locale)
    runs = []
    for technique in TECHNIQUES:
        sample = example_run(technique)
        axis, signal = example_axis_labels(technique, loc)
        slug = technique.lower()
        name = "Raman" if technique == "RAMAN" else technique
        runs.append({
            "name": name,
            "label": t(loc, f"dash.home.modality_desc.{slug}").split(" - ")[0],
            "caption": t(loc, f"dash.examples.{slug}"),
            "inspect": t(loc, "dash.explore.inspect", name=name),
            "title": t(loc, "dash.explore.title", name=name),
            "header": f"{sample.x_label},{sample.y_label}",
            "axis": axis,
            "signal": signal,
            "csv": app_href(f"/examples/{slug}.csv"),
            "preview": app_href(f"/?example={technique}"),
            "compare": app_href(f"/compare?example={technique}"),
        })
    labels = {
        key: t(loc, f"dash.explore.{key}")
        for key in ("techniques", "measure", "open", "delta", "note", "points", "loading", "retry", "unavailable", "percent")
    }
    labels.update(
        close=t(loc, "nav.close"),
        download=t(loc, "dash.examples.download"),
        compare=t(loc, "dash.examples.compare"),
        run=t(loc, "dash.examples.run", run="A"),
        markers=[t(loc, "dash.explore.marker", id=pin) for pin in ("A", "B")],
    )
    header = page_header(t(loc, "nav.explore"), t(loc, "dash.explore.hint"), t(loc, "dash.examples.synthetic"))
    return header, {"runs": runs, "labels": labels, "locale": loc}


clientside_callback(
    ClientsideFunction(namespace="traceExplorer", function_name="mount"),
    Output("trace-explorer", "lang"),
    Input("explore-config", "data"),
)
