from __future__ import annotations

import io
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from backend.library_cloud_service import ManagedLibraryCloudService
from core.batch_runner import (
    _match_xrd_reference_peaks,
    _rank_spectral_matches,
    execute_batch_template,
    filter_batch_summary_rows,
    normalize_batch_summary_rows,
    summarize_batch_outcomes,
)
from core.data_io import ThermalDataset, read_thermal_data
from core.processing_schema import set_tga_unit_mode
from core.reference_library import build_reference_library_package, get_reference_library_manager
from tests.test_backend_api import _write_mirror_root


def _manifest_etag(payload: dict) -> str:
    body = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(body).hexdigest()


def _make_tga_dataset(temperature_range, tga_signal, *, signal_unit="%"):
    return ThermalDataset(
        data=pd.DataFrame({"temperature": temperature_range, "signal": tga_signal}),
        metadata={
            "sample_name": "SyntheticTGA",
            "sample_mass": 10.0,
            "heating_rate": 20.0,
            "instrument": "TestInstrument",
            "vendor": "TestVendor",
            "display_name": "Synthetic TGA Run",
            "atmosphere": "Nitrogen",
            "atmosphere_status": "verified",
            "source_data_hash": "synthetic-tga-hash",
        },
        data_type="TGA",
        units={"temperature": "degC", "signal": signal_unit},
        original_columns={"temperature": "temperature", "signal": "signal"},
        file_path="",
    )


def _make_dta_dataset(thermal_dataset):
    dataset = thermal_dataset.copy()
    dataset.data_type = "DTA"
    dataset.units["signal"] = "uV"
    dataset.metadata.update(
        {
            "sample_name": "SyntheticDTA",
            "display_name": "Synthetic DTA Run",
            "vendor": "TestVendor",
            "instrument": "TestInstrument",
        }
    )
    return dataset


def _gaussian(axis, center, width, amplitude):
    return amplitude * np.exp(-0.5 * ((axis - center) / width) ** 2)


def _two_theta_from_d_spacing(d_spacing: float, wavelength_angstrom: float) -> float:
    return float(np.degrees(2.0 * np.arcsin(wavelength_angstrom / (2.0 * d_spacing))))


def _make_spectral_dataset(*, analysis_type: str, include_reference_library: bool = True, no_match: bool = False):
    axis = np.linspace(450.0, 1800.0, 420)
    if analysis_type.upper() == "FTIR":
        base = (
            _gaussian(axis, 720.0, 22.0, 0.9)
            + _gaussian(axis, 1115.0, 28.0, 1.3)
            + _gaussian(axis, 1510.0, 24.0, 0.8)
        )
        signal_unit = "a.u."
    else:
        base = (
            _gaussian(axis, 620.0, 18.0, 1.1)
            + _gaussian(axis, 1003.0, 15.0, 1.4)
            + _gaussian(axis, 1585.0, 20.0, 0.95)
        )
        signal_unit = "counts"

    signal = base + 0.02 * np.sin(axis / 45.0)
    metadata = {
        "sample_name": f"Synthetic{analysis_type.upper()}",
        "sample_mass": 1.0,
        "heating_rate": 1.0,
        "instrument": "SpecBench",
        "vendor": "TestVendor",
        "display_name": f"Synthetic {analysis_type.upper()} Spectrum",
        "source_data_hash": f"synthetic-{analysis_type.lower()}-hash",
    }
    if include_reference_library:
        if no_match:
            ref_signal = np.zeros_like(signal)
            metadata["spectral_reference_library"] = [
                {
                    "id": f"{analysis_type.lower()}_mismatch",
                    "name": "Intentional Mismatch",
                    "axis": axis.tolist(),
                    "signal": ref_signal.tolist(),
                }
            ]
        else:
            metadata["spectral_reference_library"] = [
                {
                    "id": f"{analysis_type.lower()}_polymer_a",
                    "name": "Polymer A",
                    "axis": axis.tolist(),
                    "signal": (signal * 0.98 + 0.01).tolist(),
                },
                {
                    "id": f"{analysis_type.lower()}_polymer_b",
                    "name": "Polymer B",
                    "axis": axis.tolist(),
                    "signal": np.roll(signal, 14).tolist(),
                },
            ]

    return ThermalDataset(
        data=pd.DataFrame({"temperature": axis, "signal": signal}),
        metadata=metadata,
        data_type=analysis_type.upper(),
        units={"temperature": "cm^-1", "signal": signal_unit},
        original_columns={"temperature": "wavenumber", "signal": "intensity"},
        file_path="",
    )


def _make_xrd_dataset(*, include_reference_library: bool = True, no_match: bool = False):
    axis = np.linspace(8.0, 88.0, 700)
    baseline = 18.0 + 0.03 * axis
    signal = (
        baseline
        + _gaussian(axis, 18.4, 0.25, 95.0)
        + _gaussian(axis, 33.2, 0.35, 160.0)
        + _gaussian(axis, 47.8, 0.45, 130.0)
        + _gaussian(axis, 63.5, 0.4, 84.0)
        + 0.8 * np.sin(axis / 4.0)
    )
    metadata = {
        "sample_name": "SyntheticXRD",
        "sample_mass": 1.0,
        "heating_rate": 1.0,
        "instrument": "XRDBench",
        "vendor": "TestVendor",
        "display_name": "Synthetic XRD Pattern",
        "source_data_hash": "synthetic-xrd-hash",
        "xrd_axis_role": "two_theta",
        "xrd_axis_unit": "degree_2theta",
        "xrd_wavelength_angstrom": 1.5406,
    }
    if include_reference_library:
        if no_match:
            metadata["xrd_reference_library"] = [
                {
                    "id": "xrd_phase_mismatch_a",
                    "name": "Mismatch A",
                    "reference_wavelength_angstrom": 1.5406,
                    "peaks": [
                        {"position": 11.2, "intensity": 1.0},
                        {"position": 25.8, "intensity": 0.7},
                        {"position": 42.1, "intensity": 0.9},
                        {"position": 78.6, "intensity": 0.65},
                    ],
                }
            ]
        else:
            metadata["xrd_reference_library"] = [
                {
                    "id": "xrd_phase_alpha",
                    "name": "Phase Alpha",
                    "reference_wavelength_angstrom": 1.5406,
                    "peaks": [
                        {"position": 18.37, "intensity": 0.62},
                        {"position": 33.18, "intensity": 1.0},
                        {"position": 47.76, "intensity": 0.84},
                        {"position": 63.52, "intensity": 0.51},
                        {"position": 72.05, "intensity": 0.22},
                    ],
                },
                {
                    "id": "xrd_phase_beta",
                    "name": "Phase Beta",
                    "reference_wavelength_angstrom": 1.5406,
                    "peaks": [
                        {"position": 21.85, "intensity": 0.63},
                        {"position": 35.75, "intensity": 0.95},
                        {"position": 52.45, "intensity": 0.88},
                        {"position": 66.25, "intensity": 0.55},
                    ],
                },
            ]

    return ThermalDataset(
        data=pd.DataFrame({"temperature": axis, "signal": signal}),
        metadata=metadata,
        data_type="XRD",
        units={"temperature": "degree_2theta", "signal": "counts"},
        original_columns={"temperature": "two_theta", "signal": "intensity"},
        file_path="",
    )


def test_execute_dsc_batch_template_saves_normalized_record(thermal_dataset):
    dataset = thermal_dataset.copy()
    dataset.metadata.update(
        {
            "vendor": "TestVendor",
            "display_name": "Synthetic DSC Run",
            "calibration_id": "DSC-CAL-01",
            "calibration_status": "verified",
        }
    )

    outcome = execute_batch_template(
        dataset_key="synthetic_dsc",
        dataset=dataset,
        analysis_type="DSC",
        workflow_template_id="dsc.polymer_tg",
        analysis_history=[{"event_id": "evt-batch-start"}],
        analyst_name="Ada",
        app_version="2.0",
        batch_run_id="batch_dsc_demo",
    )

    assert outcome["status"] == "saved"
    assert outcome["record"]["id"] == "dsc_synthetic_dsc"
    assert outcome["record"]["processing"]["workflow_template_id"] == "dsc.polymer_tg"
    assert outcome["record"]["processing"]["workflow_template_version"] == 2
    assert outcome["record"]["processing"]["method_context"]["batch_run_id"] == "batch_dsc_demo"
    assert outcome["record"]["processing"]["signal_pipeline"]["normalization"]["enabled"] is True
    assert outcome["record"]["provenance"]["batch_run_id"] == "batch_dsc_demo"
    assert outcome["record"]["review"]["batch_runner"] == "compare_workspace"
    assert outcome["validation"]["status"] in {"pass", "warn"}
    assert outcome["state"]["processing"]["workflow_template"] == "Polymer Tg"
    assert outcome["state"]["peaks"]
    assert "dtg" in outcome["state"]
    assert np.asarray(outcome["state"]["dtg"]).size > 0
    assert outcome["summary_row"]["execution_status"] == "saved"


