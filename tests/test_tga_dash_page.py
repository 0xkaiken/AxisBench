"""Tests for the TGA Dash analysis page module."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
import dash
import dash_bootstrap_components as dbc
from dash import dcc, html

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)


@pytest.fixture(autouse=True)
def _ensure_dash_app():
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


def _import_tga_page():
    import dash_app.pages.tga as mod

    return mod


def test_build_tga_quality_card_collapsed_when_clean():
    mod = _import_tga_page()
    detail = {
        "validation": {
            "status": "ok",
            "warnings": [],
            "issues": [],
            "warning_count": 0,
            "issue_count": 0,
            "checks": {},
        },
        "processing": {"method_context": {}},
        "result": {},
    }
    card = mod._build_tga_quality_card(detail, {}, "en")
    assert getattr(card, "open", True) is False


def test_build_step_cards_truncates_high_step_count():
    mod = _import_tga_page()
    rows = []
    for i in range(8):
        rows.append(
            {
                "onset_temperature": 100.0 + i * 10,
                "midpoint_temperature": 105.0 + i * 10,
                "endset_temperature": 110.0 + i * 10,
                "mass_loss_percent": float(i + 1),
                "residual_percent": 90.0 - i,
            }
        )
    div = mod._build_step_cards(rows, "en")
    s = str(div)
    assert s.count("bi-arrow-down-circle") == 6
    assert "8" in s
    assert "6" in s
    assert "source of truth" in s.lower()


def test_render_tga_literature_output_respects_preview_limit():
    from dash_app.components.literature_compare_ui import render_literature_output

    comparisons = [
        {
            "claim_text": f"Retained claim {i}",
            "provider": "openalex",
            "rationale": f"Note {i}",
            "support_label": "supports",
            "validation_posture": "validating",
        }
        for i in range(4)
    ]
    payload = {
        "literature_claims": [],
        "literature_comparisons": comparisons,
        "citations": [],
        "literature_context": {},
    }
    out = render_literature_output(
        payload,
        "en",
        i18n_prefix="dash.analysis.tga.literature",
        evidence_preview_limit=2,
        alternative_preview_limit=1,
    )
    text = str(out)
    assert "Show 2 more references" in text
    assert "(expand)" in text
    assert "Retained claim 0" in text
    assert "Retained claim 3" in text


def test_render_tga_literature_compacts_generated_claims():
    from dash_app.components.literature_compare_ui import render_literature_output

    claims = [{"claim_text": f"Claim line {i}"} for i in range(5)]
    payload = {
        "literature_claims": claims,
        "literature_comparisons": [],
        "citations": [],
        "literature_context": {},
    }
    out = render_literature_output(
        payload,
        "en",
        i18n_prefix="dash.analysis.tga.literature",
        evidence_preview_limit=2,
    )
    text = str(out)
    assert "Model-generated bullets" in text
    assert "Show 3 more claims" in text
    assert "Claim line 0" in text
    assert "Claim line 4" in text


def test_compare_tga_literature_forwards_options_and_renders_status(monkeypatch):
    mod = _import_tga_page()
    captured: dict = {}

    def fake_compare(project_id, result_id, **kwargs):
        captured.update({"project_id": project_id, "result_id": result_id, **kwargs})
        return {
            "literature_claims": [],
            "literature_comparisons": [],
            "citations": [],
            "literature_context": {},
        }

    monkeypatch.setattr("dash_app.api_client.literature_compare", fake_compare)
    output, status = mod.compare_tga_literature(1, "proj-1", "tga-r1", "5", ["persist"], "en")

    assert output is not None
    assert status is not None
    assert captured == {
        "project_id": "proj-1",
        "result_id": "tga-r1",
        "max_claims": 5,
        "persist": True,
        # No result-count or filter controls were set, so nothing is sent.
        "filters": None,
    }


def test_compare_tga_literature_missing_result_warns():
    mod = _import_tga_page()
    output, status = mod.compare_tga_literature(1, "proj-1", "", 3, [], "en")
    assert output is dash.no_update
    assert "Run a TGA analysis first" in str(status)


def test_compare_tga_literature_failure_keeps_previous_output(monkeypatch):
    mod = _import_tga_page()

    def fake_compare(*_args, **_kwargs):
        raise RuntimeError("offline")

    monkeypatch.setattr("dash_app.api_client.literature_compare", fake_compare)
    output, status = mod.compare_tga_literature(1, "proj-1", "tga-r1", 3, [], "en")
    assert output is dash.no_update
    assert "offline" in str(status)


def test_tga_validation_metric_value_formats_status():
    mod = _import_tga_page()
    detail_ok = {"validation": {"status": "ok", "warnings": [], "issues": [], "warning_count": 0, "issue_count": 0}}
    assert mod._tga_validation_metric_value(detail_ok, {}, "en") == "OK"
    detail_warn = {
        "validation": {
            "status": "warn",
            "warnings": ["x"],
            "issues": [],
            "warning_count": 2,
            "issue_count": 0,
        }
    }
    v = mod._tga_validation_metric_value(detail_warn, {}, "en")
    assert "warn" in v
    assert "2" in v


def test_build_tga_dtg_panel_renders_graph(monkeypatch):
    mod = _import_tga_page()
    import dash_app.api_client as api_client

    monkeypatch.setattr(
        api_client,
        "analysis_state_curves",
        lambda _p, _t, _k: {
            "temperature": [100.0, 110.0, 120.0],
            "dtg": [0.01, 0.02, -0.01],
            "has_dtg": True,
            "x_unit": "K",
        },
    )
    panel = mod._build_tga_dtg_panel("proj", "ds", "light", "en", locale_data="en")
    assert "tga-derivative-helper" in str(getattr(panel, "className", "") or "")
    assert isinstance(panel.children[2], dcc.Graph)
    graph = panel.children[2]
    assert graph.figure.layout.xaxis.title.text == "Temperature (K)"
    assert graph.figure.layout.yaxis.title.text == "DTG (% K⁻¹)"


def test_build_tga_dtg_panel_hidden_without_dtg(monkeypatch):
    mod = _import_tga_page()
    import dash_app.api_client as api_client

    monkeypatch.setattr(
        api_client,
        "analysis_state_curves",
        lambda _p, _t, _k: {"temperature": [1.0], "dtg": [], "has_dtg": False},
    )
    panel = mod._build_tga_dtg_panel("proj", "ds", "light", "en", locale_data="en")
    assert isinstance(panel, html.Div)
    assert not panel.children


def test_extract_graph_from_wrapped_tga_figure_area(monkeypatch):
    from dash_app.components.analysis_page import _extract_graph_figure_payload

    import dash_app.api_client as api_client

    monkeypatch.setattr(
        api_client,
        "analysis_state_curves",
        lambda _p, _t, _k: {
            "temperature": [0.0, 1.0, 2.0],
            "raw_signal": [100.0, 99.0, 98.0],
            "smoothed": [],
            "has_smoothed": False,
        },
    )
    mod = _import_tga_page()
    summary = {"step_count": 3, "total_mass_loss_percent": 12.5, "residue_percent": 40.0}
    fig = mod._build_figure("p", "k", summary, [], "light", "en")
    payload = _extract_graph_figure_payload(fig)
    assert payload is not None
    assert payload.layout.xaxis.title.text == "Temperature (°C)"
    assert payload.layout.yaxis.title.text == "Mass (%)"
    assert "Steps:" in str(fig) or "Adımlar:" in str(fig)


def test_tga_processing_draft_defaults_and_overrides():
    mod = _import_tga_page()
    d0 = mod._default_tga_processing_draft()
    assert d0["smoothing"]["method"] == "savgol"
    assert d0["smoothing"]["window_celsius"] == 12.0
    assert d0["step_detection"]["plateau_window_celsius"] is None
    ov = mod._tga_overrides_from_draft(d0)
    assert set(ov.keys()) == {"smoothing", "step_detection", "residual_mass", "dtg_per_min"}
    assert ov["smoothing"]["window_length"] == 11


def test_tga_draft_from_loaded_processing_nested_and_unit():
    mod = _import_tga_page()
    processing = {
        "signal_pipeline": {"smoothing": {"method": "moving_average", "window_length": 9}},
        "analysis_steps": {"step_detection": {"prominence": 0.02, "min_mass_loss": 0.4, "search_half_width": 60}},
        "method_context": {"tga_unit_mode_declared": "percent"},
    }
    draft, unit = mod._tga_draft_and_unit_from_loaded_processing(processing)
    assert unit == "percent"
    assert draft["smoothing"]["method"] == "moving_average"
    assert draft["step_detection"]["min_mass_loss"] == 0.4
    assert draft["step_detection"]["prominence"] == 0.02
    # A pre-v2 payload keeps its point window and loses the retired
    # sample-count search width instead of inheriting new defaults.
    assert "window_celsius" not in draft["smoothing"]
    assert "search_half_width" not in draft["step_detection"]


def test_tga_preset_processing_body_for_save_includes_method_context():
    mod = _import_tga_page()
    draft = mod._normalize_tga_processing_draft(
        {
            "smoothing": {"method": "savgol", "window_length": 15, "polyorder": 3},
            "step_detection": {"min_mass_loss": 0.6, "plateau_window_celsius": 9.0},
        }
    )
    body = mod._tga_preset_processing_body_for_save(draft, "absolute_mass")
    assert body["method_context"]["tga_unit_mode_declared"] == "absolute_mass"
    assert body["smoothing"]["window_length"] == 15
    assert body["step_detection"]["plateau_window_celsius"] == 9.0


def test_tga_snapshots_equal_for_dirty_tracking():
    mod = _import_tga_page()
    d = mod._default_tga_processing_draft()
    a = mod._tga_ui_snapshot_dict("tga.general", "auto", d)
    b = mod._tga_ui_snapshot_dict("tga.general", "auto", d)
    assert mod._tga_snapshots_equal(a, b)
    c = mod._tga_ui_snapshot_dict("tga.multi_step_decomposition", "auto", d)
    assert not mod._tga_snapshots_equal(a, c)


def test_tga_controls_to_draft_normalizes_window_and_prominence():
    mod = _import_tga_page()
    d = mod._tga_draft_from_control_values("savgol", 10, 3, 2.0, "", 0.5, 80)
    assert d["smoothing"]["window_length"] % 2 == 1
    assert d["step_detection"]["prominence"] is None
    d2 = mod._tga_draft_from_control_values("savgol", 11, 3, 2.0, "0.05", 0.5, 80)
    assert d2["step_detection"]["prominence"] == 0.05


def test_run_tga_analysis_forwards_processing_overrides(monkeypatch):
    mod = _import_tga_page()
    captured: dict = {}

    def fake_run(**kwargs):
        captured.update(kwargs)
        return {"execution_status": "failed", "detail": "noop"}

    monkeypatch.setattr("dash_app.api_client.analysis_run", fake_run)
    mod.run_tga_analysis(
        1,
        "proj-1",
        "ds-1",
        "tga.general",
        "auto",
        {"smoothing": {"method": "savgol", "window_length": 21, "polyorder": 3}, "step_detection": mod._default_tga_processing_draft()["step_detection"]},
        0,
        0,
        "en",
    )
    assert captured.get("processing_overrides") is not None
    assert captured["processing_overrides"]["smoothing"]["window_length"] == 21


def test_tga_analysis_summary_uses_tga_namespace(monkeypatch):
    mod = _import_tga_page()
    monkeypatch.setattr(mod, "translate_ui", lambda loc, key, **kw: key)
    result = mod._build_tga_analysis_summary({}, {}, {}, {}, "en")
    text = str(result)
    assert "dash.analysis.dsc.summary." not in text
    assert "dash.analysis.dsc.quality." not in text
    assert "dash.analysis.dsc.raw_metadata." not in text


def _find_component_by_id(node, target_id):
    if getattr(node, "id", None) == target_id:
        return node
    children = getattr(node, "children", None)
    if isinstance(children, (list, tuple)):
        for child in children:
            found = _find_component_by_id(child, target_id)
            if found is not None:
                return found
    elif children is not None:
        return _find_component_by_id(children, target_id)
    return None


def _number_input_passes_checkvalidity(comp, value):
    """Emulate HTML5 checkValidity() for a type="number" input.

    dash-bootstrap-components Input only calls setProps when the typed value
    passes checkValidity(); a failed validity is coerced to NaN, compares
    equal to the empty prop, and is silently dropped — the exact mechanism
    behind the manual-QA window_celsius regression.
    """
    v = float(value)
    min_v = getattr(comp, "min", None)
    max_v = getattr(comp, "max", None)
    step = getattr(comp, "step", None)
    if min_v is not None and v < float(min_v):
        return False
    if max_v is not None and v > float(max_v):
        return False
    if step in (None, "", "any"):
        return True
    base = float(min_v) if min_v is not None else 0.0
    steps = (v - base) / float(step)
    return abs(steps - round(steps)) < 1e-9


def test_tga_smooth_window_c_input_dispatches_arbitrary_numeric_values():
    """Regression guard for the manual-QA bug: typing 5 into the optional
    °C smoothing field must reach the Dash store.  With min=0.1/step=0.5 the
    input failed HTML5 checkValidity() (stepMismatch), dbc.Input coerced the
    value to NaN, and nothing was ever dispatched — the field showed 5 while
    the draft store kept null."""
    mod = _import_tga_page()
    comp = _find_component_by_id(mod.layout, "tga-smooth-window-c")
    assert comp is not None, "tga-smooth-window-c missing from layout"
    assert getattr(comp, "type", None) == "number"
    for value in (5.0, 2.5, 0.33, 100.0):
        assert _number_input_passes_checkvalidity(comp, value), (
            f"tga-smooth-window-c checkValidity() fails for {value}: "
            "dbc.Input would swallow the typed value as NaN and the draft "
            "store would never see it"
        )


def test_tga_window_celsius_reaches_effective_processing_record():
    """End-to-end regression for the manual QA path: a typed value of 5 in
    tga-smooth-window-c must land as window_celsius: 5.0 in the effective
    (template-merged) processing payload — not None."""
    from core.batch_runner import _build_processing_payload
    from core.processing_schema import ensure_processing_payload, update_processing_step

    mod = _import_tga_page()
    draft, _past, _fut = mod.sync_tga_processing_draft_from_controls(
        "savgol", 11, 3, 2.0, "", 0.5, 80,
        5,  # tga-smooth-window-c.value
        [], [], "",  # dtg-per-min, residual-enabled, residual-targets
        None, [], [],  # prev draft, undo stack, redo stack
    )
    overrides = mod._tga_overrides_from_draft(draft)
    assert overrides["smoothing"]["window_celsius"] == 5.0

    processing = ensure_processing_payload(
        None, analysis_type="TGA", workflow_template="tga.general",
    )
    for section, values in overrides.items():
        processing = update_processing_step(
            processing, section, values, analysis_type="TGA",
        )
    effective = _build_processing_payload(
        analysis_type="TGA",
        workflow_template_id="tga.general",
        existing_processing=processing,
        batch_run_id=None,
    )
    smoothing = effective["signal_pipeline"]["smoothing"]
    assert smoothing["window_celsius"] == 5.0
    assert smoothing["window_length"] == 11


def test_tga_celsius_field_maps_per_smoothing_method():
    mod = _import_tga_page()
    d = mod._tga_draft_from_control_values(
        "moving_average", 11, 3, 2.0, "", 0.5, 80, smooth_window_c=7,
    )
    assert d["smoothing"]["window_celsius"] == 7.0
    assert "sigma_celsius" not in d["smoothing"]

    d = mod._tga_draft_from_control_values(
        "gaussian", 11, 3, 2.0, "", 0.5, 80, smooth_window_c=4,
    )
    assert d["smoothing"]["sigma_celsius"] == 4.0
    assert "window_celsius" not in d["smoothing"]

    d = mod._tga_draft_from_control_values(
        "savgol", 11, 3, 2.0, "", 0.5, 80, smooth_window_c="",
    )
    assert "window_celsius" not in d["smoothing"]
    assert d["smoothing"]["window_length"] == 11


def test_tga_window_celsius_takes_precedence_over_window_length():
    """Processor-level guard: once the °C width reaches the effective payload
    it overrides the point-based window_length in the recorded smooth step."""
    import numpy as np

    from core.tga_processor import TGAProcessor

    # 0.1 °C spacing → 5 °C = 50 points → forced odd → 51, distinct from the
    # point-based window_length of 11 carried alongside in the config.
    temp = np.linspace(25.0, 625.0, 6001)
    mass = 100.0 - 0.05 * (temp - 25.0)
    proc = TGAProcessor(temp, mass, unit_mode="percent")
    proc.smooth(method="savgol", window_length=11, polyorder=3, window_celsius=5.0)
    record = proc._pipeline_steps[-1]
    assert record["window_celsius"] == 5.0
    assert record["window_length_effective"] == 51
