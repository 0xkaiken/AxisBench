"""Reusable multi-step wizard / stepper component for Dash pages."""

from __future__ import annotations

from typing import Any

import dash_bootstrap_components as dbc
from dash import html


def stepper_indicator(
    steps: list[dict[str, str]],
    active_step: int,
    completed_steps: set[int] | None = None,
) -> html.Ol:
    """Render a horizontal step indicator.

    Parameters
    ----------
    steps : list of dict
        Each dict has keys ``label`` and ``description``.
    active_step : int
        Zero-based index of the currently active step.
    completed_steps : set of int, optional
        Zero-based indices of completed steps.
    """
    if completed_steps is None:
        completed_steps = set(range(active_step))
    items: list[Any] = []
    for i, step in enumerate(steps):
        state = "current" if i == active_step else "done" if i in completed_steps else "next"
        items.append(
            html.Li(
                html.Span(step["label"]),
                className=f"stepper-{state}",
                title=step["description"],
                **{"aria-current": "step" if i == active_step else "false"},
            )
        )
    return html.Ol(items, className="stepper-bar")


def step_container(step_id: str, content: list[Any], visible: bool = True) -> html.Div:
    """Wrap step content in a toggleable div."""
    return html.Div(
        content,
        id=step_id,
        style={"display": "block" if visible else "none"},
    )


def step_navigation(
    *,
    prev_id: str,
    next_id: str,
    confirm_id: str | None = None,
    show_prev: bool = True,
    show_next: bool = True,
    show_confirm: bool = False,
) -> dbc.Row:
    """Render step navigation buttons."""
    buttons: list[dbc.Col] = []
    if show_prev:
        buttons.append(
            dbc.Col(
                dbc.Button("Back", id=prev_id, color="secondary", outline=True),
                width="auto",
            )
        )
    if show_next:
        buttons.append(
            dbc.Col(
                dbc.Button("Next", id=next_id, color="primary"),
                width="auto",
            )
        )
    if show_confirm:
        buttons.append(
            dbc.Col(
                dbc.Button("Confirm Import", id=confirm_id, color="success"),
                width="auto",
            )
        )
    return dbc.Row(buttons, className="g-2 mt-3")
