"""Tests for the DSC Dash analysis page module."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import dash
import dash_bootstrap_components as dbc

# Ensure project root is importable
_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from dash import dcc, html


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


def _import_dsc_page():
    import dash_app.pages.dsc as mod

    return mod


def test_normalize_normalization_values_defaults_to_enabled():
    mod = _import_dsc_page()

    assert mod._normalize_normalization_values(None) == {"enabled": True, "force": False}
    assert mod._normalize_normalization_values(True) == {"enabled": True, "force": False}
    assert mod._normalize_normalization_values(False) == {"enabled": False, "force": False}
    assert mod._normalize_normalization_values("off") == {"enabled": False, "force": False}


def test_normalize_peak_detection_values_sanitizes_direction_and_distance():
    mod = _import_dsc_page()

    normalized = mod._normalize_peak_detection_values("nonsense", prominence=-3, distance=0)
    assert normalized == {"direction": "both", "prominence": None, "distance": None}

    up = mod._normalize_peak_detection_values("up", prominence=0.12, distance=8)
    assert up == {"direction": "up", "prominence": 0.12, "distance": 8}


def test_undo_redo_reset_cycle_for_processing_draft():
    mod = _import_dsc_page()

    defaults = mod._default_processing_draft()
    edited = mod._apply_draft_section(defaults, "smoothing", {"method": "gaussian", "sigma": 3.4})
    undo = mod._push_undo([], defaults)

    restored, undo_after, redo_after = mod._do_undo(edited, undo, [])
    assert restored == defaults
    assert undo_after == []
    assert redo_after == [edited]

    reapplied, undo_next, redo_next = mod._do_redo(restored, undo_after, redo_after)
    assert reapplied == edited
    assert undo_next == [defaults]
    assert redo_next == []

    reset, undo_reset, redo_reset = mod._do_reset(edited, [], [{"stale": True}], defaults)
    assert reset == defaults
    assert undo_reset == [edited]
    assert redo_reset == []


def test_sync_dsc_normalization_from_setup_updates_draft_and_undo():
    mod = _import_dsc_page()
    defaults = mod._default_processing_draft()

    next_draft, undo, redo = mod.sync_dsc_normalization_from_setup(False, False, defaults, [])

    assert next_draft["normalization"] == {"enabled": False, "force": False}
    assert undo == [defaults]
    assert redo == []
    assert mod.sync_normalization_control(next_draft) == (False, False)


def test_overrides_from_draft_includes_all_user_sections():
    mod = _import_dsc_page()

    overrides = mod._overrides_from_draft(
        {
            "smoothing": {"method": "savgol", "window_length": 15, "polyorder": 3},
            "baseline": {"method": "asls", "lam": 1e6, "p": 0.01, "region": [40.0, 200.0]},
            "normalization": {"enabled": False},
            "peak_detection": {"direction": "down", "prominence": 0.02, "distance": 4},
            "glass_transition": {"mode": "auto", "region": [90.0, 180.0]},
            "other": {"ignored": True},
        }
    )

    assert set(overrides.keys()) == {"smoothing", "baseline", "normalization", "peak_detection", "glass_transition", "integration"}
    assert overrides["baseline"]["region"] == [40.0, 200.0]
    assert overrides["normalization"] == {"enabled": False, "force": False}
    assert overrides["integration"] == {"enabled": False, "bounds": None, "snap_to_characterized": False}


def test_normalize_baseline_values_optional_region():
    mod = _import_dsc_page()

    base = mod._normalize_baseline_values("asls", 1e6, 0.01, region_enabled=False, region_min=10, region_max=200)
    assert base["region"] is None

    restricted = mod._normalize_baseline_values("asls", 1e6, 0.01, region_enabled=True, region_min=30.0, region_max=180.0)
    assert restricted["region"] == [30.0, 180.0]


def test_build_derivative_panel_renders_when_dtg_present(monkeypatch):
    mod = _import_dsc_page()
    import dash_app.api_client as api_client

    monkeypatch.setattr(
        api_client,
        "analysis_state_curves",
        lambda _p, _t, _k: {
            "temperature": [100.0, 110.0, 120.0],
            "dtg": [0.01, 0.02, -0.01],
            "has_dtg": True,
        },
    )

    panel = mod._build_derivative_panel("proj", "ds", "light", "en", locale_data="en")
    assert "dsc-derivative-helper" in str(getattr(panel, "className", "") or "")
    assert isinstance(panel.children[2], dcc.Graph)


def test_build_derivative_panel_hidden_without_dtg(monkeypatch):
    mod = _import_dsc_page()
    import dash_app.api_client as api_client

    monkeypatch.setattr(
        api_client,
        "analysis_state_curves",
        lambda _p, _t, _k: {"temperature": [1.0], "dtg": [], "has_dtg": False},
    )

    panel = mod._build_derivative_panel("proj", "ds", "light", "en", locale_data="en")
    assert isinstance(panel, html.Div)
    assert not panel.children


def test_apply_dsc_preset_loads_normalization_from_processing(monkeypatch):
    mod = _import_dsc_page()
    import dash_app.api_client as api_client

    monkeypatch.setattr(
        api_client,
        "load_analysis_preset",
        lambda *_args, **_kwargs: {
            "workflow_template_id": "dsc.general",
            "processing": {
                "signal_pipeline": {
                    "smoothing": {"method": "savgol", "window_length": 17, "polyorder": 3},
                    "baseline": {"method": "asls", "lam": 1e5, "p": 0.02},
                    "normalization": {"enabled": False},
                },
                "analysis_steps": {
                    "peak_detection": {"direction": "up", "prominence": 0.01, "distance": 3},
                    "glass_transition": {"mode": "auto", "region": [95.0, 180.0]},
                },
            },
        },
    )

    defaults = mod._default_processing_draft()
    next_draft, undo, redo, template_value, status, active_tab, loaded_name, snapshot = mod.apply_dsc_preset(
        1,
        "preset-a",
        defaults,
        [],
        "en",
    )

    assert next_draft["normalization"] == {"enabled": False, "force": False}
    assert next_draft["smoothing"]["window_length"] == 17
    assert undo == [defaults]
    assert redo == []
    assert template_value == "dsc.general"
    assert active_tab == "dsc-tab-run"
    assert loaded_name == "preset-a"
    assert snapshot == mod._dsc_ui_snapshot_dict("dsc.general", next_draft)
    assert "preset-a" in status


def test_dsc_preset_dirty_flag_renders_clean_when_snapshot_matches():
    mod = _import_dsc_page()
    draft = mod._default_processing_draft()
    snap = mod._dsc_ui_snapshot_dict("dsc.general", draft)
    flag = mod.render_dsc_preset_dirty_flag(
        "en",
        "dsc.general",
        True,
        False,
        "savgol",
        11,
        3,
        2.0,
        "std_distribution",
        1e6,
        0.01,
        6,
        40,
        6,
        False,
        None,
        None,
        "both",
        0.0,
        1,
        False,
        None,
        None,
        "step",
        False,
        None,
        None,
        False,
        snap,
    )
    assert "text-success" in str(flag)


def test_dsc_preset_dirty_flag_renders_dirty_when_controls_differ():
    mod = _import_dsc_page()
    draft = mod._default_processing_draft()
    snap = mod._dsc_ui_snapshot_dict("dsc.general", draft)
    flag = mod.render_dsc_preset_dirty_flag(
        "en",
        "dsc.general",
        True,
        False,
        "gaussian",
        11,
        3,
        2.0,
        "asls",
        1e6,
        0.01,
        6,
        40,
        6,
        False,
        None,
        None,
        "both",
        0.0,
        1,
        False,
        None,
        None,
        "step",
        False,
        None,
        None,
        False,
        snap,
    )
    assert "text-warning" in str(flag)


def test_dsc_preset_dirty_flag_renders_no_baseline_without_snapshot():
    mod = _import_dsc_page()
    flag = mod.render_dsc_preset_dirty_flag(
        "en",
        "dsc.general",
        True,
        False,
        "savgol",
        11,
        3,
        2.0,
        "asls",
        1e6,
        0.01,
        6,
        40,
        6,
        False,
        None,
        None,
        "both",
        0.0,
        1,
        False,
        None,
        None,
        "step",
        False,
        None,
        None,
        False,
        None,
    )
    assert "text-muted" in str(flag)


def test_build_event_cards_compacts_secondary_events():
    mod = _import_dsc_page()

    rows = [
        {
            "peak_type": "exotherm" if idx % 2 == 0 else "endotherm",
            "peak_temperature": 120.0 + idx * 14.0,
            "onset_temperature": 116.0 + idx * 14.0,
            "endset_temperature": 124.0 + idx * 14.0,
            "area": float(10 - idx),
            "height": float(4 - idx * 0.2),
        }
        for idx in range(6)
    ]

    cards = mod._build_event_cards({"glass_transition_count": 0}, rows, "en")
    cards_html = str(cards)
    assert cards_html.count("Peak ") == 4
    assert "Show 2 additional event(s)" in cards_html


def test_assign_annotation_lanes_is_deterministic_and_stacks_close_labels():
    mod = _import_dsc_page()

    temps = [150.0, 148.0, 152.0, 149.0, 151.0, 230.0]
    lanes_a = mod._assign_annotation_lanes(temps)
    lanes_b = mod._assign_annotation_lanes(temps)

    assert lanes_a == lanes_b
    # Events 1-4 C apart can never share a lane.
    close = [lane for lane, t in zip(lanes_a, temps) if t < 160.0]
    assert sorted(close) == list(range(5))
    # A far-away label falls back to lane 0 (reuses freed space).
    assert lanes_a[temps.index(230.0)] == 0


def test_assign_annotation_lanes_reuses_lane_after_gap():
    mod = _import_dsc_page()

    lanes = mod._assign_annotation_lanes([100.0, 108.0, 140.0])
    assert lanes == [0, 1, 0]


def test_build_figure_stacks_dense_event_labels(monkeypatch):
    """Tg/onset/endset/peak labels a few degrees apart must all be drawn."""
    mod = _import_dsc_page()
    import dash_app.api_client as api_client

    monkeypatch.setattr(
        api_client,
        "analysis_state_curves",
        lambda _p, _t, _k: {
            "temperature": [100.0, 130.0, 148.0, 149.0, 150.0, 151.0, 152.0, 190.0],
            "raw_signal": [0.0, 0.4, 0.8, 0.85, 0.9, 0.85, 0.8, 0.4],
            "smoothed": [0.0, 0.4, 0.8, 0.85, 0.9, 0.85, 0.8, 0.4],
        },
    )

    fig = mod._build_dsc_go_figure(
        "proj-1",
        "dataset-1",
        {"tg_midpoint": 150.0, "tg_onset": 148.0, "tg_endset": 152.0},
        [
            {"peak_type": "exotherm", "peak_temperature": 149.0},
            {"peak_type": "endotherm", "peak_temperature": 151.0},
        ],
        "light",
        "en",
    )

    assert fig is not None
    annotations = [a for a in fig.layout.annotations if (a.text or "").strip()]
    # Nothing is dropped: all five labels render.
    assert len(annotations) == 5
    # No two labels share the exact same anchor + offset -> no collisions.
    positions = {(a.x, a.y, a.yshift) for a in annotations}
    assert len(positions) == 5
    # The close event cluster uses more than one lane.
    assert len({a.yshift for a in annotations}) >= 3


def test_run_dsc_analysis_forwards_draft_overrides_and_refreshes(monkeypatch):
    mod = _import_dsc_page()
    import dash_app.api_client as api_client

    captured: dict = {}

    def _fake_run(**kwargs):
        captured.update(kwargs)
        return {"execution_status": "saved", "result_id": "dsc_r_1"}

    monkeypatch.setattr(api_client, "analysis_run", _fake_run)
    monkeypatch.setattr(mod, "interpret_run_result", lambda *_a, **_k: (html.Div("ok"), True, "dsc_r_1"))

    draft = {
        "smoothing": {"method": "savgol", "window_length": 21, "polyorder": 3},
        "baseline": {"method": "asls", "lam": 1e5, "p": 0.02},
        "normalization": {"enabled": False},
        "peak_detection": {"direction": "both", "prominence": 0.01, "distance": 2},
        "glass_transition": {"mode": "auto", "region": [90.0, 190.0]},
    }

    alert, refresh, latest_result_id, workspace_refresh = mod.run_dsc_analysis(
        1,
        "proj-1",
        "dataset-1",
        "dsc.general",
        4,
        7,
        "en",
        draft,
    )

    assert isinstance(alert, html.Div)
    assert refresh == 5
    assert latest_result_id == "dsc_r_1"
    assert workspace_refresh == 8

    assert captured["project_id"] == "proj-1"
    assert captured["dataset_key"] == "dataset-1"
    assert captured["analysis_type"] == "DSC"
    assert captured["workflow_template_id"] == "dsc.general"
    assert captured["processing_overrides"] == mod._overrides_from_draft(draft)


def test_run_dsc_analysis_returns_danger_alert_on_backend_error(monkeypatch):
    mod = _import_dsc_page()
    import dash_app.api_client as api_client

    monkeypatch.setattr(api_client, "analysis_run", lambda **_kwargs: (_ for _ in ()).throw(RuntimeError("backend down")))

    status, refresh, latest_result_id, workspace_refresh = mod.run_dsc_analysis(
        1,
        "proj-1",
        "dataset-1",
        "dsc.general",
        0,
        0,
        "en",
        mod._default_processing_draft(),
    )

    assert isinstance(status, dbc.Alert)
    assert status.color == "danger"
    assert "backend down" in str(status)
    assert refresh is dash.no_update
    assert latest_result_id is dash.no_update
    assert workspace_refresh is dash.no_update


def test_dsc_manual_figure_actions_use_expected_replace_semantics(monkeypatch):
    import dash_app.api_client as api_client
    import plotly.graph_objects as go

    mod = _import_dsc_page()
    calls: list[dict] = []

    def _fake_register(**kwargs):
        calls.append(dict(kwargs))
        return {"status": "ok", "figure_key": kwargs["label"]}

    monkeypatch.setattr(mod, "register_result_figure_from_layout_children", _fake_register)
    monkeypatch.setattr(api_client, "workspace_result_detail", lambda *_a, **_k: {"result": {"dataset_key": "dsc_ds"}})
    fig_child = html.Div(dcc.Graph(figure=go.Figure(data=[go.Scatter(x=[1], y=[1])])))

    monkeypatch.setattr(mod.dash, "callback_context", SimpleNamespace(triggered_id="dsc-figure-save-snapshot-btn"))
    _status, refresh = mod.dsc_figure_snapshot_or_report_figure(1, 0, "dsc_r", "proj", fig_child, "en", 0)
    assert calls[-1]["replace"] is False
    assert calls[-1]["label"].startswith("DSC Snapshot - dsc_ds - ")
    assert refresh == 1

    monkeypatch.setattr(mod.dash, "callback_context", SimpleNamespace(triggered_id="dsc-figure-use-report-btn"))
    _status, refresh = mod.dsc_figure_snapshot_or_report_figure(1, 1, "dsc_r", "proj", fig_child, "en", 1)
    assert calls[-1]["replace"] is True
    assert calls[-1]["label"] == "DSC Analysis - dsc_ds"
    assert refresh == 2


def test_normalize_peak_detection_values_maps_explicit_zero_to_none():
    mod = _import_dsc_page()
    normalized = mod._normalize_peak_detection_values("both", prominence=0.0, distance=1)
    assert normalized["prominence"] is None
    assert normalized["distance"] is None

    explicit = mod._normalize_peak_detection_values("both", prominence=0.12, distance=8)
    assert explicit["prominence"] == 0.12
    assert explicit["distance"] == 8


def test_literature_compare_status_alert_not_configured_includes_setup_hint():
    from dash_app.components.literature_compare_ui import literature_compare_status_alert

    payload = {
        "literature_claims": [{"claim_text": "Qualitative interpretation"}],
        "literature_comparisons": [],
        "citations": [],
        "literature_context": {
            "provider_query_status": "not_configured",
            "no_results_reason": "not_configured",
        },
    }
    alert = literature_compare_status_alert(payload, "en", i18n_prefix="dash.analysis.dsc.literature")
    alert_html = str(alert)
    assert "MATERIALSCOPE_OPENALEX_EMAIL" in alert_html
    assert "MATERIALSCOPE_LITERATURE_FIXTURE_FALLBACK" in alert_html


def test_raw_metadata_technical_details_label_does_not_leak_i18n_key():
    mod = _import_dsc_page()
    metadata = {
        "sample_name": "Polymer A",
        "import_method": "auto",
    }
    panel = mod._build_dsc_raw_metadata_panel(metadata, "en")
    panel_html = str(panel)
    assert "Technical details" in panel_html
    assert "dash.analysis.dsc.raw_metadata.technical_details" not in panel_html


def test_raw_metadata_technical_details_label_turkish():
    mod = _import_dsc_page()
    metadata = {
        "sample_name": "Polimer A",
        "import_method": "auto",
    }
    panel = mod._build_dsc_raw_metadata_panel(metadata, "tr")
    panel_html = str(panel)
    assert "Teknik detaylar" in panel_html
    assert "dash.analysis.dsc.raw_metadata.technical_details" not in panel_html


def test_render_dsc_processing_history_chrome_uses_dsc_namespace(monkeypatch):
    mod = _import_dsc_page()
    monkeypatch.setattr(mod, "translate_ui", lambda loc, key, **kw: key)
    result = mod.render_dsc_processing_history_chrome("en")
    for output in result:
        assert "dash.analysis.dsc.processing." in output, f"Leaked key: {output}"


def test_build_figure_annotates_pipeline_detected_tg(monkeypatch):
    """Close the smoke-test gap: render a Tg the real pipeline detected.

    Previously the default pipeline returned Tg=0 on the known polymer-like
    fixture, so the Tg annotation path could not be exercised end to end.
    """
    import numpy as np
    import pandas as pd
    from core.batch_runner import execute_batch_template
    from core.data_io import ThermalDataset

    mod = _import_dsc_page()

    temperature = np.linspace(30.0, 300.0, 500)
    rng = np.random.default_rng(101)
    signal = (
        0.0004 * (temperature - 30.0)
        + 0.08 * np.tanh((temperature - 120.0) / 4.0)
        + rng.normal(0.0, 0.0015, len(temperature))
    )
    dataset = ThermalDataset(
        data=pd.DataFrame({"temperature": temperature, "signal": signal}),
        metadata={
            "sample_name": "SyntheticDSC-Tg",
            "sample_mass": 5.0,
            "heating_rate": 10.0,
            "source_data_hash": "synthetic-dsc-tg-hash",
            "raw_signal_convention": "exo_up",
            "canonical_signal_convention": "exo_up",
        },
        data_type="DSC",
        units={"temperature": "degC", "signal": "mW/mg"},
        original_columns={"temperature": "temperature", "signal": "signal"},
        file_path="",
    )
    outcome = execute_batch_template(
        dataset_key="synthetic_dsc_tg",
        dataset=dataset,
        analysis_type="DSC",
        workflow_template_id="dsc.general",
    )
    assert outcome["record"]["summary"]["glass_transition_count"] == 1

    state = outcome["state"]
    import dash_app.api_client as api_client

    monkeypatch.setattr(
        api_client,
        "analysis_state_curves",
        lambda _p, _t, _k: {
            "temperature": state["temperature"],
            "raw_signal": signal.tolist(),
            "smoothed": np.asarray(state["smoothed"]).tolist(),
            "baseline": np.asarray(state["baseline"]).tolist(),
            "corrected": np.asarray(state["corrected"]).tolist(),
        },
    )

    fig = mod._build_dsc_go_figure(
        "proj-1",
        "synthetic_dsc_tg",
        outcome["record"]["summary"],
        outcome["record"]["rows"],
        "light",
        "en",
    )

    assert fig is not None
    texts = [(a.text or "") for a in fig.layout.annotations]
    joined = " | ".join(texts)
    # Tg midpoint, onset and endset must all render; nothing is dropped.
    assert "Tg" in joined
    assert "On " in joined
    assert "End " in joined
    label_annotations = [a for a in fig.layout.annotations if (a.text or "").strip()]
    positions = {(a.x, a.y, a.yshift) for a in label_annotations}
    assert len(positions) == len(label_annotations)
