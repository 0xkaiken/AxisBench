"""Tests for the XRD Dash analysis page module."""

from __future__ import annotations

import math
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import dash_bootstrap_components as dbc
from dash import html


@pytest.fixture(autouse=True)
def _ensure_dash_app():
    """Create a minimal Dash app so dash.register_page() works."""
    import dash

    try:
        dash.get_app()
    except Exception:
        app = dash.Dash(
            __name__,
            use_pages=True,
            pages_folder="",
            suppress_callback_exceptions=True,
        )
        app.layout = html.Div(dash.page_container)
    yield


def _import_xrd_page():
    import dash_app.pages.xrd as mod

    return mod


def test_xrd_figure_artifact_callback_clear_on_result_change():
    mod = _import_xrd_page()
    assert mod.toggle_xrd_figure_artifact_buttons("new-result") == (False, False, "")


def test_xrd_figure_artifact_callback_save_snapshot_registers(monkeypatch):
    import dash_app.api_client as api_client
    from dash import dcc
    import plotly.graph_objects as go

    mod = _import_xrd_page()
    captured: list[dict] = []

    def _fake_register(**kwargs):
        captured.append(dict(kwargs))
        return {"status": "ok", "figure_key": kwargs["label"]}

    monkeypatch.setattr(mod, "register_result_figure_from_layout_children", _fake_register)
    monkeypatch.setattr(
        api_client,
        "workspace_result_detail",
        lambda *_a, **_k: {"result": {"dataset_key": "sample_xrd"}},
    )

    monkeypatch.setattr(mod.dash, "callback_context", SimpleNamespace(triggered_id="xrd-figure-save-snapshot-btn"))
    fig_child = html.Div(dcc.Graph(figure=go.Figure(data=[go.Scatter(x=[1, 2], y=[1, 2])])))
    out, refresh = mod.xrd_figure_snapshot_or_report_figure(1, 0, "xrd_1", "proj-9", fig_child, "en", 4)
    assert captured and captured[0]["replace"] is False
    assert captured[0]["result_id"] == "xrd_1"
    assert "XRD Snapshot" in captured[0]["label"]
    assert isinstance(out, dbc.Alert)
    assert refresh == 5


def test_xrd_figure_artifact_callback_report_registers_replace(monkeypatch):
    import dash_app.api_client as api_client
    from dash import dcc
    import plotly.graph_objects as go

    mod = _import_xrd_page()
    captured: list[dict] = []

    def _fake_register(**kwargs):
        captured.append(dict(kwargs))
        return {"status": "ok", "figure_key": kwargs["label"]}

    monkeypatch.setattr(mod, "register_result_figure_from_layout_children", _fake_register)
    monkeypatch.setattr(
        api_client,
        "workspace_result_detail",
        lambda *_a, **_k: {"result": {"dataset_key": "sample_xrd"}},
    )

    monkeypatch.setattr(mod.dash, "callback_context", SimpleNamespace(triggered_id="xrd-figure-use-report-btn"))
    fig_child = html.Div(dcc.Graph(figure=go.Figure(data=[go.Scatter(x=[1, 2], y=[1, 2])])))
    out, refresh = mod.xrd_figure_snapshot_or_report_figure(0, 1, "xrd_1", "proj-9", fig_child, "en", 8)
    assert captured and captured[0]["replace"] is True
    assert captured[0]["label"] == "XRD Analysis - sample_xrd"
    assert isinstance(out, dbc.Alert)
    assert refresh == 9


def test_xrd_figure_artifact_i18n_keys_resolve():
    from utils.i18n import translate_ui

    loc = "en"
    assert translate_ui(loc, "dash.analysis.xrd.figure.btn_snapshot") != "dash.analysis.xrd.figure.btn_snapshot"
    assert translate_ui(loc, "dash.analysis.xrd.figure.btn_report") != "dash.analysis.xrd.figure.btn_report"
    assert "k1" in translate_ui(loc, "dash.analysis.xrd.figure.snapshot_ok", figure_key="k1")
    assert "k2" in translate_ui(loc, "dash.analysis.xrd.figure.report_ok", figure_key="k2")
    assert "r0" in translate_ui(loc, "dash.analysis.xrd.figure.artifact_skip", reason="r0")
    assert "e0" in translate_ui(loc, "dash.analysis.xrd.figure.artifact_error", reason="e0")
    assert translate_ui(loc, "dash.analysis.xrd.figure.artifacts_none") != "dash.analysis.xrd.figure.artifacts_none"
    assert translate_ui(loc, "dash.analysis.xrd.figure.artifacts_previews_heading") != "dash.analysis.xrd.figure.artifacts_previews_heading"
    assert "3" in translate_ui(loc, "dash.analysis.xrd.figure.artifacts_previews_truncated", n=3)


