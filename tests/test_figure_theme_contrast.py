"""Result figures stay readable in both themes and export in either.

Ways this could fail, each covered below:

- a page's light-palette ink (e.g. ``#0F172A``) is drawn as-is on the dark
  plot and disappears;
- the contrast fix also rewrites light-mode palettes, so deliberately faint
  reference lines turn dark;
- alpha or non-color values (arrays) are lost or corrupted by the fix;
- the "other theme" variant for export carries the dark-adjusted colors
  instead of the page's own, or keeps the dark background.
"""

from __future__ import annotations

import plotly.graph_objects as go

from core.figure_layout import STYLE, _hex_to_rgb, contrast_ratio, series_color_for_theme
from core.plotting import apply_materialscope_plot_theme
from dash_app.components.figure_artifacts import prepare_result_graph_figure

AUTHORED = ["#0F172A", "#94A3B8", "#B45309", "#7C3AED"]


def _figure(theme: str) -> go.Figure:
    fig = go.Figure(
        [go.Scatter(x=[1, 2, 3], y=[i, i + 1, i], mode="lines", name=f"t{i}", line=dict(color=c))
         for i, c in enumerate(AUTHORED)]
        + [go.Scatter(x=[1, 2, 3], y=[1, 2, 3], mode="markers", marker=dict(color=[1, 2, 3]))]
    )
    apply_materialscope_plot_theme(fig, {}, theme=theme, title="Raman", subtitle="sample")
    return prepare_result_graph_figure(fig)


def test_dark_theme_series_reach_text_contrast():
    fig = _figure("dark")
    bg = _hex_to_rgb(STYLE["dark"]["plot"])
    for trace in fig.data[:4]:
        assert contrast_ratio(_hex_to_rgb(trace.line.color), bg) >= 4.5, trace.line.color
    # Hue is kept: the navy query line becomes a lighter blue, not grey.
    r, g, b = _hex_to_rgb(fig.data[0].line.color)
    assert b > r and b > g


def test_light_theme_keeps_the_page_palette():
    fig = _figure("light")
    assert [t.line.color for t in fig.data[:4]] == AUTHORED


def test_alpha_and_color_arrays_survive():
    assert series_color_for_theme("rgba(15,23,42,0.4)", "dark").endswith(",0.4)")
    fig = _figure("dark")
    assert list(fig.data[4].marker.color) == [1, 2, 3]


def test_export_variant_of_a_dark_figure_is_the_light_one():
    fig = _figure("dark")
    variant = fig.layout.meta["ms_theme_variant"]
    assert (variant["from"], variant["to"]) == ("dark", "light")
    assert [t.get("line.color") for t in variant["traces"][:4]] == AUTHORED
    assert [t.get("line.color") for t in variant["from_traces"][:4]] == [t.line.color for t in fig.data[:4]]
    assert variant["colors"][STYLE["dark"]["plot"].lower()] == STYLE["light"]["plot"]
    assert variant["template"]["layout"]["paper_bgcolor"] == "white"
