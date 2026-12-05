"""Regression failure modes for FTIR/Raman identification.

- A high similarity driven by one common band is accepted as an identity.
- A low-confidence candidate is accepted and saved as a top match.
- Cloud search ignores the user's peak settings, changing the evidence.
- Inverted/baseline-corrected FTIR data are labelled as raw transmittance.

These tests use actual preprocessing and ranking; only library storage/auth
and the Dash curves transport are replaced with deterministic local inputs.
"""

from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from backend.library_cloud_service import ManagedLibraryCloudService
from core.batch_runner import execute_batch_template
from core.data_io import ThermalDataset


def _band(axis, center, amplitude=1):
    return amplitude * np.exp(-0.5 * ((axis - center) / 7) ** 2)


def _dataset(modality, *, mismatch=False):
    x = np.arange(100.0, 3001.0, 2.0)
    y = _band(x, 1594) + _band(x, 2670, 0.14) + _band(x, 194, 0.08)
    ref = (_band(x, 1594) + _band(x, 1100, 0.15) + _band(x, 800, 0.08)) if mismatch else y
    entry = {
        "id": "reference",
        "name": "Unrelated polymer" if mismatch else "Known material",
        "candidate_id": "reference",
        "candidate_name": "Unrelated polymer" if mismatch else "Known material",
        "axis": x.tolist(),
        "signal": ref.tolist(),
    }
    dataset = ThermalDataset(
        data=pd.DataFrame({"temperature": x, "signal": y}),
        data_type=modality,
        units={"temperature": "cm-1", "signal": "a.u."},
        original_columns={"temperature": "Wavenumber", "signal": "Intensity"},
        file_path="",
        metadata={"sample_name": "Independent query", "spectral_reference_library": [entry]},
    )
    return dataset, entry


@pytest.mark.parametrize("modality", ["FTIR", "RAMAN"])
def test_single_common_band_does_not_become_an_accepted_identity(modality):
    dataset, _ = _dataset(modality, mismatch=True)
    out = execute_batch_template(
        dataset_key="single_band",
        dataset=dataset,
        analysis_type=modality,
        workflow_template_id=f"{modality.lower()}.general",
    )
    record = out["record"]
    assert record["rows"][0]["normalized_score"] > 0.85
    assert record["rows"][0]["evidence"]["shared_peak_count"] == 1
    assert record["summary"]["match_status"] == "inconclusive"
    assert record["summary"]["top_match_id"] is None
    assert record["summary"]["top_candidate_id"] == "reference"
    assert record["review"]["caution"]["code"] == "spectral_insufficient_peak_evidence"
    assert out["validation"]["status"] == "warn"


@pytest.mark.parametrize("modality", ["FTIR", "RAMAN"])
def test_real_multiband_match_is_preserved(modality):
    dataset, _ = _dataset(modality)
    out = execute_batch_template(
        dataset_key="known", dataset=dataset, analysis_type=modality, workflow_template_id=f"{modality.lower()}.general"
    )
    assert out["record"]["summary"]["match_status"] == "matched"
    assert out["record"]["summary"]["top_match_id"] == "reference"
    assert out["record"]["rows"][0]["evidence"]["shared_peak_count"] >= 2


@pytest.mark.parametrize("modality", ["FTIR", "RAMAN"])
def test_cloud_uses_the_requested_peak_settings(modality, tmp_path):
    dataset, entry = _dataset(modality)
    out = execute_batch_template(
        dataset_key="peak_settings",
        dataset=dataset,
        analysis_type=modality,
        workflow_template_id=f"{modality.lower()}.general",
        existing_processing={
            "analysis_steps": {"peak_detection": {"prominence": 0.035, "min_distance": 5, "max_peaks": 2}}
        },
    )
    state = out["state"]
    catalog = SimpleNamespace(
        root=tmp_path, load_entries=lambda token: [entry], live_provider_count=lambda modality=None: 1
    )
    service = ManagedLibraryCloudService(manager=SimpleNamespace(), hosted_catalog=catalog)
    service._authorize = lambda **kwargs: {"sub": "local regression", "status": "trial"}
    service._audit_search = lambda **kwargs: None
    response = service.search_spectral(
        analysis_type=modality,
        authorization=None,
        request_payload={
            "axis": state["axis"],
            "signal": state["normalized"],
            "metric": "cosine",
            "top_n": 1,
            "minimum_score": 0.45,
            "preprocessing_metadata": {"peak_detection": state["processing"]["analysis_steps"]["peak_detection"]},
        },
    )
    assert len(state["peaks"]) == 2
    assert response["rows"][0]["evidence"]["observed_peak_count"] == 2
    assert (
        response["rows"][0]["evidence"]["shared_peak_count"]
        == out["record"]["rows"][0]["evidence"]["shared_peak_count"]
    )
    assert response["match_status"] == out["record"]["summary"]["match_status"]


