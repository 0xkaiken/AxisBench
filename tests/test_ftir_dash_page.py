"""Tests for the FTIR Dash analysis page module."""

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


def _import_ftir_page():
    import dash_app.pages.ftir as mod
    return mod


def test_normalize_peak_detection_values_sanitizes_inputs():
    mod = _import_ftir_page()
    # Negative values fall back to defaults
    normalized = mod._normalize_peak_detection_values(-3, 0, 0)
    assert normalized["prominence"] == 0.035
    assert normalized["distance"] == 1
    assert normalized["max_peaks"] == 1

    explicit = mod._normalize_peak_detection_values(0.12, 8, 15)
    assert explicit["prominence"] == 0.12
    assert explicit["distance"] == 8
    assert explicit["max_peaks"] == 15


def test_normalize_baseline_values_optional_region():
    mod = _import_ftir_page()
    base = mod._normalize_baseline_values("asls", 1e6, 0.01, False, 10, 200)
    assert base["region"] is None

    restricted = mod._normalize_baseline_values("asls", 1e6, 0.01, True, 400.0, 1800.0)
    assert restricted["region"] == [400.0, 1800.0]


def test_normalize_normalization_values_defaults():
    mod = _import_ftir_page()
    assert mod._normalize_normalization_values("vector") == {"method": "vector"}
    assert mod._normalize_normalization_values("max") == {"method": "max"}
    assert mod._normalize_normalization_values("snv") == {"method": "snv"}
    assert mod._normalize_normalization_values("nonsense") == {"method": "vector"}


def test_undo_redo_reset_cycle_for_processing_draft():
    mod = _import_ftir_page()
    defaults = mod._default_ftir_processing_draft()
    edited = {
        **defaults,
        "smoothing": {"method": "gaussian", "sigma": 3.4},
    }
    from dash_app.components.ftir_explore import append_undo_after_edit, perform_undo, perform_redo

    past, fut = append_undo_after_edit([], [], defaults, edited)
    assert len(past) == 1
    assert len(fut) == 0

    res = perform_undo(past, fut, edited)
    assert res is not None
    prev, pl, fl = res
    assert prev == defaults
    assert len(pl) == 0
    assert len(fl) == 1

    res2 = perform_redo(pl, fl, prev)
    assert res2 is not None
    nxt, pl2, fl2 = res2
    assert nxt == edited
    assert len(pl2) == 1
    assert len(fl2) == 0


def test_ftir_overrides_from_draft_includes_all_sections():
    mod = _import_ftir_page()
    draft = {
        "smoothing": {"method": "savgol", "window_length": 15, "polyorder": 3},
        "baseline": {"method": "asls", "lam": 1e5, "p": 0.02, "region": [400.0, 1800.0]},
        "normalization": {"method": "snv"},
        "peak_detection": {"prominence": 0.08, "distance": 8, "max_peaks": 12},
        "similarity_matching": {"metric": "pearson", "top_n": 5, "minimum_score": 0.6},
    }
    overrides = mod._ftir_overrides_from_draft(draft)
    assert set(overrides.keys()) == {"smoothing", "baseline", "normalization", "peak_detection", "similarity_matching", "axis_conversion", "signal_conversion", "region_integration"}
    assert overrides["baseline"]["region"] == [400.0, 1800.0]
    assert overrides["similarity_matching"]["metric"] == "pearson"


def test_ftir_draft_from_loaded_processing_nested():
    mod = _import_ftir_page()
    processing = {
        "workflow_template_id": "ftir.functional_groups",
        "signal_pipeline": {"smoothing": {"method": "moving_average", "window_length": 9}},
        "analysis_steps": {
            "peak_detection": {"prominence": 0.08, "distance": 6, "max_peaks": 8},
            "similarity_matching": {"top_n": 4, "minimum_score": 0.5},
        },
    }
    draft = mod._ftir_draft_from_loaded_processing(processing)
    assert draft["smoothing"]["method"] == "moving_average"
    assert draft["peak_detection"]["prominence"] == 0.08
    assert draft["similarity_matching"]["metric"] == "cosine"


