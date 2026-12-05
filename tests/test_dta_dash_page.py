"""Tests for the DTA Dash analysis page module."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

# Ensure project root is importable
_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import dash_bootstrap_components as dbc
from dash import dcc, html


# ---------------------------------------------------------------------------
# Fixture: ensure a Dash app exists before page module import
# ---------------------------------------------------------------------------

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


def _import_dta_page():
    """Import (or reimport) the DTA page module."""
    import dash_app.pages.dta as mod
    return mod


# ---------------------------------------------------------------------------
# Module import
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Workflow templates
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Layout structure
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Peak card rendering
# ---------------------------------------------------------------------------


def test_peak_card_handles_missing_fields():
    mod = _import_dta_page()

    row = {"peak_temperature": 200.0}
    card = mod._peak_card(row, 0)
    assert isinstance(card, dbc.Card)
    card_html = str(card)
    assert "200.0" in card_html
    assert "--" in card_html


# ---------------------------------------------------------------------------
# Build helpers
# ---------------------------------------------------------------------------


def test_build_peak_cards_compacts_secondary_events():
    mod = _import_dta_page()

    rows = [
        {
            "direction": "exo" if idx % 2 == 0 else "endo",
            "peak_temperature": 120.0 + idx * 15.0,
            "onset_temperature": 115.0 + idx * 15.0,
            "endset_temperature": 125.0 + idx * 15.0,
            "area": float(10 - idx),
            "height": float(5 - idx * 0.2),
        }
        for idx in range(6)
    ]
    result = mod._build_peak_cards(rows)
    result_html = str(result)
    assert result_html.count("Peak ") == 4
    assert "Show 2 additional event(s)" in result_html


def test_derive_event_metrics_falls_back_to_rows_when_summary_counts_missing():
    mod = _import_dta_page()

    peak_count, exo_count, endo_count = mod._derive_event_metrics(
        {"peak_count": 3},
        [
            {"peak_type": "exo"},
            {"peak_type": "endotherm"},
            {"direction": "exo"},
        ],
    )

    assert peak_count == 3
    assert exo_count == 2
    assert endo_count == 1


def test_derive_event_metrics_prefers_rows_over_stale_summary_counts():
    mod = _import_dta_page()

    peak_count, exo_count, endo_count = mod._derive_event_metrics(
        {"peak_count": 9, "exotherm_count": 0, "endotherm_count": 0},
        [
            {"direction": "exo"},
            {"direction": "endo"},
        ],
    )

    assert peak_count == 2
    assert exo_count == 1
    assert endo_count == 1


def test_resolve_dta_sample_name_prefers_dataset_display_name_over_unknown():
    mod = _import_dta_page()

    sample_name = mod._resolve_dta_sample_name(
        {"sample_name": "Unknown"},
        {"dataset_key": "dta_run.csv"},
        {
            "dataset": {"display_name": "Ore Blend DTA Run"},
            "metadata": {"sample_name": "Ore Blend"},
        },
    )

    assert sample_name == "Ore Blend DTA Run"


def test_resolve_dta_sample_name_prefers_sample_name_over_file_name():
    mod = _import_dta_page()

    sample_name = mod._resolve_dta_sample_name(
        {"sample_name": "Unknown"},
        {"dataset_key": "dta_run.csv"},
        {
            "dataset": {"display_name": ""},
            "metadata": {"file_name": "raw_run.csv", "sample_name": "Ore Blend"},
        },
    )

    assert sample_name == "Ore Blend"


def test_resolve_dta_sample_name_prefers_workspace_display_when_summary_is_file_like_token():
    """Low-signal summary (mirrors file name or dataset-key stem) must not hide display_name."""
    mod = _import_dta_page()

    assert (
        mod._resolve_dta_sample_name(
            {"sample_name": "lab_import.csv"},
            {"dataset_key": "proj_lab_import_01.csv"},
            {
                "dataset": {"display_name": "Li-Ion Cell Batch A"},
                "metadata": {"file_name": "lab_import.csv"},
            },
        )
        == "Li-Ion Cell Batch A"
    )

    assert (
        mod._resolve_dta_sample_name(
            {"sample_name": "proj_run_dta"},
            {"dataset_key": "proj_run_dta.xlsx"},
            {
                "dataset": {"display_name": "Furnace Ramp Study"},
                "metadata": {},
            },
        )
        == "Furnace Ramp Study"
    )


def test_build_figure_uses_corrected_as_primary_trace(monkeypatch):
    mod = _import_dta_page()
    import dash_app.api_client as api_client

    monkeypatch.setattr(
        api_client,
        "analysis_state_curves",
        lambda _project_id, _analysis_type, _dataset_key: {
            "temperature": [100.0, 150.0, 200.0, 250.0],
            "raw_signal": [0.0, 1.2, -0.3, 0.6],
            "smoothed": [0.1, 1.0, -0.1, 0.5],
            "baseline": [0.05, 0.05, 0.05, 0.05],
            "corrected": [0.05, 0.95, -0.15, 0.45],
        },
    )

    figure_panel = mod._build_figure(
        "proj-1",
        "dataset-1",
        "Synthetic DTA Run",
        [
            {
                "direction": "exo",
                "peak_temperature": 150.0,
                "onset_temperature": 140.0,
                "endset_temperature": 165.0,
                "area": 2.5,
                "height": 0.8,
            }
        ],
        "light",
    )

    assert isinstance(figure_panel, html.Div)
    assert "dta-figure-stack" in str(getattr(figure_panel, "className", "") or "")
    panel_children = list(figure_panel.children or [])
    assert len(panel_children) == 2
    result_shell = panel_children[0]
    debug_shell = panel_children[1]
    assert isinstance(result_shell, html.Div)
    assert "ms-result-figure-shell" in str(getattr(result_shell, "className", "") or "")
    graph = result_shell.children
    assert isinstance(debug_shell, html.Div)
    assert "dta-result-debug" in str(getattr(debug_shell, "className", "") or "")
    debug_details = debug_shell.children
    assert isinstance(graph, dcc.Graph)
    assert isinstance(debug_details, html.Details)
    assert getattr(debug_details, "id", "") == "dta-debug-figure-details"
    corrected_trace = next(trace for trace in graph.figure.data if trace.name == "Corrected Signal")
    raw_trace = next(trace for trace in graph.figure.data if trace.name == "Raw Signal")
    from dash_app.components.analysis_page import _extract_graph_figure_payload

    assert _extract_graph_figure_payload(figure_panel) is graph.figure
    # The shared result layout (core.figure_layout) caps line widths and sizes
    # the figure to its card, so check emphasis rather than absolute widths.
    assert corrected_trace.line.width > raw_trace.line.width
    assert raw_trace.opacity <= 0.22
    assert graph.figure.layout.height is None
    assert graph.figure.layout.yaxis.range is not None
    assert graph.figure.layout.shapes in ((), None)


def test_build_figure_handles_missing_primary_signal(monkeypatch):
    mod = _import_dta_page()
    import dash_app.api_client as api_client

    monkeypatch.setattr(
        api_client,
        "analysis_state_curves",
        lambda _project_id, _analysis_type, _dataset_key: {
            "temperature": [100.0, 150.0, 200.0],
            "raw_signal": [0.0, 1.0],
            "smoothed": [],
            "baseline": [0.1, 0.1, 0.1],
            "corrected": [],
        },
    )

    result = mod._build_figure(
        "proj-1",
        "dataset-1",
        "Synthetic DTA Run",
        [{"direction": "exo", "peak_temperature": 150.0}],
        "light",
    )

    assert isinstance(result, html.P)
    assert "No processed DTA signal is available" in str(result)


def test_build_dta_go_figure_uses_detected_temperature_unit(monkeypatch):
    mod = _import_dta_page()
    import dash_app.api_client as api_client

    monkeypatch.setattr(
        api_client,
        "analysis_state_curves",
        lambda _project_id, _analysis_type, _dataset_key: {
            "temperature": [300.0, 320.0, 340.0, 360.0],
            "raw_signal": [0.0, 1.2, -0.3, 0.6],
            "smoothed": [0.1, 1.0, -0.1, 0.5],
            "baseline": [0.05, 0.05, 0.05, 0.05],
            "corrected": [0.05, 0.95, -0.15, 0.45],
            "x_unit": "K",
            "y_unit": "uV",
        },
    )

    fig = mod._build_dta_go_figure(
        "proj-1",
        "dataset-1",
        "Synthetic DTA Run",
        [{"direction": "exo", "peak_temperature": 320.0}],
        "light",
        view_mode="result",
    )
    assert fig is not None
    assert fig.layout.xaxis.title.text == "Temperature (K)"
    assert fig.layout.yaxis.title.text == "ΔT (µV)"


def test_build_dta_go_figure_invalid_mode_falls_back_to_result(monkeypatch):
    mod = _import_dta_page()
    import dash_app.api_client as api_client

    monkeypatch.setattr(
        api_client,
        "analysis_state_curves",
        lambda _project_id, _analysis_type, _dataset_key: {
            "temperature": [100.0, 150.0, 200.0, 250.0],
            "raw_signal": [0.0, 1.2, -0.3, 0.6],
            "smoothed": [0.1, 1.0, -0.1, 0.5],
            "baseline": [0.05, 0.05, 0.05, 0.05],
            "corrected": [0.05, 0.95, -0.15, 0.45],
        },
    )

    peak_rows = [
        {
            "direction": "exo",
            "peak_temperature": 150.0,
            "onset_temperature": 140.0,
            "endset_temperature": 165.0,
            "area": 2.5,
            "height": 0.8,
        }
    ]
    invalid_fig = mod._build_dta_go_figure(
        "proj-1",
        "dataset-1",
        "Synthetic DTA Run",
        peak_rows,
        "light",
        view_mode="nonsense",
    )
    result_fig = mod._build_dta_go_figure(
        "proj-1",
        "dataset-1",
        "Synthetic DTA Run",
        peak_rows,
        "light",
        view_mode="result",
    )

    assert invalid_fig is not None
    assert result_fig is not None
    invalid_data = invalid_fig.to_plotly_json()["data"]
    result_data = result_fig.to_plotly_json()["data"]
    assert len(invalid_data) == len(result_data)
    assert [trace["name"] for trace in invalid_data] == [trace["name"] for trace in result_data]
    assert invalid_fig.to_plotly_json() == result_fig.to_plotly_json()


# ---------------------------------------------------------------------------
# Template descriptions
# ---------------------------------------------------------------------------

def test_template_descriptions_cover_all_templates():
    mod = _import_dta_page()

    for t in mod._DTA_WORKFLOW_TEMPLATES:
        assert t["id"] in mod._TEMPLATE_DESCRIPTIONS, f"Missing description for {t['id']}"


# ---------------------------------------------------------------------------
# Integration: DTA page with Dash server
# ---------------------------------------------------------------------------


def test_dta_analysis_state_curves_sorted_temperature():
    """Verify DTA analysis-state curves return sorted temperature axis."""
    import base64

    from fastapi.testclient import TestClient
    from synthetic_samples import sample_for
    from dash_app.server import create_combined_app

    app = create_combined_app()
    client = TestClient(app)

    workspace = client.post("/workspace/new")
    project_id = workspace.json()["project_id"]

    sample_path, _ = sample_for("DSC")
    payload = base64.b64encode(sample_path.read_bytes()).decode("ascii")

    imported = client.post(
        "/dataset/import",
        json={
            "project_id": project_id,
            "file_name": sample_path.name,
            "file_base64": payload,
            "data_type": "DTA",
        },
    )
    dataset_key = imported.json()["dataset"]["key"]

    client.post(
        "/analysis/run",
        json={
            "project_id": project_id,
            "dataset_key": dataset_key,
            "analysis_type": "DTA",
            "workflow_template_id": "dta.general",
        },
    )

    curves = client.get(f"/workspace/{project_id}/analysis-state/DTA/{dataset_key}").json()
    temps = curves["temperature"]
    assert temps == sorted(temps)


# ---------------------------------------------------------------------------
# Phase 1: smoothing draft / undo / redo / reset helpers
# ---------------------------------------------------------------------------


def test_normalize_smoothing_values_enforces_odd_window_and_bounds():
    mod = _import_dta_page()

    savgol = mod._normalize_smoothing_values("savgol", window_length=12, polyorder=3, sigma=None)
    assert savgol == {"method": "savgol", "window_length": 13, "polyorder": 3}

    mov_avg = mod._normalize_smoothing_values("moving_average", window_length=8, polyorder=None, sigma=None)
    assert mov_avg == {"method": "moving_average", "window_length": 9}

    gauss = mod._normalize_smoothing_values("gaussian", window_length=None, polyorder=None, sigma=1.5)
    assert gauss == {"method": "gaussian", "sigma": 1.5}

    # Unknown method falls back to savgol defaults (sanitizes bad input)
    fallback = mod._normalize_smoothing_values("exotic", window_length=15, polyorder=3, sigma=None)
    assert fallback == {"method": "savgol", "window_length": 15, "polyorder": 3}


def test_apply_draft_section_does_not_mutate_input():
    mod = _import_dta_page()

    base = mod._default_processing_draft()
    next_draft = mod._apply_draft_section(
        base, "smoothing", {"method": "gaussian", "sigma": 3.5}
    )

    assert base["smoothing"]["method"] == "savgol"  # unchanged
    assert next_draft["smoothing"] == {"method": "gaussian", "sigma": 3.5}


def test_undo_redo_cycle_restores_previous_and_future_drafts():
    mod = _import_dta_page()

    draft0 = mod._default_processing_draft()
    draft1 = mod._apply_draft_section(
        draft0, "smoothing", {"method": "savgol", "window_length": 21, "polyorder": 3}
    )
    undo_stack = mod._push_undo([], draft0)

    # Undo brings draft0 back and pushes draft1 onto redo
    restored, undo_after, redo_after = mod._do_undo(draft1, undo_stack, [])
    assert restored == draft0
    assert undo_after == []
    assert redo_after == [draft1]

    # Redo restores draft1 and pushes draft0 back onto undo
    reapplied, undo_next, redo_next = mod._do_redo(restored, undo_after, redo_after)
    assert reapplied == draft1
    assert undo_next == [draft0]
    assert redo_next == []


def test_undo_on_empty_stack_is_noop():
    mod = _import_dta_page()

    draft = mod._default_processing_draft()
    restored, undo_after, redo_after = mod._do_undo(draft, [], [])
    assert restored == draft
    assert undo_after == []
    assert redo_after == []


def test_reset_restores_defaults_and_pushes_current_to_undo():
    mod = _import_dta_page()

    defaults = mod._default_processing_draft()
    draft = mod._apply_draft_section(
        defaults, "smoothing", {"method": "gaussian", "sigma": 4.0}
    )

    next_draft, next_undo, next_redo = mod._do_reset(draft, [], [{"stale": True}], defaults)
    assert next_draft == defaults
    assert next_undo == [draft]
    # Reset clears redo stack even when previously populated
    assert next_redo == []

    # Reset when already at defaults is a no-op (does not push to undo)
    same_draft, same_undo, same_redo = mod._do_reset(defaults, [], [], defaults)
    assert same_draft == defaults
    assert same_undo == []
    assert same_redo == []


def test_smoothing_overrides_from_draft_returns_only_smoothing_section():
    mod = _import_dta_page()

    assert mod._smoothing_overrides_from_draft(None) == {}
    assert mod._smoothing_overrides_from_draft({}) == {}
    overrides = mod._smoothing_overrides_from_draft(
        {"smoothing": {"method": "savgol", "window_length": 21, "polyorder": 3}, "other": {}}
    )
    assert overrides == {"smoothing": {"method": "savgol", "window_length": 21, "polyorder": 3}}


# ---------------------------------------------------------------------------
# Phase 1: backend override propagation via /analysis/run
# ---------------------------------------------------------------------------

def test_dta_analysis_run_honors_smoothing_overrides():
    """Per-step overrides must win over template defaults in persisted processing."""
    import base64

    from fastapi.testclient import TestClient
    from synthetic_samples import sample_for
    from dash_app.server import create_combined_app

    app = create_combined_app()
    client = TestClient(app)

    workspace = client.post("/workspace/new")
    project_id = workspace.json()["project_id"]

    sample_path, _ = sample_for("DSC")
    payload = base64.b64encode(sample_path.read_bytes()).decode("ascii")

    imported = client.post(
        "/dataset/import",
        json={
            "project_id": project_id,
            "file_name": sample_path.name,
            "file_base64": payload,
            "data_type": "DTA",
        },
    )
    dataset_key = imported.json()["dataset"]["key"]

    run_response = client.post(
        "/analysis/run",
        json={
            "project_id": project_id,
            "dataset_key": dataset_key,
            "analysis_type": "DTA",
            "workflow_template_id": "dta.general",
            "processing_overrides": {
                "smoothing": {"method": "savgol", "window_length": 21, "polyorder": 3},
            },
        },
    )
    assert run_response.status_code == 200, run_response.text
    run_payload = run_response.json()
    assert run_payload["execution_status"] == "saved"
    result_id = run_payload["result_id"]

    detail = client.get(f"/workspace/{project_id}/results/{result_id}").json()
    smoothing = (detail.get("processing") or {}).get("signal_pipeline", {}).get("smoothing", {})
    assert smoothing.get("window_length") == 21
    assert smoothing.get("method") == "savgol"


def test_dta_analysis_run_rejects_unsupported_override_section():
    """Unknown processing sections for DTA must return a 400."""
    import base64

    from fastapi.testclient import TestClient
    from synthetic_samples import sample_for
    from dash_app.server import create_combined_app

    app = create_combined_app()
    client = TestClient(app)

    workspace = client.post("/workspace/new")
    project_id = workspace.json()["project_id"]

    sample_path, _ = sample_for("DSC")
    payload = base64.b64encode(sample_path.read_bytes()).decode("ascii")

    imported = client.post(
        "/dataset/import",
        json={
            "project_id": project_id,
            "file_name": sample_path.name,
            "file_base64": payload,
            "data_type": "DTA",
        },
    )
    dataset_key = imported.json()["dataset"]["key"]

    run_response = client.post(
        "/analysis/run",
        json={
            "project_id": project_id,
            "dataset_key": dataset_key,
            "analysis_type": "DTA",
            "workflow_template_id": "dta.general",
            # normalization is NOT a DTA pipeline section
            "processing_overrides": {"normalization": {"method": "vector"}},
        },
    )
    assert run_response.status_code == 400, run_response.text


def test_dta_api_client_forwards_processing_overrides(monkeypatch):
    """dash_app.api_client.analysis_run must forward processing_overrides in the POST body."""
    import dash_app.api_client as api_client

    captured: dict = {}

    class _FakeResponse:
        status_code = 200

        def json(self):
            return {"execution_status": "saved", "result_id": "dta_fake"}

        def raise_for_status(self):
            return None

    class _FakeClient:
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

        def post(self, url, json=None):  # noqa: A002 - match httpx signature
            captured["url"] = url
            captured["json"] = json
            return _FakeResponse()

    monkeypatch.setattr(api_client, "_client", lambda: _FakeClient())
    monkeypatch.setattr(api_client, "_raise_with_detail", lambda _r: None)

    result = api_client.analysis_run(
        project_id="proj-1",
        dataset_key="ds-1",
        analysis_type="DTA",
        workflow_template_id="dta.general",
        processing_overrides={"smoothing": {"method": "savgol", "window_length": 21, "polyorder": 3}},
    )
    assert result == {"execution_status": "saved", "result_id": "dta_fake"}
    assert captured["url"] == "/analysis/run"
    assert captured["json"]["processing_overrides"] == {
        "smoothing": {"method": "savgol", "window_length": 21, "polyorder": 3}
    }


# ---------------------------------------------------------------------------
# Phase 2a: baseline + peak-detection draft helpers + layout + backend parity
# ---------------------------------------------------------------------------


def test_normalize_baseline_values_gates_asls_params():
    mod = _import_dta_page()

    asls = mod._normalize_baseline_values("asls", lam=50000, p=0.02)
    assert asls == {"method": "asls", "lam": 50000.0, "p": 0.02}

    airpls = mod._normalize_baseline_values("airpls", lam=75000, p=0.02)
    assert airpls == {"method": "airpls", "lam": 75000.0}

    modpoly = mod._normalize_baseline_values("modpoly", lam=None, p=None, poly_order=7)
    assert modpoly == {"method": "modpoly", "poly_order": 7}

    imodpoly = mod._normalize_baseline_values("imodpoly", lam=None, p=None, poly_order=5)
    assert imodpoly == {"method": "imodpoly", "poly_order": 5}

    snip = mod._normalize_baseline_values("snip", lam=None, p=None, poly_order=None, max_half_window=33)
    assert snip == {"method": "snip", "max_half_window": 33}

    spline = mod._normalize_baseline_values("spline", lam=None, p=None, poly_order=None, max_half_window=None, n_anchors=8)
    assert spline == {"method": "spline", "n_anchors": 8}

    linear = mod._normalize_baseline_values("linear", lam=123, p=0.5)
    assert linear == {"method": "linear"}

    rubber = mod._normalize_baseline_values("rubberband", lam=None, p=None)
    assert rubber == {"method": "rubberband"}

    fallback = mod._normalize_baseline_values("exotic", lam=None, p=None)
    assert fallback == {"method": "std_distribution"}

    clamped = mod._normalize_baseline_values("asls", lam=-5, p=1.5)
    assert clamped["method"] == "asls"
    assert clamped["lam"] == 1e-3
    assert clamped["p"] == 0.5


def test_apply_and_sync_dta_baseline_controls_cover_extended_methods():
    mod = _import_dta_page()

    updated, undo, redo = mod.apply_baseline(
        1,
        "snip",
        None,
        None,
        None,
        28,
        None,
        mod._default_processing_draft(),
        [],
    )

    assert updated["baseline"] == {"method": "snip", "max_half_window": 28}
    assert len(undo) == 1
    assert redo == []

    synced = mod.sync_baseline_controls(
        {"baseline": {"method": "spline", "n_anchors": 9}},
        "en",
    )
    assert synced == ("spline", 1e6, 0.01, 6, 40, 9, "Applied: Spline - anchors=9")


def test_normalize_peak_detection_values_coerces_inputs():
    mod = _import_dta_page()

    defaults = mod._normalize_peak_detection_values(True, True, 0.0, 1)
    assert defaults == {
        "detect_endothermic": True,
        "detect_exothermic": True,
        "prominence": 0.0,
        "distance": 1,
    }

    tuned = mod._normalize_peak_detection_values(False, True, "0.05", "5")
    assert tuned == {
        "detect_endothermic": False,
        "detect_exothermic": True,
        "prominence": 0.05,
        "distance": 5,
    }

    clamped = mod._normalize_peak_detection_values(None, None, -1.0, 0)
    assert clamped == {
        "detect_endothermic": True,
        "detect_exothermic": True,
        "prominence": 0.0,
        "distance": 1,
    }


def test_baseline_and_peak_overrides_extractors_return_only_their_sections():
    mod = _import_dta_page()

    assert mod._baseline_overrides_from_draft(None) == {}
    assert mod._baseline_overrides_from_draft({"smoothing": {}}) == {}
    baseline = mod._baseline_overrides_from_draft(
        {"baseline": {"method": "linear"}, "other": {}}
    )
    assert baseline == {"baseline": {"method": "linear"}}

    assert mod._peak_detection_overrides_from_draft(None) == {}
    assert mod._peak_detection_overrides_from_draft({"baseline": {}}) == {}
    peaks = mod._peak_detection_overrides_from_draft(
        {"peak_detection": {"prominence": 0.05, "distance": 5}}
    )
    assert peaks == {"peak_detection": {"prominence": 0.05, "distance": 5}}


def test_overrides_from_draft_unions_all_sections():
    mod = _import_dta_page()

    assert mod._overrides_from_draft(None) == {}
    assert mod._overrides_from_draft({"unrelated": {"x": 1}}) == {}

    draft = {
        "smoothing": {"method": "savgol", "window_length": 21, "polyorder": 3},
        "baseline": {"method": "linear"},
        "peak_detection": {"prominence": 0.02, "distance": 4},
        "junk": {"ignored": True},
    }
    combined = mod._overrides_from_draft(draft)
    assert combined == {
        "smoothing": {"method": "savgol", "window_length": 21, "polyorder": 3},
        "baseline": {"method": "linear"},
        "peak_detection": {"prominence": 0.02, "distance": 4},
    }
    # Returned dict must be an independent deep copy
    combined["smoothing"]["window_length"] = 99
    assert draft["smoothing"]["window_length"] == 21


def test_dta_analysis_run_honors_baseline_and_peak_overrides():
    """Baseline + peak_detection overrides must reach persisted processing for DTA."""
    import base64

    from fastapi.testclient import TestClient
    from synthetic_samples import sample_for
    from dash_app.server import create_combined_app

    app = create_combined_app()
    client = TestClient(app)

    workspace = client.post("/workspace/new")
    project_id = workspace.json()["project_id"]

    sample_path, _ = sample_for("DSC")
    payload = base64.b64encode(sample_path.read_bytes()).decode("ascii")

    imported = client.post(
        "/dataset/import",
        json={
            "project_id": project_id,
            "file_name": sample_path.name,
            "file_base64": payload,
            "data_type": "DTA",
        },
    )
    dataset_key = imported.json()["dataset"]["key"]

    run_response = client.post(
        "/analysis/run",
        json={
            "project_id": project_id,
            "dataset_key": dataset_key,
            "analysis_type": "DTA",
            "workflow_template_id": "dta.general",
            "processing_overrides": {
                "baseline": {"method": "linear"},
                "peak_detection": {
                    "detect_endothermic": True,
                    "detect_exothermic": True,
                    "prominence": 0.01,
                    "distance": 5,
                },
            },
        },
    )
    assert run_response.status_code == 200, run_response.text
    run_payload = run_response.json()
    assert run_payload["execution_status"] == "saved"
    result_id = run_payload["result_id"]

    detail = client.get(f"/workspace/{project_id}/results/{result_id}").json()
    processing = detail.get("processing") or {}
    baseline = processing.get("signal_pipeline", {}).get("baseline", {})
    peaks = processing.get("analysis_steps", {}).get("peak_detection", {})
    assert baseline.get("method") == "linear"
    assert peaks.get("prominence") == 0.01
    assert peaks.get("distance") == 5


# ---------------------------------------------------------------------------
# Phase 2b: literature compare panel + figure capture for Report Center
# ---------------------------------------------------------------------------


def test_dta_api_client_literature_compare_forwards_payload(monkeypatch):
    """api_client.literature_compare must POST to the per-result endpoint with options."""
    import dash_app.api_client as api_client

    captured: dict = {}

    class _FakeResponse:
        status_code = 200

        def json(self):
            return {
                "project_id": "proj-42",
                "result_id": "dta_1",
                "literature_context": {"count": 1},
                "literature_claims": [{"statement": "T_peak ~ 350 C", "source": "doi:1"}],
                "literature_comparisons": [],
                "citations": [],
            }

        def raise_for_status(self):
            return None

    class _FakeClient:
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

        def post(self, url, json=None):  # noqa: A002 - match httpx signature
            captured["url"] = url
            captured["json"] = json
            return _FakeResponse()

    monkeypatch.setattr(api_client, "_client", lambda: _FakeClient())
    monkeypatch.setattr(api_client, "_raise_with_detail", lambda _r: None)

    result = api_client.literature_compare(
        "proj-42",
        "dta_1",
        max_claims=5,
        persist=True,
        provider_ids=["openalex_like_provider"],
        filters={"min_year": 2000},
        user_documents=[{"title": "local note"}],
    )
    assert captured["url"] == "/workspace/proj-42/results/dta_1/literature/compare"
    assert captured["json"] == {
        "max_claims": 5,
        "persist": True,
        "provider_ids": ["openalex_like_provider"],
        "filters": {"min_year": 2000},
        "user_documents": [{"title": "local note"}],
    }
    assert result["literature_claims"][0]["statement"] == "T_peak ~ 350 C"


def test_dta_api_client_register_result_figure_forwards_base64(monkeypatch):
    """api_client.register_result_figure must POST base64-encoded PNG bytes."""
    import base64 as _b64

    import dash_app.api_client as api_client

    captured: dict = {}

    class _FakeResponse:
        status_code = 200

        def json(self):
            return {
                "project_id": "proj-7",
                "result_id": "dta_x",
                "figure_key": "DTA Analysis - ds-1",
                "figure_keys": ["DTA Analysis - ds-1"],
            }

        def raise_for_status(self):
            return None

    class _FakeClient:
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

        def post(self, url, json=None):  # noqa: A002 - match httpx signature
            captured["url"] = url
            captured["json"] = json
            return _FakeResponse()

    monkeypatch.setattr(api_client, "_client", lambda: _FakeClient())
    monkeypatch.setattr(api_client, "_raise_with_detail", lambda _r: None)

    png_bytes = b"\x89PNG\r\n\x1a\nFAKE"
    result = api_client.register_result_figure(
        "proj-7",
        "dta_x",
        png_bytes,
        label="DTA Analysis - ds-1",
        replace=True,
    )
    assert captured["url"] == "/workspace/proj-7/results/dta_x/figure"
    body = captured["json"]
    assert body["figure_label"] == "DTA Analysis - ds-1"
    assert body["replace"] is True
    assert _b64.b64decode(body["figure_png_base64"].encode("ascii")) == png_bytes
    assert result["figure_key"] == "DTA Analysis - ds-1"


def test_backend_register_figure_writes_state_and_artifacts():
    """POST /workspace/{pid}/results/{rid}/figure registers PNG + updates figure_keys."""
    import base64 as _b64

    from fastapi.testclient import TestClient
    from synthetic_samples import sample_for
    from dash_app.server import create_combined_app

    app = create_combined_app()
    client = TestClient(app)

    project_id = client.post("/workspace/new").json()["project_id"]
    sample_path, _ = sample_for("DSC")
    payload = _b64.b64encode(sample_path.read_bytes()).decode("ascii")
    imported = client.post(
        "/dataset/import",
        json={
            "project_id": project_id,
            "file_name": sample_path.name,
            "file_base64": payload,
            "data_type": "DTA",
        },
    )
    dataset_key = imported.json()["dataset"]["key"]
    run = client.post(
        "/analysis/run",
        json={
            "project_id": project_id,
            "dataset_key": dataset_key,
            "analysis_type": "DTA",
            "workflow_template_id": "dta.general",
        },
    ).json()
    result_id = run["result_id"]
    assert result_id

    png = b"\x89PNG\r\n\x1a\nFIG-BYTES"
    register = client.post(
        f"/workspace/{project_id}/results/{result_id}/figure",
        json={
            "figure_png_base64": _b64.b64encode(png).decode("ascii"),
            "figure_label": f"DTA Analysis - {dataset_key}",
            "replace": True,
        },
    )
    assert register.status_code == 200, register.text
    body = register.json()
    assert body["figure_key"] == f"DTA Analysis - {dataset_key}"
    assert body["figure_keys"] == [f"DTA Analysis - {dataset_key}"]

    import io
    import json
    import zipfile

    archive_b64 = client.post("/project/save", json={"project_id": project_id}).json()["archive_base64"]
    archive_bytes = _b64.b64decode(archive_b64.encode("ascii"))
    with zipfile.ZipFile(io.BytesIO(archive_bytes), "r") as archive:
        persisted_results = json.loads(archive.read("results.json").decode("utf-8"))
    artifacts = persisted_results[result_id]["artifacts"]
    assert artifacts["figure_keys"] == [f"DTA Analysis - {dataset_key}"]
    assert artifacts["report_figure_key"] == f"DTA Analysis - {dataset_key}"

    summary = client.get(f"/workspace/{project_id}").json()
    assert summary["summary"]["figure_count"] == 1

    # Re-register same label without replace → 409 conflict.
    conflict = client.post(
        f"/workspace/{project_id}/results/{result_id}/figure",
        json={
            "figure_png_base64": _b64.b64encode(png).decode("ascii"),
            "figure_label": f"DTA Analysis - {dataset_key}",
        },
    )
    assert conflict.status_code == 409, conflict.text

    # Re-register with replace=True → 200 and key still dedup'd.
    replace = client.post(
        f"/workspace/{project_id}/results/{result_id}/figure",
        json={
            "figure_png_base64": _b64.b64encode(b"NEW-BYTES").decode("ascii"),
            "figure_label": f"DTA Analysis - {dataset_key}",
            "replace": True,
        },
    )
    assert replace.status_code == 200, replace.text
    assert replace.json()["figure_keys"] == [f"DTA Analysis - {dataset_key}"]


def test_backend_register_figure_rejects_invalid_inputs():
    """Unknown result_id → 404; empty label → 400; bad base64 → 400."""
    import base64 as _b64

    from fastapi.testclient import TestClient
    from synthetic_samples import sample_for
    from dash_app.server import create_combined_app

    client = TestClient(create_combined_app())
    project_id = client.post("/workspace/new").json()["project_id"]

    unknown = client.post(
        f"/workspace/{project_id}/results/does-not-exist/figure",
        json={"figure_png_base64": "aGVsbG8=", "figure_label": "label"},
    )
    assert unknown.status_code == 404, unknown.text

    # Build a valid saved result to exercise 400 paths against a real rid.
    sample_path, _ = sample_for("DSC")
    payload = _b64.b64encode(sample_path.read_bytes()).decode("ascii")
    imported = client.post(
        "/dataset/import",
        json={
            "project_id": project_id,
            "file_name": sample_path.name,
            "file_base64": payload,
            "data_type": "DTA",
        },
    )
    dataset_key = imported.json()["dataset"]["key"]
    run = client.post(
        "/analysis/run",
        json={
            "project_id": project_id,
            "dataset_key": dataset_key,
            "analysis_type": "DTA",
            "workflow_template_id": "dta.general",
        },
    ).json()
    result_id = run["result_id"]

    empty_label = client.post(
        f"/workspace/{project_id}/results/{result_id}/figure",
        json={"figure_png_base64": "aGVsbG8=", "figure_label": "   "},
    )
    assert empty_label.status_code == 400, empty_label.text

    bad_b64 = client.post(
        f"/workspace/{project_id}/results/{result_id}/figure",
        json={"figure_png_base64": "!!!not-base64!!!", "figure_label": "label"},
    )
    assert bad_b64.status_code == 400, bad_b64.text


def test_capture_dta_figure_posts_png_once_per_result(monkeypatch):
    """capture_dta_figure renders PNG and calls register_result_figure once."""
    mod = _import_dta_page()
    import dash_app.api_client as api_client

    detail_payload = {
        "result": {"dataset_key": "ds-xyz", "artifacts": {}},
        "summary": {"sample_name": "Synthetic DTA"},
        "rows": [{"direction": "exo", "peak_temperature": 150.0}],
    }
    dataset_payload = {"dataset": {"sample_name": "Synthetic DTA"}}
    curves_payload = {
        "temperature": [100.0, 150.0, 200.0, 250.0],
        "raw_signal": [0.0, 1.2, -0.3, 0.6],
        "smoothed": [0.1, 1.0, -0.1, 0.5],
        "baseline": [0.05, 0.05, 0.05, 0.05],
        "corrected": [0.05, 0.95, -0.15, 0.45],
    }

    register_calls: list[dict] = []

    monkeypatch.setattr(
        api_client,
        "workspace_result_detail",
        lambda *_a, **_k: detail_payload,
    )
    monkeypatch.setattr(
        api_client,
        "workspace_dataset_detail",
        lambda *_a, **_k: dataset_payload,
    )
    monkeypatch.setattr(
        api_client,
        "analysis_state_curves",
        lambda *_a, **_k: curves_payload,
    )
    monkeypatch.setattr(
        api_client,
        "register_result_figure",
        lambda pid, rid, png_bytes, *, label, replace=False, theme_variants=None: register_calls.append(
            {"pid": pid, "rid": rid, "bytes": bytes(png_bytes), "label": label, "replace": replace,
             "theme_variants": theme_variants}
        )
        or {"figure_key": label, "figure_keys": [label]},
    )

    # The stub draws the figure's own background, so each PNG names the theme it was built for.
    monkeypatch.setattr(
        mod,
        "render_plotly_figure_png",
        lambda fig, **_k: (f"PNG:{str(fig.layout.paper_bgcolor).upper()}".encode(), None),
    )

    captured_first = mod.capture_dta_figure("dta_fake_id", "proj-1", {}, "light", "en")
    assert captured_first["dta_fake_id"]["status"] == "ok"
    assert captured_first["dta_fake_id"]["label"] == "DTA Analysis - ds-xyz"
    assert len(register_calls) == 1
    call = register_calls[0]
    assert call["pid"] == "proj-1"
    assert call["rid"] == "dta_fake_id"
    assert call["label"] == "DTA Analysis - ds-xyz"
    assert call["bytes"] == b"PNG:#FFFFFF"
    assert call["replace"] is True
    # The report picks its figure theme, so the dark drawing is stored with the light one.
    assert call["theme_variants"] == {"dark": b"PNG:#1A1917"}

    import dash as _dash

    with pytest.raises(_dash.exceptions.PreventUpdate):
        mod.capture_dta_figure("dta_fake_id", "proj-1", captured_first, "light", "en")
    assert len(register_calls) == 1


def test_capture_dta_figure_degrades_when_kaleido_missing(monkeypatch):
    """If figure rendering fails, capture must record the failure without calling register."""
    mod = _import_dta_page()
    import dash_app.api_client as api_client

    monkeypatch.setattr(
        api_client,
        "workspace_result_detail",
        lambda *_a, **_k: {"result": {"dataset_key": "ds-q"}, "summary": {}, "rows": []},
    )
    monkeypatch.setattr(api_client, "workspace_dataset_detail", lambda *_a, **_k: {})
    monkeypatch.setattr(
        api_client,
        "analysis_state_curves",
        lambda *_a, **_k: {
            "temperature": [1.0, 2.0, 3.0],
            "raw_signal": [0.0, 1.0, 0.0],
            "smoothed": [],
            "baseline": [],
            "corrected": [0.0, 1.0, 0.0],
        },
    )

    register_calls: list[dict] = []
    monkeypatch.setattr(
        api_client,
        "register_result_figure",
        lambda *_a, **_k: register_calls.append(_k) or {},
    )

    monkeypatch.setattr(mod, "render_plotly_figure_png", lambda *_a, **_k: (None, "kaleido missing"))

    result = mod.capture_dta_figure("dta_q", "proj-1", {}, "light", "en")
    assert result["dta_q"]["status"] == "skipped"
    assert register_calls == []


def test_compare_dta_literature_renders_claims_and_citations(monkeypatch):
    """Compare click must call api_client.literature_compare and render claims + citations."""
    mod = _import_dta_page()
    import dash_app.api_client as api_client

    payload = {
        "literature_claims": [
            {"statement": "Onset around 350 C", "source": "doi:aaa"},
        ],
        "literature_comparisons": [
            {"summary": "Within 5 C of reference", "provider": "openalex_like_provider"},
        ],
        "citations": [{"title": "Ref Paper", "doi": "doi:aaa"}],
    }
    captured: dict = {}

    def _fake(project_id, result_id, *, max_claims, persist, **_extra):
        captured["args"] = (project_id, result_id, max_claims, persist)
        return payload

    monkeypatch.setattr(api_client, "literature_compare", _fake)

    children, status = mod.compare_dta_literature(
        1,
        "proj-1",
        "dta_fake",
        3,
        ["persist"],
        "en",
    )
    assert captured["args"] == ("proj-1", "dta_fake", 3, True)
    rendered = str(children)
    assert "Onset around 350 C" in rendered
    assert "Within 5 C of reference" in rendered
    assert "Ref Paper" in rendered
    assert "Generated interpretation claims" in rendered
    assert "Retained literature evidence" in rendered
    status_text = str(status)
    assert "Retained literature evidence was found" in status_text
    assert "Thermal Literature Search Summary" not in rendered


def test_compare_dta_literature_prefers_claim_text(monkeypatch):
    """Claim rows must use claim_text before statement/claim/title/summary."""
    mod = _import_dta_page()
    import dash_app.api_client as api_client

    payload = {
        "literature_claims": [
            {"claim_text": "Peak shift matches reported transition", "statement": ""},
        ],
        "literature_comparisons": [],
        "citations": [],
    }

    monkeypatch.setattr(api_client, "literature_compare", lambda *_a, **_k: payload)

    children, status = mod.compare_dta_literature(
        1,
        "proj-1",
        "dta_fake",
        3,
        [],
        "en",
    )
    rendered = str(children)
    assert "Peak shift matches reported transition" in rendered
    assert "Generated interpretation claims" in rendered
    assert "Interpretation claims were generated, but no retained literature evidence was found." in str(status)


def test_compare_dta_literature_renders_alt_bucket_and_collapsed_technical_details(monkeypatch):
    """Dash should render curated evidence buckets and collapse technical diagnostics."""
    mod = _import_dta_page()
    import dash_app.api_client as api_client

    payload = {
        "literature_context": {
            "query_display_title": "Sample X",
            "query_display_mode": "DTA / thermal events",
            "query_text": "sample x thermal transition",
            "provider_query_status": "completed",
            "source_count": 2,
            "citation_count": 1,
            "low_specificity_retrieval": True,
            "provider_error_message": "Timed out once",
        },
        "literature_claims": [{"claim_text": "Claim text"}],
        "literature_comparisons": [
            {"summary": "Relevant comp", "support_label": "supports", "provider": "p1"},
            {"summary": "Alt comp", "support_label": "contradicts", "provider": "p2"},
        ],
        "citations": [{"title": "Paper A", "doi": "10.1000/test"}],
    }

    monkeypatch.setattr(api_client, "literature_compare", lambda *_a, **_k: payload)
    children, status = mod.compare_dta_literature(1, "proj-1", "dta_fake", 3, [], "en")
    rendered = str(children)
    assert "Generated interpretation claims" in rendered
    assert "Relevant retained references" in rendered
    assert "Alternative or non-validating references" in rendered
    assert "Alt comp" in rendered
    assert "Technical search details" in rendered
    assert "Provider status" in rendered
    assert "Retained literature evidence is limited" in str(status)


def test_compare_dta_literature_no_evidence_block_translates_provider_reason(monkeypatch):
    """When retained evidence is missing, user-facing explanation should be plain language."""
    mod = _import_dta_page()
    import dash_app.api_client as api_client

    payload = {
        "literature_context": {
            "provider_query_status": "not_configured",
            "no_results_reason": "not_configured",
            "source_count": 0,
            "citation_count": 0,
        },
        "literature_claims": [{"claim_text": "Generated claim"}],
        "literature_comparisons": [],
        "citations": [],
    }
    monkeypatch.setattr(api_client, "literature_compare", lambda *_a, **_k: payload)

    children, status = mod.compare_dta_literature(1, "proj-1", "dta_fake", 3, [], "en")
    rendered = str(children)
    assert "No retained literature evidence" in rendered
    assert "Live literature search is not configured in this environment." in rendered
    assert "Technical search details" in rendered
    assert "Provider status" in rendered
    assert "not_configured" in rendered
    assert "Interpretation claims were generated, but no retained literature evidence was found." in str(status)


def test_compare_dta_literature_blocks_without_result_id():
    mod = _import_dta_page()

    import dash

    # No click yet — PreventUpdate
    with pytest.raises(dash.exceptions.PreventUpdate):
        mod.compare_dta_literature(0, "proj-1", None, 3, [], "en")

    # Clicked but no result id — warning alert returned in status slot
    _children, status = mod.compare_dta_literature(1, "proj-1", None, 3, [], "en")
    assert "Run a DTA analysis first" in str(status)


# ---------------------------------------------------------------------------
# Phase 3a — stepwise dbc.Tabs layout
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Phase 3b — processing preset save/load/delete + DTA preset panel
# ---------------------------------------------------------------------------


def test_api_client_list_analysis_presets_forwards_GET_to_typed_route(monkeypatch):
    from dash_app import api_client

    captured: dict = {}

    class _FakeResponse:
        status_code = 200

        def json(self):
            return {
                "analysis_type": "DTA",
                "count": 2,
                "max_count": 10,
                "presets": [
                    {
                        "analysis_type": "DTA",
                        "preset_name": "alpha",
                        "workflow_template_id": "dta.general",
                        "created_at": "2026-01-01T00:00:00+00:00",
                        "updated_at": "2026-01-01T00:00:00+00:00",
                    }
                ],
            }

        def raise_for_status(self):
            return None

    class _FakeClient:
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

        def get(self, url):
            captured["url"] = url
            return _FakeResponse()

    monkeypatch.setattr(api_client, "_client", lambda: _FakeClient())
    monkeypatch.setattr(api_client, "_raise_with_detail", lambda _r: None)

    result = api_client.list_analysis_presets("DTA")
    assert captured["url"] == "/presets/DTA"
    assert result["count"] == 2
    assert result["presets"][0]["preset_name"] == "alpha"


def test_api_client_save_analysis_preset_forwards_POST_with_payload(monkeypatch):
    from dash_app import api_client

    captured: dict = {}

    class _FakeResponse:
        status_code = 200

        def json(self):
            return {
                "analysis_type": "DTA",
                "preset_name": "beta",
                "workflow_template_id": "dta.general",
                "updated_at": "2026-04-16T00:00:00+00:00",
            }

        def raise_for_status(self):
            return None

    class _FakeClient:
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

        def post(self, url, json=None):  # noqa: A002 - match httpx signature
            captured["url"] = url
            captured["json"] = json
            return _FakeResponse()

    monkeypatch.setattr(api_client, "_client", lambda: _FakeClient())
    monkeypatch.setattr(api_client, "_raise_with_detail", lambda _r: None)

    result = api_client.save_analysis_preset(
        "DTA",
        "beta",
        workflow_template_id="dta.general",
        processing={"smoothing": {"method": "savgol"}},
    )
    assert captured["url"] == "/presets/DTA"
    assert captured["json"] == {
        "preset_name": "beta",
        "workflow_template_id": "dta.general",
        "processing": {"smoothing": {"method": "savgol"}},
    }
    assert result["preset_name"] == "beta"


def test_api_client_load_analysis_preset_forwards_GET_by_name(monkeypatch):
    from dash_app import api_client

    captured: dict = {}

    class _FakeResponse:
        status_code = 200

        def json(self):
            return {
                "analysis_type": "DTA",
                "preset_name": "gamma",
                "workflow_template_id": "dta.thermal_events",
                "processing": {
                    "workflow_template_id": "dta.thermal_events",
                    "smoothing": {"method": "savgol", "window_length": 15, "polyorder": 3},
                },
            }

        def raise_for_status(self):
            return None

    class _FakeClient:
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

        def get(self, url):
            captured["url"] = url
            return _FakeResponse()

    monkeypatch.setattr(api_client, "_client", lambda: _FakeClient())
    monkeypatch.setattr(api_client, "_raise_with_detail", lambda _r: None)

    result = api_client.load_analysis_preset("DTA", "gamma")
    assert captured["url"] == "/presets/DTA/gamma"
    assert result["workflow_template_id"] == "dta.thermal_events"
    assert result["processing"]["smoothing"]["window_length"] == 15


def test_api_client_delete_analysis_preset_forwards_DELETE(monkeypatch):
    from dash_app import api_client

    captured: dict = {}

    class _FakeResponse:
        status_code = 200

        def json(self):
            return {"analysis_type": "DTA", "preset_name": "delta", "deleted": True}

        def raise_for_status(self):
            return None

    class _FakeClient:
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

        def delete(self, url):
            captured["url"] = url
            return _FakeResponse()

    monkeypatch.setattr(api_client, "_client", lambda: _FakeClient())
    monkeypatch.setattr(api_client, "_raise_with_detail", lambda _r: None)

    result = api_client.delete_analysis_preset("DTA", "delta")
    assert captured["url"] == "/presets/DTA/delta"
    assert result["deleted"] is True


def test_apply_dta_preset_pushes_undo_and_updates_draft_and_template(monkeypatch):
    """Apply must push the previous draft onto the undo stack, replay the saved
    sections onto the new draft, and restore the saved workflow template."""
    from dash_app import api_client

    mod = _import_dta_page()

    loaded_payload = {
        "analysis_type": "DTA",
        "preset_name": "my-preset",
        "workflow_template_id": "dta.thermal_events",
        "processing": {
            "workflow_template_id": "dta.thermal_events",
            "smoothing": {"method": "savgol", "window_length": 21, "polyorder": 3},
            "baseline": {"method": "asls", "lam": 2e7, "p": 0.001},
            "peak_detection": {"min_prominence": 0.02, "min_distance_c": 7.0},
        },
    }
    monkeypatch.setattr(
        api_client,
        "load_analysis_preset",
        lambda analysis_type, preset_name: loaded_payload,
    )

    initial_draft = mod._default_processing_draft()
    initial_undo: list = []

    next_draft, next_undo, next_redo, template_output, status, active_tab = mod.apply_dta_preset(
        1,
        "my-preset",
        initial_draft,
        initial_undo,
        "en",
    )

    assert next_draft["smoothing"]["window_length"] == 21
    assert next_draft["baseline"]["lam"] == 2e7
    assert next_draft["peak_detection"]["min_distance_c"] == 7.0
    assert len(next_undo) == 1
    assert next_undo[0] == initial_draft
    assert next_redo == []
    assert template_output == "dta.thermal_events"
    assert "my-preset" in str(status)
    assert active_tab == "dta-tab-run"


def test_apply_dta_preset_ignores_unknown_workflow_template(monkeypatch):
    """If the saved preset carries a template id that is no longer valid the
    callback must keep the current workflow-select value (dash.no_update)."""
    import dash as _dash
    from dash_app import api_client

    mod = _import_dta_page()

    monkeypatch.setattr(
        api_client,
        "load_analysis_preset",
        lambda _t, _n: {
            "workflow_template_id": "dta.deprecated",
            "processing": {"smoothing": {"method": "savgol", "window_length": 11, "polyorder": 3}},
        },
    )

    _draft, _undo, _redo, template_output, _status, tab_out = mod.apply_dta_preset(
        1, "ghost", mod._default_processing_draft(), [], "en"
    )
    assert template_output is _dash.no_update
    # Preset still applied successfully — Phase 4 advances to Run tab.
    assert tab_out == "dta-tab-run"


def test_refresh_dta_preset_options_populates_dropdown_and_caption(monkeypatch):
    from dash_app import api_client

    mod = _import_dta_page()
    monkeypatch.setattr(
        api_client,
        "list_analysis_presets",
        lambda _t: {
            "analysis_type": "DTA",
            "count": 2,
            "max_count": 10,
            "presets": [
                {"preset_name": "alpha", "workflow_template_id": "dta.general"},
                {"preset_name": "beta", "workflow_template_id": "dta.thermal_events"},
            ],
        },
    )

    options, caption = mod.refresh_dta_preset_options(0, "en")
    values = [o["value"] for o in options]
    assert values == ["alpha", "beta"]
    assert "2/10" in caption
    assert "DTA" in caption


def test_refresh_dta_preset_options_reports_backend_error(monkeypatch):
    from dash_app import api_client

    mod = _import_dta_page()

    def _boom(_t):
        raise RuntimeError("offline")

    monkeypatch.setattr(api_client, "list_analysis_presets", _boom)

    options, caption = mod.refresh_dta_preset_options(0, "en")
    assert options == []
    assert "offline" in str(caption)


def test_save_dta_preset_forwards_overrides_and_returns_refresh_bump(monkeypatch):
    """Regression: the save callback must actually execute end-to-end.

    Previously referenced an undefined ``_combined_processing_overrides`` and
    raised ``NameError: name '_combined_processing_overrides' is not defined``
    the moment the Save button was clicked. This test exercises the callback
    body with a mocked ``api_client.save_analysis_preset`` so any similar
    undefined-symbol regression is caught before it ships.
    """
    from dash_app import api_client

    mod = _import_dta_page()
    captured: dict = {}

    def _fake_save(analysis_type, preset_name, *, workflow_template_id, processing):
        captured["analysis_type"] = analysis_type
        captured["preset_name"] = preset_name
        captured["workflow_template_id"] = workflow_template_id
        captured["processing"] = processing
        return {
            "analysis_type": analysis_type,
            "preset_name": preset_name,
            "workflow_template_id": workflow_template_id or "",
            "updated_at": "2026-04-16T00:00:00+00:00",
        }

    monkeypatch.setattr(api_client, "save_analysis_preset", _fake_save)

    draft = mod._default_processing_draft()
    draft["smoothing"] = {"method": "savgol", "window_length": 21, "polyorder": 3}

    next_refresh, cleared_name, status, active_tab = mod.save_dta_preset(
        1,
        "my-preset",
        draft,
        "dta.general",
        3,
        "en",
    )

    assert next_refresh == 4
    assert cleared_name == ""
    assert "my-preset" in str(status)
    assert captured["analysis_type"] == "DTA"
    assert captured["preset_name"] == "my-preset"
    assert captured["workflow_template_id"] == "dta.general"
    assert captured["processing"]["smoothing"]["window_length"] == 21
    assert "baseline" in captured["processing"]
    assert "peak_detection" in captured["processing"]
    assert active_tab == "dta-tab-run"


def test_save_dta_preset_reports_backend_failure_without_bumping_refresh(monkeypatch):
    from dash_app import api_client

    mod = _import_dta_page()

    def _boom(*_a, **_k):
        raise RuntimeError("409 Conflict: limit reached")

    monkeypatch.setattr(api_client, "save_analysis_preset", _boom)

    refresh_out, name_out, status, tab_out = mod.save_dta_preset(
        1,
        "my-preset",
        mod._default_processing_draft(),
        "dta.general",
        2,
        "en",
    )

    import dash as _dash

    assert refresh_out is _dash.no_update
    assert name_out is _dash.no_update
    assert tab_out is _dash.no_update
    assert "409" in str(status) or "limit" in str(status).lower()


def test_delete_dta_preset_bumps_refresh_and_clears_selection(monkeypatch):
    from dash_app import api_client

    mod = _import_dta_page()
    calls: dict = {}

    def _fake_delete(analysis_type, preset_name):
        calls["analysis_type"] = analysis_type
        calls["preset_name"] = preset_name
        return {"analysis_type": analysis_type, "preset_name": preset_name, "deleted": True}

    monkeypatch.setattr(api_client, "delete_analysis_preset", _fake_delete)

    refresh_out, selection_out, status = mod.delete_dta_preset(
        1, "gone", 7, "en"
    )
    assert refresh_out == 8
    assert selection_out is None
    assert "gone" in str(status)
    assert calls["analysis_type"] == "DTA"
    assert calls["preset_name"] == "gone"


# ---------------------------------------------------------------------------
# Phase 3c — richer results summary (dataset metadata parity)
# ---------------------------------------------------------------------------


def test_format_dataset_metadata_value_handles_empty_and_numeric():
    mod = _import_dta_page()

    assert mod._format_dataset_metadata_value(None) is None
    assert mod._format_dataset_metadata_value("  ") is None
    assert mod._format_dataset_metadata_value("DTA_sample.csv") == "DTA_sample.csv"
    assert mod._format_dataset_metadata_value(12.5) == "12.5"
    assert mod._format_dataset_metadata_value(float("nan")) is None


def test_build_dta_dataset_summary_en_shows_all_fields_when_present():
    mod = _import_dta_page()

    dataset_detail = {
        "dataset": {"display_name": "Sample A", "heating_rate": 10.0},
        "metadata": {
            "file_name": "sample_a.csv",
            "sample_name": "Sample A",
            "sample_mass": 12.3,
            "heating_rate": 10.0,
        },
    }
    summary = {"sample_name": "Sample A"}
    result_meta = {"dataset_key": "ds-1"}

    panel = mod._build_dta_dataset_summary(
        dataset_detail, summary, result_meta, loc="en", locale_data="en"
    )
    text = str(panel)

    assert "Analysis Summary" in text
    assert "sample_a.csv" in text
    assert "Sample A" in text
    assert "12.3 mg" in text
    assert "10 °C/min" in text
    assert "ms-meta-value" in text


def test_build_dta_dataset_summary_omits_missing_mass_and_heating_rate():
    mod = _import_dta_page()

    dataset_detail = {
        "dataset": {"display_name": "Sample B"},
        "metadata": {"file_name": "sample_b.csv", "sample_name": "Sample B"},
    }
    panel = mod._build_dta_dataset_summary(
        dataset_detail,
        {"sample_name": "Sample B"},
        {"dataset_key": "ds-2"},
        loc="en",
        locale_data="en",
    )
    text = str(panel)

    assert "sample_b.csv" in text
    assert "Sample B" in text
    # Mass/heating labels must be skipped entirely when unavailable.
    assert "Mass" not in text
    assert "Heating Rate" not in text


def test_build_dta_dataset_summary_falls_back_to_dataset_key():
    mod = _import_dta_page()

    panel = mod._build_dta_dataset_summary(
        {}, {}, {"dataset_key": "orphan-key"}, loc="en", locale_data="en"
    )
    text = str(panel)
    # When metadata is absent, the dataset label must fall back to the key.
    assert "orphan-key" in text


def test_display_result_empty_state_returns_eight_panels():
    """Phase 4 — display_result emits eight panels (dataset summary, metrics,
    quality, raw metadata, figure, peaks, table, processing)."""
    mod = _import_dta_page()

    panels = mod.display_result(None, 0, "light", "en", None)
    assert len(panels) == 8

    summary_text = str(panels[0])
    assert "No results yet" in summary_text


def test_display_result_backend_error_preserves_empty_dataset_summary(monkeypatch):
    """A backend failure must not drop the dataset summary panel — it stays
    with the localized empty message while the error bubbles up on metrics."""
    mod = _import_dta_page()
    from dash_app import api_client

    def _boom(project_id, result_id):
        raise RuntimeError("backend offline")

    monkeypatch.setattr(api_client, "workspace_result_detail", _boom)

    panels = mod.display_result("result-x", 1, "light", "en", "project-1")
    assert len(panels) == 8
    assert "No results yet" in str(panels[0])
    assert "backend offline" in str(panels[1])


def test_render_dta_processing_history_chrome_uses_dta_namespace(monkeypatch):
    mod = _import_dta_page()
    monkeypatch.setattr(mod, "translate_ui", lambda loc, key, **kw: key)
    result = mod.render_dta_processing_history_chrome("en")
    # The DTA _t() wrapper returns fallback when translate_ui returns the key,
    # so outputs are either "dash.analysis.dta.processing.*" keys or fallback
    # strings like "Processing history". Either way they must not reference
    # another modality namespace.
    for output in result:
        assert "dash.analysis.tga." not in output, f"TGA namespace leaked: {output}"
        assert "dash.analysis.dsc." not in output, f"DSC namespace leaked: {output}"