@pytest.mark.parametrize("modality", ["FTIR", "RAMAN"])
def test_cloud_low_confidence_candidate_is_preserved_without_identity(modality, tmp_path):
    service = ManagedLibraryCloudService(
        manager=SimpleNamespace(),
        hosted_catalog=SimpleNamespace(root=tmp_path, live_provider_count=lambda modality=None: 1),
    )
    row = {
        "rank": 1,
        "candidate_id": "weak",
        "candidate_name": "Weak candidate",
        "normalized_score": 0.6214,
        "confidence_band": "low",
        "evidence": {"shared_peak_count": 3},
    }
    response = service._build_spectral_response(
        analysis_type=modality, request_id="regression", rows=[row], minimum_score=0.45
    )
    assert response["match_status"] == "inconclusive"
    assert response["summary"]["top_match_id"] is None
    assert response["summary"]["top_candidate_id"] == "weak"
    assert response["rows"] == [row]
    assert response["caution_code"] == "spectral_low_confidence"


@pytest.mark.parametrize(
    "modality,view", [("FTIR", "processed"), ("FTIR", "raw"), ("FTIR", "normalized"), ("RAMAN", "normalized")]
)
def test_plot_units_follow_the_visible_signal(monkeypatch, modality, view):
    import importlib
    import dash
    from dash import dcc
    import dash_app.api_client as api_client

    try:
        dash.get_app()
    except Exception:
        dash.Dash(__name__, use_pages=True, pages_folder="", suppress_callback_exceptions=True)
    page = importlib.import_module(f"dash_app.pages.{modality.lower()}")
    raw = [98.0, 90.0, 96.0, 99.0]
    corrected = [1.0, 9.0, 3.0, 0.0]
    normalized = (np.asarray(corrected) / np.linalg.norm(corrected)).tolist()
    monkeypatch.setattr(
        api_client,
        "analysis_state_curves",
        lambda *_: {
            "temperature": [1000.0, 1100.0, 1200.0, 1300.0],
            "raw_signal": raw,
            "smoothed": corrected,
            "corrected": corrected,
            "normalized": normalized,
            "baseline": [],
            "peaks": [],
            "y_unit": "%" if modality == "FTIR" else "counts",
            "signal_role": "transmittance" if modality == "FTIR" else "intensity",
            "diagnostics": {"inverted_for_transmittance": modality == "FTIR"},
        },
    )
    settings = {
        "show_raw": view == "raw",
        "show_smoothed": False,
        "show_corrected": view == "processed",
        "show_normalized": view == "normalized",
        "show_peaks": False,
    }
    div = page._build_figure("project", "dataset", {}, "light", "en", plot_settings=settings)
    graph = next(c for c in div.children if isinstance(c, dcc.Graph))
    traces = [trace for trace in graph.figure.data if trace.visible != "legendonly"]
    expected = {"raw": raw, "processed": corrected, "normalized": normalized}[view]
    assert len(traces) == 1
    np.testing.assert_allclose(traces[0].y, expected)
    expected_title = {
        "raw": "Transmittance (%)",
        "processed": "Processed inverted transmittance (%)",
        "normalized": "Normalized intensity (a.u.)",
    }[view]
    assert graph.figure.layout.yaxis.title.text == expected_title