def test_ftir_preset_processing_body_for_save_includes_all_sections():
    mod = _import_ftir_page()
    draft = mod._normalize_ftir_processing_draft({
        "smoothing": {"method": "savgol", "window_length": 15, "polyorder": 3},
        "peak_detection": {"prominence": 0.1, "distance": 10, "max_peaks": 20},
    })
    body = mod._ftir_preset_processing_body_for_save(draft)
    assert set(body.keys()) == {"smoothing", "baseline", "normalization", "peak_detection", "similarity_matching", "axis_conversion", "signal_conversion", "region_integration"}
    assert body["smoothing"]["window_length"] == 15
    assert body["similarity_matching"]["metric"] == "cosine"


def test_ftir_snapshots_equal_for_dirty_tracking():
    mod = _import_ftir_page()
    d = mod._default_ftir_processing_draft()
    a = mod._ftir_ui_snapshot_dict("ftir.general", d)
    b = mod._ftir_ui_snapshot_dict("ftir.general", d)
    assert mod._ftir_snapshots_equal(a, b)
    c = mod._ftir_ui_snapshot_dict("ftir.functional_groups", d)
    assert not mod._ftir_snapshots_equal(a, c)


def test_ftir_controls_to_draft_normalizes_window_and_prominence():
    mod = _import_ftir_page()
    d = mod._ftir_draft_from_control_values(
        "savgol", 10, 3, 2.0,
        "asls", 1e6, 0.01, False, None, None,
        "vector",
        0.0, 1, 1,
        "pearson", 3, 0.45,
    )
    assert d["smoothing"]["window_length"] % 2 == 1
    assert d["peak_detection"]["prominence"] == 0.0
    assert d["similarity_matching"]["metric"] == "pearson"


def test_run_ftir_analysis_forwards_processing_overrides(monkeypatch):
    mod = _import_ftir_page()
    captured: dict = {}

    def fake_run(**kwargs):
        captured.update(kwargs)
        return {"execution_status": "failed", "detail": "noop"}

    monkeypatch.setattr("dash_app.api_client.analysis_run", fake_run)
    mod.run_ftir_analysis(
        1,
        "proj-1",
        "ds-1",
        "ftir.general",
        {"smoothing": {"method": "savgol", "window_length": 21, "polyorder": 3}, "peak_detection": mod._default_ftir_processing_draft()["peak_detection"]},
        0,
        0,
        "en",
    )
    assert captured.get("processing_overrides") is not None
    assert captured["processing_overrides"]["smoothing"]["window_length"] == 21
    assert captured["processing_overrides"]["similarity_matching"]["metric"] == "cosine"


def test_build_ftir_quality_card_collapsed_when_clean():
    mod = _import_ftir_page()
    detail = {
        "validation": {
            "status": "ok",
            "warnings": [],
            "issues": [],
            "warning_count": 0,
            "issue_count": 0,
        },
        "result": {},
    }
    card = mod._build_ftir_quality_card(detail, {}, "en")
    assert getattr(card, "open", True) is False


def test_build_ftir_quality_card_warning_count_matches_warning_list():
    mod = _import_ftir_page()
    detail = {
        "validation": {
            "status": "warn",
            "warnings": ["a"] * 10,
            "issues": [],
            "warning_count": 11,
            "issue_count": 0,
        },
        "result": {},
    }
    card = mod._build_ftir_quality_card(detail, {}, "en")
    text = str(card).lower()
    assert "10 warnings" in text
    assert "11 warnings" not in text


def test_build_top_match_panel_library_unavailable_is_configuration_message():
    mod = _import_ftir_page()
    panel = mod._build_top_match_panel({"match_status": "library_unavailable"}, [], "en")
    s = str(panel).lower()
    assert "reference library" in s
    assert "alert" in s


def test_ftir_summary_separates_peak_detection_from_skipped_library_matching():
    mod = _import_ftir_page()
    summary = {
        "peak_count": 12,
        "match_status": "library_unavailable",
        "caution_message": "Reference spectral library matching was unavailable or not configured for this run.",
    }

    assert mod._ftir_library_status_label("en", summary) == "Library matching skipped: no reference library"
    panel = mod._build_ftir_analysis_summary(
        {"metadata": {"file_name": "ftir_particleboard_50g_figshare.csv"}, "dataset": {}},
        summary,
        {"dataset_key": "ftir-demo"},
        "en",
        locale_data="en",
    )
    rendered = str(panel)
    assert "Peak detection" in rendered
    assert "Completed (12 peaks)" in rendered
    assert "Library matching skipped: no reference library" in rendered
    assert "Configure or import an FTIR reference library" in rendered