def test_execute_dsc_batch_template_honors_normalization_override(thermal_dataset):
    dataset = thermal_dataset.copy()

    normalized = execute_batch_template(
        dataset_key="synthetic_dsc_norm_on",
        dataset=dataset,
        analysis_type="DSC",
        workflow_template_id="dsc.general",
        batch_run_id="batch_dsc_norm_on",
    )
    raw = execute_batch_template(
        dataset_key="synthetic_dsc_norm_off",
        dataset=dataset,
        analysis_type="DSC",
        workflow_template_id="dsc.general",
        existing_processing={"signal_pipeline": {"normalization": {"enabled": False}}},
        batch_run_id="batch_dsc_norm_off",
    )

    assert normalized["status"] == "saved"
    assert raw["status"] == "saved"
    assert normalized["record"]["processing"]["signal_pipeline"]["normalization"]["enabled"] is True
    assert raw["record"]["processing"]["signal_pipeline"]["normalization"]["enabled"] is False

    normalized_smoothed = np.asarray(normalized["state"]["smoothed"], dtype=float)
    raw_smoothed = np.asarray(raw["state"]["smoothed"], dtype=float)

    # PR-9: this fixture declares an already-specific unit (mW/mg), so
    # normalization must be a no-op even when enabled — dividing again
    # would be a double normalization.
    if str((dataset.units or {}).get("signal") or "") in {"mW/mg", "W/g"}:
        np.testing.assert_allclose(
            normalized_smoothed, raw_smoothed, rtol=1e-6, atol=1e-9
        )
        assert normalized["record"]["summary"]["normalization_applied"] is False
    else:
        np.testing.assert_allclose(
            normalized_smoothed,
            raw_smoothed / float(dataset.metadata["sample_mass"]),
            rtol=1e-6,
            atol=1e-9,
        )


def test_execute_tga_batch_template_saves_normalized_record(temperature_range, tga_signal):
    dataset = _make_tga_dataset(temperature_range, tga_signal)

    outcome = execute_batch_template(
        dataset_key="synthetic_tga",
        dataset=dataset,
        analysis_type="TGA",
        workflow_template_id="tga.single_step_decomposition",
        analysis_history=[{"event_id": "evt-batch-start"}],
        analyst_name="Ada",
        app_version="2.0",
        batch_run_id="batch_tga_demo",
    )

    assert outcome["status"] == "saved"
    assert outcome["record"]["id"] == "tga_synthetic_tga"
    assert outcome["record"]["processing"]["workflow_template_id"] == "tga.single_step_decomposition"
    assert outcome["record"]["processing"]["workflow_template_version"] == 2
    assert outcome["record"]["processing"]["method_context"]["batch_run_id"] == "batch_tga_demo"
    assert outcome["record"]["processing"]["method_context"]["tga_unit_mode_declared"] == "auto"
    assert outcome["record"]["processing"]["method_context"]["tga_unit_mode_resolved"] == "percent"
    assert outcome["record"]["processing"]["method_context"]["tga_unit_auto_inference_used"] is True
    assert outcome["record"]["provenance"]["batch_run_id"] == "batch_tga_demo"
    assert outcome["state"]["tga_result"] is not None
    assert outcome["summary_row"]["step_count"] >= 1
    assert outcome["summary_row"]["execution_status"] == "saved"


def test_execute_dta_batch_template_saves_normalized_record_with_general_default(thermal_dataset):
    dataset = _make_dta_dataset(thermal_dataset)

    outcome = execute_batch_template(
        dataset_key="synthetic_dta",
        dataset=dataset,
        analysis_type="DTA",
        workflow_template_id="dta.general",
        analysis_history=[{"event_id": "evt-batch-start"}],
        analyst_name="Ada",
        app_version="2.0",
        batch_run_id="batch_dta_demo",
    )

    assert outcome["status"] == "saved"
    assert outcome["record"]["id"] == "dta_synthetic_dta"
    assert outcome["record"]["processing"]["workflow_template_id"] == "dta.general"
    assert outcome["record"]["processing"]["method_context"]["batch_run_id"] == "batch_dta_demo"
    assert outcome["record"]["provenance"]["batch_run_id"] == "batch_dta_demo"
    assert outcome["record"]["review"]["batch_runner"] == "compare_workspace"
    assert outcome["validation"]["status"] in {"pass", "warn"}
    assert outcome["state"]["processing"]["workflow_template"] == "General DTA"
    assert outcome["summary_row"]["execution_status"] == "saved"


def test_execute_dta_batch_template_honors_thermal_events_override(thermal_dataset):
    dataset = _make_dta_dataset(thermal_dataset)

    outcome = execute_batch_template(
        dataset_key="synthetic_dta",
        dataset=dataset,
        analysis_type="DTA",
        workflow_template_id="dta.thermal_events",
        batch_run_id="batch_dta_events",
    )

    assert outcome["status"] == "saved"
    assert outcome["analysis_type"] == "DTA"
    assert outcome["record"]["processing"]["workflow_template_id"] == "dta.thermal_events"
    assert outcome["record"]["processing"]["workflow_template"] == "Thermal Event Screening"
    assert outcome["summary_row"]["workflow_template_id"] == "dta.thermal_events"


def test_execute_ftir_batch_template_returns_ranked_similarity_matches():
    dataset = _make_spectral_dataset(analysis_type="FTIR")

    outcome = execute_batch_template(
        dataset_key="synthetic_ftir",
        dataset=dataset,
        analysis_type="FTIR",
        workflow_template_id="ftir.general",
        batch_run_id="batch_ftir_demo",
    )

    assert outcome["status"] == "saved"
    assert outcome["record"]["id"] == "ftir_synthetic_ftir"
    assert outcome["record"]["summary"]["match_status"] == "matched"
    assert outcome["record"]["summary"]["top_match_id"] == "ftir_polymer_a"
    assert outcome["record"]["summary"]["confidence_band"] in {"high", "medium", "low"}
    assert outcome["record"]["summary"]["library_result_source"] == "dataset_embedded"
    assert outcome["record"]["summary"]["library_access_mode"] in {"not_configured", "limited_cached_fallback"}
    assert outcome["record"]["summary"]["library_offline_limited_mode"] is True
    assert outcome["record"]["rows"][0]["normalized_score"] >= outcome["record"]["rows"][-1]["normalized_score"]
    assert outcome["record"]["rows"][0]["evidence"]["shared_peak_count"] >= 1
    assert outcome["summary_row"]["match_status"] == "matched"


def test_execute_raman_batch_template_handles_no_match_without_failing():
    dataset = _make_spectral_dataset(analysis_type="RAMAN", no_match=True)

    outcome = execute_batch_template(
        dataset_key="synthetic_raman",
        dataset=dataset,
        analysis_type="RAMAN",
        workflow_template_id="raman.general",
        batch_run_id="batch_raman_demo",
    )

    assert outcome["status"] == "saved"
    assert outcome["record"]["id"] == "raman_synthetic_raman"
    assert outcome["record"]["summary"]["match_status"] == "no_match"
    assert outcome["record"]["summary"]["caution_code"] == "spectral_no_match"
    assert outcome["record"]["review"]["caution"]["code"] == "spectral_no_match"
    assert outcome["summary_row"]["execution_status"] == "saved"
    assert outcome["summary_row"]["match_status"] == "no_match"


