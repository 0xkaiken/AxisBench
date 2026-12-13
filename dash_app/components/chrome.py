"""Reusable page header component (mirrors ui/components/chrome.py)."""

from __future__ import annotations

from collections.abc import Callable

from dash import Input, Output, callback, html


class PageLabels:
    """Combine a page's locale-only sections into one Dash round trip.

    Only group outputs present in the static layout. Dynamic panels and
    controls that depend on a dataset keep their own callbacks.
    """

    def __init__(self):
        self._sections: list[tuple[tuple[Output, ...], Callable]] = []

    def section(self, *outputs: Output):
        def collect(render):
            self._sections.append((outputs, render))
            return render

        return collect

    def register(self) -> None:
        outputs, renderers = zip(*self._sections)

        @callback(output=list(outputs), inputs=Input("ui-locale", "data"))
        def localize(locale):
            return [render(locale) for render in renderers]


def page_header(title: str, caption: str = "", badge: str = "") -> html.Div:
    children = []
    if badge:
        children.append(
            html.Span(badge, className="ta-hero-badge")
        )
    children.append(html.H2(title, className="ta-hero-title"))
    if caption:
        children.append(html.P(caption, className="ta-hero-copy"))
    return html.Div(children, className="ta-hero")