def test_build_figure_preserves_drawn_shapes_with_theme_contrast(monkeypatch):
    mod = _import_ftir_page()
    import dash_app.api_client as api_client

    monkeypatch.setattr(
        api_client,
        "analysis_state_curves",
        lambda *_: {
            "temperature": [4000.0, 3000.0, 2000.0, 1000.0],
            "raw_signal": [0.1, 0.5, 0.3, 0.2],
            "smoothed": [0.12, 0.48, 0.32, 0.18],
            "baseline": [0.05, 0.05, 0.05, 0.05],
            "corrected": [0.07, 0.43, 0.27, 0.13],
            "normalized": [],
            "peaks": [],
            "diagnostics": {"plot_normalized_primary_axis": False},
        },
    )
    shapes = [{"type": "line", "x0": 1000, "y0": 0.1, "x1": 2000, "y1": 0.2, "line": {"color": "#1C1A1A"}}]

    fig_div = mod._build_figure("proj", "ds", {}, "dark", "en", drawn_shapes=shapes)
    graph = next(c for c in fig_div.children if isinstance(c, dcc.Graph))

    assert mod._spectral_shapes_from_relayout({"shapes": shapes}) == shapes
    assert len(graph.figure.layout.shapes) == 1
    assert graph.figure.layout.shapes[0].line.color == "#F2F0EB"


def test_build_figure_no_data_when_empty_curves(monkeypatch):
    mod = _import_ftir_page()
    import dash_app.api_client as api_client

    monkeypatch.setattr(
        api_client,
        "analysis_state_curves",
        lambda _p, _t, _k: {"temperature": []},
    )
    fig = mod._build_figure("proj", "ds", {}, "light", "en")
    assert isinstance(fig, html.P)


def test_build_figure_uses_transmittance_label_when_signal_role_is_transmittance(monkeypatch):
    mod = _import_ftir_page()
    import dash_app.api_client as api_client

    monkeypatch.setattr(
        api_client,
        "analysis_state_curves",
        lambda *_: {
            "temperature": [4000.0, 3000.0, 2000.0, 1000.0],
            "raw_signal": [90.0, 70.0, 60.0, 50.0],
            "smoothed": [90.0, 70.0, 60.0, 50.0],
            "baseline": [],
            "corrected": [],
            "normalized": [],
            "peaks": [],
            "y_unit": "%",
            "signal_role": "transmittance",
            "diagnostics": {"plot_normalized_primary_axis": False},
        },
    )
    fig_div = mod._build_figure("proj", "ds", {}, "light", "en")
    graph = next(c for c in fig_div.children if isinstance(c, dcc.Graph))
    assert graph.figure.layout.yaxis.title.text == "Transmittance (%)"


def test_build_figure_uses_absorbance_label_after_signal_conversion(monkeypatch):
    """After an enabled transmittance→absorbance conversion the curves payload
    carries the effective absorbance basis; the result figure must label the
    y-axis Absorbance, not Transmittance."""
    mod = _import_ftir_page()
    import dash_app.api_client as api_client

    monkeypatch.setattr(
        api_client,
        "analysis_state_curves",
        lambda *_: {
            "temperature": [10.0, 6.67, 5.0, 3.33],
            "raw_signal": [],
            "smoothed": [0.036, 0.22, 0.46, 0.05],
            "baseline": [0.02, 0.02, 0.02, 0.02],
            "corrected": [0.016, 0.20, 0.44, 0.03],
            "normalized": [],
            "peaks": [],
            "x_unit": "um",
            "axis_role": "wavelength",
            "y_unit": "absorbance",
            "signal_role": "absorbance",
            "diagnostics": {
                "signal_role": "absorbance",
                "absorbance_conversion": {"basis": "converted", "converted": True},
            },
        },
    )
    fig_div = mod._build_figure("proj", "ds", {}, "light", "en")
    graph = next(c for c in fig_div.children if isinstance(c, dcc.Graph))
    assert graph.figure.layout.xaxis.title.text == "Wavelength (µm)"
    assert graph.figure.layout.yaxis.title.text == "Absorbance (a.u.)"