def test_execute_ftir_batch_template_similarity_is_deterministic():
    dataset = _make_spectral_dataset(analysis_type="FTIR")

    first = execute_batch_template(
        dataset_key="synthetic_ftir",
        dataset=dataset,
        analysis_type="FTIR",
        workflow_template_id="ftir.general",
        batch_run_id="batch_ftir_first",
    )
    second = execute_batch_template(
        dataset_key="synthetic_ftir",
        dataset=dataset,
        analysis_type="FTIR",
        workflow_template_id="ftir.general",
        batch_run_id="batch_ftir_second",
    )

    first_processing = dict(first["record"]["processing"])
    second_processing = dict(second["record"]["processing"])
    first_context = dict(first_processing["method_context"])
    second_context = dict(second_processing["method_context"])
    first_context.pop("batch_run_id", None)
    second_context.pop("batch_run_id", None)
    first_processing["method_context"] = first_context
    second_processing["method_context"] = second_context

    assert first["status"] == second["status"] == "saved"
    assert first_processing == second_processing
    assert first["record"]["summary"] == second["record"]["summary"]
    assert first["record"]["rows"] == second["record"]["rows"]


def test_execute_xrd_batch_template_returns_ranked_candidate_match_with_confidence_context():
    dataset = _make_xrd_dataset()

    outcome = execute_batch_template(
        dataset_key="synthetic_xrd",
        dataset=dataset,
        analysis_type="XRD",
        workflow_template_id="xrd.general",
        batch_run_id="batch_xrd_demo",
    )

    assert outcome["status"] == "saved"
    assert outcome["record"]["id"] == "xrd_synthetic_xrd"
    assert outcome["record"]["processing"]["workflow_template_id"] == "xrd.general"
    assert outcome["record"]["processing"]["method_context"]["xrd_peak_detection_method"] == "scipy_find_peaks"
    assert outcome["record"]["processing"]["method_context"]["xrd_peak_ranking"] == "prominence_desc_then_position_asc"
    assert outcome["record"]["summary"]["peak_count"] >= 3
    assert outcome["record"]["summary"]["match_status"] == "matched"
    assert outcome["record"]["summary"]["top_phase_id"] == "xrd_phase_alpha"
    assert outcome["record"]["summary"]["top_candidate_id"] == "xrd_phase_alpha"
    assert outcome["record"]["summary"]["top_candidate_name"] == "Phase Alpha"
    assert outcome["record"]["summary"]["top_candidate_score"] == outcome["record"]["summary"]["top_phase_score"]
    assert outcome["record"]["summary"]["library_result_source"] == "dataset_embedded"
    assert outcome["record"]["summary"]["library_offline_limited_mode"] is True
    assert outcome["record"]["summary"]["confidence_band"] in {"high", "medium", "low"}
    assert outcome["summary_row"]["peak_count"] == outcome["record"]["summary"]["peak_count"]
    assert outcome["summary_row"]["execution_status"] == "saved"

    rows = list(outcome["record"]["rows"])
    ranks = [row["rank"] for row in rows]
    assert ranks == sorted(ranks)
    scores = [row["normalized_score"] for row in rows]
    assert scores == sorted(scores, reverse=True)
    assert rows[0]["evidence"]["shared_peak_count"] >= 3
    assert rows[0]["evidence"]["mean_delta_position"] is not None
    assert "unmatched_major_peak_positions" in rows[0]["evidence"]
    assert "matched_peak_pairs" in rows[0]["evidence"]
    assert "unmatched_observed_peaks" in rows[0]["evidence"]
    assert "unmatched_reference_peaks" in rows[0]["evidence"]
    assert rows[0]["evidence"]["matched_peak_pairs"][0]["observed_index"] >= 0
    assert rows[0]["evidence"]["matched_peak_pairs"][0]["reference_index"] >= 0


def test_rank_spectral_matches_uses_selected_metric_for_scoring_and_ranking(monkeypatch):
    axis = np.asarray([0.0, 1.0, 2.0], dtype=float)
    references = [
        {"candidate_id": "ref_a", "candidate_name": "Ref A", "axis": axis, "signal": np.asarray([1.0, 0.0, 0.0], dtype=float)},
        {"candidate_id": "ref_b", "candidate_name": "Ref B", "axis": axis, "signal": np.asarray([2.0, 0.0, 0.0], dtype=float)},
    ]

    monkeypatch.setattr("core.batch_runner._apply_spectral_smoothing", lambda signal, config: np.asarray(signal, dtype=float))
    monkeypatch.setattr("core.batch_runner._normalize_spectral_signal", lambda signal, config: (np.asarray(signal, dtype=float), True, ""))
    monkeypatch.setattr(
        "core.batch_runner._detect_spectral_peaks",
        lambda axis, signal, config: ([{"position": float(axis[0]), "intensity": float(signal[0])}], False, ""),
    )

    def fake_similarity(query_signal, reference_signal, metric):
        token = float(reference_signal[0])
        if metric == "cosine":
            return 0.9 if token == 1.0 else 0.2
        if metric == "pearson":
            return 0.1 if token == 1.0 else 0.95
        raise AssertionError(metric)

    monkeypatch.setattr("core.batch_runner._spectral_similarity", fake_similarity)

    cosine_rows = _rank_spectral_matches(
        axis=axis,
        query_signal=np.asarray([1.0, 0.5, 0.0], dtype=float),
        observed_peaks=[{"position": 0.0, "intensity": 1.0}],
        references=references,
        matching_config={"metric": "cosine", "top_n": 1, "minimum_score": 0.4},
        peak_config={},
    )
    pearson_rows = _rank_spectral_matches(
        axis=axis,
        query_signal=np.asarray([1.0, 0.5, 0.0], dtype=float),
        observed_peaks=[{"position": 0.0, "intensity": 1.0}],
        references=references,
        matching_config={"metric": "pearson", "top_n": 1, "minimum_score": 0.4},
        peak_config={},
    )

    assert cosine_rows[0]["candidate_id"] == "ref_a"
    assert cosine_rows[0]["evidence"]["metric"] == "cosine"
    assert pearson_rows[0]["candidate_id"] == "ref_b"
    assert pearson_rows[0]["evidence"]["metric"] == "pearson"


@pytest.mark.parametrize("metric", ["cosine", "pearson", "cosine_prerank_then_pearson_peak_overlap"])
def test_rank_spectral_matches_reports_unrelated_spectrum_as_no_match(metric):
    """Regression: scores were rescaled as (c + 1) / 2, so a spectrum sharing
    no band with the query scored 0.5 and cleared the 0.45 minimum as 'low'."""
    axis = np.linspace(400.0, 4000.0, 1800)

    def bands(*centers):
        return sum(np.exp(-0.5 * ((axis - c) / 15.0) ** 2) for c in centers)

    query = bands(1000.0, 1600.0, 2900.0)
    rows = _rank_spectral_matches(
        axis=axis,
        query_signal=query / np.linalg.norm(query),
        observed_peaks=[{"position": c} for c in (1000.0, 1600.0, 2900.0)],
        references=[
            {"candidate_id": "same", "candidate_name": "Same", "axis": axis, "signal": query},
            {"candidate_id": "unrelated", "candidate_name": "Unrelated", "axis": axis, "signal": bands(700.0, 1250.0, 3400.0)},
        ],
        matching_config={"metric": metric, "top_n": 2, "minimum_score": 0.45},
        peak_config={},
    )
    by_id = {row["candidate_id"]: row for row in rows}

    assert by_id["same"]["normalized_score"] == pytest.approx(1.0, abs=1e-3)
    assert by_id["same"]["confidence_band"] == "high"
    assert by_id["unrelated"]["normalized_score"] < 0.05
    assert by_id["unrelated"]["confidence_band"] == "no_match"


