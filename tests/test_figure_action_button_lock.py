"""Snapshot / report-figure buttons lock while a figure is being registered.

A repeat click used to re-render the figure and log another "Figure Captured"
history event each time (12 in 6 s seen in production on 2026-10-29).
"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import pytest
from dash import html

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

MODALITIES = ["dsc", "dta", "ftir", "raman", "tga", "xrd"]


@pytest.fixture(autouse=True)
def _ensure_dash_app():
    """Create a minimal Dash app so dash.register_page() works."""
    import dash

    try:
        dash.get_app()
    except Exception:
        app = dash.Dash(__name__, use_pages=True, pages_folder="", suppress_callback_exceptions=True)
        app.layout = html.Div(dash.page_container)
    yield


def _action_callback_spec(prefix: str, monkeypatch: pytest.MonkeyPatch) -> dict:
    """Read the spec from a fresh import of the page.

    Any app set up earlier in this process has already drained Dash's global
    callback list, so the spec of an imported page may no longer be in it.
    """
    import dash._callback as dash_callback

    name = f"dash_app.pages.{prefix}"
    page = importlib.import_module(name)
    specs: list[dict] = []
    monkeypatch.setattr(dash_callback, "GLOBAL_CALLBACK_LIST", specs)
    monkeypatch.setattr(dash_callback, "GLOBAL_CALLBACK_MAP", {})
    monkeypatch.setattr(sys.modules["dash_app.pages"], prefix, page)
    monkeypatch.delitem(sys.modules, name)
    importlib.import_module(name)

    matches = [
        spec
        for spec in specs
        if f"{prefix}-figure-artifact-refresh.data" in spec["output"]
        and any(i["id"] == f"{prefix}-figure-use-report-btn" for i in spec["inputs"])
    ]
    assert len(matches) == 1
    return matches[0]


@pytest.mark.parametrize("prefix", MODALITIES)
def test_figure_action_callback_locks_buttons_and_only_buttons_trigger_it(prefix, monkeypatch):
    spec = _action_callback_spec(prefix, monkeypatch)

    assert {i["id"] for i in spec["inputs"]} == {
        f"{prefix}-figure-save-snapshot-btn",
        f"{prefix}-figure-use-report-btn",
    }
    assert f"{prefix}-latest-result-id" in {s["id"] for s in spec["state"]}
    running = json.dumps(spec.get("running"), default=str)
    assert f"{prefix}-figure-save-snapshot-btn" in running
    assert f"{prefix}-figure-use-report-btn" in running


@pytest.mark.parametrize("prefix", MODALITIES)
def test_result_change_toggles_buttons_and_clears_status(prefix):
    mod = importlib.import_module(f"dash_app.pages.{prefix}")
    toggle = getattr(mod, f"toggle_{prefix}_figure_artifact_buttons")

    assert toggle(None) == (True, True, "")
    assert toggle(f"{prefix}_result") == (False, False, "")


def test_figure_action_running_spec():
    from dash_app.components.figure_artifacts import figure_action_running

    spec = figure_action_running("raman")
    assert [(o.component_id, o.component_property, on, off) for o, on, off in spec] == [
        ("raman-figure-save-snapshot-btn", "disabled", True, False),
        ("raman-figure-use-report-btn", "disabled", True, False),
        ("raman-figure-artifact-status", "style", {"visibility": "hidden"}, {"visibility": "visible"}),
    ]