def test_preset_dirty_flag_renders_clean_when_snapshot_matches():
    mod = _import_ftir_page()
    draft = mod._default_ftir_processing_draft()
    snap = mod._ftir_ui_snapshot_dict("ftir.general", draft)
    flag = mod.render_ftir_preset_dirty_flag(
        "en", "ftir.general",
        "savgol", 11, 3, 2.0,
        "asls", 1e6, 0.01, False, None, None,
        "vector",
        0.035, 5, 12,
        "cosine", 3, 0.45,
        "as_is", "auto", [], "",
        snap,
    )
    assert "text-success" in str(flag)


def test_preset_dirty_flag_renders_dirty_when_snapshot_differs():
    mod = _import_ftir_page()
    draft = mod._default_ftir_processing_draft()
    snap = mod._ftir_ui_snapshot_dict("ftir.general", draft)
    flag = mod.render_ftir_preset_dirty_flag(
        "en", "ftir.general",
        "gaussian", 11, 3, 2.0,
        "asls", 1e6, 0.01, False, None, None,
        "vector",
        0.035, 5, 12,
        "cosine", 3, 0.45,
        "as_is", "auto", [], "",
        snap,
    )
    assert "text-warning" in str(flag)


def test_build_figure_shows_diagnostics_when_present(monkeypatch):
    mod = _import_ftir_page()
    import dash_app.api_client as api_client

    monkeypatch.setattr(
        api_client,
        "analysis_state_curves",
        lambda _p, _t, _k: {
            "temperature": [4000.0, 3000.0, 2000.0, 1000.0],
            "raw_signal": [0.1, 0.5, 0.3, 0.2],
            "smoothed": [0.12, 0.48, 0.32, 0.18],
            "baseline": [],
            "corrected": [],
            "normalized": [],
            "peaks": [],
            "has_smoothed": True,
            "has_baseline": False,
            "has_corrected": False,
            "has_normalized": False,
            "diagnostics": {
                "signal_role": "transmittance",
                "inverted_for_transmittance": True,
                "baseline_suppressed": True,
                "baseline_suppression_reason": "Baseline fit increases signal variance",
                "normalization_skipped": True,
                "normalization_skip_reason": "Signal has zero range",
                "peak_detection_no_peaks": True,
                "peak_detection_reason": "No peaks found",
            },
        },
    )
    fig_div = mod._build_figure("proj", "ds", {"peak_count": 0, "top_match_name": None, "match_status": "no_match", "confidence_band": "no_match"}, "light", "en")
    s = str(fig_div)
    assert "inverted" in s.lower()
    assert "baseline suppressed" in s.lower()
    assert "normalization skipped" in s.lower()
    assert "no peaks detected" in s.lower()


def test_ftir_literature_technical_collapsible_no_raw_key_leak():
    from dash_app.components.literature_compare_ui import render_literature_output

    payload = {
        "literature_claims": [],
        "literature_comparisons": [],
        "citations": [],
        "literature_context": {"provider_query_status": "ok", "query_text": "FTIR binder example query"},
    }
    tree = render_literature_output(
        payload,
        "en",
        i18n_prefix="dash.analysis.ftir.literature",
        evidence_preview_limit=2,
        alternative_preview_limit=1,
    )
    html_s = str(tree)
    assert "dash.analysis.ftir.literature.technical_details_title" not in html_s
    assert "Technical search details" in html_s