def test_execute_ftir_batch_template_prefers_cloud_search_when_configured(monkeypatch):
    dataset = _make_spectral_dataset(analysis_type="FTIR")
    captured: dict[str, object] = {}

    class _StubCloudClient:
        configured = True
        last_error = ""

        def search(self, *, analysis_type, payload):
            assert analysis_type == "FTIR"
            captured["payload"] = payload
            return {
                "request_id": "cloud_req_123",
                "analysis_type": "FTIR",
                "match_status": "matched",
                "candidate_count": 1,
                "rows": [
                    {
                        "rank": 1,
                        "candidate_id": "cloud_ref_ftir_1",
                        "candidate_name": "Cloud FTIR Ref",
                        "normalized_score": 0.91,
                        "confidence_band": "high",
                        "library_provider": "openspecy",
                        "library_package": "openspecy_ftir_cloud",
                        "library_version": "2026.03",
                        "evidence": {"shared_peak_count": 4, "peak_overlap_ratio": 0.66},
                    }
                ],
                "caution_code": "",
                "caution_message": "",
                "library_provider": "openspecy",
                "library_package": "openspecy_ftir_cloud",
                "library_version": "2026.03",
                "library_access_mode": "cloud_full_access",
                "library_result_source": "cloud_search",
                "library_provider_scope": ["openspecy"],
                "library_offline_limited_mode": False,
            }

    monkeypatch.setattr("core.batch_runner.get_library_cloud_client", lambda: _StubCloudClient())

    outcome = execute_batch_template(
        dataset_key="synthetic_ftir",
        dataset=dataset,
        analysis_type="FTIR",
        workflow_template_id="ftir.general",
        batch_run_id="batch_ftir_cloud_demo",
    )

    assert outcome["status"] == "saved"
    assert outcome["record"]["summary"]["library_result_source"] == "cloud_search"
    assert outcome["record"]["summary"]["library_access_mode"] == "cloud_full_access"
    assert outcome["record"]["summary"]["library_request_id"] == "cloud_req_123"
    assert outcome["record"]["summary"]["top_match_id"] == "cloud_ref_ftir_1"
    assert outcome["record"]["rows"][0]["library_provider"] == "openspecy"
    assert captured["payload"]["metric"] == "cosine"


def test_managed_cloud_spectral_search_forwards_metric_to_ranker(monkeypatch, tmp_path):
    class _HostedCatalog:
        def live_provider_count(self, modality=None):
            return 1

        def __init__(self, root):
            self.root = root

        def load_entries(self, token):
            assert token == "FTIR"
            return [
                {
                    "candidate_id": "hosted_ref_1",
                    "candidate_name": "Hosted Ref 1",
                    "axis": [1.0, 2.0, 3.0],
                    "signal": [0.1, 0.2, 0.3],
                    "provider": "openspecy",
                    "package_id": "openspecy_ftir_hosted",
                    "package_version": "2026.03",
                }
            ]

    service = ManagedLibraryCloudService(manager=SimpleNamespace(), hosted_catalog=_HostedCatalog(tmp_path))
    service._authorize = lambda **kwargs: {"sub": "tester", "status": "trial"}
    service._audit_search = lambda **kwargs: None

    monkeypatch.setattr("core.batch_runner._sorted_axis_signal", lambda axis, signal: (axis, signal))
    monkeypatch.setattr("core.batch_runner._apply_spectral_smoothing", lambda signal, config: signal)
    monkeypatch.setattr("core.batch_runner._normalize_spectral_signal", lambda signal, config: (signal, True, ""))
    monkeypatch.setattr(
        "core.batch_runner._detect_spectral_peaks",
        lambda axis, signal, config: ([{"position": float(axis[0]), "intensity": float(signal[0])}], False, ""),
    )
    captured: dict[str, object] = {}

    def fake_rank(*, axis, query_signal, observed_peaks, references, matching_config, peak_config):
        captured["matching_config"] = dict(matching_config)
        return [
            {
                "rank": 1,
                "candidate_id": "hosted_ref_1",
                "candidate_name": "Hosted Ref 1",
                "normalized_score": 0.91,
                "confidence_band": "high",
                "library_provider": "openspecy",
                "library_package": "openspecy_ftir_hosted",
                "library_version": "2026.03",
                "evidence": {"metric": matching_config["metric"]},
            }
        ]

    monkeypatch.setattr("core.batch_runner._rank_spectral_matches", fake_rank)

    response = service.search_spectral(
        analysis_type="FTIR",
        request_payload={
            "axis": [1.0, 2.0, 3.0],
            "signal": [0.1, 0.2, 0.3],
            "metric": "pearson",
            "top_n": 1,
            "minimum_score": 0.4,
        },
        authorization="Bearer ignored",
    )

    assert captured["matching_config"]["metric"] == "pearson"
    assert response["rows"][0]["evidence"]["metric"] == "pearson"


def test_execute_xrd_batch_template_uses_reference_d_spacing_for_non_cu_wavelength():
    reference_d_spacings = [4.828, 2.698, 1.902, 1.466]
    dataset_wavelength = 1.002
    axis = np.linspace(8.0, 70.0, 700)
    signal = 18.0 + 0.025 * axis
    amplitudes = [95.0, 160.0, 130.0, 84.0]
    for d_spacing, amplitude in zip(reference_d_spacings, amplitudes):
        signal += _gaussian(axis, _two_theta_from_d_spacing(d_spacing, dataset_wavelength), 0.28, amplitude)

    dataset = ThermalDataset(
        data=pd.DataFrame({"temperature": axis, "signal": signal}),
        metadata={
            "sample_name": "ShiftedXRD",
            "display_name": "Shifted XRD Pattern",
            "source_data_hash": "shifted-xrd-hash",
            "xrd_axis_role": "two_theta",
            "xrd_axis_unit": "degree_2theta",
            "xrd_wavelength_angstrom": dataset_wavelength,
            "xrd_reference_library": [
                {
                    "id": "xrd_phase_alpha_shifted",
                    "name": "Phase Alpha Shifted",
                    "peaks": [
                        {
                            "position": _two_theta_from_d_spacing(d_spacing, 1.5406),
                            "d_spacing": d_spacing,
                            "intensity": intensity,
                        }
                        for d_spacing, intensity in zip(reference_d_spacings, [0.62, 1.0, 0.84, 0.51])
                    ],
                },
                {
                    "id": "xrd_phase_beta_shifted",
                    "name": "Phase Beta Shifted",
                    "peaks": [
                        {
                            "position": _two_theta_from_d_spacing(d_spacing, 1.5406),
                            "d_spacing": d_spacing,
                            "intensity": intensity,
                        }
                        for d_spacing, intensity in zip([3.97, 2.51, 1.74, 1.41], [0.63, 0.95, 0.88, 0.55])
                    ],
                },
            ],
        },
        data_type="XRD",
        units={"temperature": "degree_2theta", "signal": "counts"},
        original_columns={"temperature": "two_theta", "signal": "intensity"},
        file_path="",
    )

    outcome = execute_batch_template(
        dataset_key="shifted_xrd",
        dataset=dataset,
        analysis_type="XRD",
        workflow_template_id="xrd.general",
        batch_run_id="batch_xrd_shifted",
    )

    assert outcome["status"] == "saved"
    assert outcome["record"]["summary"]["match_status"] == "matched"
    assert outcome["record"]["summary"]["top_phase_id"] == "xrd_phase_alpha_shifted"
    assert outcome["record"]["summary"]["match_coordinate_space"] == "two_theta"
    assert outcome["record"]["rows"][0]["evidence"]["comparison_space"] == "two_theta"


def test_execute_xrd_batch_template_is_deterministic_for_candidate_match_and_peak_limit_override():
    dataset = _make_xrd_dataset()
    existing_processing = {
        "analysis_type": "XRD",
        "workflow_template_id": "xrd.general",
        "analysis_steps": {
            "peak_detection": {"prominence": 0.14, "distance": 9, "width": 3, "max_peaks": 3},
        },
        "method_context": {
            "xrd_match_top_n": 2,
        },
    }

    first = execute_batch_template(
        dataset_key="synthetic_xrd",
        dataset=dataset,
        analysis_type="XRD",
        workflow_template_id="xrd.general",
        existing_processing=existing_processing,
        batch_run_id="batch_xrd_first",
    )
    second = execute_batch_template(
        dataset_key="synthetic_xrd",
        dataset=dataset,
        analysis_type="XRD",
        workflow_template_id="xrd.general",
        existing_processing=existing_processing,
        batch_run_id="batch_xrd_second",
    )

    first_processing = dict(first["record"]["processing"])
    second_processing = dict(second["record"]["processing"])
    first_context = dict(first_processing["method_context"])
    second_context = dict(second_processing["method_context"])
    first_context.pop("batch_run_id", None)
    second_context.pop("batch_run_id", None)
    first_processing["method_context"] = first_context
    second_processing["method_context"] = second_context

    assert first["status"] == second["status"] == "saved"
    assert first_processing == second_processing
    assert first["record"]["summary"] == second["record"]["summary"]
    assert first["record"]["rows"] == second["record"]["rows"]
    assert first["record"]["summary"]["peak_count"] <= 3
    assert first["record"]["summary"]["candidate_count"] <= 2