def test_xrd_status_label_separates_peak_detection_from_unavailable_matching():
    mod = _import_xrd_page()
    summary = {
        "peak_count": 12,
        "match_status": "not_run",
        "caution_code": "xrd_reference_library_unavailable",
        "caution_message": "No XRD reference library/index configured.",
    }

    assert mod._xrd_phase_status_label("en", summary) == "Phase matching skipped: no reference library"
    panel = mod._build_xrd_analysis_summary(
        {"metadata": {"file_name": "xrd_2024_0304_zenodo.csv"}, "dataset": {}},
        summary,
        {"dataset_key": "xrd-demo"},
        "en",
        locale_data="en",
    )
    rendered = str(panel)
    assert "Peak detection" in rendered
    assert "Completed (12 peaks)" in rendered
    assert "Phase matching skipped: no reference library" in rendered
    assert "Configure or import an XRD reference library/index" in rendered


def test_build_match_cards_with_caution():
    mod = _import_xrd_page()
    result = mod._build_match_cards(
        [
            {
                "candidate_name": "Quartz",
                "normalized_score": 0.62,
                "confidence_band": "low_confidence",
                "evidence": {"shared_peak_count": 3},
            }
        ],
        {"caution_message": "Screening only.", "top_candidate_name": "Quartz"},
    )
    html_str = str(result)
    assert "Screening only." in html_str
    assert "Top candidate: Quartz" in html_str


def test_xrd_relayout_shape_payload_is_carried_for_theme_rebuild():
    mod = _import_xrd_page()

    shapes = [{"type": "line", "x0": 10, "y0": 1, "x1": 20, "y1": 2, "line": {"color": "#000000"}}]
    assert mod._xrd_shapes_from_relayout({"shapes": shapes}) == shapes
    assert mod._xrd_shapes_from_relayout({"xaxis.range[0]": 10}) is None


def test_xrd_default_corrected_view_demotes_raw_from_autorange():
    from dash_app.components.xrd_result_plot import build_xrd_result_figure

    fig = build_xrd_result_figure(
        axis=[10.0, 20.0, 30.0, 40.0],
        raw_signal=[2000.0, 5000.0, 3500.0, 1500.0],
        smoothed=[21.0, 48.0, 34.0, 16.0],
        baseline=[4.0, 4.0, 4.0, 4.0],
        corrected=[17.0, 44.0, 30.0, 12.0],
        peaks=[],
        selected_match=None,
        plot_settings={},
        ui_theme="light",
        loc="en",
        sample_name="XRD Run A",
        axis_title="2θ (°)",
    )

    raw_trace = next(trace for trace in fig.data if trace.name == "Raw Diffractogram")
    corrected_trace = next(trace for trace in fig.data if trace.name == "Corrected Diffractogram")
    assert raw_trace.visible == "legendonly"
    assert raw_trace.showlegend is True
    assert corrected_trace.visible in (None, True)
    assert corrected_trace.line.width == 3.0
    assert fig.layout.yaxis.range[1] < 60