def test_build_figure_omits_normalized_when_backend_flags_shared_axis_unhelpful(monkeypatch):
    mod = _import_ftir_page()
    import dash_app.api_client as api_client
    from utils.i18n import translate_ui

    legend_norm = translate_ui("en", "dash.analysis.ftir.legend_normalized_spectrum")

    monkeypatch.setattr(
        api_client,
        "analysis_state_curves",
        lambda *_: {
            "temperature": [4000.0, 3000.0, 2000.0, 1000.0],
            "raw_signal": [0.1, 0.5, 0.3, 0.2],
            "smoothed": [0.12, 0.48, 0.32, 0.18],
            "baseline": [0.05, 0.05, 0.05, 0.05],
            "corrected": [7.0, 9.0, 8.0, 6.0],
            "normalized": [0.001, 0.0011, 0.001, 0.001],
            "peaks": [],
            "diagnostics": {"plot_normalized_primary_axis": False},
        },
    )
    fig_div = mod._build_figure("proj", "ds", {}, "light", "en")
    graph = next(c for c in fig_div.children if isinstance(c, dcc.Graph))
    names = [tr.name for tr in graph.figure.data]
    assert legend_norm not in names


def test_build_figure_honors_plot_settings_for_traces_and_ranges(monkeypatch):
    mod = _import_ftir_page()
    import dash_app.api_client as api_client

    monkeypatch.setattr(
        api_client,
        "analysis_state_curves",
        lambda *_: {
            "temperature": [4000.0, 3000.0, 2000.0, 1000.0],
            "raw_signal": [0.1, 0.5, 0.3, 0.2],
            "smoothed": [0.12, 0.48, 0.32, 0.18],
            "baseline": [0.05, 0.05, 0.05, 0.05],
            "corrected": [0.07, 0.43, 0.27, 0.13],
            "normalized": [0.1, 0.6, 0.4, 0.2],
            "peaks": [{"position": 2920.0, "intensity": 0.6}],
            "diagnostics": {"plot_normalized_primary_axis": True},
        },
    )
    settings = mod.normalize_spectral_plot_settings(
        {
            "show_raw": False,
            "show_corrected": False,
            "show_normalized": False,
            "show_peaks": False,
            "show_smoothed": True,
            "x_range_enabled": True,
            "x_min": 1000,
            "x_max": 4000,
            "y_range_enabled": True,
            "y_min": -1,
            "y_max": 1,
        }
    )
    fig_div = mod._build_figure("proj", "ds", {}, "light", "en", plot_settings=settings)
    graph = next(c for c in fig_div.children if isinstance(c, dcc.Graph))
    names = [tr.name for tr in graph.figure.data]
    assert any("Smoothed" in str(name) for name in names)
    assert not any("Imported" in str(name) for name in names)
    assert not any("Normalized" in str(name) for name in names)
    assert not any(str(name).startswith("Peak") for name in names)
    assert list(graph.figure.layout.xaxis.range) == [4000.0, 1000.0]
    assert list(graph.figure.layout.yaxis.range) == [-1.0, 1.0]


def test_build_figure_sparse_peak_labels_for_dense_clusters(monkeypatch):
    mod = _import_ftir_page()
    import dash_app.api_client as api_client

    peaks = [
        {"position": 1000.0 + idx * 8.0, "intensity": 1.0 - idx * 0.03}
        for idx in range(10)
    ]
    monkeypatch.setattr(
        api_client,
        "analysis_state_curves",
        lambda *_: {
            "temperature": [900.0, 1000.0, 1100.0, 1200.0],
            "raw_signal": [10.0, 20.0, 15.0, 12.0],
            "smoothed": [0.12, 0.48, 0.32, 0.18],
            "baseline": [0.05, 0.05, 0.05, 0.05],
            "corrected": [0.07, 0.43, 0.27, 0.13],
            "normalized": [],
            "peaks": peaks,
            "diagnostics": {"plot_normalized_primary_axis": False},
        },
    )

    fig_div = mod._build_figure("proj", "ds", {}, "light", "en")
    graph = next(c for c in fig_div.children if isinstance(c, dcc.Graph))
    labels = [trace.text[0] for trace in graph.figure.data if str(trace.name).startswith("Peak") and trace.text[0]]
    assert len(labels) <= 4
    assert graph.figure.layout.yaxis.range[1] < 1.0


def test_build_match_table_library_unavailable_is_hidden():
    mod = _import_ftir_page()
    table = mod._build_match_table([], "en", summary={"match_status": "library_unavailable"})
    s = str(table).lower()
    assert "d-none" in s
    assert "match_data_table" not in s
    assert "no match" not in s