def test_execute_xrd_batch_template_keeps_no_match_as_cautionary_saved_output():
    dataset = _make_xrd_dataset(no_match=True)

    outcome = execute_batch_template(
        dataset_key="synthetic_xrd",
        dataset=dataset,
        analysis_type="XRD",
        workflow_template_id="xrd.general",
        batch_run_id="batch_xrd_no_match",
    )

    assert outcome["status"] == "saved"
    assert outcome["record"]["summary"]["match_status"] == "no_match"
    assert outcome["record"]["summary"]["confidence_band"] == "no_match"
    assert outcome["record"]["summary"]["caution_code"] == "xrd_no_match"
    assert outcome["record"]["summary"]["top_candidate_id"] == "xrd_phase_mismatch_a"
    assert outcome["record"]["summary"]["top_candidate_name"] == "Mismatch A"
    assert outcome["record"]["summary"]["top_candidate_score"] is not None
    assert outcome["record"]["summary"]["top_candidate_reason_below_threshold"]
    assert outcome["record"]["summary"]["top_candidate_unmatched_major_peak_count"] >= 0
    assert outcome["record"]["summary"]["top_candidate_weighted_overlap_score"] is not None
    assert outcome["record"]["summary"]["top_candidate_coverage_ratio"] is not None
    assert "matched_peak_pairs" in outcome["record"]["rows"][0]["evidence"]
    assert "unmatched_observed_peaks" in outcome["record"]["rows"][0]["evidence"]
    assert "unmatched_reference_peaks" in outcome["record"]["rows"][0]["evidence"]
    assert "screening result" in outcome["record"]["summary"]["caution_message"].lower()
    assert outcome["record"]["review"]["caution"]["code"] == "xrd_no_match"
    assert outcome["record"]["review"]["caution"]["top_candidate_name"] == "Mismatch A"
    assert outcome["summary_row"]["match_status"] == "no_match"


def test_execute_xrd_batch_template_surfaces_missing_wavelength_provenance_in_summary():
    dataset = _make_xrd_dataset()
    dataset.metadata.pop("xrd_wavelength_angstrom", None)

    outcome = execute_batch_template(
        dataset_key="synthetic_xrd_missing_lambda",
        dataset=dataset,
        analysis_type="XRD",
        workflow_template_id="xrd.general",
        batch_run_id="batch_xrd_missing_lambda",
    )

    assert outcome["status"] == "saved"
    assert outcome["record"]["summary"]["xrd_provenance_state"] == "incomplete"
    assert "wavelength" in outcome["record"]["summary"]["xrd_provenance_warning"].lower()
    assert "wavelength" in " ".join(outcome["validation"]["warnings"]).lower()


def test_execute_xrd_batch_template_blocks_stable_match_when_axis_mapping_requires_review():
    dataset = _make_xrd_dataset(include_reference_library=False)
    dataset.metadata["xrd_axis_mapping_review_required"] = True
    dataset.metadata["xrd_stable_matching_blocked"] = True

    outcome = execute_batch_template(
        dataset_key="synthetic_xrd_review",
        dataset=dataset,
        analysis_type="XRD",
        workflow_template_id="xrd.general",
        batch_run_id="batch_xrd_review_block",
    )

    assert outcome["status"] == "blocked"
    assert outcome["record"] is None
    assert outcome["validation"]["status"] == "fail"
    assert any("2theta/angle confirmation" in issue.lower() for issue in outcome["validation"]["issues"])


def test_execute_batch_template_uses_installed_global_reference_libraries(monkeypatch, tmp_path):
    mirror_root = _write_mirror_root(tmp_path / "reference_library_mirror")
    monkeypatch.setenv("MATERIALSCOPE_LIBRARY_MIRROR_ROOT", str(mirror_root))
    # Keep the hosted-catalog fallback and CWD-relative job state inside the test sandbox.
    monkeypatch.setenv("MATERIALSCOPE_LIBRARY_HOSTED_ROOT", str(tmp_path / "reference_library_hosted"))
    monkeypatch.chdir(tmp_path)
    manager = get_reference_library_manager()
    manager.sync(force=True, package_ids=["openspecy_ftir_0001", "cod_xrd_0001"])

    spectral_dataset = _make_spectral_dataset(analysis_type="FTIR", include_reference_library=False)
    spectral_outcome = execute_batch_template(
        dataset_key="synthetic_ftir_global",
        dataset=spectral_dataset,
        analysis_type="FTIR",
        workflow_template_id="ftir.general",
        batch_run_id="batch_ftir_global",
    )

    assert spectral_outcome["status"] == "saved"
    assert spectral_outcome["record"]["summary"]["library_package"] == "openspecy_ftir_0001"
    assert spectral_outcome["record"]["summary"]["library_provider"] == "OpenSpecy"
    assert spectral_outcome["record"]["summary"]["library_cache_status"] == "warm"
    assert spectral_outcome["record"]["rows"][0]["library_package"] == "openspecy_ftir_0001"

    xrd_dataset = _make_xrd_dataset(include_reference_library=False)
    xrd_outcome = execute_batch_template(
        dataset_key="synthetic_xrd_global",
        dataset=xrd_dataset,
        analysis_type="XRD",
        workflow_template_id="xrd.general",
        batch_run_id="batch_xrd_global",
    )

    assert xrd_outcome["status"] == "saved"
    assert xrd_outcome["record"]["summary"]["library_package"] == "cod_xrd_0001"
    assert xrd_outcome["record"]["summary"]["library_provider"] == "COD"
    assert xrd_outcome["record"]["summary"]["library_cache_status"] == "warm"
    assert xrd_outcome["record"]["summary"]["top_candidate_package"] == "cod_xrd_0001"
    assert xrd_outcome["record"]["rows"][0]["library_package"] == "cod_xrd_0001"


def test_execute_batch_template_blocks_failed_validation(thermal_dataset):
    dataset = thermal_dataset.copy()
    dataset.data.loc[10, "temperature"] = dataset.data.loc[9, "temperature"]

    outcome = execute_batch_template(
        dataset_key="broken_dsc",
        dataset=dataset,
        analysis_type="DSC",
        workflow_template_id="dsc.general",
        batch_run_id="batch_broken_demo",
    )

    assert outcome["status"] == "blocked"
    assert outcome["record"] is None
    assert outcome["state"] is None
    assert outcome["validation"]["status"] == "fail"
    assert "strictly increasing" in " ".join(outcome["validation"]["issues"])
    assert outcome["summary_row"]["execution_status"] == "blocked"


def test_batch_summary_helpers_normalize_legacy_error_rows():
    rows = [
        {"dataset_key": "run_a", "execution_status": "saved"},
        {"dataset_key": "run_b", "execution_status": "blocked", "failure_reason": "Validation blocked", "error_id": "TA-DSC-1"},
        {"dataset_key": "run_c", "execution_status": "error", "message": "Processor exploded", "error_id": "TA-DSC-2"},
    ]

    normalized = normalize_batch_summary_rows(rows)
    totals = summarize_batch_outcomes(rows)
    failed_only = filter_batch_summary_rows(rows, execution_status="failed")

    assert [row["execution_status"] for row in normalized] == ["saved", "blocked", "failed"]
    assert normalized[2]["failure_reason"] == "Processor exploded"
    assert totals == {"total": 3, "saved": 1, "blocked": 1, "failed": 1}
    assert [row["dataset_key"] for row in failed_only] == ["run_c"]