def test_xrd_dense_peak_cluster_labels_are_sparse_and_readable():
    from dash_app.components.xrd_result_plot import build_xrd_result_figure

    peaks = [
        {"position": 10.0, "intensity": 100.0},
        {"position": 10.2, "intensity": 95.0},
        {"position": 10.4, "intensity": 90.0},
        {"position": 10.6, "intensity": 85.0},
        {"position": 10.8, "intensity": 80.0},
        {"position": 16.0, "intensity": 70.0},
        {"position": 16.3, "intensity": 68.0},
        {"position": 24.0, "intensity": 65.0},
        {"position": 32.0, "intensity": 60.0},
        {"position": 40.0, "intensity": 55.0},
    ]
    fig = build_xrd_result_figure(
        axis=[10.0, 20.0, 30.0, 40.0],
        raw_signal=[20.0, 50.0, 35.0, 15.0],
        smoothed=[21.0, 48.0, 34.0, 16.0],
        baseline=[4.0, 4.0, 4.0, 4.0],
        corrected=[17.0, 44.0, 30.0, 12.0],
        peaks=peaks,
        selected_match=None,
        plot_settings={},
        ui_theme="light",
        loc="en",
        sample_name="XRD Dense Peaks",
        axis_title="2θ (°)",
    )

    label_trace = next(trace for trace in fig.data if trace.mode == "text")
    visible_labels = [label for label in label_trace.text if label]
    assert len(visible_labels) <= 4
    assert len(visible_labels) < len(peaks)
    assert "10.00°" in visible_labels[0]


def test_build_xrd_result_figure_preserves_log_y_range_after_shared_theme():
    from dash_app.components.xrd_result_plot import build_xrd_result_figure

    fig = build_xrd_result_figure(
        axis=[10.0, 20.0, 30.0, 40.0],
        raw_signal=[20.0, 50.0, 35.0, 15.0],
        smoothed=[21.0, 48.0, 34.0, 16.0],
        baseline=[4.0, 4.0, 4.0, 4.0],
        corrected=[17.0, 44.0, 30.0, 12.0],
        peaks=[],
        selected_match=None,
        plot_settings={
            "log_y": True,
            "y_range_enabled": True,
            "y_min": 1.0,
            "y_max": 100.0,
            "x_range_enabled": True,
            "x_min": 12.0,
            "x_max": 38.0,
        },
        ui_theme="light",
        loc="en",
        sample_name="XRD Run Log",
        axis_title="2θ (°)",
    )

    assert fig.layout.yaxis.type == "log"
    assert list(fig.layout.yaxis.range) == [math.log10(1.0), math.log10(100.0)]
    assert list(fig.layout.xaxis.range) == [12.0, 38.0]
    assert fig.layout.xaxis.title.text == "2θ (°)"
    assert fig.layout.yaxis.title.text == "Intensity (counts)"
    assert fig.layout.meta["plot_view_mode"] == "result"


def test_build_xrd_result_figure_preserves_drawn_shapes_with_theme_contrast():
    from dash_app.components.xrd_result_plot import build_xrd_result_figure

    fig = build_xrd_result_figure(
        axis=[10.0, 20.0, 30.0, 40.0],
        raw_signal=[20.0, 50.0, 35.0, 15.0],
        smoothed=[21.0, 48.0, 34.0, 16.0],
        baseline=[4.0, 4.0, 4.0, 4.0],
        corrected=[17.0, 44.0, 30.0, 12.0],
        peaks=[],
        selected_match=None,
        plot_settings={},
        ui_theme="dark",
        loc="en",
        sample_name="XRD Drawing",
        axis_title="2θ (°)",
        drawn_shapes=[{"type": "line", "x0": 10, "y0": 1, "x1": 20, "y1": 2, "line": {"color": "#000000"}}],
    )

    assert len(fig.layout.shapes) == 1
    assert fig.layout.shapes[0].line.color != "#000000"


def test_build_figure_handles_missing_primary_signal(monkeypatch):
    mod = _import_xrd_page()
    import dash_app.api_client as api_client

    monkeypatch.setattr(
        api_client,
        "analysis_state_curves",
        lambda _project_id, _analysis_type, _dataset_key: {
            "temperature": [10.0, 20.0, 30.0],
            "raw_signal": [1.0, 2.0],
            "smoothed": [],
            "baseline": [0.2, 0.2, 0.2],
            "corrected": [],
        },
    )

    result = mod._build_figure(
        "proj-1",
        "dataset-1",
        {"sample_name": "XRD Run B"},
        {"method_context": {"xrd_axis_role": "two_theta"}},
        "light",
    )

    assert isinstance(result, html.P)
    assert "No processed XRD signal is available" in str(result)