def test_execute_dsc_batch_template_is_deterministic_for_same_input_and_template(thermal_dataset):
    dataset = thermal_dataset.copy()
    dataset.metadata.update(
        {
            "vendor": "TestVendor",
            "display_name": "Synthetic DSC Run",
            "calibration_id": "DSC-CAL-01",
            "calibration_status": "verified",
        }
    )

    first = execute_batch_template(
        dataset_key="synthetic_dsc",
        dataset=dataset,
        analysis_type="DSC",
        workflow_template_id="dsc.polymer_tg",
        batch_run_id="batch_dsc_first",
    )
    second = execute_batch_template(
        dataset_key="synthetic_dsc",
        dataset=dataset,
        analysis_type="DSC",
        workflow_template_id="dsc.polymer_tg",
        batch_run_id="batch_dsc_second",
    )

    first_processing = dict(first["record"]["processing"])
    second_processing = dict(second["record"]["processing"])
    first_context = dict(first_processing["method_context"])
    second_context = dict(second_processing["method_context"])
    first_context.pop("batch_run_id", None)
    second_context.pop("batch_run_id", None)
    first_processing["method_context"] = first_context
    second_processing["method_context"] = second_context

    assert first["status"] == second["status"] == "saved"
    assert first_processing == second_processing
    assert first["record"]["summary"] == second["record"]["summary"]
    assert first["record"]["rows"] == second["record"]["rows"]
    np.testing.assert_allclose(first["state"]["corrected"], second["state"]["corrected"])


def test_execute_tga_batch_template_is_deterministic_for_same_input_and_template(temperature_range, tga_signal):
    dataset = _make_tga_dataset(temperature_range, tga_signal)

    first = execute_batch_template(
        dataset_key="synthetic_tga",
        dataset=dataset,
        analysis_type="TGA",
        workflow_template_id="tga.single_step_decomposition",
        batch_run_id="batch_tga_first",
    )
    second = execute_batch_template(
        dataset_key="synthetic_tga",
        dataset=dataset,
        analysis_type="TGA",
        workflow_template_id="tga.single_step_decomposition",
        batch_run_id="batch_tga_second",
    )

    first_processing = dict(first["record"]["processing"])
    second_processing = dict(second["record"]["processing"])
    first_context = dict(first_processing["method_context"])
    second_context = dict(second_processing["method_context"])
    first_context.pop("batch_run_id", None)
    second_context.pop("batch_run_id", None)
    first_processing["method_context"] = first_context
    second_processing["method_context"] = second_context

    assert first["status"] == second["status"] == "saved"
    assert first_processing == second_processing
    assert first["record"]["summary"] == second["record"]["summary"]
    assert first["record"]["rows"] == second["record"]["rows"]
    np.testing.assert_allclose(first["state"]["smoothed"], second["state"]["smoothed"])


def test_execute_tga_batch_template_preserves_explicit_absolute_mass_mode(temperature_range, tga_percent_signal):
    dataset = _make_tga_dataset(temperature_range, tga_percent_signal, signal_unit="")
    dataset.metadata["sample_mass"] = 100.0
    existing_processing = set_tga_unit_mode(
        {"workflow_template_id": "tga.general", "workflow_template": "General TGA"},
        "absolute_mass",
    )

    outcome = execute_batch_template(
        dataset_key="explicit_mass_tga",
        dataset=dataset,
        analysis_type="TGA",
        workflow_template_id="tga.general",
        existing_processing=existing_processing,
        batch_run_id="batch_explicit_mass_tga",
    )

    method_context = outcome["record"]["processing"]["method_context"]
    assert outcome["status"] == "saved"
    assert method_context["tga_unit_mode_declared"] == "absolute_mass"
    assert method_context["tga_unit_mode_resolved"] == "absolute_mass"
    assert method_context["tga_unit_auto_inference_used"] is False
    assert method_context["tga_unit_reference_source"] == "initial_mass_mg"


def _make_ftir_transmittance_dataset():
    axis = np.linspace(450.0, 1800.0, 420)
    absorbance = (
        _gaussian(axis, 720.0, 22.0, 0.9)
        + _gaussian(axis, 1115.0, 28.0, 1.3)
        + _gaussian(axis, 1510.0, 24.0, 0.8)
    )
    signal = 100.0 - absorbance * 50.0
    metadata = {
        "sample_name": "SyntheticFTIRTransmittance",
        "sample_mass": 1.0,
        "heating_rate": 1.0,
        "instrument": "SpecBench",
        "vendor": "TestVendor",
        "display_name": "Synthetic FTIR Transmittance",
        "source_data_hash": "synthetic-ftir-transmittance-hash",
    }
    return ThermalDataset(
        data=pd.DataFrame({"temperature": axis, "signal": signal}),
        metadata=metadata,
        data_type="FTIR",
        units={"temperature": "cm^-1", "signal": "transmittance"},
        original_columns={"temperature": "wavenumber", "signal": "transmittance"},
        file_path="",
    )


def test_ftir_transmittance_inversion_detects_troughs_as_peaks():
    dataset = _make_ftir_transmittance_dataset()
    outcome = execute_batch_template(
        dataset_key="synthetic_ftir_t",
        dataset=dataset,
        analysis_type="FTIR",
        workflow_template_id="ftir.general",
        batch_run_id="batch_ftir_t_demo",
    )
    assert outcome["status"] == "saved"
    diagnostics = outcome["state"]["diagnostics"]
    assert diagnostics["signal_role"] == "transmittance"
    assert diagnostics["inverted_for_transmittance"] is True
    assert len(outcome["state"]["peaks"]) >= 3
    # Ensure corrected signal has positive peaks (inverted troughs)
    corrected = np.asarray(outcome["state"]["corrected"])
    assert np.max(corrected) > 0
    # Baseline should not be suppressed for this clean synthetic data
    assert not diagnostics.get("baseline_suppressed", False)
    # No double inversion: raw signal max ~100, min lower
    raw_signal = dataset.data["signal"].values
    assert np.max(raw_signal) > 90
    assert np.min(raw_signal) < 90


def test_ftir_absorbance_no_inversion():
    dataset = _make_spectral_dataset(analysis_type="FTIR")
    dataset.units["signal"] = "absorbance"
    outcome = execute_batch_template(
        dataset_key="synthetic_ftir_a",
        dataset=dataset,
        analysis_type="FTIR",
        workflow_template_id="ftir.general",
        batch_run_id="batch_ftir_a_demo",
    )
    assert outcome["status"] == "saved"
    diagnostics = outcome["state"]["diagnostics"]
    assert diagnostics["signal_role"] == "absorbance"
    assert diagnostics["inverted_for_transmittance"] is False
    assert len(outcome["state"]["peaks"]) >= 3


def test_ftir_baseline_rejection_for_implausible_fit():
    axis = np.linspace(450.0, 1800.0, 420)
    signal = 0.5 + 0.001 * axis
    dataset = ThermalDataset(
        data=pd.DataFrame({"temperature": axis, "signal": signal}),
        metadata={"sample_name": "LinearFTIR"},
        data_type="FTIR",
        units={"temperature": "cm^-1", "signal": "a.u."},
        original_columns={"temperature": "wavenumber", "signal": "intensity"},
        file_path="",
    )
    outcome = execute_batch_template(
        dataset_key="synthetic_ftir_linear",
        dataset=dataset,
        analysis_type="FTIR",
        workflow_template_id="ftir.general",
        batch_run_id="batch_ftir_linear_demo",
    )
    assert outcome["status"] == "saved"
    diagnostics = outcome["state"]["diagnostics"]
    assert diagnostics.get("baseline_suppressed") is True
    assert "collapses" in diagnostics.get("baseline_suppression_reason", "").lower() or "implausible" in diagnostics.get("baseline_suppression_reason", "").lower()
    assert outcome["state"]["baseline"] == []
    assert outcome["state"]["corrected"] == []
    warnings = outcome["validation"].get("warnings", [])
    assert any("baseline estimation was suppressed" in w.lower() for w in warnings)


def test_ftir_normalization_skip_for_flat_signal():
    axis = np.linspace(450.0, 1800.0, 420)
    signal = np.full_like(axis, 0.5)
    dataset = ThermalDataset(
        data=pd.DataFrame({"temperature": axis, "signal": signal}),
        metadata={"sample_name": "FlatFTIR"},
        data_type="FTIR",
        units={"temperature": "cm^-1", "signal": "a.u."},
        original_columns={"temperature": "wavenumber", "signal": "intensity"},
        file_path="",
    )
    outcome = execute_batch_template(
        dataset_key="synthetic_ftir_flat",
        dataset=dataset,
        analysis_type="FTIR",
        workflow_template_id="ftir.general",
        batch_run_id="batch_ftir_flat_demo",
    )
    assert outcome["status"] == "saved"
    diagnostics = outcome["state"]["diagnostics"]
    assert diagnostics.get("normalization_skipped") is True
    assert outcome["state"]["normalized"] == []
    warnings = outcome["validation"].get("warnings", [])
    assert any("normalization was skipped" in w.lower() for w in warnings)


def test_ftir_peak_detection_fallback_and_zero_peaks_diagnostic():
    axis = np.linspace(450.0, 1800.0, 420)
    signal = (
        _gaussian(axis, 720.0, 22.0, 0.9)
        + _gaussian(axis, 1115.0, 28.0, 1.3)
        + _gaussian(axis, 1510.0, 24.0, 0.8)
    )
    dataset = ThermalDataset(
        data=pd.DataFrame({"temperature": axis, "signal": signal}),
        metadata={"sample_name": "LowAmpFTIR"},
        data_type="FTIR",
        units={"temperature": "cm^-1", "signal": "a.u."},
        original_columns={"temperature": "wavenumber", "signal": "intensity"},
        file_path="",
    )
    existing_processing = {
        "analysis_type": "FTIR",
        "workflow_template_id": "ftir.general",
        "analysis_steps": {
            "peak_detection": {"prominence": 25.0, "distance": 6, "max_peaks": 12},
        },
    }
    outcome = execute_batch_template(
        dataset_key="synthetic_ftir_lowamp",
        dataset=dataset,
        analysis_type="FTIR",
        workflow_template_id="ftir.general",
        existing_processing=existing_processing,
        batch_run_id="batch_ftir_lowamp_demo",
    )
    assert outcome["status"] == "saved"
    diagnostics = outcome["state"]["diagnostics"]
    assert diagnostics.get("peak_detection_fallback") is True
    assert "relaxed" in diagnostics.get("peak_detection_reason", "").lower()
    assert len(outcome["state"]["peaks"]) >= 3
    warnings = outcome["validation"].get("warnings", [])
    assert any("peak detection used fallback logic" in w.lower() or "relaxed prominence" in w.lower() for w in warnings)


def test_ftir_zero_peaks_surfaces_diagnostic_reason():
    axis = np.linspace(450.0, 1800.0, 420)
    signal = np.zeros_like(axis)
    dataset = ThermalDataset(
        data=pd.DataFrame({"temperature": axis, "signal": signal}),
        metadata={"sample_name": "ZeroFTIR"},
        data_type="FTIR",
        units={"temperature": "cm^-1", "signal": "a.u."},
        original_columns={"temperature": "wavenumber", "signal": "intensity"},
        file_path="",
    )
    outcome = execute_batch_template(
        dataset_key="synthetic_ftir_zero",
        dataset=dataset,
        analysis_type="FTIR",
        workflow_template_id="ftir.general",
        batch_run_id="batch_ftir_zero_demo",
    )
    assert outcome["status"] == "saved"
    diagnostics = outcome["state"]["diagnostics"]
    assert diagnostics.get("peak_detection_no_peaks") is True
    assert len(outcome["state"]["peaks"]) == 0
    warnings = outcome["validation"].get("warnings", [])
    assert any("peak detection returned no peaks" in w.lower() for w in warnings)


def test_ftir_analysis_state_curves_carry_correct_outputs():
    dataset = _make_spectral_dataset(analysis_type="FTIR")
    outcome = execute_batch_template(
        dataset_key="synthetic_ftir",
        dataset=dataset,
        analysis_type="FTIR",
        workflow_template_id="ftir.general",
        batch_run_id="batch_ftir_curves_demo",
    )
    assert outcome["status"] == "saved"
    state = outcome["state"]
    assert "diagnostics" in state
    assert state["diagnostics"]["signal_role"] == "unknown"
    assert len(state["smoothed"]) == len(state["axis"])
    assert len(state["baseline"]) == len(state["axis"])
    assert len(state["corrected"]) == len(state["axis"])
    assert len(state["normalized"]) == len(state["axis"])
    assert len(state["peaks"]) >= 1


def test_execute_ftir_batch_without_candidates_reports_library_unavailable(monkeypatch):
    dataset = _make_spectral_dataset(analysis_type="FTIR", include_reference_library=False)

    class _OffCloud:
        configured = False
        last_error = ""

        def search(self, **kwargs):
            return None

    class _StubMgr:
        def library_context(self, analysis_type):
            return {
                "analysis_type": analysis_type,
                "reference_package_count": 0,
                "reference_candidate_count": 0,
                "library_sync_mode": "off",
                "library_cache_status": "unknown",
                "library_mode": "not_configured",
                "cloud_url": "",
                "cloud_enabled_by_env": False,
                "cloud_access_enabled": False,
                "cloud_provider_count": 0,
                "fallback_package_count": 0,
                "fallback_entry_count": 0,
                "last_cloud_lookup_at": None,
                "last_cloud_error": "",
            }

        def count_installed_candidates(self, analysis_type):
            return 0

        def load_entries(self, analysis_type):
            return []

        def record_cloud_lookup(self, **kwargs):
            return None

    monkeypatch.setattr("core.batch_runner.get_library_cloud_client", lambda: _OffCloud())
    monkeypatch.setattr("core.batch_runner.get_reference_library_manager", lambda: _StubMgr())
    monkeypatch.setattr("core.batch_runner.load_demo_spectral_references", lambda _analysis_type: [])

    outcome = execute_batch_template(
        dataset_key="synthetic_ftir_no_lib",
        dataset=dataset,
        analysis_type="FTIR",
        workflow_template_id="ftir.general",
        batch_run_id="batch_ftir_no_lib",
    )
    assert outcome["status"] == "saved"
    assert outcome["record"]["summary"]["match_status"] == "library_unavailable"
    assert outcome["record"]["summary"]["caution_code"] == "spectral_library_unavailable"
    assert not outcome["record"]["rows"]


def test_execute_ftir_batch_uses_bundled_demo_references_when_no_library_configured(monkeypatch):
    dataset = _make_spectral_dataset(analysis_type="FTIR", include_reference_library=False)

    class _OffCloud:
        configured = False
        last_error = ""

        def search(self, **kwargs):
            return None

    monkeypatch.setattr("core.batch_runner.get_library_cloud_client", lambda: _OffCloud())

    outcome = execute_batch_template(
        dataset_key="synthetic_ftir_demo_seed",
        dataset=dataset,
        analysis_type="FTIR",
        workflow_template_id="ftir.general",
        batch_run_id="batch_ftir_demo_seed",
    )

    assert outcome["status"] == "saved"
    assert outcome["record"]["summary"]["match_status"] in {"matched", "no_match"}
    assert outcome["record"]["summary"]["candidate_count"] > 0
    assert outcome["record"]["summary"]["library_result_source"] in {
        "demo_seed_reference_library",
        "limited_fallback_cache",
        "dataset_embedded",
    }


def test_execute_raman_batch_uses_bundled_demo_references_when_no_library_configured(monkeypatch):
    dataset = _make_spectral_dataset(analysis_type="RAMAN", include_reference_library=False)

    class _OffCloud:
        configured = False
        last_error = ""

        def search(self, **kwargs):
            return None

    monkeypatch.setattr("core.batch_runner.get_library_cloud_client", lambda: _OffCloud())

    outcome = execute_batch_template(
        dataset_key="synthetic_raman_demo_seed",
        dataset=dataset,
        analysis_type="RAMAN",
        workflow_template_id="raman.general",
        batch_run_id="batch_raman_demo_seed",
    )

    assert outcome["status"] == "saved"
    assert outcome["record"]["summary"]["match_status"] in {"matched", "no_match"}
    assert outcome["record"]["summary"]["candidate_count"] > 0
    assert outcome["record"]["summary"]["library_result_source"] in {
        "demo_seed_reference_library",
        "limited_fallback_cache",
        "dataset_embedded",
    }


def test_ftir_retains_multiple_visible_peaks_wide_axis():
    axis = np.linspace(550.0, 3850.0, 1600)
    centers = (880.0, 1180.0, 1620.0, 1745.0, 2925.0, 3350.0)
    signal = sum(_gaussian(axis, c, 32.0, 1.12) for c in centers) + 0.012 * np.sin(axis / 90.0)
    dataset = ThermalDataset(
        data=pd.DataFrame({"temperature": axis, "signal": signal}),
        metadata={"sample_name": "WideFTIR", "display_name": "Wide FTIR", "source_data_hash": "wide-ftir-hash"},
        data_type="FTIR",
        units={"temperature": "cm^-1", "signal": "absorbance"},
        original_columns={"temperature": "wavenumber", "signal": "intensity"},
        file_path="",
    )
    outcome = execute_batch_template(
        dataset_key="synthetic_ftir_wide_peaks",
        dataset=dataset,
        analysis_type="FTIR",
        workflow_template_id="ftir.general",
        batch_run_id="batch_ftir_wide_peaks",
    )
    assert outcome["status"] == "saved"
    assert len(outcome["state"]["peaks"]) >= 5
    diag = outcome["state"]["diagnostics"]
    assert "plot_normalized_primary_axis" in diag
    assert "normalized_axis_ratio_vs_corrected" in diag


# ---------------------------------------------------------------------------
# Post-merge integration regression: Tg must survive the default pipeline
# ---------------------------------------------------------------------------

def _make_tg_dsc_dataset(temperature, signal):
    """DSC dataset shaped like the Dash-imported polymer-like Tg CSV."""
    return ThermalDataset(
        data=pd.DataFrame({"temperature": temperature, "signal": signal}),
        metadata={
            "sample_name": "SyntheticDSC-Tg",
            "sample_mass": 5.0,
            "heating_rate": 10.0,
            "instrument": "TestInstrument",
            "source_data_hash": "synthetic-dsc-tg-hash",
            "raw_signal_convention": "exo_up",
            "canonical_signal_convention": "exo_up",
        },
        data_type="DSC",
        units={"temperature": "degC", "signal": "mW/mg"},
        original_columns={"temperature": "temperature", "signal": "signal"},
        file_path="",
    )


def _polymer_tg_signal(temperature_range):
    """Deterministic polymer-like signal: linear baseline + tanh Tg step ~120 C."""
    rng = np.random.default_rng(101)
    return (
        0.0004 * (temperature_range - 30.0)
        + 0.08 * np.tanh((temperature_range - 120.0) / 4.0)
        + rng.normal(0.0, 0.0015, len(temperature_range))
    )


def _caox_like_signal():
    """Decomposition-only run: sharp peaks, no baseline step (PR #44 fixture)."""
    t = np.linspace(100.0, 900.0, 3000)
    rng = np.random.default_rng(7)
    signal = (
        0.5 + 0.0004 * (t - 30.0)
        - _gaussian(t, 180.0, 8.0, 0.9)
        - _gaussian(t, 480.0, 6.0, 0.7)
        - _gaussian(t, 756.0, 7.0, 1.2)
        + rng.normal(0.0, 0.002, len(t))
    )
    return t, signal


class TestDscTgPipelineIntegration:
    """The default DSC pipeline must not destroy the step Tg is measured from.

    Peak baseline correction (ASLS) is designed to absorb slowly-varying
    structure — which is exactly what a glass transition is.  These tests run
    the real ``execute_batch_template`` path used by the Dash workflow and
    assert the known Tg survives end to end into the saved record.
    """

    def test_known_tg_survives_general_template_pipeline(self, temperature_range):
        dataset = _make_tg_dsc_dataset(temperature_range, _polymer_tg_signal(temperature_range))

        outcome = execute_batch_template(
            dataset_key="synthetic_dsc_tg",
            dataset=dataset,
            analysis_type="DSC",
            workflow_template_id="dsc.general",
            batch_run_id="batch_dsc_tg",
        )

        assert outcome["status"] == "saved"
        transitions = outcome["state"]["glass_transitions"]
        assert len(transitions) == 1
        tg = transitions[0]
        assert tg.tg_onset < tg.tg_midpoint < tg.tg_endset
        assert tg.tg_midpoint == pytest.approx(120.0, abs=8.0)
        assert tg.heat_flow_step > 0.0

        # The detected Tg must survive serialization into the saved record.
        summary = outcome["record"]["summary"]
        assert summary["glass_transition_count"] == 1
        assert summary["tg_midpoint"] == pytest.approx(120.0, abs=8.0)
        assert summary["tg_onset"] < summary["tg_midpoint"] < summary["tg_endset"]

        # Provenance: Tg is a baseline step measured on the pre-baseline
        # signal; peaks still use the baseline-corrected signal.
        tg_step = outcome["record"]["processing"]["analysis_steps"]["glass_transition"]
        assert tg_step["event_count"] == 1
        assert tg_step["signal"] == "pre_baseline"

    def test_known_tg_survives_polymer_tg_template(self, temperature_range):
        dataset = _make_tg_dsc_dataset(temperature_range, _polymer_tg_signal(temperature_range))

        outcome = execute_batch_template(
            dataset_key="synthetic_dsc_tg_polymer",
            dataset=dataset,
            analysis_type="DSC",
            workflow_template_id="dsc.polymer_tg",
            batch_run_id="batch_dsc_tg_polymer",
        )

        assert outcome["status"] == "saved"
        transitions = outcome["state"]["glass_transitions"]
        assert len(transitions) == 1
        assert transitions[0].tg_midpoint == pytest.approx(120.0, abs=8.0)

    def test_caox_like_decomposition_yields_no_tg_through_pipeline(self):
        """The PR #44 false-positive must not return via the pipeline fix."""
        t, signal = _caox_like_signal()
        dataset = _make_tg_dsc_dataset(t, signal)

        outcome = execute_batch_template(
            dataset_key="synthetic_dsc_caox",
            dataset=dataset,
            analysis_type="DSC",
            workflow_template_id="dsc.general",
            batch_run_id="batch_dsc_caox",
        )

        assert outcome["status"] == "saved"
        assert outcome["state"]["glass_transitions"] == []
        assert outcome["record"]["summary"]["glass_transition_count"] == 0
        # Decomposition events remain valid peaks.
        assert len(outcome["state"]["peaks"]) > 0

    def test_peak_characterization_still_uses_corrected_signal(self, temperature_range):
        """Fixing Tg must not sacrifice normal peak analysis."""
        rng = np.random.default_rng(202)
        signal = (
            0.0002 * (temperature_range - 30.0)
            + _gaussian(temperature_range, 125.0, 7.0, 1.2)
            - _gaussian(temperature_range, 215.0, 9.0, 1.6)
            + rng.normal(0.0, 0.002, len(temperature_range))
        )
        dataset = _make_tg_dsc_dataset(temperature_range, signal)

        outcome = execute_batch_template(
            dataset_key="synthetic_dsc_melt",
            dataset=dataset,
            analysis_type="DSC",
            workflow_template_id="dsc.polymer_melting_crystallization",
            batch_run_id="batch_dsc_melt",
        )

        assert outcome["status"] == "saved"
        peak_temps = [p.peak_temperature for p in outcome["state"]["peaks"]]
        assert any(abs(tp - 125.0) < 10.0 for tp in peak_temps)
        assert any(abs(tp - 215.0) < 10.0 for tp in peak_temps)

    def test_specific_signal_is_not_renormalized_for_tg(self, temperature_range):
        """mW/mg is already specific: normalization must stay a no-op."""
        dataset = _make_tg_dsc_dataset(temperature_range, _polymer_tg_signal(temperature_range))

        outcome = execute_batch_template(
            dataset_key="synthetic_dsc_tg_norm",
            dataset=dataset,
            analysis_type="DSC",
            workflow_template_id="dsc.general",
        )

        assert outcome["record"]["summary"]["normalization_applied"] is False
        assert outcome["record"]["summary"]["normalization_skip_reason"] == "already_specific_power"
        assert outcome["record"]["summary"]["working_signal_unit"] == "mW/mg"
        assert len(outcome["state"]["glass_transitions"]) == 1
