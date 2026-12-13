"""Brownfield batch template execution for compare-workspace stable modalities."""

from __future__ import annotations

import copy
import math
import os
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Mapping

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.signal import find_peaks, savgol_filter

from core.baseline import THERMAL_DEFAULT_BASELINE_METHOD, als_baseline
from core.dta_processor import DTAProcessor
from core.dsc_processor import DSCProcessor
from core.library_cloud_client import get_library_cloud_client
from core.preprocessing import compute_derivative
from core.processing_schema import (
    ensure_processing_payload,
    get_workflow_templates,
    set_tga_unit_mode,
    update_method_context,
    update_processing_step,
    update_tga_unit_context,
)
from core.provenance import build_calibration_reference_context, build_result_provenance
from core.recipe import build_result_recipe, dataset_content_identity, reference_snapshot
from core.recipe_steps import method_inputs
from core.reference_library import get_reference_library_manager
from core.sign_convention import (
    CANONICAL_METHOD_CONTEXT_ID,
    UNKNOWN_METHOD_CONTEXT_ID,
    canonical_frame_label,
    parse_declared,
    summarize_provenance,
)
from core.xrd_reference_dossier import build_xrd_reference_bundle
from core.result_serialization import (
    make_result_record,
    serialize_dsc_result,
    serialize_dta_result,
    serialize_spectral_result,
    serialize_tga_result,
    serialize_xrd_result,
)
from core.tga_processor import (
    TGA_DEFAULT_SMOOTHING_WINDOW_C,
    TGAProcessor,
    resolve_tga_unit_interpretation,
)
from core.validation import enrich_spectral_result_validation, enrich_xrd_result_validation, validate_thermal_dataset
from core.hosted_library import demo_references_allowed
from core.spectral_demo_references import load_demo_spectral_references
from core.spectral_depth import (
    RAMAN_SHIFT_CM1,
    WAVELENGTH_NM,
    WAVELENGTH_UM,
    WAVENUMBER_CM1,
    RegionIntegral,
    annotate_peak_table,
    convert_spectral_axis,
    integrate_regions,
    normalize_spectral_axis_unit,
    transmittance_to_absorbance,
)
from core.xrd_display import xrd_candidate_display_payload
from core.xrd_demo_references import load_demo_xrd_references
from core.xrd_depth import analyze_xrd_scherrer, scherrer_median_nm


_DSC_INTEGRATION_DEFAULTS = {
    "enabled": False,
    "bounds": None,
    "snap_to_characterized": False,
    "sensitivity_delta_fraction": 0.02,
}

_DSC_TEMPLATE_DEFAULTS = {
    "dsc.general": {
        "smoothing": {"method": "savgol", "window_length": 11, "polyorder": 3},
        "baseline": {"method": THERMAL_DEFAULT_BASELINE_METHOD},
        "normalization": {"enabled": True},
        "peak_detection": {"direction": "both"},
        "glass_transition": {"mode": "auto", "region": None, "method": "step"},
        "integration": copy.deepcopy(_DSC_INTEGRATION_DEFAULTS),
    },
    "dsc.polymer_tg": {
        "smoothing": {"method": "savgol", "window_length": 15, "polyorder": 3},
        "baseline": {"method": THERMAL_DEFAULT_BASELINE_METHOD},
        "normalization": {"enabled": True},
        "peak_detection": {"direction": "both"},
        "glass_transition": {"mode": "auto", "region": None, "method": "step"},
        "integration": copy.deepcopy(_DSC_INTEGRATION_DEFAULTS),
    },
    "dsc.polymer_melting_crystallization": {
        "smoothing": {"method": "savgol", "window_length": 11, "polyorder": 3},
        "baseline": {"method": THERMAL_DEFAULT_BASELINE_METHOD},
        "normalization": {"enabled": True},
        "peak_detection": {"direction": "both"},
        "glass_transition": {"mode": "auto", "region": None, "method": "step"},
        "integration": copy.deepcopy(_DSC_INTEGRATION_DEFAULTS),
    },
}

_TGA_TEMPLATE_DEFAULTS = {
    "tga.general": {
        "smoothing": {"method": "savgol", "window_length": 11, "polyorder": 3, "window_celsius": TGA_DEFAULT_SMOOTHING_WINDOW_C, "sigma_celsius": None},
        "step_detection": {"method": "dtg_peaks", "prominence": None, "min_mass_loss": 0.5, "plateau_window_celsius": None},
        "residual_mass": {"enabled": False, "targets": []},
        "dtg_per_min": {"enabled": True},
    },
    "tga.single_step_decomposition": {
        "smoothing": {"method": "savgol", "window_length": 11, "polyorder": 3, "window_celsius": TGA_DEFAULT_SMOOTHING_WINDOW_C, "sigma_celsius": None},
        "step_detection": {"method": "dtg_peaks", "prominence": None, "min_mass_loss": 0.5, "plateau_window_celsius": None},
        "residual_mass": {"enabled": False, "targets": []},
        "dtg_per_min": {"enabled": True},
    },
    "tga.multi_step_decomposition": {
        "smoothing": {"method": "savgol", "window_length": 15, "polyorder": 3, "window_celsius": TGA_DEFAULT_SMOOTHING_WINDOW_C, "sigma_celsius": None},
        "step_detection": {"method": "dtg_peaks", "prominence": None, "min_mass_loss": 0.3, "plateau_window_celsius": None},
        "residual_mass": {"enabled": False, "targets": []},
        "dtg_per_min": {"enabled": True},
    },
}
_DTA_TEMPLATE_DEFAULTS = {
    "dta.general": {
        "smoothing": {"method": "savgol", "window_length": 11, "polyorder": 3},
        "baseline": {"method": THERMAL_DEFAULT_BASELINE_METHOD},
        "peak_detection": {
            "detect_endothermic": True,
            "detect_exothermic": True,
        },
    },
    "dta.thermal_events": {
        "smoothing": {"method": "savgol", "window_length": 15, "polyorder": 3},
        "baseline": {"method": THERMAL_DEFAULT_BASELINE_METHOD},
        "peak_detection": {
            "detect_endothermic": True,
            "detect_exothermic": True,
            "prominence": 0.0,
            "distance": 8,
        },
    },
}
_SPECTRAL_DEPTH_DEFAULTS = {
    "axis_conversion": {"enabled": False, "target": "", "source_unit": None, "laser_wavelength_nm": None},
    "signal_conversion": {"enabled": False},
    "region_integration": {"enabled": False, "regions": []},
}
_FTIR_TEMPLATE_DEFAULTS = {
    "ftir.general": {
        "smoothing": {"method": "moving_average", "window_length": 11},
        "baseline": {"method": "linear"},
        "normalization": {"method": "vector"},
        "peak_detection": {"prominence": 0.035, "min_distance": 5, "max_peaks": 14},
        "similarity_matching": {"metric": "cosine", "top_n": 3, "minimum_score": 0.45},
        **_SPECTRAL_DEPTH_DEFAULTS,
    },
    "ftir.functional_groups": {
        "smoothing": {"method": "moving_average", "window_length": 9},
        "baseline": {"method": "linear"},
        "normalization": {"method": "vector"},
        "peak_detection": {"prominence": 0.04, "min_distance": 5, "max_peaks": 16},
        "similarity_matching": {"metric": "cosine", "top_n": 5, "minimum_score": 0.42},
        **_SPECTRAL_DEPTH_DEFAULTS,
    },
}
_RAMAN_TEMPLATE_DEFAULTS = {
    "raman.general": {
        "smoothing": {"method": "moving_average", "window_length": 9},
        "baseline": {"method": "linear"},
        "normalization": {"method": "snv"},
        "peak_detection": {"prominence": 0.04, "min_distance": 5, "max_peaks": 14},
        "similarity_matching": {"metric": "cosine", "top_n": 3, "minimum_score": 0.45},
        **_SPECTRAL_DEPTH_DEFAULTS,
    },
    "raman.polymorph_screening": {
        "smoothing": {"method": "moving_average", "window_length": 7},
        "baseline": {"method": "linear"},
        "normalization": {"method": "snv"},
        "peak_detection": {"prominence": 0.03, "min_distance": 4, "max_peaks": 18},
        "similarity_matching": {"metric": "pearson", "top_n": 5, "minimum_score": 0.4},
        **_SPECTRAL_DEPTH_DEFAULTS,
    },
}
# Preprocessing windows in degrees 2theta (see resolve_xrd_degree_windows).
XRD_DEFAULT_SMOOTHING_WINDOW_DEG = 0.2
XRD_DEFAULT_BASELINE_WINDOW_DEG = 3.0
XRD_DEFAULT_BASELINE_SMOOTHING_DEG = 0.5
XRD_DEFAULT_PEAK_DISTANCE_DEG = 0.1
XRD_SCREENING_SMOOTHING_WINDOW_DEG = 0.3
XRD_SCREENING_PEAK_DISTANCE_DEG = 0.15
_XRD_TEMPLATE_DEFAULTS = {
    "xrd.general": {
        "axis_normalization": {"sort_axis": True, "deduplicate": "first", "axis_min": None, "axis_max": None},
        "smoothing": {"method": "savgol", "window_deg": XRD_DEFAULT_SMOOTHING_WINDOW_DEG, "polyorder": 3},
        "baseline": {
            "method": "rolling_minimum",
            "window_deg": XRD_DEFAULT_BASELINE_WINDOW_DEG,
            "smoothing_window_deg": XRD_DEFAULT_BASELINE_SMOOTHING_DEG,
        },
        "peak_detection": {
            "method": "scipy_find_peaks",
            "prominence": 0.08,
            "distance_deg": XRD_DEFAULT_PEAK_DISTANCE_DEG,
            "width": 2,
            "max_peaks": 12,
        },
        "scherrer": {"enabled": False, "shape_factor": 0.9, "instrumental_fwhm_deg": None},
        "method_context": {
            "xrd_match_metric": "peak_overlap_weighted",
            "xrd_match_tolerance_deg": 0.28,
            "xrd_match_top_n": 5,
            "xrd_match_minimum_score": 0.42,
            "xrd_match_intensity_weight": 0.35,
            "xrd_match_major_peak_fraction": 0.4,
            "xrd_match_max_shift_deg": 0.3,
        },
    },
    "xrd.phase_screening": {
        "axis_normalization": {"sort_axis": True, "deduplicate": "first", "axis_min": 5.0, "axis_max": 90.0},
        "smoothing": {"method": "savgol", "window_deg": XRD_SCREENING_SMOOTHING_WINDOW_DEG, "polyorder": 3},
        "baseline": {
            "method": "rolling_minimum",
            "window_deg": XRD_DEFAULT_BASELINE_WINDOW_DEG,
            "smoothing_window_deg": XRD_DEFAULT_BASELINE_SMOOTHING_DEG,
        },
        "peak_detection": {
            "method": "scipy_find_peaks",
            "prominence": 0.12,
            "distance_deg": XRD_SCREENING_PEAK_DISTANCE_DEG,
            "width": 3,
            "max_peaks": 16,
        },
        "scherrer": {"enabled": False, "shape_factor": 0.9, "instrumental_fwhm_deg": None},
        "method_context": {
            "xrd_match_metric": "peak_overlap_weighted",
            "xrd_match_tolerance_deg": 0.24,
            "xrd_match_top_n": 7,
            "xrd_match_minimum_score": 0.45,
            "xrd_match_intensity_weight": 0.4,
            "xrd_match_major_peak_fraction": 0.45,
            "xrd_match_max_shift_deg": 0.3,
        },
    },
}
_VALID_EXECUTION_STATUSES = {"saved", "blocked", "failed"}


def _resolve_batch_tga_processing(processing: dict[str, Any], dataset) -> tuple[dict[str, Any], dict[str, Any]]:
    method_context = processing.get("method_context") or {}
    unit_context = resolve_tga_unit_interpretation(
        dataset.data["signal"].values,
        unit_mode=method_context.get("tga_unit_mode_declared") or "auto",
        signal_unit=(dataset.units or {}).get("signal"),
        initial_mass_mg=dataset.metadata.get("sample_mass"),
    )
    return update_tga_unit_context(processing, unit_context), unit_context


def execute_batch_template(
    *,
    dataset_key: str,
    dataset,
    analysis_type: str,
    workflow_template_id: str,
    existing_processing: Mapping[str, Any] | None = None,
    analysis_history: list[dict[str, Any]] | None = None,
    analyst_name: str | None = None,
    app_version: str | None = None,
    batch_run_id: str | None = None,
    unit_mode: str | None = None,
    strict_replay: bool = False,
    local_only: bool = False,
) -> dict[str, Any]:
    """Execute one batch template against one dataset without UI dependencies.

    When ``strict_replay`` is set the ``existing_processing`` payload is
    treated as the authoritative recorded recipe parameters: current template
    defaults are NOT merged on top of it (caller validates completeness
    first).  Every saved outcome carries a versioned ``recipe`` block.
    """
    normalized_type = (analysis_type or "UNKNOWN").upper()
    processing = _build_processing_payload(
        analysis_type=normalized_type,
        workflow_template_id=workflow_template_id,
        existing_processing=existing_processing,
        batch_run_id=batch_run_id,
        apply_template_defaults=not strict_replay,
        runner_label="recipe_replay" if strict_replay else "compare_workspace",
    )
    declared_method_context = _declared_method_context(processing)

    pre_validation = validate_thermal_dataset(dataset, analysis_type=normalized_type, processing=processing)
    if pre_validation["status"] == "fail":
        return {
            "status": "blocked",
            "analysis_type": normalized_type,
            "dataset_key": dataset_key,
            "processing": processing,
            "validation": pre_validation,
            "record": None,
            "state": None,
            "summary_row": _make_summary_row(
                dataset_key=dataset_key,
                dataset=dataset,
                analysis_type=normalized_type,
                processing=processing,
                validation=pre_validation,
                execution_status="blocked",
                failure_reason="; ".join(pre_validation["issues"]) or "Dataset blocked by validation.",
            ),
        }

    if normalized_type == "DSC":
        outcome = _execute_dsc_batch(
            dataset_key=dataset_key,
            dataset=dataset,
            processing=processing,
            analysis_history=analysis_history,
            analyst_name=analyst_name,
            app_version=app_version,
            batch_run_id=batch_run_id,
        )
    elif normalized_type == "TGA":
        outcome = _execute_tga_batch(
            dataset_key=dataset_key,
            dataset=dataset,
            processing=processing,
            analysis_history=analysis_history,
            analyst_name=analyst_name,
            app_version=app_version,
            batch_run_id=batch_run_id,
            unit_mode=unit_mode,
        )
    elif normalized_type == "DTA":
        outcome = _execute_dta_batch(
            dataset_key=dataset_key,
            dataset=dataset,
            processing=processing,
            analysis_history=analysis_history,
            analyst_name=analyst_name,
            app_version=app_version,
            batch_run_id=batch_run_id,
        )
    elif normalized_type in {"FTIR", "RAMAN"}:
        outcome = _execute_spectral_batch(
            local_only=local_only,
            dataset_key=dataset_key,
            dataset=dataset,
            analysis_type=normalized_type,
            processing=processing,
            analysis_history=analysis_history,
            analyst_name=analyst_name,
            app_version=app_version,
            batch_run_id=batch_run_id,
        )
    elif normalized_type == "XRD":
        outcome = _execute_xrd_batch(
            local_only=local_only,
            dataset_key=dataset_key,
            dataset=dataset,
            processing=processing,
            analysis_history=analysis_history,
            analyst_name=analyst_name,
            app_version=app_version,
            batch_run_id=batch_run_id,
        )
    else:
        raise ValueError(f"Unsupported batch analysis type '{analysis_type}'")

    _stamp_result_recipe(
        outcome,
        dataset_key=dataset_key,
        dataset=dataset,
        analysis_type=normalized_type,
        declared_method_context=declared_method_context,
        app_version=app_version,
    )
    return outcome


def _declared_method_context(processing: Mapping[str, Any]) -> dict[str, Any]:
    """Snapshot the declared method context (inputs, not runtime annotations)."""
    context = processing.get("method_context")
    return dict(context) if isinstance(context, Mapping) else {}


def _stamp_result_recipe(
    outcome: dict[str, Any],
    *,
    dataset_key: str,
    dataset,
    analysis_type: str,
    declared_method_context: Mapping[str, Any],
    app_version: str | None,
) -> None:
    """Stamp the versioned recipe block onto a saved batch record."""
    record = outcome.get("record")
    if not isinstance(record, dict):
        return
    processing = outcome.get("processing") or {}
    method_context = dict(declared_method_context)
    # TGA unit mode is a declared input resolved during execution; capture it.
    final_context = processing.get("method_context")
    if analysis_type == "TGA" and isinstance(final_context, Mapping):
        for key in ("tga_unit_mode_declared", "tga_unit_mode_label"):
            if final_context.get(key) not in (None, ""):
                method_context[key] = final_context[key]
    identity = dataset_content_identity(dataset, dataset_key)
    record["recipe"] = build_result_recipe(
        analysis_type=analysis_type,
        processing=processing if isinstance(processing, Mapping) else {},
        dataset_key=dataset_key,
        dataset_identities=[identity] if identity else [],
        declared_method_context=method_context,
        app_version=app_version,
    )
    if library := reference_snapshot(record):
        record["recipe"]["reference_library"] = library
    # A wavelength, for example, can be either a user setting or an observed
    # value. Field names alone cannot distinguish them on the next run.
    declared = record["recipe"]["parameters"]["method_context"]
    processing["declared_method_context"] = copy.deepcopy(declared)
    record["processing"]["declared_method_context"] = copy.deepcopy(declared)


# (point-count key, physical-width key) pairs per processing section.  A
# template default for the physical key outranks the point key at run time,
# so an override that sets only the point key must not inherit it.
_PHYSICAL_WINDOW_PAIRS: dict[str, tuple[tuple[str, str], ...]] = {
    "smoothing": (("window_length", "window_celsius"), ("sigma", "sigma_celsius"), ("window_length", "window_deg")),
    "baseline": (("window_length", "window_deg"), ("smoothing_window", "smoothing_window_deg")),
    "peak_detection": (("distance", "distance_deg"),),
}


def _build_processing_payload(
    *,
    analysis_type: str,
    workflow_template_id: str,
    existing_processing: Mapping[str, Any] | None,
    batch_run_id: str | None,
    apply_template_defaults: bool = True,
    runner_label: str = "compare_workspace",
) -> dict[str, Any]:
    template_label = _workflow_template_label(analysis_type, workflow_template_id)
    inputs = dict(existing_processing or {})
    if isinstance(inputs.get("declared_method_context"), Mapping):
        # Consume only inputs. Normalizing the whole previous result would
        # pull back execution diagnostics via the top-level TGA aliases.
        inputs = method_inputs({
            "signal_pipeline": inputs.get("signal_pipeline"),
            "analysis_steps": inputs.get("analysis_steps"),
            "method_context": inputs["declared_method_context"],
        })
    processing = ensure_processing_payload(
        inputs,
        analysis_type=analysis_type,
        workflow_template=workflow_template_id,
        workflow_template_label=template_label,
    )
    if apply_template_defaults:
        defaults = _template_defaults(analysis_type, workflow_template_id)
        for section_name, values in defaults.items():
            override = _resolve_processing_override(processing, section_name)
            merged_values = copy.deepcopy(values)
            if isinstance(override, Mapping):
                for point_key, physical_key in _PHYSICAL_WINDOW_PAIRS.get(section_name, ()):
                    if point_key in override and physical_key not in override:
                        merged_values.pop(physical_key, None)
                if section_name == "smoothing" and override.get("method") == "gaussian":
                    # The TGA template's window is not a Gaussian width.
                    # Keep the point settings used for its separate DTG filter.
                    merged_values.pop("window_celsius", None)
                merged_values.update(copy.deepcopy(dict(override)))
            # Resolve partial interactive choices once, never during replay.
            if section_name == "smoothing":
                if merged_values.get("method") in {"savgol", "savitzky_golay"}:
                    merged_values.setdefault("polyorder", 3)
                elif merged_values.get("method") == "gaussian" and not merged_values.get("sigma_celsius"):
                    merged_values.setdefault("sigma", 2.0)
            if section_name == "method_context":
                processing = update_method_context(processing, merged_values, analysis_type=analysis_type)
            else:
                processing = update_processing_step(
                    processing, section_name, merged_values, analysis_type=analysis_type
                )

    method_context = {
        "batch_template_runner": runner_label,
        "batch_run_id": batch_run_id or "",
    }
    return update_method_context(processing, method_context, analysis_type=analysis_type)


def _resolve_processing_override(processing: Mapping[str, Any], section_name: str) -> Mapping[str, Any]:
    signal_pipeline = processing.get("signal_pipeline")
    if isinstance(signal_pipeline, Mapping) and isinstance(signal_pipeline.get(section_name), Mapping):
        return dict(signal_pipeline.get(section_name) or {})
    analysis_steps = processing.get("analysis_steps")
    if isinstance(analysis_steps, Mapping) and isinstance(analysis_steps.get(section_name), Mapping):
        return dict(analysis_steps.get(section_name) or {})
    section = processing.get(section_name)
    if isinstance(section, Mapping):
        return dict(section)
    return {}


def _dataset_working_sign_convention(dataset) -> str:
    """Resolve the polarity frame of a stored dataset's working signal.

    Datasets imported through the PR-8 canon are stored canonicalized to
    exo-up.  Datasets without recorded provenance (legacy project
    archives, unknown-polarity imports) keep polarity unresolved and are
    NEVER silently treated as exo-up.
    """
    metadata = getattr(dataset, "metadata", {}) or {}
    raw = str(metadata.get("raw_signal_convention") or "").strip().lower()
    if raw in {"exo_up", "endo_up"}:
        return "exo_up"  # canonicalized once at import (see core.sign_convention)
    return "unknown"


def _sign_convention_method_context(dataset, resolved_convention: str) -> dict[str, Any]:
    """Method-context values recording the enforced PR-8 sign canon.

    The raw/source provenance travels with every record so exports are
    unambiguous about whether the working signal was inverted.
    """
    metadata = getattr(dataset, "metadata", {}) or {}
    convention_id = CANONICAL_METHOD_CONTEXT_ID if resolved_convention == "exo_up" else UNKNOWN_METHOD_CONTEXT_ID
    return {
        "sign_convention_id": convention_id,
        "sign_convention_label": canonical_frame_label(parse_declared(resolved_convention)),
        "raw_signal_convention": metadata.get("raw_signal_convention"),
        "canonical_signal_convention": metadata.get("canonical_signal_convention"),
        "signal_inverted_at_import": bool(metadata.get("signal_inverted_at_import", False)),
        "sign_convention_declared_by": str(metadata.get("sign_convention_declared_by") or "not_recorded"),
        "sign_convention_header_evidence": metadata.get("sign_convention_header_evidence"),
    }


def _apply_unknown_polarity_warning(validation: dict[str, Any], resolved_convention: str) -> dict[str, Any]:
    """Surface unresolved polarity as an explicit analysis-time warning."""
    if resolved_convention != "unknown":
        return validation
    warnings = [str(item) for item in ((validation or {}).get("warnings") or []) if item]
    warnings.append(
        "Sign polarity is not recorded for this dataset (legacy or unknown-polarity "
        "import); endo/exo labels are withheld. Re-import or declare the sign "
        "convention to resolve event labels."
    )
    return {**(validation or {}), "warnings": warnings}


def _execute_dsc_batch(
    *,
    dataset_key: str,
    dataset,
    processing: dict[str, Any],
    analysis_history: list[dict[str, Any]] | None,
    analyst_name: str | None,
    app_version: str | None,
    batch_run_id: str | None,
) -> dict[str, Any]:
    temperature = dataset.data["temperature"].values
    signal = dataset.data["signal"].values
    sample_mass = dataset.metadata.get("sample_mass")
    heating_rate = dataset.metadata.get("heating_rate")
    heating_rate_source = dataset.metadata.get("heating_rate_source")
    signal_unit = (dataset.units or {}).get("signal")

    smoothing = copy.deepcopy((processing.get("signal_pipeline") or {}).get("smoothing") or {})
    baseline = copy.deepcopy((processing.get("signal_pipeline") or {}).get("baseline") or {})
    normalization = copy.deepcopy((processing.get("signal_pipeline") or {}).get("normalization") or {})
    peak_detection = copy.deepcopy((processing.get("analysis_steps") or {}).get("peak_detection") or {})
    glass_transition = copy.deepcopy((processing.get("analysis_steps") or {}).get("glass_transition") or {})
    integration = copy.deepcopy((processing.get("analysis_steps") or {}).get("integration") or {})
    normalization_enabled = bool(normalization.get("enabled", True))
    # PR-12: explicit opt-in for re-normalizing an already-specific signal;
    # the source value stays on the record so the run is reproducible.
    normalization_force = bool(
        normalization.get("force") or normalization.get("allow_renormalization")
    )
    processing = update_processing_step(
        processing,
        "normalization",
        {
            "enabled": normalization_enabled,
            "force": normalization_force,
        },
        analysis_type="DSC",
    )
    if peak_detection.get("prominence") in ("", 0, 0.0, None):
        peak_detection["prominence"] = None
    if peak_detection.get("distance") in ("", 0, 0.0, 1, None):
        peak_detection["distance"] = None

    processor = DSCProcessor(
        temperature,
        signal,
        sample_mass=sample_mass,
        heating_rate=heating_rate,
        sign_convention=_dataset_working_sign_convention(dataset),
        signal_unit=signal_unit,
        heating_rate_source=heating_rate_source,
    )

    smooth_method = smoothing.pop("method", "savgol")
    processor.smooth(method=smooth_method, **smoothing)
    if normalization_enabled:
        processor.normalize(force=normalization_force)
    # Record the actual outcome (applied / skipped + reason) so the record
    # states what happened rather than what was requested.
    processing = update_processing_step(
        processing,
        "normalization",
        {
            "enabled": normalization_enabled,
            "force": normalization_force,
            "applied": bool(processor.normalization_applied),
            "skip_reason": processor.normalization_skip_reason,
            # Effective working-signal unit after this step (mW -> mW/mg when
            # normalization ran), so saved processed bases can be labelled
            # from recorded semantics instead of re-derived values.
            "source_signal_unit": processor.source_signal_unit,
            "working_signal_unit": processor.working_signal_unit,
        },
        analysis_type="DSC",
    )
    smoothed_signal = processor.get_result().smoothed_signal.copy()

    baseline_method = baseline.pop("method", THERMAL_DEFAULT_BASELINE_METHOD)
    processor.correct_baseline(method=baseline_method, **baseline)
    corrected_signal = processor.get_result().smoothed_signal.copy()

    t_arr = np.asarray(temperature, dtype=float)
    corr_arr = np.asarray(corrected_signal, dtype=float)
    if t_arr.shape == corr_arr.shape and t_arr.size >= 3:
        try:
            dtg_signal = compute_derivative(t_arr, corr_arr, order=1, smooth_first=True)
        except Exception:
            dtg_signal = np.array([])
    else:
        dtg_signal = np.array([])

    processor.find_peaks(**peak_detection)

    # PR-15: optional configurable integration bounds.  When enabled the
    # peaks are re-integrated over the configured window (or their
    # characterised onset/endset), the area is recomputed through the PR-9
    # enthalpy path, and a bound-perturbation sensitivity is recorded on
    # each affected peak.
    integration_enabled = bool(integration.get("enabled"))
    integration_bounds = integration.get("bounds")
    if isinstance(integration_bounds, (list, tuple)) and len(integration_bounds) == 2:
        try:
            integration_bounds = (float(integration_bounds[0]), float(integration_bounds[1]))
        except (TypeError, ValueError):
            integration_bounds = None
    else:
        integration_bounds = None
    integration_snap = bool(integration.get("snap_to_characterized"))
    try:
        integration_delta = float(integration.get("sensitivity_delta_fraction") or 0.02)
    except (TypeError, ValueError):
        integration_delta = 0.02
    if not (0.0 < integration_delta < 0.5):
        integration_delta = 0.02
    if integration_enabled:
        processor.integrate_peaks(
            bounds=integration_bounds,
            snap_to_characterized=integration_snap,
            sensitivity_delta_fraction=integration_delta,
        )
    integration_step_meta = next(
        (
            step
            for step in reversed(processor.get_result().metadata.get("steps") or [])
            if isinstance(step, dict) and step.get("step") == "integrate_peaks"
        ),
        {},
    )
    processing = update_processing_step(
        processing,
        "integration",
        {
            "enabled": integration_enabled,
            "bounds": list(integration_bounds) if integration_bounds else None,
            "snap_to_characterized": integration_snap,
            "sensitivity_delta_fraction": integration_delta,
            "integrated_count": integration_step_meta.get("integrated_count", 0),
            "outcome": integration_step_meta.get("outcome", "disabled"),
        },
        analysis_type="DSC",
    )
    tg_region = glass_transition.get("region")
    tg_region_tuple = tuple(tg_region) if isinstance(tg_region, (list, tuple)) and len(tg_region) == 2 else None
    # PR-16: method 'iso' runs the ISO-11357-2-style two-tangent /
    # Cp-offset construction alongside (not instead of) the plateau-shift
    # detector; it also reports every gated transition, not only the best.
    tg_method_requested = str(glass_transition.get("method") or "step").strip().lower()
    tg_method = "iso" if tg_method_requested == "iso" else "step"
    if tg_method == "iso":
        processor.detect_glass_transition_iso(region=tg_region_tuple)
    else:
        processor.detect_glass_transition(region=tg_region_tuple)
    result = processor.get_result()
    # Record which signal Tg was measured on: a glass transition is a
    # baseline step, so detection uses the pre-baseline signal whenever peak
    # baseline correction ran; peaks still use the corrected signal.
    tg_step_meta = next(
        (
            step
            for step in reversed(result.metadata.get("steps") or [])
            if isinstance(step, dict)
            and step.get("step") in ("detect_glass_transition", "detect_glass_transition_iso")
        ),
        {},
    )
    processing = update_processing_step(
        processing,
        "glass_transition",
        {
            "mode": glass_transition.get("mode", "auto"),
            "method": tg_method,
            "method_requested": tg_method_requested,
            "region": tg_region,
            "event_count": len(result.glass_transitions),
            "signal": tg_step_meta.get("signal"),
        },
        analysis_type="DSC",
    )

    calibration_context = build_calibration_reference_context(
        dataset=dataset,
        analysis_type="DSC",
        reference_temperature_c=_select_dsc_reference_temperature(result),
    )
    processing = update_method_context(processing, calibration_context, analysis_type="DSC")
    working_sign_convention = _dataset_working_sign_convention(dataset)
    processing = update_method_context(
        processing,
        _sign_convention_method_context(dataset, working_sign_convention),
        analysis_type="DSC",
    )
    validation = _apply_unknown_polarity_warning(
        validate_thermal_dataset(dataset, analysis_type="DSC", processing=processing),
        working_sign_convention,
    )
    provenance = build_result_provenance(
        dataset=dataset,
        dataset_key=dataset_key,
        analysis_history=analysis_history,
        app_version=app_version,
        analyst_name=analyst_name,
        extra={
            "batch_run_id": batch_run_id,
            "batch_runner": "compare_workspace",
            "calibration_state": calibration_context.get("calibration_state"),
            "reference_state": calibration_context.get("reference_state"),
            "reference_name": calibration_context.get("reference_name"),
            "reference_delta_c": calibration_context.get("reference_delta_c"),
            "sign_convention": summarize_provenance(dataset.metadata),
        },
    )
    record = serialize_dsc_result(
        dataset_key,
        dataset,
        result.peaks,
        glass_transitions=result.glass_transitions,
        artifacts={},
        processing=processing,
        provenance=provenance,
        validation=validation,
        review={"commercial_scope": "stable_dsc", "batch_runner": "compare_workspace"},
    )
    axis_list = np.asarray(temperature, dtype=float).tolist()
    # PR-9: carry the processor's real unit provenance so the record states
    # whether the working signal was actually normalized by mass.
    record["summary"].update(
        {
            "source_signal_unit": processor.source_signal_unit,
            "working_signal_unit": processor.working_signal_unit,
            "normalization_applied": processor.normalization_applied,
            "normalization_skip_reason": processor.normalization_skip_reason,
            "renormalization_forced": bool(
                normalization_force
                and processor.normalization_applied
                and any(
                    step.get("forced") for step in (result.metadata.get("steps") or [])
                    if isinstance(step, dict) and step.get("step") == "normalize"
                )
            ),
        }
    )
    state = {
        "axis": axis_list,
        "temperature": axis_list,
        "smoothed": smoothed_signal,
        "baseline": result.baseline,
        "corrected": corrected_signal,
        "dtg": dtg_signal,
        "peaks": result.peaks,
        "glass_transitions": result.glass_transitions,
        "processor": None,
        "processing": processing,
    }
    return {
        "status": "saved",
        "analysis_type": "DSC",
        "dataset_key": dataset_key,
        "processing": processing,
        "validation": validation,
        "record": record,
        "state": state,
        "summary_row": _make_summary_row(
            dataset_key=dataset_key,
            dataset=dataset,
            analysis_type="DSC",
            processing=processing,
            validation=validation,
            execution_status="saved",
            record=record,
            failure_reason="",
        ),
    }


def _execute_tga_batch(
    *,
    dataset_key: str,
    dataset,
    processing: dict[str, Any],
    analysis_history: list[dict[str, Any]] | None,
    analyst_name: str | None,
    app_version: str | None,
    batch_run_id: str | None,
    unit_mode: str | None = None,
) -> dict[str, Any]:
    temperature = dataset.data["temperature"].values
    signal = dataset.data["signal"].values
    initial_mass_mg = dataset.metadata.get("sample_mass")
    if unit_mode:
        processing = set_tga_unit_mode(processing, unit_mode)
    processing, unit_context = _resolve_batch_tga_processing(processing, dataset)

    smoothing = copy.deepcopy((processing.get("signal_pipeline") or {}).get("smoothing") or {})
    analysis_steps = processing.get("analysis_steps") or {}
    step_detection = copy.deepcopy(analysis_steps.get("step_detection") or {})
    residual_mass_cfg = copy.deepcopy(analysis_steps.get("residual_mass") or {})
    dtg_per_min_cfg = copy.deepcopy(analysis_steps.get("dtg_per_min") or {})

    processor = TGAProcessor(
        temperature,
        signal,
        initial_mass_mg=initial_mass_mg,
        metadata=dataset.metadata,
        unit_mode=str(unit_context["resolved_unit_mode"]),
        signal_unit=(dataset.units or {}).get("signal"),
    )

    smooth_method = smoothing.pop("method", "savgol")
    processor.smooth(method=smooth_method, **smoothing)
    processor.compute_dtg(
        smooth_dtg=True,
        window_length=smoothing.get("window_length", 11),
        polyorder=smoothing.get("polyorder", 3),
        window_celsius=smoothing.get("window_celsius"),
    )
    # PR-17: residual mass at declared target temperatures.  Only run when
    # the section is enabled AND at least one target is declared — a
    # residual at no declared target would be a meaningless no-op record.
    residual_targets = residual_mass_cfg.get("targets")
    if residual_mass_cfg.get("enabled") and isinstance(residual_targets, (list, tuple)) and residual_targets:
        processor.measure_residual_mass(residual_targets)
    step_detection.pop("method", None)
    # Retired sample-count window from v1 TGA templates; steps are now
    # evaluated on temperature windows (plateau_window_celsius).
    step_detection.pop("search_half_width", None)
    processor.detect_steps(
        prominence=step_detection.pop("prominence", None),
        min_mass_loss=step_detection.pop("min_mass_loss", 0.5),
        plateau_window_celsius=step_detection.pop("plateau_window_celsius", None),
        **step_detection,
    )
    # PR-17: DTG %/min is attempted when enabled; the result is withheld
    # with an explicit reason unless the heating rate is traceable
    # (resolve_beta inside compute_dtg_per_min).
    if dtg_per_min_cfg.get("enabled"):
        processor.compute_dtg_per_min()
    result = processor.get_result()

    calibration_context = build_calibration_reference_context(
        dataset=dataset,
        analysis_type="TGA",
        reference_temperature_c=_select_tga_reference_temperature(result),
    )
    processing = update_method_context(processing, calibration_context, analysis_type="TGA")
    validation = validate_thermal_dataset(dataset, analysis_type="TGA", processing=processing)
    provenance = build_result_provenance(
        dataset=dataset,
        dataset_key=dataset_key,
        analysis_history=analysis_history,
        app_version=app_version,
        analyst_name=analyst_name,
        extra={
            "batch_run_id": batch_run_id,
            "batch_runner": "compare_workspace",
            "calibration_state": calibration_context.get("calibration_state"),
            "reference_state": calibration_context.get("reference_state"),
            "reference_name": calibration_context.get("reference_name"),
            "reference_delta_c": calibration_context.get("reference_delta_c"),
        },
    )
    record = serialize_tga_result(
        dataset_key,
        dataset,
        result,
        artifacts={},
        processing=processing,
        provenance=provenance,
        validation=validation,
        review={"commercial_scope": "stable_tga", "batch_runner": "compare_workspace"},
    )
    axis_list = np.asarray(temperature, dtype=float).tolist()
    state = {
        "axis": axis_list,
        "temperature": axis_list,
        "smoothed": result.smoothed_signal,
        "dtg": result.dtg_signal,
        "dtg_per_min": result.dtg_per_min,
        "tga_result": result,
        "processing": processing,
    }
    return {
        "status": "saved",
        "analysis_type": "TGA",
        "dataset_key": dataset_key,
        "processing": processing,
        "validation": validation,
        "record": record,
        "state": state,
        "summary_row": _make_summary_row(
            dataset_key=dataset_key,
            dataset=dataset,
            analysis_type="TGA",
            processing=processing,
            validation=validation,
            execution_status="saved",
            record=record,
            failure_reason="",
        ),
    }


def _template_defaults(analysis_type: str, workflow_template_id: str) -> dict[str, Any]:
    if analysis_type == "DSC":
        catalog = _DSC_TEMPLATE_DEFAULTS
        fallback = "dsc.general"
    elif analysis_type == "TGA":
        catalog = _TGA_TEMPLATE_DEFAULTS
        fallback = "tga.general"
    elif analysis_type == "DTA":
        catalog = _DTA_TEMPLATE_DEFAULTS
        fallback = "dta.general"
    elif analysis_type == "FTIR":
        catalog = _FTIR_TEMPLATE_DEFAULTS
        fallback = "ftir.general"
    elif analysis_type == "RAMAN":
        catalog = _RAMAN_TEMPLATE_DEFAULTS
        fallback = "raman.general"
    elif analysis_type == "XRD":
        catalog = _XRD_TEMPLATE_DEFAULTS
        fallback = "xrd.general"
    else:
        raise ValueError(f"Unsupported batch analysis type '{analysis_type}'")

    if workflow_template_id in catalog:
        return copy.deepcopy(catalog[workflow_template_id])
    return copy.deepcopy(catalog[fallback])


def _workflow_template_label(analysis_type: str, workflow_template_id: str) -> str:
    for entry in get_workflow_templates(analysis_type):
        if entry["id"] == workflow_template_id:
            return entry["label"]
    return workflow_template_id


def _select_dsc_reference_temperature(result) -> float | None:
    peaks = getattr(result, "peaks", []) or []
    if peaks:
        return getattr(peaks[0], "peak_temperature", None)
    glass_transitions = getattr(result, "glass_transitions", []) or []
    if glass_transitions:
        return getattr(glass_transitions[0], "tg_midpoint", None)
    return None


def _select_tga_reference_temperature(result) -> float | None:
    steps = getattr(result, "steps", []) or []
    if steps:
        return getattr(steps[0], "midpoint_temperature", None) or getattr(steps[0], "onset_temperature", None)
    return None


def _execute_dta_batch(
    *,
    dataset_key: str,
    dataset,
    processing: dict[str, Any],
    analysis_history: list[dict[str, Any]] | None,
    analyst_name: str | None,
    app_version: str | None,
    batch_run_id: str | None,
) -> dict[str, Any]:
    temperature = dataset.data["temperature"].values
    signal = dataset.data["signal"].values

    smoothing = copy.deepcopy((processing.get("signal_pipeline") or {}).get("smoothing") or {})
    baseline = copy.deepcopy((processing.get("signal_pipeline") or {}).get("baseline") or {})
    peak_detection = copy.deepcopy((processing.get("analysis_steps") or {}).get("peak_detection") or {})

    processor = DTAProcessor(
        temperature,
        signal,
        metadata=dataset.metadata,
        sign_convention=_dataset_working_sign_convention(dataset),
    )

    smooth_method = smoothing.pop("method", "savgol")
    processor.smooth(method=smooth_method, **smoothing)

    baseline_method = baseline.pop("method", THERMAL_DEFAULT_BASELINE_METHOD)
    processor.correct_baseline(method=baseline_method, **baseline)

    direction = str(peak_detection.pop("direction", "both") or "both").lower()
    detect_endothermic = peak_detection.pop("detect_endothermic", None)
    detect_exothermic = peak_detection.pop("detect_exothermic", None)
    if detect_endothermic is None:
        detect_endothermic = direction in {"both", "down", "endo", "endothermic"}
    if detect_exothermic is None:
        detect_exothermic = direction in {"both", "up", "exo", "exothermic"}
    if not detect_endothermic and not detect_exothermic:
        detect_endothermic = True
        detect_exothermic = True
    if peak_detection.get("prominence") in ("", 0, 0.0):
        peak_detection["prominence"] = None
    if peak_detection.get("distance") in ("", 0, 0.0):
        peak_detection["distance"] = None
    if peak_detection.get("min_peak_height") in ("", 0, 0.0):
        peak_detection["min_peak_height"] = None

    processor.find_peaks(
        detect_endothermic=bool(detect_endothermic),
        detect_exothermic=bool(detect_exothermic),
        **peak_detection,
    )
    result = processor.get_result()

    calibration_context = build_calibration_reference_context(
        dataset=dataset,
        analysis_type="DTA",
        reference_temperature_c=_select_dta_reference_temperature(result),
    )
    processing = update_method_context(processing, calibration_context, analysis_type="DTA")
    working_sign_convention = _dataset_working_sign_convention(dataset)
    processing = update_method_context(
        processing,
        _sign_convention_method_context(dataset, working_sign_convention),
        analysis_type="DTA",
    )
    validation = _apply_unknown_polarity_warning(
        validate_thermal_dataset(dataset, analysis_type="DTA", processing=processing),
        working_sign_convention,
    )
    provenance = build_result_provenance(
        dataset=dataset,
        dataset_key=dataset_key,
        analysis_history=analysis_history,
        app_version=app_version,
        analyst_name=analyst_name,
        extra={
            "batch_run_id": batch_run_id,
            "batch_runner": "compare_workspace",
            "calibration_state": calibration_context.get("calibration_state"),
            "reference_state": calibration_context.get("reference_state"),
            "reference_name": calibration_context.get("reference_name"),
            "reference_delta_c": calibration_context.get("reference_delta_c"),
            "sign_convention": summarize_provenance(dataset.metadata),
        },
    )
    record = serialize_dta_result(
        dataset_key,
        dataset,
        result.peaks,
        artifacts={},
        processing=processing,
        provenance=provenance,
        validation=validation,
        review={"commercial_scope": "stable_dta", "batch_runner": "compare_workspace"},
    )
    axis_list = np.asarray(temperature, dtype=float).tolist()
    state = {
        "axis": axis_list,
        "temperature": axis_list,
        "smoothed": result.smoothed_signal,
        "baseline": result.baseline,
        "corrected": result.smoothed_signal,
        "peaks": result.peaks,
        "processing": processing,
    }
    return {
        "status": "saved",
        "analysis_type": "DTA",
        "dataset_key": dataset_key,
        "processing": processing,
        "validation": validation,
        "record": record,
        "state": state,
        "summary_row": _make_summary_row(
            dataset_key=dataset_key,
            dataset=dataset,
            analysis_type="DTA",
            processing=processing,
            validation=validation,
            execution_status="saved",
            record=record,
            failure_reason="",
        ),
    }


def _select_dta_reference_temperature(result) -> float | None:
    peaks = getattr(result, "peaks", []) or []
    if peaks:
        return getattr(peaks[0], "peak_temperature", None) or getattr(peaks[0], "temperature", None)
    return None


def _slug_token(value: Any) -> str:
    text = "".join(char.lower() if char.isalnum() else "_" for char in str(value or "").strip())
    token = "_".join(part for part in text.split("_") if part)
    return token or "reference"


def _to_float_array(values: Any) -> np.ndarray | None:
    if values is None:
        return None
    try:
        array = np.asarray(values, dtype=float)
    except Exception:
        return None
    if array.ndim != 1 or array.size < 3:
        return None
    if not np.isfinite(array).all():
        return None
    return array


def _sorted_axis_signal(axis: np.ndarray, signal: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    order = np.argsort(axis)
    sorted_axis = axis[order]
    sorted_signal = signal[order]
    unique_axis, unique_idx = np.unique(sorted_axis, return_index=True)
    return unique_axis, sorted_signal[unique_idx]


def _apply_spectral_smoothing(signal: np.ndarray, config: Mapping[str, Any]) -> np.ndarray:
    """Smooth a spectrum with the method the config names.

    ``savgol`` uses ``window_length``/``polyorder`` and ``gaussian`` uses
    ``sigma`` (in samples); anything else is a centred moving average with
    edge padding.
    """
    method = str(config.get("method") or "moving_average").strip().lower()
    if method in {"none", "off"}:
        return signal.copy()
    if method == "gaussian":
        sigma = _coerce_positive_float(config.get("sigma"), 2.0)
        return gaussian_filter1d(np.asarray(signal, dtype=float), sigma=sigma, mode="nearest")
    if method in {"savgol", "savitzky_golay"}:
        window = _resolve_odd_window(_coerce_positive_int(config.get("window_length"), 11), signal.size)
        polyorder = _coerce_positive_int(config.get("polyorder"), 3)
        if polyorder >= window:
            polyorder = max(1, window - 2)
        return savgol_filter(signal, window_length=window, polyorder=polyorder, mode="interp")
    window = int(config.get("window_length") or 9)
    if window < 3:
        window = 3
    if window % 2 == 0:
        window += 1
    kernel = np.ones(window, dtype=float) / float(window)
    pad = window // 2
    padded = np.pad(signal, (pad, pad), mode="edge")
    return np.convolve(padded, kernel, mode="valid")


def _infer_spectral_signal_context(dataset) -> tuple[str, str, str]:
    """Resolve ``(signal_unit, signal_role, provenance)`` for a spectral dataset.

    The declared unit is the primary evidence.  Generic tokens (``a.u.``,
    ``%``, ``unknown``) carry no transmittance/absorbance information, so the
    only remaining evidence is the explicitly mapped source-column header —
    e.g. an FTIR dataset imported before the ``%T`` unit fix recorded
    ``units["signal"] == "%"`` but kept ``original_columns["signal"] ==
    "Transmittance (%T)"``.  Header names are honoured only when they contain
    an explicit basis token; an arbitrary percentage column is never promoted
    to transmittance.
    """
    unit = str(
        getattr(dataset, "units", {}).get("signal")
        or getattr(dataset, "metadata", {}).get("inferred_signal_unit")
        or ""
    ).strip()
    token = unit.lower()
    if token == "absorbance":
        return unit, "absorbance", "declared_unit"
    if token in {"transmittance", "%t"}:
        return unit, "transmittance", "declared_unit"

    header = str(
        (getattr(dataset, "original_columns", {}) or {}).get("signal") or ""
    ).strip().lower()
    if "absorbance" in header:
        return "absorbance", "absorbance", "column_header"
    if "transmittance" in header or "%t" in header:
        return "%T" if "%" in header else "transmittance", "transmittance", "column_header"
    return unit, "unknown", "unresolved"


def _infer_spectral_signal_role(dataset) -> str:
    return _infer_spectral_signal_context(dataset)[1]


def infer_spectral_signal_context(dataset) -> tuple[str, str, str]:
    """Public entry point for the spectral signal-role/unit inference.

    Returns ``(signal_unit, signal_role, provenance)`` using the same rules the
    spectral pipeline applies to an imported dataset, so callers that need the
    *raw* signal semantics (rather than the saved analysis semantics) do not
    re-implement them.
    """
    return _infer_spectral_signal_context(dataset)


def _maybe_invert_spectral_signal(signal: np.ndarray, role: str) -> tuple[np.ndarray, bool]:
    if role == "transmittance":
        max_val = float(np.max(signal))
        return max_val - signal, True
    return signal.copy(), False


def _estimate_spectral_baseline(axis: np.ndarray, signal: np.ndarray, config: Mapping[str, Any]) -> np.ndarray:
    method = str(config.get("method") or "linear").strip().lower()
    if method in {"none", "off"}:
        return np.zeros_like(signal)

    region = config.get("region")
    weights = None
    if isinstance(region, (list, tuple)) and len(region) == 2:
        rmin, rmax = float(region[0]), float(region[1])
        weights = ((axis >= rmin) & (axis <= rmax)).astype(float)

    if method == "linear":
        start = float(signal[0])
        end = float(signal[-1])
        if float(axis[-1]) == float(axis[0]):
            return np.full_like(signal, start)
        slope = (end - start) / (float(axis[-1]) - float(axis[0]))
        return start + slope * (axis - float(axis[0]))

    try:
        from pybaselines import Baseline
        bl = Baseline(x_data=axis)
        if method == "asls":
            lam = float(config.get("lam", 1e6))
            p = float(config.get("p", 0.01))
            baseline, _ = bl.asls(signal, lam=lam, p=p, weights=weights)
            return baseline
        if method == "rubberband":
            baseline, _ = bl.rubberband(signal, segments=1, weights=weights)
            return baseline
    except Exception:
        pass

    start = float(signal[0])
    end = float(signal[-1])
    if float(axis[-1]) == float(axis[0]):
        return np.full_like(signal, start)
    slope = (end - start) / (float(axis[-1]) - float(axis[0]))
    return start + slope * (axis - float(axis[0]))


def _validate_spectral_baseline(axis: np.ndarray, signal: np.ndarray, baseline: np.ndarray) -> tuple[bool, str]:
    if baseline.shape != signal.shape:
        return False, "Baseline shape mismatch."
    if not np.isfinite(baseline).all():
        return False, "Baseline contains non-finite values."
    corrected = signal - baseline
    var_signal = float(np.var(signal))
    var_corrected = float(np.var(corrected))
    if var_signal > 0 and var_corrected > var_signal * 1.5:
        return False, "Baseline fit increases signal variance; fit is implausible."
    sig_range = float(np.ptp(signal))
    corr_range = float(np.ptp(corrected))
    if sig_range > 0 and corr_range < 0.02 * sig_range:
        return False, "Baseline correction collapses signal to near-flat line."
    return True, ""


def _normalize_spectral_signal(signal: np.ndarray, config: Mapping[str, Any]) -> tuple[np.ndarray, bool, str]:
    method = str(config.get("method") or "vector").strip().lower()
    sig_range = float(np.ptp(signal))
    if sig_range <= 0:
        return signal.copy(), False, "Signal has zero range; normalization skipped."

    result = signal.copy()
    if method == "snv":
        centered = signal - float(np.mean(signal))
        std = float(np.std(centered))
        if std > 0:
            result = centered / std
        else:
            return signal.copy(), False, "Signal standard deviation is zero; SNV normalization skipped."
    elif method == "max":
        scale = float(np.max(np.abs(signal)))
        if scale > 0:
            result = signal / scale
        else:
            return signal.copy(), False, "Signal maximum absolute value is zero; max normalization skipped."
    else:  # vector
        norm = float(np.linalg.norm(signal))
        if norm > 0:
            result = signal / norm
        else:
            return signal.copy(), False, "Signal vector norm is zero; vector normalization skipped."

    norm_range = float(np.ptp(result))
    if norm_range < 1e-4:
        return signal.copy(), False, "Normalization produced a near-flat result; displaying corrected spectrum instead."

    return result, True, ""


def _detect_spectral_peaks(axis: np.ndarray, signal: np.ndarray, config: Mapping[str, Any]) -> tuple[list[dict[str, float]], bool, str]:
    signal_arr = np.asarray(signal, dtype=float)
    sig_ptp = float(np.ptp(signal_arr))
    prominence_cfg = float(config.get("prominence") or 0.05)
    distance = int(config.get("distance") or config.get("min_distance") or 5)
    max_peaks = int(config.get("max_peaks") or 10)

    if not np.isfinite(sig_ptp) or sig_ptp <= 0:
        return [], False, "Signal has zero or non-finite range; peak detection skipped."

    # Absolute prominence from workflow, blended with a data-driven floor so units/scale changes
    # (e.g. normalized vs corrected absorbance) do not discard visible features too aggressively.
    relative_floor = max(sig_ptp * 0.01, 1e-9)
    effective_prominence = min(prominence_cfg, max(relative_floor, prominence_cfg * 0.35))

    peak_indices, properties = find_peaks(signal_arr, prominence=effective_prominence, distance=distance)

    fallback = False
    reason = ""

    if peak_indices.size == 0:
        fallback_prominence = max(
            1e-9,
            min(
                effective_prominence * 0.25,
                sig_ptp * 0.12,
                max(prominence_cfg * 0.2, sig_ptp * 0.03),
            ),
        )
        peak_indices, properties = find_peaks(signal_arr, prominence=fallback_prominence, distance=distance)
        if peak_indices.size == 0:
            reason = f"No peaks found with prominence down to {fallback_prominence:.6f}; signal may be too noisy or flat."
            return [], fallback, reason
        fallback = True
        reason = (
            f"No peaks met the configured prominence ({prominence_cfg}); "
            f"relaxed prominence ({fallback_prominence:.6f}) was used after scaling to the signal range."
        )

    prominences = np.asarray(properties.get("prominences", []), dtype=float)
    ranking = sorted(
        range(len(peak_indices)),
        key=lambda idx: (-float(prominences[idx]), float(axis[peak_indices[idx]])),
    )
    selected = ranking[:max_peaks]
    peaks: list[dict[str, float]] = []
    for rank, index in enumerate(selected, start=1):
        peak_index = int(peak_indices[index])
        peaks.append(
            {
                "rank": rank,
                "position": float(axis[peak_index]),
                "intensity": float(signal_arr[peak_index]),
                "prominence": float(prominences[index]) if index < len(prominences) else 0.0,
            }
        )
    below = sum(1 for peak in peaks if peak["prominence"] < prominence_cfg)
    if below and not fallback:
        # The scale-adjusted threshold sits below the configured one; a peak
        # it lets through must not pass as meeting the configured threshold.
        fallback = True
        reason = (
            f"{below} peak(s) below the configured prominence ({prominence_cfg:g}) were accepted "
            f"under the scale-adjusted threshold ({effective_prominence:.6g})."
        )
    return peaks, fallback, reason


def _first_defined_value(*values: Any) -> Any:
    for value in values:
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        if isinstance(value, (list, tuple, dict, set)) and not value:
            continue
        return value
    return None


def _extract_reference_signal(entry: Mapping[str, Any]) -> tuple[np.ndarray | None, np.ndarray | None]:
    axis = _to_float_array(_first_defined_value(entry.get("axis"), entry.get("temperature"), entry.get("x")))
    signal = _to_float_array(_first_defined_value(entry.get("signal"), entry.get("intensity"), entry.get("y")))
    if axis is None or signal is None or axis.size != signal.size:
        return None, None
    return _sorted_axis_signal(axis, signal)


def _reference_row(
    *,
    candidate_id: str,
    candidate_name: str,
    priority: int = 0,
    provider: str = "",
    package_id: str = "",
    package_version: str = "",
    attribution: str = "",
    source_url: str = "",
    axis: np.ndarray | None = None,
    signal: np.ndarray | None = None,
    peaks: list[dict[str, float]] | None = None,
) -> dict[str, Any]:
    payload = {
        "candidate_id": _slug_token(candidate_id),
        "candidate_name": candidate_name,
        "priority": int(priority),
        "provider": provider,
        "package_id": package_id,
        "package_version": package_version,
        "attribution": attribution,
        "source_url": source_url,
    }
    if axis is not None and signal is not None:
        payload["axis"] = axis
        payload["signal"] = signal
    if peaks is not None:
        payload["peaks"] = peaks
    return payload


def _normalize_cloud_ranked_rows(rows: Any) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    if not isinstance(rows, list):
        return normalized
    for index, item in enumerate(rows, start=1):
        if not isinstance(item, Mapping):
            continue
        try:
            score = float(item.get("normalized_score") or 0.0)
        except (TypeError, ValueError):
            score = 0.0
        payload = {
            "rank": int(item.get("rank") or index),
            "candidate_id": str(item.get("candidate_id") or ""),
            "candidate_name": str(item.get("candidate_name") or item.get("candidate_id") or ""),
            "normalized_score": round(max(0.0, min(1.0, score)), 4),
            "confidence_band": str(item.get("confidence_band") or "no_match"),
            "library_provider": str(item.get("library_provider") or ""),
            "library_package": str(item.get("library_package") or ""),
            "library_version": str(item.get("library_version") or ""),
            "display_name": str(item.get("display_name") or "") or None,
            "phase_name": str(item.get("phase_name") or "") or None,
            "formula_pretty": str(item.get("formula_pretty") or "") or None,
            "formula": str(item.get("formula") or "") or None,
            "display_name_unicode": str(item.get("display_name_unicode") or "") or None,
            "formula_unicode": str(item.get("formula_unicode") or "") or None,
            "source_id": str(item.get("source_id") or "") or None,
            "reference_metadata": dict(item.get("reference_metadata") or {}),
            "reference_peaks": [
                dict(peak) for peak in (item.get("reference_peaks") or [])
                if isinstance(peak, Mapping)
            ],
            "structure_payload": dict(item.get("structure_payload") or {}),
            "source_assets": [
                dict(asset) for asset in (item.get("source_assets") or [])
                if isinstance(asset, Mapping)
            ],
            "evidence": dict(item.get("evidence") or {}),
        }
        normalized.append(payload)
    normalized.sort(key=lambda item: int(item.get("rank") or 0))
    if not normalized:
        return normalized
    for index, item in enumerate(normalized, start=1):
        item["rank"] = index
    return normalized


def _provider_scope_from_ranked_rows(rows: list[dict[str, Any]]) -> list[str]:
    scope: set[str] = set()
    for row in rows:
        token = str(row.get("library_provider") or "").strip()
        if token:
            scope.add(token)
    return sorted(scope)


def _resolve_spectral_references(
    *,
    dataset,
    analysis_type: str,
    processing: Mapping[str, Any],
) -> list[dict[str, Any]]:
    metadata = getattr(dataset, "metadata", {}) or {}
    method_context = (processing.get("method_context") or {}) if isinstance(processing, Mapping) else {}
    raw_references = (
        metadata.get("spectral_reference_library")
        or metadata.get("reference_library")
        or method_context.get("spectral_reference_library")
        or []
    )
    normalized: list[dict[str, Any]] = []
    manager = get_reference_library_manager()
    for entry in manager.load_entries(analysis_type):
        axis, signal = _extract_reference_signal(entry)
        if axis is None or signal is None:
            continue
        normalized.append(
            _reference_row(
                candidate_id=str(entry.get("candidate_id") or ""),
                candidate_name=str(entry.get("candidate_name") or ""),
                priority=int(entry.get("priority") or 0),
                provider=str(entry.get("provider") or ""),
                package_id=str(entry.get("package_id") or ""),
                package_version=str(entry.get("package_version") or ""),
                attribution=str(entry.get("attribution") or ""),
                source_url=str(entry.get("source_url") or ""),
                axis=axis,
                signal=signal,
            )
        )
    if not normalized and isinstance(raw_references, list):
        for index, item in enumerate(raw_references, start=1):
            if not isinstance(item, Mapping):
                continue
            candidate_id = str(item.get("id") or item.get("candidate_id") or f"reference_{index}")
            candidate_name = str(item.get("name") or item.get("candidate_name") or candidate_id)
            axis, signal = _extract_reference_signal(item)
            if axis is None or signal is None:
                continue
            normalized.append(
                _reference_row(
                    candidate_id=candidate_id,
                    candidate_name=candidate_name,
                    priority=1000,
                    provider=str(item.get("provider") or "dataset"),
                    package_id=str(item.get("package_id") or "dataset_metadata"),
                    package_version=str(item.get("package_version") or "embedded"),
                    attribution=str(item.get("attribution") or ""),
                    source_url=str(item.get("source_url") or ""),
                    axis=axis,
                    signal=signal,
                )
            )
    if not normalized and demo_references_allowed():
        for entry in load_demo_spectral_references(analysis_type):
            axis, signal = _extract_reference_signal(entry)
            if axis is None or signal is None:
                continue
            normalized.append(
                _reference_row(
                    candidate_id=str(entry.get("candidate_id") or ""),
                    candidate_name=str(entry.get("candidate_name") or ""),
                    priority=int(entry.get("priority") or 0),
                    provider=str(entry.get("provider") or "Demo Spectral"),
                    package_id=str(entry.get("package_id") or f"demo_{analysis_type.lower()}_seed"),
                    package_version=str(entry.get("package_version") or "demo"),
                    attribution=str(entry.get("attribution") or ""),
                    source_url=str(entry.get("source_url") or ""),
                    axis=axis,
                    signal=signal,
                )
            )
    normalized.sort(
        key=lambda item: (
            -int(item.get("priority") or 0),
            str(item.get("provider") or ""),
            str(item.get("candidate_id") or ""),
        )
    )
    return normalized


def _spectral_similarity(observed: np.ndarray, reference: np.ndarray, metric: str) -> float:
    """Cosine or Pearson similarity, clipped to [0, 1].

    The raw coefficient is the score: 0 means the spectra share nothing and a
    negative value (anti-correlation) is no evidence of a match either.
    Rescaling with ``(c + 1) / 2`` would hand every unrelated spectrum a score
    of 0.5, which clears the default 0.45 minimum and reports it as a match.
    A NaN anywhere in either spectrum scores 0: clipping NaN with ``min(1.0, ...)``
    would otherwise return 1.0 and report the broken reference as a perfect match.
    """
    token = metric.strip().lower()
    if token == "pearson":
        obs = observed - float(np.mean(observed))
        ref = reference - float(np.mean(reference))
        obs_norm = float(np.linalg.norm(obs))
        ref_norm = float(np.linalg.norm(ref))
        if obs_norm == 0.0 or ref_norm == 0.0:
            return 0.0
        correlation = float(np.dot(obs, ref) / (obs_norm * ref_norm))
        return max(0.0, min(1.0, correlation)) if math.isfinite(correlation) else 0.0
    obs_norm = float(np.linalg.norm(observed))
    ref_norm = float(np.linalg.norm(reference))
    if obs_norm == 0.0 or ref_norm == 0.0:
        return 0.0
    similarity = float(np.dot(observed, reference) / (obs_norm * ref_norm))
    return max(0.0, min(1.0, similarity)) if math.isfinite(similarity) else 0.0


def _confidence_band(score: float, minimum_score: float) -> str:
    if score >= max(minimum_score + 0.35, 0.85):
        return "high"
    if score >= max(minimum_score + 0.15, 0.65):
        return "medium"
    if score >= minimum_score:
        return "low"
    return "no_match"


def _spectral_match_decision(top: Mapping[str, Any] | None, minimum_score: float) -> dict[str, Any]:
    """Separate a ranked spectral candidate from an accepted qualitative match.

    Similarity bands are heuristic, not probabilities. Use the existing medium
    band as the acceptance floor and require more than one common detected band.
    Keep inconclusive candidates available for review without asserting identity.
    """
    score = float((top or {}).get("normalized_score") or 0.0)
    band = _confidence_band(score, minimum_score)
    status, code, message = "matched", "", ""
    if not top or not math.isfinite(score) or score < minimum_score:
        status, band, code = "no_match", "no_match", "spectral_no_match"
        message = "No reference candidate met the minimum similarity threshold."
    elif band == "low":
        status, code = "inconclusive", "spectral_low_confidence"
        message = (
            "Material identity was not confirmed: the best-ranked candidate is only in the low similarity band. "
            "Review the candidate spectra and reference-library coverage."
        )
    elif int(((top or {}).get("evidence") or {}).get("shared_peak_count") or 0) < 2:
        status, band, code = "inconclusive", "low", "spectral_insufficient_peak_evidence"
        message = (
            "Material identity was not confirmed: fewer than two common detected peaks support the candidate. "
            "A high similarity score driven by a single band is insufficient."
        )
    return {
        "matched": status == "matched",
        "match_status": status,
        "confidence_band": band,
        "caution_code": code,
        "caution_message": message,
    }


def _shared_peak_count(observed_peaks: list[dict[str, float]], reference_peaks: list[dict[str, float]], tolerance: float = 12.0) -> int:
    if not observed_peaks or not reference_peaks:
        return 0
    remaining = [float(item["position"]) for item in reference_peaks]
    shared = 0
    for observed in observed_peaks:
        position = float(observed["position"])
        closest_index = None
        closest_delta = None
        for idx, candidate in enumerate(remaining):
            delta = abs(position - candidate)
            if closest_delta is None or delta < closest_delta:
                closest_delta = delta
                closest_index = idx
        if closest_delta is not None and closest_delta <= tolerance and closest_index is not None:
            shared += 1
            remaining.pop(closest_index)
    return shared


def _resolve_spectral_matching_metric(matching_config: Mapping[str, Any]) -> str:
    token = str((matching_config or {}).get("metric") or "").strip().lower()
    if token in {"cosine", "pearson", "cosine_prerank_then_pearson_peak_overlap"}:
        return token
    return "cosine"


def _rank_spectral_matches(
    *,
    axis: np.ndarray,
    query_signal: np.ndarray,
    observed_peaks: list[dict[str, float]],
    references: list[dict[str, Any]],
    matching_config: Mapping[str, Any],
    peak_config: Mapping[str, Any],
) -> list[dict[str, Any]]:
    top_n = int(matching_config.get("top_n") or 3)
    minimum_score = float(matching_config.get("minimum_score") or 0.45)
    metric = _resolve_spectral_matching_metric(matching_config)
    if top_n < 1:
        top_n = 1

    prerank_metric = "cosine" if metric == "cosine_prerank_then_pearson_peak_overlap" else metric
    axis = np.asarray(axis, dtype=float)
    query_signal = np.asarray(query_signal, dtype=float)
    query_span = float(axis.max() - axis.min()) if axis.size else 0.0
    preranked: list[dict[str, Any]] = []
    for reference in references:
        reference_axis = np.asarray(reference["axis"], dtype=float)
        reference_signal = np.asarray(reference["signal"], dtype=float)
        # Compare only where both spectra were measured.  np.interp would
        # extend the reference's end values across the rest of the query, so a
        # reference that never covers the scan could still correlate with it.
        # The part of the scan the reference cannot speak for scales the
        # score down: a reference covering half the scan explains half of it.
        low = max(float(axis.min()), float(reference_axis.min()))
        high = min(float(axis.max()), float(reference_axis.max()))
        inside = (axis >= low) & (axis <= high)
        coverage = (high - low) / query_span if query_span > 0.0 and high > low else 0.0
        if int(inside.sum()) < 3 or coverage <= 0.0:
            continue
        interpolated = np.interp(axis[inside], reference_axis, reference_signal)
        reference_smoothed = _apply_spectral_smoothing(interpolated, {"method": "none"})
        reference_normalized, _, _ = _normalize_spectral_signal(reference_smoothed, {"method": "vector"})
        prerank_score = coverage * _spectral_similarity(query_signal[inside], reference_normalized, prerank_metric)
        preranked.append(
            {
                "reference": reference,
                "reference_normalized": reference_normalized,
                "inside": inside,
                "coverage": float(min(1.0, coverage)),
                "prerank_score": prerank_score,
            }
        )

    preranked.sort(
        key=lambda item: (
            -float(item["prerank_score"]),
            -int((item["reference"] or {}).get("priority") or 0),
            str((item["reference"] or {}).get("candidate_id") or ""),
        )
    )
    shortlist_count = min(len(preranked), max(top_n * 5, 10))
    ranked: list[dict[str, Any]] = []
    for item in preranked[:shortlist_count]:
        reference = item["reference"]
        reference_normalized = item["reference_normalized"]
        inside = item["inside"]
        coverage = item["coverage"]
        query_inside = query_signal[inside]
        # Peak detection is the costly step; only the shortlist ever uses it.
        reference_peaks, _, _ = _detect_spectral_peaks(axis[inside], reference_normalized, peak_config)
        shared = _shared_peak_count(observed_peaks, reference_peaks)
        # Observed peaks outside the reference's range stay in the
        # denominator: the reference does not explain them.
        overlap_ratio = float(shared / max(len(observed_peaks), len(reference_peaks), 1))
        cosine_score = _spectral_similarity(query_inside, reference_normalized, "cosine")
        pearson_score = _spectral_similarity(query_inside, reference_normalized, "pearson")
        if metric == "cosine_prerank_then_pearson_peak_overlap":
            score = float(max(0.0, min(1.0, coverage * ((0.7 * pearson_score) + (0.3 * overlap_ratio)))))
        else:
            score = coverage * float(_spectral_similarity(query_inside, reference_normalized, metric))
        confidence_band = _confidence_band(score, minimum_score)
        ranked.append(
            {
                "candidate_id": reference["candidate_id"],
                "candidate_name": reference["candidate_name"],
                "normalized_score": round(score, 4),
                "confidence_band": confidence_band,
                "library_provider": reference.get("provider") or "",
                "library_package": reference.get("package_id") or "",
                "library_version": reference.get("package_version") or "",
                "evidence": {
                    "metric": metric,
                    "observed_peak_count": len(observed_peaks),
                    "reference_peak_count": len(reference_peaks),
                    "shared_peak_count": shared,
                    "peak_overlap_ratio": round(overlap_ratio, 4),
                    "axis_coverage": round(coverage, 4),
                    "prerank_metric": prerank_metric,
                    "prerank_score": round(float(item["prerank_score"]), 4),
                    "cosine_score": round(cosine_score, 4),
                    "pearson_score": round(pearson_score, 4),
                    "library_provider": reference.get("provider") or "",
                    "library_package": reference.get("package_id") or "",
                    "library_version": reference.get("package_version") or "",
                },
            }
        )

    ranked.sort(
        key=lambda item: (
            -float(item["normalized_score"]),
            str(item.get("library_provider") or ""),
            str(item["candidate_id"]),
        )
    )
    trimmed = ranked[:top_n]
    for rank, item in enumerate(trimmed, start=1):
        item["rank"] = rank
    return trimmed


# A candidate within this much of the shortlist cut-off is kept: the indexed score sums in a
# different order than the exact one and may differ from it in the last bits.
_SPECTRAL_PRERANK_SLACK = 1e-6


def _spectral_index_regular(index: Any) -> np.ndarray:
    """Per candidate: at least two points on a strictly increasing, finite axis (cached on the index).

    Only such axes are interpolated in bulk; any other candidate always goes to exact scoring.
    """
    cached = index.memo.get("spectral_regular")
    if cached is not None:
        return cached
    count = len(index)
    lengths = np.diff(index.offsets)
    bad = np.zeros(count)
    for first, stop in index.candidate_chunks():
        lo, hi = int(index.offsets[first]), int(index.offsets[stop])
        xs = np.asarray(index.arrays["axis"][lo:hi], dtype=float)
        if xs.size < 2:
            continue
        owner = np.repeat(np.arange(first, stop), lengths[first:stop])
        with np.errstate(invalid="ignore"):
            rising = np.diff(xs) > 0.0
        # A step that crosses into the next candidate is not part of either axis.
        same = owner[1:] == owner[:-1]
        bad += np.bincount(owner[1:][same & ~rising], minlength=count)
        bad += np.bincount(owner[~np.isfinite(xs)], minlength=count)
    regular = (lengths >= 2) & (bad == 0)
    index.memo["spectral_regular"] = regular
    return regular


def _spectral_prerank_scores(index: Any, *, axis: np.ndarray, query_signal: np.ndarray, metric: str) -> np.ndarray:
    """``_rank_spectral_matches``'s prerank score for every regular indexed candidate.

    Same interpolation and overlap rule as the exact prerank, with a handful of
    numpy calls per candidate instead of ~50: the overlap is a slice of the
    sorted query, the query's sum of squares over it comes from a prefix sum, and the
    reference is not normalized (both similarities are scale-invariant).
    Candidates the exact prerank skips (fewer than three shared points, no
    overlap) score ``-inf``; irregular ones score NaN.
    """
    count = len(index)
    scores = np.full(count, np.nan)
    q = np.asarray(axis, dtype=float)
    query = np.asarray(query_signal, dtype=float)
    if count == 0 or q.size == 0:
        return scores
    pearson = metric == "pearson"
    q_low, q_high = float(q[0]), float(q[-1])
    span = q_high - q_low
    q_sq = np.concatenate([[0.0], np.cumsum(query * query)])
    regular = _spectral_index_regular(index)
    offsets = index.offsets
    searchsorted = q.searchsorted
    for first, stop in index.candidate_chunks():
        lo, hi = int(offsets[first]), int(offsets[stop])
        xs = np.asarray(index.arrays["axis"][lo:hi], dtype=float)
        ys = np.asarray(index.arrays["signal"][lo:hi], dtype=float)
        bounds = (offsets[first : stop + 1] - lo).tolist()
        for local, candidate in enumerate(range(first, stop)):
            if not regular[candidate]:
                continue
            begin, end = bounds[local], bounds[local + 1]
            ref_axis = xs[begin:end]
            low = max(q_low, float(ref_axis[0]))
            high = min(q_high, float(ref_axis[-1]))
            if span <= 0.0 or high <= low:
                scores[candidate] = -np.inf
                continue
            i0 = int(searchsorted(low, side="left"))
            i1 = int(searchsorted(high, side="right"))
            points = i1 - i0
            if points < 3:
                scores[candidate] = -np.inf
                continue
            observed = query[i0:i1]
            reference = np.interp(q[i0:i1], ref_axis, ys[begin:end])
            if pearson:
                # Centre explicitly: sum-of-squares shortcuts cancel badly for weak correlations.
                observed = observed - float(observed.mean())
                reference = reference - float(reference.mean())
                obs_sq = float(observed @ observed)
            else:
                obs_sq = float(q_sq[i1] - q_sq[i0])
            dot = float(observed @ reference)
            ref_sq = float(reference @ reference)
            similarity = dot / math.sqrt(obs_sq * ref_sq) if obs_sq > 0.0 and ref_sq > 0.0 else 0.0
            similarity = max(0.0, min(1.0, similarity)) if math.isfinite(similarity) else 0.0
            scores[candidate] = ((high - low) / span) * similarity
    return scores


def spectral_prerank_shortlist(
    index: Any,
    *,
    axis: np.ndarray,
    query_signal: np.ndarray,
    matching_config: Mapping[str, Any],
) -> np.ndarray:
    """Indexed candidates that ``_rank_spectral_matches`` could put on its shortlist.

    Ranking only these gives the same rows as ranking every candidate: the
    exact ranker scores its top ``max(top_n * 5, 10)`` prerank candidates, and
    this keeps at least twice that many by the same prerank score, every tie
    with the cut-off, and every candidate whose axis cannot be scored in bulk.
    ``axis`` must be strictly increasing (``_sorted_axis_signal``).
    """
    top_n = max(1, int(matching_config.get("top_n") or 3))
    metric = _resolve_spectral_matching_metric(matching_config)
    prerank_metric = "cosine" if metric == "cosine_prerank_then_pearson_peak_overlap" else metric
    scores = _spectral_prerank_scores(index, axis=axis, query_signal=query_signal, metric=prerank_metric)
    shortlist = max(top_n * 5, 10)
    keep = max(2 * shortlist, shortlist + 50)
    scored = np.isfinite(scores)
    chosen = np.isnan(scores)
    if int(scored.sum()) <= keep:
        chosen |= scored
    else:
        cutoff = float(np.partition(scores[scored], -keep)[-keep])
        chosen |= scored & (scores >= cutoff - _SPECTRAL_PRERANK_SLACK)
    return np.flatnonzero(chosen)


def _execute_spectral_batch(
    *,
    local_only: bool,
    dataset_key: str,
    dataset,
    analysis_type: str,
    processing: dict[str, Any],
    analysis_history: list[dict[str, Any]] | None,
    analyst_name: str | None,
    app_version: str | None,
    batch_run_id: str | None,
) -> dict[str, Any]:
    axis = np.asarray(dataset.data["temperature"], dtype=float)
    signal = np.asarray(dataset.data["signal"], dtype=float)

    signal_pipeline = processing.get("signal_pipeline") or {}
    analysis_steps = processing.get("analysis_steps") or {}
    smoothing = copy.deepcopy(signal_pipeline.get("smoothing") or {})
    baseline = copy.deepcopy(signal_pipeline.get("baseline") or {})
    normalization = copy.deepcopy(signal_pipeline.get("normalization") or {})
    axis_conversion = copy.deepcopy(signal_pipeline.get("axis_conversion") or {})
    signal_conversion = copy.deepcopy(signal_pipeline.get("signal_conversion") or {})
    peak_detection = copy.deepcopy(analysis_steps.get("peak_detection") or {})
    similarity_matching = copy.deepcopy(analysis_steps.get("similarity_matching") or {})
    region_integration = copy.deepcopy(analysis_steps.get("region_integration") or {})

    # PR-18: optional axis conversion (FTIR wavelength<->wavenumber; Raman
    # nm<->shift gated on a declared excitation wavelength).  Applied before
    # sorting so every downstream stage sees the converted axis.
    axis_unit_cfg = axis_conversion.get("source_unit")
    if axis_unit_cfg in (None, "", "auto"):
        # "From dataset (declared)": a generic cm^-1 unit cannot distinguish
        # a Raman shift from an absolute wavenumber — the dataset's declared
        # physical role must travel with it.  An explicit source-unit
        # selection is itself a declaration and stands on its own.
        axis_unit_declared = (dataset.units or {}).get("temperature")
        axis_role_declared = (
            str((dataset.metadata or {}).get("spectral_axis_role") or "").strip().lower()
            or "ambiguous"
        )
    else:
        axis_unit_declared = axis_unit_cfg
        axis_role_declared = None
    axis_conv = None
    axis_unit_effective = axis_unit_declared
    if axis_conversion.get("enabled") and axis_conversion.get("target"):
        axis_conv = convert_spectral_axis(
            axis,
            analysis_type=analysis_type,
            source_unit=axis_unit_declared,
            target_unit=axis_conversion.get("target"),
            laser_wavelength_nm=axis_conversion.get("laser_wavelength_nm"),
            dataset_metadata=dataset.metadata,
            source_role=axis_role_declared,
        )
        if axis_conv.applied and axis_conv.axis is not None:
            axis = axis_conv.axis
            axis_unit_effective = axis_conv.target_unit

    # Effective axis role/display unit for honest downstream labeling.  The
    # Raman-shift token is physically a cm^-1 quantity — the display unit is
    # cm-1 while the role distinguishes shift from absolute wavenumber.
    _unit_tok = normalize_spectral_axis_unit(axis_unit_effective)
    if _unit_tok in {WAVELENGTH_UM, WAVELENGTH_NM}:
        axis_role_effective = "wavelength"
    elif _unit_tok == RAMAN_SHIFT_CM1:
        axis_role_effective = "raman_shift"
    elif analysis_type == "RAMAN":
        axis_role_effective = str(dataset.metadata.get("spectral_axis_role") or "raman_shift")
    else:
        axis_role_effective = str(dataset.metadata.get("spectral_axis_role") or "wavenumber")
    axis_unit_display = WAVENUMBER_CM1 if _unit_tok == RAMAN_SHIFT_CM1 else _unit_tok

    axis, signal = _sorted_axis_signal(axis, signal)
    finite_mask = np.isfinite(axis) & np.isfinite(signal)
    if not finite_mask.all():
        axis, signal = axis[finite_mask], signal[finite_mask]

    signal_unit_declared, signal_role, signal_role_provenance = _infer_spectral_signal_context(dataset)
    # PR-18: when enabled and the signal is transmittance, convert to true
    # absorbance (A = -log10 T) instead of the crude max-min inversion.  An
    # enabled conversion that cannot legitimately run is never a silent
    # no-op: it records an explicit withheld reason and a validation warning.
    converted_to_absorbance = False
    absorbance_clipped_points = 0
    absorbance_conversion_reason = ""
    signal_conversion_basis = "not_requested"
    signal_unit_effective = signal_unit_declared
    conv = None
    if signal_conversion.get("enabled"):
        if signal_role == "transmittance":
            conv = transmittance_to_absorbance(signal, signal_unit=signal_unit_declared)
            if conv.basis == "converted" and conv.absorbance is not None:
                working_signal = conv.absorbance
                was_inverted = False
                converted_to_absorbance = True
                absorbance_clipped_points = conv.clipped_points
                signal_role = "absorbance"
                signal_unit_effective = "absorbance"
                signal_conversion_basis = "converted"
            else:
                absorbance_conversion_reason = conv.withheld_reason or "conversion_failed"
                signal_conversion_basis = "withheld"
                working_signal, was_inverted = _maybe_invert_spectral_signal(signal, "transmittance")
        elif signal_role == "absorbance":
            signal_conversion_basis = "not_applicable"
            working_signal, was_inverted = _maybe_invert_spectral_signal(signal, signal_role)
        else:
            absorbance_conversion_reason = f"signal_role_not_transmittance:{signal_role or 'unknown'}"
            signal_conversion_basis = "withheld"
            working_signal, was_inverted = _maybe_invert_spectral_signal(signal, signal_role)
    else:
        working_signal, was_inverted = _maybe_invert_spectral_signal(signal, signal_role)

    smoothed = _apply_spectral_smoothing(working_signal, smoothing)
    baseline_curve = _estimate_spectral_baseline(axis, smoothed, baseline)
    baseline_valid, baseline_reason = _validate_spectral_baseline(axis, smoothed, baseline_curve)
    baseline_suppressed = False
    if not baseline_valid:
        baseline_curve = np.zeros_like(smoothed)
        baseline_suppressed = True

    corrected = smoothed - baseline_curve

    normalized_signal, norm_informative, norm_reason = _normalize_spectral_signal(corrected, normalization)
    normalization_skipped = not norm_informative

    peak_basis = normalized_signal if norm_informative else corrected
    observed_peaks, peak_fallback, peak_reason = _detect_spectral_peaks(axis, peak_basis, peak_detection)

    # PR-18: region (band-area) integration on the baseline-corrected,
    # pre-normalization signal — normalization would destroy the physical
    # area.  When the baseline was suppressed, the smoothed signal is the
    # honest basis.
    region_integrals: list[RegionIntegral] = []
    region_basis = "corrected" if not baseline_suppressed else "smoothed"
    if region_integration.get("enabled"):
        region_integrals = integrate_regions(
            axis,
            corrected if not baseline_suppressed else smoothed,
            region_integration.get("regions") or [],
        )

    # PR-18: annotated peak table — detection values plus axis unit, the
    # signal basis peaks were measured on, and integration-region labels.
    peak_signal_basis = "normalized" if norm_informative else "corrected"
    if converted_to_absorbance:
        peak_signal_basis = f"{peak_signal_basis}_absorbance"
    peak_table = annotate_peak_table(
        observed_peaks,
        axis_unit=axis_unit_display,
        signal_basis=peak_signal_basis,
        regions=region_integrals,
        analysis_type=analysis_type,
        axis_role=axis_role_effective,
    )

    match_basis = normalized_signal if norm_informative else corrected

    manager = get_reference_library_manager()
    library_context = manager.library_context(analysis_type)
    cloud_client = None if local_only else get_library_cloud_client()
    cloud_payload: Mapping[str, Any] | None = None
    ranked_matches: list[dict[str, Any]] = []
    references: list[dict[str, Any]] = []
    library_access_mode = str(library_context.get("library_mode") or "not_configured")
    library_result_source = ""
    library_request_id = ""
    library_provider_scope: list[str] = []
    library_offline_limited_mode = True

    if cloud_client is not None and cloud_client.configured:
        cloud_candidate_payload = cloud_client.search(
            analysis_type=analysis_type,
            payload={
                "axis": axis.tolist(),
                "signal": match_basis.tolist(),
                "preprocessing_metadata": {
                    "peak_detection": peak_detection,
                    "smoothing": smoothing,
                    "baseline": baseline,
                    "normalization": normalization,
                },
                "sample_metadata": {
                    "sample_name": (dataset.metadata or {}).get("sample_name"),
                    "instrument": (dataset.metadata or {}).get("instrument"),
                    "vendor": (dataset.metadata or {}).get("vendor"),
                },
                "import_metadata": {
                    "import_review_required": bool((dataset.metadata or {}).get("import_review_required")),
                },
                "metric": str(similarity_matching.get("metric") or "cosine"),
                "top_n": int(similarity_matching.get("top_n") or 3),
                "minimum_score": float(similarity_matching.get("minimum_score") or 0.45),
            },
        )
        if isinstance(cloud_candidate_payload, Mapping):
            cloud_payload = cloud_candidate_payload
            ranked_matches = _normalize_cloud_ranked_rows(cloud_payload.get("rows"))
            library_request_id = str(cloud_payload.get("request_id") or "")
            library_access_mode = str(cloud_payload.get("library_access_mode") or "cloud_full_access")
            library_result_source = str(cloud_payload.get("library_result_source") or "cloud_search")
            library_provider_scope = [
                str(item)
                for item in (cloud_payload.get("library_provider_scope") or [])
                if str(item or "").strip()
            ]
            if not library_provider_scope:
                library_provider_scope = _provider_scope_from_ranked_rows(ranked_matches)
            library_offline_limited_mode = bool(cloud_payload.get("library_offline_limited_mode"))
            manager.record_cloud_lookup(success=True, provider_count=len(library_provider_scope))
        elif cloud_client.last_error:
            manager.record_cloud_lookup(success=False, error=cloud_client.last_error)

    if cloud_payload is None:
        references = _resolve_spectral_references(dataset=dataset, analysis_type=analysis_type, processing=processing)
        ranked_matches = _rank_spectral_matches(
            axis=axis,
            query_signal=match_basis,
            observed_peaks=observed_peaks,
            references=references,
            matching_config=similarity_matching,
            peak_config=peak_detection,
        )
        if manager.count_installed_candidates(analysis_type) > 0:
            library_result_source = "limited_fallback_cache"
            library_access_mode = "limited_cached_fallback"
        elif (
            (dataset.metadata or {}).get("spectral_reference_library")
            or (dataset.metadata or {}).get("reference_library")
        ):
            library_result_source = "dataset_embedded"
            if library_access_mode == "cloud_full_access":
                library_access_mode = "not_configured"
        else:
            library_result_source = "demo_seed_reference_library" if references else "unavailable"
            if references:
                library_access_mode = "limited_cached_fallback"
            if library_access_mode == "cloud_full_access":
                library_access_mode = "not_configured"
        library_provider_scope = _provider_scope_from_ranked_rows(ranked_matches)
        library_offline_limited_mode = library_result_source != "cloud_search"
    else:
        cloud_candidate_count = int(cloud_payload.get("candidate_count") or len(ranked_matches))
        references = [{}] * max(cloud_candidate_count, len(ranked_matches))
        if not library_result_source:
            library_result_source = "cloud_search"
    effective_library_reference_package_count = library_context["reference_package_count"]
    effective_library_reference_candidate_count = library_context["reference_candidate_count"]
    if references and int(effective_library_reference_candidate_count or 0) <= 0:
        effective_library_reference_candidate_count = len(references)
        effective_library_reference_package_count = max(1, len(library_provider_scope))

    minimum_score = float(similarity_matching.get("minimum_score") or 0.45)
    top_match = ranked_matches[0] if ranked_matches else None
    decision = _spectral_match_decision(top_match, minimum_score)
    matched = decision["matched"]
    match_status = decision["match_status"]
    if not ranked_matches:
        if library_result_source in ("unavailable", "not_configured") or (
            library_access_mode == "not_configured" and library_result_source != "dataset_embedded"
        ):
            match_status = "library_unavailable"
        else:
            match_status = "no_match"
    top_score = float(top_match["normalized_score"]) if top_match else 0.0
    confidence_band = decision["confidence_band"]
    top_provider = str(top_match.get("library_provider") or "") if top_match else ""
    top_package = str(top_match.get("library_package") or "") if top_match else ""
    top_version = str(top_match.get("library_version") or "") if top_match else ""
    cloud_caution_code = str((cloud_payload or {}).get("caution_code") or "")
    cloud_caution_message = str((cloud_payload or {}).get("caution_message") or "")
    if matched:
        caution_payload: dict[str, Any] = {}
    elif match_status == "library_unavailable":
        caution_payload = {
            "code": cloud_caution_code or "spectral_library_unavailable",
            "message": cloud_caution_message
            or (
                "Reference spectral library matching was unavailable or not configured for this run. "
                "Absence of ranked candidates reflects library access limits, not a spectroscopic no-match conclusion."
            ),
            "minimum_score": minimum_score,
            "top_candidate_score": round(top_score, 4),
        }
    else:
        caution_payload = {
            "code": decision["caution_code"],
            "message": decision["caution_message"],
            "minimum_score": minimum_score,
            "top_candidate_score": round(top_score, 4),
        }

    modality_label = "FTIR" if analysis_type == "FTIR" else "RAMAN"
    processing = update_method_context(
        processing,
        {
            "batch_run_id": batch_run_id or "",
            "batch_template_runner": "compare_workspace",
            "reference_candidate_count": len(references),
            "matching_metric": str(similarity_matching.get("metric") or "cosine"),
            "matching_top_n": int(similarity_matching.get("top_n") or 3),
            "matching_minimum_score": minimum_score,
            "library_sync_mode": library_context["library_sync_mode"],
            "library_cache_status": library_context["library_cache_status"],
            "library_reference_package_count": effective_library_reference_package_count,
            "library_reference_candidate_count": effective_library_reference_candidate_count,
            "library_access_mode": library_access_mode,
            "library_request_id": library_request_id,
            "library_result_source": library_result_source,
            "library_provider_scope": library_provider_scope,
            "library_offline_limited_mode": bool(library_offline_limited_mode),
            "ftir_signal_role": signal_role,
            "ftir_inverted_for_transmittance": was_inverted,
            "raman_signal_role": signal_role if analysis_type == "RAMAN" else "",
            "raman_inverted_for_transmittance": was_inverted if analysis_type == "RAMAN" else False,
            # PR-18 depth provenance
            "spectral_axis_unit_effective": axis_unit_display or "",
            "spectral_axis_role_effective": axis_role_effective,
            "spectral_axis_conversion_basis": (axis_conv.basis if axis_conv else "not_requested"),
            "spectral_axis_conversion_withheld_reason": (
                axis_conv.withheld_reason if axis_conv else None
            ),
            "laser_wavelength_nm": (axis_conv.laser_wavelength_nm if axis_conv else None),
            "laser_wavelength_source": (axis_conv.laser_wavelength_source if axis_conv else None),
            "converted_to_absorbance": converted_to_absorbance,
            "absorbance_clipped_points": absorbance_clipped_points,
            "spectral_signal_role_effective": signal_role,
            "spectral_signal_unit_effective": signal_unit_effective or "",
            "spectral_signal_role_provenance": signal_role_provenance,
            "spectral_signal_conversion_basis": signal_conversion_basis,
            "spectral_signal_conversion_withheld_reason": absorbance_conversion_reason or None,
        },
        analysis_type=analysis_type,
    )
    validation = validate_thermal_dataset(dataset, analysis_type=analysis_type, processing=processing)
    spectral_warnings: list[str] = []
    if signal_role == "unknown":
        spectral_warnings.append(
            f"{modality_label} signal role is uncertain (absorbance vs transmittance); review unit metadata and interpret results with caution."
        )
    if was_inverted:
        spectral_warnings.append(
            f"{modality_label} signal was interpreted as transmittance and inverted for analysis; peak positions are accurate but intensities are on an inverted scale."
        )
    if converted_to_absorbance:
        spectral_warnings.append(
            f"{modality_label} transmittance was converted to absorbance (A = -log10 T)"
            + (
                f"; {absorbance_clipped_points} non-positive sample(s) clipped to the absorbance ceiling."
                if absorbance_clipped_points
                else "."
            )
        )
    if absorbance_conversion_reason:
        spectral_warnings.append(
            f"{modality_label} transmittance→absorbance conversion was withheld ({absorbance_conversion_reason}); "
            + (
                "the inversion fallback was used."
                if was_inverted
                else "the declared signal was used unchanged."
            )
        )
    elif signal_conversion_basis == "not_applicable":
        spectral_warnings.append(
            f"{modality_label} signal is already absorbance; transmittance→absorbance conversion was skipped (not_applicable)."
        )
    if axis_conv is not None and axis_conv.basis == "withheld":
        spectral_warnings.append(
            f"{modality_label} axis conversion to '{axis_conversion.get('target')}' was withheld ({axis_conv.withheld_reason}); the declared axis was used unchanged."
        )
    elif axis_conv is not None and axis_conv.applied:
        spectral_warnings.append(
            f"{modality_label} axis converted {axis_conv.source_unit} → {axis_conv.target_unit}"
            + (
                f" using declared excitation λ={axis_conv.laser_wavelength_nm:g} nm ({axis_conv.laser_wavelength_source})."
                if axis_conv.laser_wavelength_nm
                else "."
            )
        )
    for region in region_integrals:
        if region.withheld_reason:
            spectral_warnings.append(
                f"{modality_label} region integration [{region.lo:g}, {region.hi:g}] withheld: {region.withheld_reason}."
            )
    if baseline_suppressed:
        spectral_warnings.append(f"{modality_label} baseline estimation was suppressed because the fit was implausible: {baseline_reason}")
    if normalization_skipped:
        spectral_warnings.append(f"{modality_label} normalization was skipped: {norm_reason}")
    if peak_fallback:
        spectral_warnings.append(f"{modality_label} peak detection used fallback logic: {peak_reason}")
    elif not observed_peaks:
        spectral_warnings.append(f"{modality_label} peak detection returned no peaks: {peak_reason}")

    for w in spectral_warnings:
        if w not in validation.setdefault("warnings", []):
            validation["warnings"].append(w)
    validation["warning_count"] = len(validation.get("warnings", []))

    provenance = build_result_provenance(
        dataset=dataset,
        dataset_key=dataset_key,
        analysis_history=analysis_history,
        app_version=app_version,
        analyst_name=analyst_name,
        extra={
            "batch_run_id": batch_run_id,
            "batch_runner": "compare_workspace",
            "analysis_type": analysis_type,
            "match_status": match_status,
            "reference_candidate_count": len(references),
            "library_provider": top_provider,
            "library_package": top_package,
            "library_version": top_version,
            "library_sync_mode": library_context["library_sync_mode"],
            "library_cache_status": library_context["library_cache_status"],
            "library_access_mode": library_access_mode,
            "library_request_id": library_request_id,
            "library_result_source": library_result_source,
            "library_provider_scope": library_provider_scope,
            "library_offline_limited_mode": bool(library_offline_limited_mode),
        },
    )

    summary = {
        "peak_count": len(observed_peaks),
        "match_status": match_status,
        "candidate_count": len(ranked_matches),
        "top_match_id": top_match["candidate_id"] if matched and top_match else None,
        "top_match_name": top_match["candidate_name"] if matched and top_match else None,
        "top_match_score": round(top_score, 4),
        "top_candidate_id": top_match["candidate_id"] if top_match else None,
        "top_candidate_name": top_match["candidate_name"] if top_match else None,
        "top_candidate_score": round(top_score, 4),
        "confidence_band": confidence_band,
        "caution_code": caution_payload.get("code", ""),
        "caution_message": caution_payload.get("message", ""),
        "library_provider": top_provider,
        "library_package": top_package,
        "library_version": top_version,
        "library_sync_mode": library_context["library_sync_mode"],
        "library_cache_status": library_context["library_cache_status"],
        "library_reference_package_count": effective_library_reference_package_count,
        "library_reference_candidate_count": effective_library_reference_candidate_count,
        "library_access_mode": library_access_mode,
        "library_request_id": library_request_id,
        "library_result_source": library_result_source,
        "library_provider_scope": library_provider_scope,
        "library_offline_limited_mode": bool(library_offline_limited_mode),
        # PR-18: region integrals + annotated peak table (additive).
        "region_integrals": [
            {
                "lo": r.lo,
                "hi": r.hi,
                "label": r.label,
                "area": r.area,
                "n_points": r.n_points,
                "basis": region_basis,
                "withheld_reason": r.withheld_reason,
            }
            for r in region_integrals
        ],
        "peak_table": peak_table,
        "spectral_axis_unit_effective": axis_unit_display or None,
        "spectral_axis_role_effective": axis_role_effective,
        "spectral_axis_conversion_basis": (axis_conv.basis if axis_conv else "not_requested"),
        "spectral_axis_conversion_withheld_reason": (
            axis_conv.withheld_reason if axis_conv else None
        ),
        "converted_to_absorbance": converted_to_absorbance,
        "spectral_signal_role_effective": signal_role,
        "spectral_signal_unit_effective": signal_unit_effective or None,
        "spectral_signal_conversion_basis": signal_conversion_basis,
        "spectral_signal_conversion_withheld_reason": absorbance_conversion_reason or None,
    }
    rows = [
        {
            "rank": item["rank"],
            "candidate_id": item["candidate_id"],
            "candidate_name": item["candidate_name"],
            "display_name": item.get("display_name"),
            "phase_name": item.get("phase_name"),
            "formula_pretty": item.get("formula_pretty"),
            "formula": item.get("formula"),
            "formula_unicode": item.get("formula_unicode"),
            "source_id": item.get("source_id"),
            "normalized_score": item["normalized_score"],
            "confidence_band": item["confidence_band"],
            "library_provider": item.get("library_provider") or "",
            "library_package": item.get("library_package") or "",
            "library_version": item.get("library_version") or "",
            "reference_metadata": dict(item.get("reference_metadata") or {}),
            "evidence": item["evidence"],
        }
        for item in ranked_matches
    ]
    validation = enrich_spectral_result_validation(
        validation,
        analysis_type=analysis_type,
        summary=summary,
        rows=rows,
    )
    record = serialize_spectral_result(
        dataset_key,
        dataset,
        analysis_type=analysis_type,
        summary=summary,
        rows=rows,
        status="stable",
        artifacts={},
        processing=processing,
        provenance=provenance,
        validation=validation,
        review={
            "commercial_scope": f"stable_{analysis_type.lower()}",
            "batch_runner": "compare_workspace",
            "caution": caution_payload,
        },
    )

    diagnostics: dict[str, Any] = {
        "signal_role": signal_role,
        "inverted_for_transmittance": was_inverted,
    }
    if axis_conv is not None:
        diagnostics["axis_conversion"] = {
            "basis": axis_conv.basis,
            "source_unit": axis_conv.source_unit,
            "target_unit": axis_conv.target_unit,
            "withheld_reason": axis_conv.withheld_reason,
            "laser_wavelength_nm": axis_conv.laser_wavelength_nm,
            "laser_wavelength_source": axis_conv.laser_wavelength_source,
            "notes": axis_conv.notes,
        }
    if signal_conversion.get("enabled"):
        diagnostics["absorbance_conversion"] = {
            "basis": signal_conversion_basis,
            "converted": converted_to_absorbance,
            "input_unit": (conv.input_unit if conv else signal_unit_declared) or None,
            "signal_unit_effective": signal_unit_effective or None,
            "signal_role_provenance": signal_role_provenance,
            "clipped_points": absorbance_clipped_points,
            "withheld_reason": absorbance_conversion_reason or None,
        }
    if baseline_suppressed:
        diagnostics["baseline_suppressed"] = True
        diagnostics["baseline_suppression_reason"] = baseline_reason
    if normalization_skipped:
        diagnostics["normalization_skipped"] = True
        diagnostics["normalization_skip_reason"] = norm_reason
    if peak_fallback:
        diagnostics["peak_detection_fallback"] = True
        diagnostics["peak_detection_reason"] = peak_reason
    if not observed_peaks and peak_reason:
        diagnostics["peak_detection_no_peaks"] = True
        diagnostics["peak_detection_reason"] = peak_reason

    corr_ptp = float(np.ptp(corrected))
    norm_ptp = float(np.ptp(normalized_signal)) if norm_informative else 0.0
    norm_axis_ratio = (norm_ptp / corr_ptp) if corr_ptp > 1e-12 else 0.0
    diagnostics["plot_normalized_primary_axis"] = bool(norm_informative and norm_axis_ratio >= 0.022)
    diagnostics["normalized_axis_ratio_vs_corrected"] = round(float(norm_axis_ratio), 6) if norm_informative else 0.0

    state = {
        "axis": axis.tolist(),
        "axis_unit": axis_unit_display,
        "axis_role": axis_role_effective,
        "signal_role": signal_role,
        "signal_unit": signal_unit_effective,
        "smoothed": smoothed.tolist(),
        "baseline": baseline_curve.tolist() if not baseline_suppressed else [],
        "corrected": corrected.tolist() if not baseline_suppressed else [],
        "normalized": normalized_signal.tolist() if norm_informative else [],
        "peaks": observed_peaks,
        "peak_table": peak_table,
        "matches": ranked_matches,
        "processing": processing,
        "diagnostics": diagnostics,
    }

    return {
        "status": "saved",
        "analysis_type": analysis_type,
        "dataset_key": dataset_key,
        "processing": processing,
        "validation": validation,
        "record": record,
        "state": state,
        "summary_row": _make_summary_row(
            dataset_key=dataset_key,
            dataset=dataset,
            analysis_type=analysis_type,
            processing=processing,
            validation=validation,
            execution_status="saved",
            record=record,
            failure_reason="",
        ),
    }


def _coerce_optional_float(value: Any, default: float | None = None) -> float | None:
    if value in (None, ""):
        return default
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return default
    if not np.isfinite(parsed):
        return default
    return parsed


def _coerce_positive_float(value: Any, default: float) -> float:
    parsed = _coerce_optional_float(value, default)
    if parsed is None or parsed <= 0.0:
        return default
    return float(parsed)


def _coerce_positive_int(value: Any, default: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    if parsed < 1:
        return default
    return parsed


def _resolve_odd_window(window: int, sample_count: int, *, minimum: int = 3) -> int:
    resolved = max(int(window), minimum)
    if resolved % 2 == 0:
        resolved += 1
    max_allowed = sample_count if sample_count % 2 == 1 else sample_count - 1
    if max_allowed < minimum:
        return minimum
    return min(resolved, max_allowed)


def resolve_xrd_degree_windows(
    axis: np.ndarray,
    smoothing: dict[str, Any],
    baseline: dict[str, Any],
    peak_detection: dict[str, Any],
    *,
    observed_space: str = "two_theta",
    wavelength_angstrom: float | None = None,
) -> None:
    """Turn the degree-2theta window settings into sample counts for this scan.

    ``smoothing.window_deg``, ``baseline.window_deg``,
    ``baseline.smoothing_window_deg`` and ``peak_detection.distance_deg``
    take precedence over the point counts beside them, so a window keeps the
    same physical width at any step size: 31 points of rolling minimum is
    0.31 degrees at a 0.01 degree step, narrower than the base of a broad
    peak, which the baseline then eats into.  The resolved counts are written
    next to the degree values (``*_points_resolved``) for the record.
    Configs without degree keys keep their point counts unchanged.

    A d-spacing axis is in angstrom, so a degree width cannot be divided by
    its step.  With the wavelength the axis is mapped to 2theta and the step
    taken there; without it the degree keys are set aside and the point
    counts apply, recorded as ``degree_windows_skipped``.
    """
    values = np.asarray(axis, dtype=float)
    configs = (smoothing, baseline, peak_detection)
    if observed_space == "d_spacing":
        wavelength = _coerce_optional_float(wavelength_angstrom)
        if wavelength is None or wavelength <= 0.0:
            for config in configs:
                if any(str(key).endswith("_deg") for key in config):
                    config["degree_windows_skipped"] = "d_spacing_axis_without_wavelength"
            return
        ratio = wavelength / (2.0 * values)
        values = np.degrees(2.0 * np.arcsin(ratio[np.isfinite(ratio) & (ratio > 0.0) & (ratio <= 1.0)]))
        for config in configs:
            config["degree_window_axis"] = "two_theta_from_d_spacing"
    steps = np.abs(np.diff(np.sort(values)))
    steps = steps[np.isfinite(steps) & (steps > 0)]
    if steps.size == 0:
        return
    step = float(np.median(steps))

    def points(config: dict[str, Any], deg_key: str, point_key: str, *, minimum: int, odd: bool) -> None:
        degrees = _coerce_optional_float(config.get(deg_key))
        if degrees is None or not math.isfinite(degrees) or degrees <= 0.0:
            return
        count = max(minimum, int(round(degrees / step)))
        if odd and count % 2 == 0:
            count += 1
        config[point_key] = count
        config[f"{point_key}_points_resolved"] = count

    points(smoothing, "window_deg", "window_length", minimum=5, odd=True)
    points(baseline, "window_deg", "window_length", minimum=5, odd=True)
    points(baseline, "smoothing_window_deg", "smoothing_window", minimum=3, odd=True)
    points(peak_detection, "distance_deg", "distance", minimum=1, odd=False)


def _apply_xrd_smoothing(signal: np.ndarray, config: Mapping[str, Any]) -> np.ndarray:
    method = str(config.get("method") or "savgol").strip().lower()
    if method in {"none", "off"}:
        return signal.copy()
    if method in {"moving_average", "mean"}:
        return _apply_spectral_smoothing(signal, config)

    window = _resolve_odd_window(
        _coerce_positive_int(config.get("window_length"), 11),
        signal.size,
    )
    polyorder = _coerce_positive_int(config.get("polyorder"), 3)
    if polyorder >= window:
        polyorder = max(1, window - 2)
    return savgol_filter(signal, window_length=window, polyorder=polyorder, mode="interp")


def _rolling_minimum(signal: np.ndarray, window: int) -> np.ndarray:
    half = window // 2
    padded = np.pad(signal, (half, half), mode="edge")
    slices = [padded[index:index + signal.size] for index in range(window)]
    return np.min(np.vstack(slices), axis=0)


def _estimate_xrd_baseline(signal: np.ndarray, config: dict[str, Any]) -> np.ndarray:
    method = str(config.get("method") or "rolling_minimum").strip().lower()
    if method in {"none", "off"}:
        config["applied"] = False
        config["status"] = "disabled"
        return np.zeros_like(signal)
    if method == "linear":
        config["applied"] = True
        config["status"] = "applied"
        config["definition"] = "straight line between the first and last measured points"
        return np.linspace(float(signal[0]), float(signal[-1]), num=signal.size, endpoint=True)
    if method == "asls":
        # PR-19: route through the real pybaselines AsLS implementation used by
        # the thermal modalities; the previous endpoint-line stand-in is gone.
        lam = _coerce_positive_float(config.get("lam"), 1e6)
        asymmetry = _coerce_optional_float(config.get("p"), 0.01)
        if asymmetry is None or not 0.0 < float(asymmetry) < 1.0:
            asymmetry = 0.01
        config["lam"] = float(lam)
        config["p"] = float(asymmetry)
        config["implementation"] = "pybaselines.Baseline.asls"
        try:
            baseline = als_baseline(
                np.arange(signal.size, dtype=float),
                signal,
                lam=float(lam),
                p=float(asymmetry),
            )
        except Exception as exc:
            config["applied"] = False
            config["status"] = "failed"
            config["error"] = f"asls baseline failed: {exc}"
            return np.zeros_like(signal)
        config["applied"] = True
        config["status"] = "applied"
        return np.asarray(baseline, dtype=float)

    window = _resolve_odd_window(
        _coerce_positive_int(config.get("window_length"), 31),
        signal.size,
    )
    config["resolved_window_length"] = int(window)
    baseline = _rolling_minimum(signal, window)
    smooth_window = _resolve_odd_window(
        _coerce_positive_int(config.get("smoothing_window"), 9),
        signal.size,
    )
    config["resolved_smoothing_window"] = int(smooth_window)
    if smooth_window >= 3:
        kernel = np.ones(smooth_window, dtype=float) / float(smooth_window)
        pad = smooth_window // 2
        padded = np.pad(baseline, (pad, pad), mode="edge")
        baseline = np.convolve(padded, kernel, mode="valid")
    config["applied"] = True
    config["status"] = "applied"
    return baseline


def _detect_xrd_peaks(
    axis: np.ndarray,
    corrected_signal: np.ndarray,
    config: Mapping[str, Any],
) -> tuple[list[dict[str, float]], dict[str, Any]]:
    prominence = _coerce_positive_float(config.get("prominence"), 0.08)
    distance = _coerce_positive_int(config.get("distance"), 6)
    width = _coerce_positive_int(config.get("width"), 2)
    max_peaks = _coerce_positive_int(config.get("max_peaks"), 12)

    peak_indices, properties = find_peaks(
        corrected_signal,
        prominence=prominence,
        distance=distance,
        width=width,
    )
    prominences = np.asarray(properties.get("prominences", []), dtype=float)
    widths = np.asarray(properties.get("widths", []), dtype=float)
    if peak_indices.size == 0:
        return [], {
            "method": "scipy_find_peaks",
            "prominence": prominence,
            "distance": distance,
            "width": width,
            "max_peaks": max_peaks,
            "peak_ranking": "prominence_desc_then_position_asc",
        }

    ranking = sorted(
        range(len(peak_indices)),
        key=lambda idx: (-float(prominences[idx]), float(axis[peak_indices[idx]])),
    )
    selected = ranking[:max_peaks]
    peaks: list[dict[str, float]] = []
    for rank, index in enumerate(selected, start=1):
        peak_index = int(peak_indices[index])
        peaks.append(
            {
                "rank": rank,
                "position": float(axis[peak_index]),
                "intensity": float(corrected_signal[peak_index]),
                "prominence": float(prominences[index]),
                "width": float(widths[index]) if index < len(widths) else 0.0,
            }
        )

    return peaks, {
        "method": "scipy_find_peaks",
        "prominence": prominence,
        "distance": distance,
        "width": width,
        "max_peaks": max_peaks,
        "peak_ranking": "prominence_desc_then_position_asc",
    }


# Share of the XRD score given to how much of the *observed* pattern a reference explains
# (matched observed intensity / total observed intensity). Without it a reference with a
# handful of peaks that happen to sit on the strongest observed peaks outranks the phase
# that explains every peak.
XRD_OBSERVED_COVERAGE_WEIGHT = 0.35
# Largest common 2theta offset (zero error / sample displacement) fitted
# between a scan and a reference when the template does not set one.
XRD_DEFAULT_MAX_SHIFT_DEG = 0.3
# Coverage is counted over at least this many detectable reference peaks: a
# reference with only a few reflections above the detection floor cannot claim
# full coverage from a few coincident peaks.  Over the ~780k-candidate hosted
# corpus, references with three strong reflections landing on three of twelve
# observed peaks (a 0.3 degree offset helps) reached "medium" on a clay mineral
# mixture at a floor of 3; at 5 the best such candidate falls to "low".
XRD_MIN_COVERAGE_PEAKS = 5


def _coerce_unit_interval(value: Any, default: float) -> float:
    parsed = _coerce_optional_float(value, default)
    if parsed is None:
        return float(default)
    return float(max(0.0, min(1.0, parsed)))


def _resolve_xrd_matching_config(processing: Mapping[str, Any]) -> dict[str, Any]:
    method_context = (processing.get("method_context") or {}) if isinstance(processing, Mapping) else {}
    tolerance_deg = _coerce_positive_float(method_context.get("xrd_match_tolerance_deg"), 0.28)
    top_n = _coerce_positive_int(method_context.get("xrd_match_top_n"), 5)
    minimum_score = _coerce_unit_interval(method_context.get("xrd_match_minimum_score"), 0.42)
    intensity_weight = _coerce_unit_interval(method_context.get("xrd_match_intensity_weight"), 0.35)
    major_peak_fraction = _coerce_unit_interval(method_context.get("xrd_match_major_peak_fraction"), 0.4)
    observed_coverage_weight = _coerce_unit_interval(
        method_context.get("xrd_match_observed_coverage_weight"), XRD_OBSERVED_COVERAGE_WEIGHT
    )
    max_shift_deg = _coerce_optional_float(method_context.get("xrd_match_max_shift_deg"), XRD_DEFAULT_MAX_SHIFT_DEG)
    if max_shift_deg is None or not math.isfinite(max_shift_deg) or max_shift_deg < 0.0:
        max_shift_deg = XRD_DEFAULT_MAX_SHIFT_DEG
    return {
        "metric": str(method_context.get("xrd_match_metric") or "peak_overlap_weighted"),
        "max_shift_deg": float(max_shift_deg),
        "tolerance_deg": tolerance_deg,
        "top_n": top_n,
        "minimum_score": minimum_score,
        "intensity_weight": intensity_weight,
        "major_peak_fraction": major_peak_fraction,
        "observed_coverage_weight": observed_coverage_weight,
    }


def _d_spacing_from_two_theta(two_theta_deg: float, wavelength_angstrom: float) -> float | None:
    if two_theta_deg <= 0.0 or wavelength_angstrom <= 0.0 or two_theta_deg >= 180.0:
        return None
    theta_radians = np.radians(two_theta_deg / 2.0)
    sine_value = float(np.sin(theta_radians))
    if sine_value <= 0.0:
        return None
    return float(wavelength_angstrom / (2.0 * sine_value))


def _two_theta_from_d_spacing(d_spacing: float, wavelength_angstrom: float) -> float | None:
    if d_spacing <= 0.0 or wavelength_angstrom <= 0.0:
        return None
    ratio = float(wavelength_angstrom / (2.0 * d_spacing))
    if ratio <= 0.0 or ratio >= 1.0:
        return None
    return float(np.degrees(2.0 * np.arcsin(ratio)))


def _resolve_xrd_peak_wavelength(
    peak: Mapping[str, Any],
    *,
    default: float | None = None,
) -> float | None:
    wavelength = _coerce_optional_float(
        peak.get("reference_wavelength_angstrom")
        or peak.get("wavelength_angstrom")
        or peak.get("xrd_wavelength_angstrom"),
        default,
    )
    if wavelength is None or wavelength <= 0.0:
        return None
    return float(wavelength)


def _resolve_xrd_observed_space(dataset) -> str:
    metadata = getattr(dataset, "metadata", {}) or {}
    units = getattr(dataset, "units", {}) or {}
    axis_role = str(metadata.get("xrd_axis_role") or "").strip().lower()
    axis_unit = str(metadata.get("xrd_axis_unit") or units.get("temperature") or "").strip().lower()
    if "d" in axis_role and "spacing" in axis_role:
        return "d_spacing"
    if "theta" in axis_role:
        return "two_theta"
    if any(token in axis_unit for token in ("d_spacing", "d-spacing", "angstrom")) and "theta" not in axis_unit:
        return "d_spacing"
    return "two_theta"


def _resolve_xrd_comparison_value(
    peak: Mapping[str, Any],
    *,
    comparison_space: str,
    wavelength_angstrom: float | None,
) -> float | None:
    d_spacing = _coerce_optional_float(peak.get("d_spacing") or peak.get("d") or peak.get("dspace"))
    position = _coerce_optional_float(
        peak.get("position")
        or peak.get("two_theta")
        or peak.get("x")
        or peak.get("temperature")
    )
    reference_wavelength = _resolve_xrd_peak_wavelength(peak, default=None)
    if comparison_space == "d_spacing":
        if d_spacing is not None:
            return float(d_spacing)
        if reference_wavelength is not None and position is not None:
            return _d_spacing_from_two_theta(float(position), float(reference_wavelength))
        return None
    if wavelength_angstrom is not None and d_spacing is not None:
        converted_position = _two_theta_from_d_spacing(float(d_spacing), float(wavelength_angstrom))
        if converted_position is not None:
            return converted_position
    if position is not None:
        # Raw 2theta positions are only directly comparable when the two
        # wavelengths are not known to differ. Comparing positions recorded at
        # a declared-but-different wavelength would silently produce a false
        # mismatch/ match, so those peaks are treated as unplaceable here.
        if (
            wavelength_angstrom is not None
            and reference_wavelength is not None
            and not math.isclose(float(reference_wavelength), float(wavelength_angstrom), rel_tol=1e-4, abs_tol=1e-4)
        ):
            return None
        return float(position)
    if reference_wavelength is not None and d_spacing is not None:
        return _two_theta_from_d_spacing(float(d_spacing), float(reference_wavelength))
    return None


def _xrd_tolerance_in_comparison_space(
    reference_peak: Mapping[str, Any],
    *,
    comparison_space: str,
    tolerance_deg: float,
    wavelength_angstrom: float | None,
) -> float:
    if comparison_space != "d_spacing":
        return float(tolerance_deg)
    resolved_wavelength = wavelength_angstrom or _resolve_xrd_peak_wavelength(reference_peak, default=None)
    if resolved_wavelength is None:
        return float(tolerance_deg)
    reference_two_theta = _resolve_xrd_comparison_value(
        reference_peak,
        comparison_space="two_theta",
        wavelength_angstrom=resolved_wavelength,
    )
    reference_d = _resolve_xrd_comparison_value(
        reference_peak,
        comparison_space="d_spacing",
        wavelength_angstrom=resolved_wavelength,
    )
    if reference_two_theta is None or reference_d is None:
        return float(tolerance_deg)
    low = max(reference_two_theta - tolerance_deg, 1e-6)
    high = min(reference_two_theta + tolerance_deg, 179.999)
    low_d = _d_spacing_from_two_theta(low, resolved_wavelength)
    high_d = _d_spacing_from_two_theta(high, resolved_wavelength)
    if low_d is None or high_d is None:
        return float(tolerance_deg)
    return float(max(abs(reference_d - low_d), abs(reference_d - high_d)))


def _extract_xrd_reference_peaks(entry: Mapping[str, Any]) -> list[dict[str, float]]:
    default_wavelength = _resolve_xrd_peak_wavelength(entry)
    raw_peaks = entry.get("peaks") or entry.get("reference_peaks") or []
    normalized: list[dict[str, float]] = []
    if isinstance(raw_peaks, list):
        for item in raw_peaks:
            if not isinstance(item, Mapping):
                continue
            peak_wavelength = _resolve_xrd_peak_wavelength(item, default=default_wavelength)
            position = _coerce_optional_float(
                item.get("position")
                or item.get("two_theta")
                or item.get("x")
                or item.get("temperature")
            )
            d_spacing = _coerce_optional_float(item.get("d_spacing") or item.get("d") or item.get("dspace"))
            if d_spacing is None and position is not None and peak_wavelength is not None:
                d_spacing = _d_spacing_from_two_theta(float(position), float(peak_wavelength))
            if position is None and d_spacing is not None and peak_wavelength is not None:
                position = _two_theta_from_d_spacing(float(d_spacing), float(peak_wavelength))
            if position is None and d_spacing is None:
                continue
            intensity = _coerce_positive_float(
                item.get("intensity")
                or item.get("relative_intensity")
                or item.get("signal"),
                1.0,
            )
            peak_payload = {"intensity": float(intensity)}
            if position is not None:
                peak_payload["position"] = float(position)
            if d_spacing is not None:
                peak_payload["d_spacing"] = float(d_spacing)
            if peak_wavelength is not None:
                peak_payload["reference_wavelength_angstrom"] = float(peak_wavelength)
            normalized.append(peak_payload)

    if not normalized:
        positions = _to_float_array(entry.get("peak_positions") or entry.get("positions") or entry.get("two_theta"))
        intensities = _to_float_array(entry.get("peak_intensities") or entry.get("intensities") or entry.get("signal"))
        d_spacings = _to_float_array(entry.get("peak_d_spacings") or entry.get("d_spacings") or entry.get("d_spacing"))
        if positions is None and d_spacings is None:
            return []
        if d_spacings is None and positions is not None and default_wavelength is not None:
            converted = [
                _d_spacing_from_two_theta(float(position), float(default_wavelength))
                for position in positions.tolist()
            ]
            if all(value is not None for value in converted):
                d_spacings = np.asarray([float(value) for value in converted], dtype=float)
        if positions is None and d_spacings is not None and default_wavelength is not None:
            converted = [
                _two_theta_from_d_spacing(float(d_spacing), float(default_wavelength))
                for d_spacing in d_spacings.tolist()
            ]
            if all(value is not None for value in converted):
                positions = np.asarray([float(value) for value in converted], dtype=float)
        point_count = len(positions) if positions is not None else len(d_spacings)
        if intensities is None or intensities.size != point_count:
            intensities = np.ones(point_count, dtype=float)
        iterable_positions = positions.tolist() if positions is not None else [None] * point_count
        iterable_d_spacings = d_spacings.tolist() if d_spacings is not None else [None] * point_count
        for index, intensity in enumerate(intensities.tolist()):
            peak_payload = {"intensity": float(max(float(intensity), 1e-9))}
            position = iterable_positions[index]
            d_spacing = iterable_d_spacings[index]
            if position is not None:
                peak_payload["position"] = float(position)
            if d_spacing is not None:
                peak_payload["d_spacing"] = float(d_spacing)
            if default_wavelength is not None:
                peak_payload["reference_wavelength_angstrom"] = float(default_wavelength)
            normalized.append(peak_payload)

    normalized.sort(
        key=lambda item: (
            float(item.get("d_spacing")) if item.get("d_spacing") is not None else float(item.get("position", 0.0))
        )
    )
    return normalized


def _resolve_xrd_references(
    *,
    dataset,
    processing: Mapping[str, Any],
) -> list[dict[str, Any]]:
    metadata = getattr(dataset, "metadata", {}) or {}
    method_context = (processing.get("method_context") or {}) if isinstance(processing, Mapping) else {}
    raw_references = (
        metadata.get("xrd_reference_library")
        or metadata.get("reference_library")
        or method_context.get("xrd_reference_library")
        or []
    )
    normalized: list[dict[str, Any]] = []
    manager = get_reference_library_manager()
    for entry in manager.load_entries("XRD"):
        peaks = _extract_xrd_reference_peaks(entry)
        if not peaks:
            continue
        normalized.append(
            _reference_row(
                candidate_id=str(entry.get("candidate_id") or ""),
                candidate_name=str(entry.get("candidate_name") or ""),
                priority=int(entry.get("priority") or 0),
                provider=str(entry.get("provider") or ""),
                package_id=str(entry.get("package_id") or ""),
                package_version=str(entry.get("package_version") or ""),
                attribution=str(entry.get("attribution") or ""),
                source_url=str(entry.get("source_url") or ""),
                peaks=peaks,
            )
        )
    if not normalized and isinstance(raw_references, list):
        for index, entry in enumerate(raw_references, start=1):
            if not isinstance(entry, Mapping):
                continue
            peaks = _extract_xrd_reference_peaks(entry)
            if not peaks:
                continue
            candidate_id = str(entry.get("id") or entry.get("candidate_id") or f"xrd_reference_{index}")
            candidate_name = str(entry.get("name") or entry.get("candidate_name") or candidate_id)
            normalized.append(
                _reference_row(
                    candidate_id=candidate_id,
                    candidate_name=candidate_name,
                    priority=1000,
                    provider=str(entry.get("provider") or "dataset"),
                    package_id=str(entry.get("package_id") or "dataset_metadata"),
                    package_version=str(entry.get("package_version") or "embedded"),
                    attribution=str(entry.get("attribution") or ""),
                    source_url=str(entry.get("source_url") or ""),
                    peaks=peaks,
                )
            )
    if not normalized and demo_references_allowed():
        for entry in load_demo_xrd_references():
            peaks = _extract_xrd_reference_peaks(entry)
            if not peaks:
                continue
            normalized.append(
                _reference_row(
                    candidate_id=str(entry.get("candidate_id") or ""),
                    candidate_name=str(entry.get("candidate_name") or ""),
                    priority=int(entry.get("priority") or 0),
                    provider=str(entry.get("provider") or "Demo XRD"),
                    package_id=str(entry.get("package_id") or "demo_xrd_seed"),
                    package_version=str(entry.get("package_version") or "demo"),
                    attribution=str(entry.get("attribution") or ""),
                    source_url=str(entry.get("source_url") or ""),
                    peaks=peaks,
                )
            )
    normalized.sort(
        key=lambda item: (
            -int(item.get("priority") or 0),
            str(item.get("provider") or ""),
            str(item.get("candidate_id") or ""),
        )
    )
    return normalized


def _match_xrd_reference_peaks(
    observed_peaks: list[dict[str, float]],
    reference_peaks: list[dict[str, float]],
    *,
    tolerance_deg: float,
    comparison_space: str = "two_theta",
    wavelength_angstrom: float | None = None,
    two_theta_shift_deg: float = 0.0,
) -> tuple[list[dict[str, float]], list[int]]:
    """Greedy one-to-one pairing of reference peaks with observed peaks.

    ``two_theta_shift_deg`` moves every reference position by the same 2theta
    offset before pairing (zero error / sample displacement of the scan); it
    only applies in the 2theta comparison space.
    """
    if not observed_peaks or not reference_peaks:
        return [], list(range(len(reference_peaks)))
    shift = float(two_theta_shift_deg) if comparison_space == "two_theta" else 0.0

    used_observed: set[int] = set()
    matches: list[dict[str, float]] = []
    unmatched_reference_indices: list[int] = []
    for ref_index, reference in enumerate(reference_peaks):
        reference_position = _resolve_xrd_comparison_value(
            reference,
            comparison_space=comparison_space,
            wavelength_angstrom=wavelength_angstrom,
        )
        if reference_position is None:
            unmatched_reference_indices.append(ref_index)
            continue
        reference_position = float(reference_position) + shift
        best_observed_index: int | None = None
        best_delta: float | None = None
        tolerance = _xrd_tolerance_in_comparison_space(
            reference,
            comparison_space=comparison_space,
            tolerance_deg=tolerance_deg,
            wavelength_angstrom=wavelength_angstrom,
        )
        for obs_index, observed in enumerate(observed_peaks):
            if obs_index in used_observed:
                continue
            observed_position = _resolve_xrd_comparison_value(
                observed,
                comparison_space=comparison_space,
                wavelength_angstrom=wavelength_angstrom,
            )
            if observed_position is None:
                continue
            delta = abs(float(observed_position) - float(reference_position))
            if best_delta is None or delta < best_delta:
                best_delta = delta
                best_observed_index = obs_index
        if best_delta is None or best_delta > tolerance or best_observed_index is None:
            unmatched_reference_indices.append(ref_index)
            continue
        used_observed.add(best_observed_index)
        observed = observed_peaks[best_observed_index]
        observed_position = _resolve_xrd_comparison_value(
            observed,
            comparison_space=comparison_space,
            wavelength_angstrom=wavelength_angstrom,
        )
        matches.append(
            {
                "reference_index": int(ref_index),
                "observed_index": int(best_observed_index),
                "reference_position": float(reference_position),
                "observed_position": float(observed_position if observed_position is not None else observed.get("position", 0.0)),
                "delta_position": float(best_delta),
                "comparison_tolerance": float(tolerance),
                "reference_intensity": float(reference["intensity"]),
                "observed_intensity": float(observed.get("intensity", 0.0)),
                "comparison_space": comparison_space,
                "reference_position_raw": float(reference.get("position", 0.0)),
                "observed_position_raw": float(observed.get("position", 0.0)),
                "reference_d_spacing": _resolve_xrd_comparison_value(
                    reference,
                    comparison_space="d_spacing",
                    wavelength_angstrom=wavelength_angstrom,
                ),
                "observed_d_spacing": _resolve_xrd_comparison_value(
                    observed,
                    comparison_space="d_spacing",
                    wavelength_angstrom=wavelength_angstrom,
                ),
            }
        )
    return matches, unmatched_reference_indices


def _xrd_reference_wavelength_gate(
    reference_peaks: list[dict[str, float]],
) -> tuple[list[dict[str, float]], int]:
    """Split reference peaks into wavelength-placeable and excluded sets.

    A reference peak is placeable when it carries a d-spacing or a declared
    radiation wavelength; either makes its lattice signature interpretable in
    any comparison space. Peaks carrying only a raw 2theta position with no
    declared wavelength cannot be interpreted — the radiation they were
    recorded at is unknown — so they are excluded rather than silently
    compared against the observed axis.
    """
    placeable: list[dict[str, float]] = []
    excluded = 0
    for peak in reference_peaks:
        d_spacing = _coerce_optional_float(peak.get("d_spacing") or peak.get("d") or peak.get("dspace"))
        declared_wavelength = _resolve_xrd_peak_wavelength(peak, default=None)
        if d_spacing is not None or declared_wavelength is not None:
            placeable.append(peak)
        else:
            excluded += 1
    return placeable, excluded


def _xrd_reference_declared_wavelengths(reference_peaks: list[dict[str, float]]) -> list[float]:
    declared = {
        float(value)
        for value in (
            _resolve_xrd_peak_wavelength(peak, default=None) for peak in reference_peaks
        )
        if value is not None
    }
    return sorted(declared)


def _xrd_unscored_row(
    reference: Mapping[str, Any],
    *,
    metric: str,
    comparison_space: str,
    tolerance_deg: float,
    evidence: Mapping[str, Any],
) -> dict[str, Any]:
    """A zero-score ``no_match`` row for a reference that cannot be compared."""
    display_payload = xrd_candidate_display_payload(reference)
    return {
        "candidate_id": reference["candidate_id"],
        "candidate_name": reference["candidate_name"],
        "normalized_score": 0.0,
        "confidence_band": "no_match",
        "library_provider": reference.get("provider") or "",
        "library_package": reference.get("package_id") or "",
        "library_version": reference.get("package_version") or "",
        "display_name": display_payload.get("display_name"),
        "phase_name": display_payload.get("phase_name"),
        "formula_pretty": display_payload.get("formula_pretty"),
        "formula": display_payload.get("formula"),
        "source_id": display_payload.get("source_id"),
        "reference_metadata": {},
        "reference_peaks": [],
        "structure_payload": {},
        "source_assets": [],
        "evidence": {
            "metric": metric,
            "comparison_space": comparison_space,
            "tolerance_deg": tolerance_deg,
            "reference_peak_count": 0,
            "shared_peak_count": 0,
            "weighted_overlap_score": 0.0,
            "coverage_ratio": 0.0,
            "mean_delta_position": None,
            "mean_delta_ratio": None,
            "unmatched_major_peak_count": 0,
            "unmatched_major_peak_positions": [],
            "matched_peak_pairs": [],
            "unmatched_observed_peaks": [],
            "unmatched_reference_peaks": [],
            **dict(evidence),
            "library_provider": reference.get("provider") or "",
            "library_package": reference.get("package_id") or "",
            "library_version": reference.get("package_version") or "",
        },
    }


def _xrd_peaks_in_scan_range(
    reference_peaks: list[dict[str, float]],
    observed_range: tuple[float, float],
    *,
    comparison_space: str,
    wavelength_angstrom: float | None,
) -> tuple[list[dict[str, float]], int]:
    """Split reference peaks into those inside the scanned interval and a count of the rest."""
    low, high = sorted((float(observed_range[0]), float(observed_range[1])))
    inside: list[dict[str, float]] = []
    outside = 0
    for peak in reference_peaks:
        value = _resolve_xrd_comparison_value(
            peak, comparison_space=comparison_space, wavelength_angstrom=wavelength_angstrom
        )
        if value is not None and low <= float(value) <= high:
            inside.append(peak)
        else:
            outside += 1
    return inside, outside


# A common 2theta offset is applied only when it pairs at least this many
# reference peaks; fewer pairs cannot tell an offset from a coincidence.
XRD_SHIFT_MIN_SUPPORT = 3


def _estimate_xrd_two_theta_shift(
    observed_peaks: list[dict[str, float]],
    reference_peaks: list[dict[str, float]],
    *,
    tolerance_deg: float,
    max_shift_deg: float,
    wavelength_angstrom: float | None,
) -> tuple[float, int]:
    """Best common 2theta offset (scan minus reference) within ``max_shift_deg``.

    Every observed-minus-reference difference within the limit is a candidate
    offset; each is scored by the intensity of the reference peaks it brings
    within half the matching tolerance of an observed peak.  The winning offset
    is refined to the intensity-weighted mean of its paired differences.  It is
    kept only when it pairs ``XRD_SHIFT_MIN_SUPPORT`` peaks and pairs more
    intensity than no offset does, so an aligned scan stays exactly at zero.

    Returns ``(shift_deg, supporting_peak_count)``.
    """
    def values(peaks: list[dict[str, float]]) -> tuple[np.ndarray, np.ndarray]:
        pairs = [
            (_resolve_xrd_comparison_value(peak, comparison_space="two_theta", wavelength_angstrom=wavelength_angstrom),
             max(float(peak.get("intensity", 0.0)), 0.0))
            for peak in peaks
        ]
        pairs = [(float(v), w) for v, w in pairs if v is not None]
        if not pairs:
            return np.zeros(0), np.zeros(0)
        arr = np.asarray(pairs, dtype=float)
        return arr[:, 0], arr[:, 1]

    observed, _ = values(observed_peaks)
    reference, weight = values(reference_peaks)
    if observed.size == 0 or reference.size == 0 or not max_shift_deg > 0.0:
        return 0.0, 0
    window = 0.5 * float(tolerance_deg)
    diffs = observed[:, None] - reference[None, :]
    candidates = np.unique(np.round(diffs[np.abs(diffs) <= max_shift_deg], 4))
    candidates = np.concatenate(([0.0], candidates))
    hits = (np.abs(diffs[None, :, :] - candidates[:, None, None]) <= window).any(axis=1)
    support = hits.astype(float) @ weight
    counts = hits.sum(axis=1)
    order = np.lexsort((np.abs(candidates), -support))
    best = int(order[0])
    if best == 0 or counts[best] < XRD_SHIFT_MIN_SUPPORT or support[best] <= support[0] + 1e-12:
        return 0.0, int(counts[0])

    paired = hits[best]
    nearest = np.argmin(np.abs(diffs[:, paired] - candidates[best]), axis=0)
    paired_diffs = diffs[nearest, np.flatnonzero(paired)]
    paired_weight = weight[paired]
    shift = (
        float(np.average(paired_diffs, weights=paired_weight))
        if paired_weight.sum() > 0.0
        else float(np.mean(paired_diffs))
    )
    return float(np.clip(shift, -max_shift_deg, max_shift_deg)), int(counts[best])


def _score_xrd_reference(
    reference: Mapping[str, Any],
    *,
    observed_peaks: list[dict[str, float]],
    observed_scale: float,
    tolerance_deg: float,
    intensity_weight: float,
    major_peak_fraction: float,
    minimum_score: float,
    metric: str,
    comparison_space: str,
    wavelength_angstrom: float | None,
    observed_coverage_weight: float = XRD_OBSERVED_COVERAGE_WEIGHT,
    observed_range: tuple[float, float] | None = None,
    max_shift_deg: float = 0.0,
) -> dict[str, Any] | None:
    """Full evidence row for one XRD reference; ``None`` when it carries no peaks.

    A reference is judged only on what the scan could have shown:

    * ``observed_range`` — the scanned axis interval in the comparison space.
      Reference peaks outside it cannot be observed and are left out of every
      term (they used to count as unmatched, so a narrow scan or a reference
      computed to 90 degrees 2theta capped the score of the right phase).
    * Coverage counts only reference peaks at least as strong, relative to
      the reference's strongest in-range peak, as the weakest detected peak is
      relative to the strongest one.  Weaker reference reflections could not
      have been detected and say nothing about the match.  The count is taken
      over at least ``XRD_MIN_COVERAGE_PEAKS`` peaks.
    * Observed coverage credits each paired observed peak only up to the
      relative intensity of the reference peak paired with it, so weak
      reflections of a peak-dense reference cannot explain strong peaks.
    * ``max_shift_deg`` (2theta space only) allows one common 2theta offset
      between scan and reference — zero error or sample displacement — fitted
      per reference and reported as ``two_theta_shift_deg``.
    """
    all_reference_peaks = [dict(item) for item in reference.get("peaks") or [] if isinstance(item, Mapping)]
    reference_peaks, excluded_peak_count = _xrd_reference_wavelength_gate(all_reference_peaks)
    declared_wavelengths = _xrd_reference_declared_wavelengths(all_reference_peaks)
    wavelength_compatible = len(reference_peaks) > 0
    if not all_reference_peaks:
        return None

    unscored = {
        "observed_peak_count": len(observed_peaks),
        "reference_peak_count_total": len(all_reference_peaks),
        "wavelength_excluded_peak_count": int(excluded_peak_count),
        "reference_wavelengths_angstrom": declared_wavelengths,
    }
    if not wavelength_compatible:
        return _xrd_unscored_row(
            reference,
            metric=metric,
            comparison_space=comparison_space,
            tolerance_deg=tolerance_deg,
            evidence={
                **unscored,
                "wavelength_compatible": False,
                "wavelength_gate_reason": (
                    "no reference peak carries a d-spacing or a declared radiation "
                    "wavelength; 2theta positions without wavelength provenance cannot "
                    "be compared honestly"
                ),
            },
        )

    out_of_range_count = 0
    if observed_range is not None:
        reference_peaks, out_of_range_count = _xrd_peaks_in_scan_range(
            reference_peaks,
            observed_range,
            comparison_space=comparison_space,
            wavelength_angstrom=wavelength_angstrom,
        )
        if not reference_peaks:
            return _xrd_unscored_row(
                reference,
                metric=metric,
                comparison_space=comparison_space,
                tolerance_deg=tolerance_deg,
                evidence={
                    **unscored,
                    "wavelength_compatible": True,
                    "reference_peak_count_out_of_scan_range": int(out_of_range_count),
                    "observed_scan_range": [float(observed_range[0]), float(observed_range[1])],
                    "scan_range_gate_reason": "no reference peak lies inside the observed scan range",
                },
            )

    reference_scale = max([float(item.get("intensity", 0.0)) for item in reference_peaks] + [1e-12])
    observed_intensities = [max(float(item.get("intensity", 0.0)), 0.0) for item in observed_peaks]
    detection_floor = (
        min(observed_intensities) / max(observed_intensities)
        if observed_intensities and max(observed_intensities) > 0.0
        else 1.0
    )
    detectable_indices = {
        idx for idx, item in enumerate(reference_peaks)
        if float(item.get("intensity", 0.0)) / reference_scale >= detection_floor - 1e-12
    }

    two_theta_shift = 0.0
    shift_support = 0
    if max_shift_deg > 0.0 and comparison_space == "two_theta":
        two_theta_shift, shift_support = _estimate_xrd_two_theta_shift(
            observed_peaks,
            [reference_peaks[idx] for idx in sorted(detectable_indices)],
            tolerance_deg=tolerance_deg,
            max_shift_deg=max_shift_deg,
            wavelength_angstrom=wavelength_angstrom,
        )

    matches, unmatched_indices = _match_xrd_reference_peaks(
        observed_peaks=observed_peaks,
        reference_peaks=reference_peaks,
        tolerance_deg=tolerance_deg,
        comparison_space=comparison_space,
        wavelength_angstrom=wavelength_angstrom,
        two_theta_shift_deg=two_theta_shift,
    )
    total_reference_weight = sum(
        max(float(item.get("intensity", 0.0)) / reference_scale, 0.0)
        for item in reference_peaks
    )
    matched_weight = 0.0
    for item in matches:
        ref_weight = max(float(item["reference_intensity"]) / reference_scale, 0.0)
        obs_weight = max(float(item["observed_intensity"]) / observed_scale, 0.0)
        matched_weight += min(ref_weight, obs_weight)

    shared_peak_count = len(matches)
    weighted_overlap_score = (
        float(matched_weight / max(total_reference_weight, 1e-9))
        if total_reference_weight > 0.0
        else 0.0
    )
    matched_detectable = sum(1 for item in matches if int(item["reference_index"]) in detectable_indices)
    coverage_ratio = float(matched_detectable / max(len(detectable_indices), XRD_MIN_COVERAGE_PEAKS))
    mean_delta = (
        float(sum(item["delta_position"] for item in matches) / shared_peak_count)
        if shared_peak_count > 0
        else None
    )
    mean_delta_ratio = (
        float(
            sum(
                item["delta_position"] / max(float(item.get("comparison_tolerance") or tolerance_deg), 1e-9)
                for item in matches
            )
            / shared_peak_count
        )
        if shared_peak_count > 0
        else None
    )
    delta_score = (
        float(max(0.0, 1.0 - mean_delta_ratio))
        if mean_delta_ratio is not None
        else 0.0
    )

    max_reference_intensity = max(float(item.get("intensity", 0.0)) for item in reference_peaks)
    major_threshold = major_peak_fraction * max_reference_intensity
    major_reference_indices = [
        idx for idx, item in enumerate(reference_peaks)
        if float(item.get("intensity", 0.0)) >= major_threshold
    ]
    major_reference_index_set = set(major_reference_indices)
    unmatched_major_positions = [
        float(
            _resolve_xrd_comparison_value(
                reference_peaks[idx],
                comparison_space=comparison_space,
                wavelength_angstrom=wavelength_angstrom,
            )
            or reference_peaks[idx].get("position")
            or 0.0
        )
        for idx in unmatched_indices
        if idx in major_reference_indices
    ]
    major_penalty = float(len(unmatched_major_positions) / max(len(major_reference_indices), 1))

    matched_peak_pairs: list[dict[str, Any]] = []
    matched_observed_indices: set[int] = set()
    for item in matches:
        observed_index = int(item.get("observed_index", -1))
        reference_index = int(item.get("reference_index", -1))
        matched_observed_indices.add(observed_index)
        matched_peak_pairs.append(
            {
                "observed_index": observed_index,
                "reference_index": reference_index,
                "observed_position": round(float(item.get("observed_position_raw", item.get("observed_position", 0.0))), 4),
                "reference_position": round(float(item.get("reference_position_raw", item.get("reference_position", 0.0))), 4),
                "delta_position": round(float(item.get("delta_position", 0.0)), 4),
                "comparison_tolerance": round(float(item.get("comparison_tolerance", tolerance_deg)), 4),
                "observed_intensity": round(float(item.get("observed_intensity", 0.0)), 4),
                "reference_intensity": round(float(item.get("reference_intensity", 0.0)), 4),
                "observed_d_spacing": (
                    round(float(item["observed_d_spacing"]), 4)
                    if item.get("observed_d_spacing") not in (None, "")
                    else None
                ),
                "reference_d_spacing": (
                    round(float(item["reference_d_spacing"]), 4)
                    if item.get("reference_d_spacing") not in (None, "")
                    else None
                ),
                "comparison_space": comparison_space,
            }
        )
    matched_peak_pairs.sort(
        key=lambda item: (
            float(item.get("observed_position") or 0.0),
            float(item.get("reference_position") or 0.0),
        )
    )

    unmatched_observed_peaks: list[dict[str, Any]] = []
    for observed_index, observed in enumerate(observed_peaks):
        if observed_index in matched_observed_indices:
            continue
        observed_d_spacing = _resolve_xrd_comparison_value(
            observed,
            comparison_space="d_spacing",
            wavelength_angstrom=wavelength_angstrom,
        )
        unmatched_observed_peaks.append(
            {
                "observed_index": int(observed_index),
                "position": round(float(observed.get("position", 0.0)), 4),
                "intensity": round(float(observed.get("intensity", 0.0)), 4),
                "d_spacing": (
                    round(float(observed_d_spacing), 4)
                    if observed_d_spacing not in (None, "")
                    else None
                ),
            }
        )
    unmatched_observed_peaks.sort(
        key=lambda item: float(item.get("position") or 0.0)
    )

    unmatched_reference_peaks: list[dict[str, Any]] = []
    for ref_index in sorted(set(int(idx) for idx in unmatched_indices)):
        if ref_index < 0 or ref_index >= len(reference_peaks):
            continue
        ref_peak = reference_peaks[ref_index]
        reference_d_spacing = _resolve_xrd_comparison_value(
            ref_peak,
            comparison_space="d_spacing",
            wavelength_angstrom=wavelength_angstrom,
        )
        unmatched_reference_peaks.append(
            {
                "reference_index": int(ref_index),
                "position": round(float(ref_peak.get("position", 0.0)), 4),
                "intensity": round(float(ref_peak.get("intensity", 0.0)), 4),
                "d_spacing": (
                    round(float(reference_d_spacing), 4)
                    if reference_d_spacing not in (None, "")
                    else None
                ),
                "is_major": ref_index in major_reference_index_set,
            }
        )
    unmatched_reference_peaks.sort(
        key=lambda item: float(item.get("position") or 0.0)
    )

    delta_weight = max(0.0, 0.45 - intensity_weight)
    reference_terms = (0.5 * coverage_ratio) + (intensity_weight * weighted_overlap_score) + (delta_weight * delta_score)
    observed_total = sum(max(float(item.get("intensity", 0.0)), 0.0) for item in observed_peaks)
    # A reference peak explains an observed peak only up to its own relative
    # intensity: a 2 % reflection paired with the scan's second-strongest peak
    # explains 2 % of the scan's scale, not the whole peak.
    observed_matched = sum(
        min(
            max(float(item["observed_intensity"]), 0.0),
            max(float(item["reference_intensity"]) / reference_scale, 0.0) * observed_scale,
        )
        for item in matches
    )
    observed_coverage = float(observed_matched / observed_total) if observed_total > 0.0 else 0.0
    score = ((1.0 - observed_coverage_weight) * reference_terms) + (observed_coverage_weight * observed_coverage)
    score -= 0.15 * major_penalty
    score = float(max(0.0, min(1.0, score)))
    confidence_band = _confidence_band(score, minimum_score)
    display_payload = xrd_candidate_display_payload(reference)
    reference_bundle = build_xrd_reference_bundle(
        {
            "candidate_id": reference.get("candidate_id"),
            "candidate_name": reference.get("candidate_name"),
            "library_provider": reference.get("provider"),
            "library_package": reference.get("package_id"),
            "library_version": reference.get("package_version"),
            "display_name": display_payload.get("display_name"),
            "phase_name": display_payload.get("phase_name"),
            "formula_pretty": display_payload.get("formula_pretty"),
            "formula": display_payload.get("formula"),
            "source_id": display_payload.get("source_id"),
        },
        reference,
    )
    return (
        {
            "candidate_id": reference["candidate_id"],
            "candidate_name": reference["candidate_name"],
            "normalized_score": round(score, 4),
            "confidence_band": confidence_band,
            "library_provider": reference.get("provider") or "",
            "library_package": reference.get("package_id") or "",
            "library_version": reference.get("package_version") or "",
            "display_name": display_payload.get("display_name"),
            "phase_name": display_payload.get("phase_name"),
            "formula_pretty": display_payload.get("formula_pretty"),
            "formula": display_payload.get("formula"),
            "display_name_unicode": reference_bundle.get("display_name_unicode"),
            "formula_unicode": reference_bundle.get("formula_unicode"),
            "source_id": display_payload.get("source_id"),
            "reference_metadata": reference_bundle.get("reference_metadata") or {},
            "reference_peaks": reference_bundle.get("reference_peaks") or [],
            "structure_payload": reference_bundle.get("structure_payload") or {},
            "source_assets": reference_bundle.get("source_assets") or [],
            "evidence": {
                "metric": metric,
                "comparison_space": comparison_space,
                "tolerance_deg": tolerance_deg,
                "observed_peak_count": len(observed_peaks),
                "reference_peak_count": len(reference_peaks),
                "reference_peak_count_total": len(all_reference_peaks),
                "wavelength_compatible": True,
                "reference_peak_count_out_of_scan_range": int(out_of_range_count),
                "observed_scan_range": (
                    [float(observed_range[0]), float(observed_range[1])] if observed_range is not None else None
                ),
                "detectable_reference_peak_count": len(detectable_indices),
                "detection_floor_relative_intensity": round(float(detection_floor), 4),
                "two_theta_shift_deg": round(float(two_theta_shift), 4),
                "two_theta_shift_support": int(shift_support),
                "max_shift_deg": float(max_shift_deg) if comparison_space == "two_theta" else 0.0,
                "wavelength_excluded_peak_count": int(excluded_peak_count),
                "reference_wavelengths_angstrom": declared_wavelengths,
                "shared_peak_count": shared_peak_count,
                "weighted_overlap_score": round(weighted_overlap_score, 4),
                "coverage_ratio": round(coverage_ratio, 4),
                "observed_coverage": round(observed_coverage, 4),
                "observed_coverage_weight": round(observed_coverage_weight, 4),
                "mean_delta_position": round(mean_delta, 4) if mean_delta is not None else None,
                "mean_delta_ratio": round(mean_delta_ratio, 4) if mean_delta_ratio is not None else None,
                "unmatched_major_peak_count": len(unmatched_major_positions),
                "unmatched_major_peak_positions": [round(item, 4) for item in sorted(unmatched_major_positions)],
                "matched_peak_pairs": matched_peak_pairs,
                "unmatched_observed_peaks": unmatched_observed_peaks,
                "unmatched_reference_peaks": unmatched_reference_peaks,
                "library_provider": reference.get("provider") or "",
                "library_package": reference.get("package_id") or "",
                "library_version": reference.get("package_version") or "",
            },
        }
    )


def _xrd_rank_sort_key(item: Mapping[str, Any]) -> tuple[float, int, float, str, str]:
    evidence = item["evidence"]
    return (
        -float(item["normalized_score"]),
        -int(evidence["shared_peak_count"]),
        float(evidence["mean_delta_position"] if evidence["mean_delta_position"] is not None else 1e9),
        str(item.get("library_provider") or ""),
        str(item["candidate_id"]),
    )


def _xrd_observed_range(matching_config: Mapping[str, Any]) -> tuple[float, float] | None:
    raw = matching_config.get("observed_range")
    if not isinstance(raw, (list, tuple)) or len(raw) != 2:
        return None
    low = _coerce_optional_float(raw[0])
    high = _coerce_optional_float(raw[1])
    if low is None or high is None or not (math.isfinite(low) and math.isfinite(high)) or low == high:
        return None
    return (min(low, high), max(low, high))


def _xrd_max_shift(matching_config: Mapping[str, Any], comparison_space: str) -> float:
    if comparison_space != "two_theta":
        return 0.0
    value = _coerce_optional_float(matching_config.get("max_shift_deg"), XRD_DEFAULT_MAX_SHIFT_DEG)
    return float(value) if value is not None and math.isfinite(value) and value > 0.0 else 0.0


def _rank_xrd_phase_candidates(
    *,
    observed_peaks: list[dict[str, float]],
    references: list[dict[str, Any]],
    matching_config: Mapping[str, Any],
    comparison_space: str = "two_theta",
    wavelength_angstrom: float | None = None,
) -> list[dict[str, Any]]:
    tolerance_deg = _coerce_positive_float(matching_config.get("tolerance_deg"), 0.28)
    top_n = _coerce_positive_int(matching_config.get("top_n"), 5)
    minimum_score = _coerce_unit_interval(matching_config.get("minimum_score"), 0.42)
    intensity_weight = _coerce_unit_interval(matching_config.get("intensity_weight"), 0.35)
    observed_coverage_weight = _coerce_unit_interval(
        matching_config.get("observed_coverage_weight"), XRD_OBSERVED_COVERAGE_WEIGHT
    )
    major_peak_fraction = _coerce_unit_interval(matching_config.get("major_peak_fraction"), 0.4)
    metric = str(matching_config.get("metric") or "peak_overlap_weighted")
    observed_range = _xrd_observed_range(matching_config)
    max_shift_deg = _xrd_max_shift(matching_config, comparison_space)

    observed_scale = max([float(item.get("intensity", 0.0)) for item in observed_peaks] + [1.0])
    prefiltered: list[dict[str, Any]] = []
    prefilter_tolerance = tolerance_deg * 2.0 + max_shift_deg
    prefilter_limit = max(top_n * 10, 20)
    for reference in references:
        all_reference_peaks = [dict(item) for item in reference.get("peaks") or [] if isinstance(item, Mapping)]
        reference_peaks, _excluded = _xrd_reference_wavelength_gate(all_reference_peaks)
        loose_matches, _ = _match_xrd_reference_peaks(
            observed_peaks=observed_peaks,
            reference_peaks=reference_peaks,
            tolerance_deg=prefilter_tolerance,
            comparison_space=comparison_space,
            wavelength_angstrom=wavelength_angstrom,
        )
        prefiltered.append(
            {
                "reference": reference,
                "shared_peak_count": len(loose_matches),
                "placeable_peak_count": len(reference_peaks),
            }
        )
    prefiltered.sort(
        key=lambda item: (
            -int(item["shared_peak_count"]),
            -int((item["reference"] or {}).get("priority") or 0),
            str((item["reference"] or {}).get("candidate_id") or ""),
        )
    )
    ranked: list[dict[str, Any]] = []
    for candidate in prefiltered[:prefilter_limit]:
        row = _score_xrd_reference(
            candidate["reference"],
            observed_peaks=observed_peaks,
            observed_scale=observed_scale,
            tolerance_deg=tolerance_deg,
            intensity_weight=intensity_weight,
            major_peak_fraction=major_peak_fraction,
            minimum_score=minimum_score,
            metric=metric,
            comparison_space=comparison_space,
            wavelength_angstrom=wavelength_angstrom,
            observed_coverage_weight=observed_coverage_weight,
            observed_range=observed_range,
            max_shift_deg=max_shift_deg,
        )
        if row is not None:
            ranked.append(row)

    ranked.sort(key=_xrd_rank_sort_key)
    trimmed = ranked[:top_n]
    for rank, item in enumerate(trimmed, start=1):
        item["rank"] = rank
    return trimmed


_XRD_BOUND_EPSILON = 1e-4
_XRD_INDEXED_MAX_EXACT = 3000
# Peaks per slice when the indexed XRD search works over the whole corpus; bounds its temporaries.
_XRD_INDEX_CHUNK = 2_000_000
# Threads that work through those slices at once.
_XRD_INDEX_WORKERS = max(1, min(4, os.cpu_count() or 1))


def _run_index_slices(work: Any, slices: list[tuple[int, int]]) -> None:
    """Call ``work(first, stop)`` for every slice, on worker threads when there are several."""
    if len(slices) <= 1 or _XRD_INDEX_WORKERS <= 1:
        for first, stop in slices:
            work(first, stop)
        return
    with ThreadPoolExecutor(max_workers=min(_XRD_INDEX_WORKERS, len(slices)), thread_name_prefix="xrd-index") as pool:
        for future in [pool.submit(work, first, stop) for first, stop in slices]:
            future.result()


def _xrd_two_theta_from_d(d_values: np.ndarray, d_valid: np.ndarray, wavelength: float) -> np.ndarray:
    """2theta (degrees) of every peak whose d-spacing a reflection at ``wavelength`` can reach, else NaN.

    Element-wise, so the same d-spacings give the same bits whichever slice or
    order they are computed in.
    """
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = wavelength / (2.0 * d_values)
        ok = d_valid & (d_values > 0.0) & (ratio > 0.0) & (ratio < 1.0)
        return np.where(ok, np.degrees(2.0 * np.arcsin(np.where(ok, ratio, 0.0))), np.nan)


def _xrd_index_build_lock(index: Any) -> threading.Lock:
    """One lock per index for building its cached XRD layouts, so concurrent searches build each once."""
    return vars(index).setdefault("_xrd_build_lock", threading.Lock())


def _xrd_index_comparison_arrays(
    index: Any,
    *,
    comparison_space: str,
    wavelength_angstrom: float | None,
    tolerance_deg: float,
) -> tuple[np.ndarray, np.ndarray | float, np.ndarray]:
    """Vectorized ``_resolve_xrd_comparison_value`` / tolerance / placeability for every indexed peak.

    Returns ``(comparison, tolerance, placeable)``. Hosted peaks never carry a
    declared wavelength, so only the request wavelength enters the formulas.
    Cached on the index per ``(space, wavelength, tolerance)``.
    """
    key = ("xrd_cmp", comparison_space, wavelength_angstrom, round(float(tolerance_deg), 9))
    cached = index.memo.get(key)
    if cached is not None:
        return cached
    with _xrd_index_build_lock(index):
        cached = index.memo.get(key)
        if cached is not None:
            return cached
        return _build_xrd_index_comparison_arrays(
            index,
            key=key,
            comparison_space=comparison_space,
            wavelength_angstrom=wavelength_angstrom,
            tolerance_deg=tolerance_deg,
        )


def _build_xrd_index_comparison_arrays(
    index: Any,
    *,
    key: tuple[Any, ...],
    comparison_space: str,
    wavelength_angstrom: float | None,
    tolerance_deg: float,
) -> tuple[np.ndarray, np.ndarray | float, np.ndarray]:
    total = int(index.element_count)
    tag = uuid.uuid4().hex[:12]
    comparison = index.derived(f"cmp-{tag}", (total,), np.float64)
    placeable = index.derived(f"placeable-{tag}", (total,), np.bool_)
    per_peak_tolerance = comparison_space == "d_spacing" and wavelength_angstrom is not None
    tolerance: np.ndarray | float = (
        index.derived(f"tol-{tag}", (total,), np.float64) if per_peak_tolerance else float(tolerance_deg)
    )

    # Element-wise, so computing it in slices (on worker threads) gives the same values with bounded temporaries.
    def fill_slice(lo: int, hi: int) -> None:
        d_values = np.asarray(index.arrays["d_spacing"][lo:hi], dtype=float)
        positions = np.asarray(index.arrays["position"][lo:hi], dtype=float)
        # ``peak.get("d_spacing") or ...`` treats 0 as missing, so zero is not placeable either.
        d_valid = np.isfinite(d_values) & (d_values != 0.0)
        placeable[lo:hi] = d_valid

        if comparison_space == "d_spacing":
            chunk_comparison = np.where(d_valid, d_values, np.nan)
            comparison[lo:hi] = chunk_comparison
            if per_peak_tolerance:
                converted = _xrd_two_theta_from_d(d_values, d_valid, float(wavelength_angstrom))
                two_theta = np.where(np.isfinite(converted), converted, np.where(positions != 0.0, positions, np.nan))
                low = np.maximum(two_theta - tolerance_deg, 1e-6)
                high = np.minimum(two_theta + tolerance_deg, 179.999)
                with np.errstate(divide="ignore", invalid="ignore"):
                    low_sine = np.sin(np.radians(low / 2.0))
                    high_sine = np.sin(np.radians(high / 2.0))
                    low_d = np.where((low > 0.0) & (low < 180.0) & (low_sine > 0.0), wavelength_angstrom / (2.0 * low_sine), np.nan)
                    high_d = np.where((high > 0.0) & (high < 180.0) & (high_sine > 0.0), wavelength_angstrom / (2.0 * high_sine), np.nan)
                    spread = np.maximum(np.abs(chunk_comparison - low_d), np.abs(chunk_comparison - high_d))
                usable = np.isfinite(two_theta) & np.isfinite(chunk_comparison) & np.isfinite(low_d) & np.isfinite(high_d)
                tolerance[lo:hi] = np.where(usable, spread, float(tolerance_deg))
        else:
            raw = np.where(positions != 0.0, positions, np.nan)
            if wavelength_angstrom is None:
                comparison[lo:hi] = raw
            else:
                converted = _xrd_two_theta_from_d(d_values, d_valid, float(wavelength_angstrom))
                comparison[lo:hi] = np.where(np.isfinite(converted), converted, raw)

    _run_index_slices(fill_slice, [(lo, min(lo + _XRD_INDEX_CHUNK, total)) for lo in range(0, total, _XRD_INDEX_CHUNK)])
    comparison = index.seal(comparison)
    placeable = index.seal(placeable)
    if isinstance(tolerance, np.ndarray):
        tolerance = index.seal(tolerance)
    result = (comparison, tolerance, placeable)
    # Keep at most two comparison layouts; each is about 17 bytes per indexed peak.
    stale = [item for item in index.memo if isinstance(item, tuple) and item and item[0] == "xrd_cmp"]
    for item in stale[:-1]:
        index.release(*index.filenames(index.memo.pop(item, ())))
    index.memo[key] = result
    return result


# Spacing of the 2theta offsets the indexed search bounds over.  Each grid
# point widens the tolerance by half a spacing, so a finer grid gives tighter
# bounds (fewer exact scorings) at the cost of one bound pass per point.
XRD_SHIFT_BOUND_GRID_STEP_DEG = 0.15


def _xrd_score_upper_bounds(
    index: Any,
    *,
    observed_peaks: list[dict[str, float]],
    comparison_space: str,
    wavelength_angstrom: float | None,
    tolerance_deg: float,
    intensity_weight: float,
    major_peak_fraction: float,
    observed_coverage_weight: float = XRD_OBSERVED_COVERAGE_WEIGHT,
    observed_range: tuple[float, float] | None = None,
    max_shift_deg: float = 0.0,
) -> np.ndarray:
    """An upper bound on ``_score_xrd_reference``'s score for every indexed candidate.

    A reference peak can only be matched if some observed peak lies within its
    tolerance, and every observed peak is used at most once. Ignoring the
    one-to-one pairing therefore over-counts matches, which over-states coverage
    and weighted overlap and under-states the unmatched-major penalty; the delta
    term is bounded by 1. The exact score can never exceed this bound.  Only
    reference peaks inside ``observed_range`` take part, as in the exact score.

    The exact score may move a reference by any common 2theta offset up to
    ``max_shift_deg``.  Widening every tolerance by the whole limit would stay
    valid but loose enough to send thousands of candidates to exact scoring.
    Instead the offset range is covered by a grid: any offset lies within half
    a grid step of a grid point, so the bound at that point with the tolerance
    widened by half a step covers it, and the per-candidate maximum over the
    grid bounds every offset.  The offset-independent sums are computed once.
    """
    count = len(index)
    if count == 0:
        return np.zeros(0)
    if max_shift_deg > 0.0 and comparison_space == "two_theta":
        points = int(np.ceil(2.0 * max_shift_deg / XRD_SHIFT_BOUND_GRID_STEP_DEG)) + 1
        offsets = np.linspace(-max_shift_deg, max_shift_deg, points)
        margin = float(offsets[1] - offsets[0]) / 2.0 if points > 1 else 0.0
    else:
        offsets = np.zeros(1)
        margin = 0.0
    comparison, tolerance, placeable = _xrd_index_comparison_arrays(
        index,
        comparison_space=comparison_space,
        wavelength_angstrom=wavelength_angstrom,
        tolerance_deg=tolerance_deg,
    )
    resolved = [
        (
            _resolve_xrd_comparison_value(peak, comparison_space=comparison_space, wavelength_angstrom=wavelength_angstrom),
            max(float(peak.get("intensity", 0.0)), 0.0),
        )
        for peak in observed_peaks
    ]
    observed_pairs = sorted((float(value), intensity) for value, intensity in resolved if value is not None)
    observed_values = [value for value, _ in observed_pairs]
    observed_sorted = np.asarray(observed_values, dtype=float)
    observed_sorted_intensity = np.asarray([intensity for _, intensity in observed_pairs], dtype=float)
    observed_intensities = [intensity for _, intensity in resolved]
    observed_total = float(sum(observed_intensities))
    # The scale ``rank_xrd_candidates_indexed`` passes to the exact score.
    observed_scale = max([float(peak.get("intensity", 0.0)) for peak in observed_peaks] + [1.0])
    observed_count = int(observed_sorted.size)
    detection_floor = (
        min(observed_intensities) / max(observed_intensities)
        if observed_intensities and max(observed_intensities) > 0.0
        else 1.0
    )
    grid_size = offsets.size
    # Widest offset plus the match slack, with room for rounding in ``observed - offset``.
    reach_slack = float(np.max(np.abs(offsets))) + 1e-9 + 1e-6
    detectable_count = np.zeros(count)
    placeable_count = np.zeros(count)
    total_weight = np.zeros(count)
    major_count = np.zeros(count)
    detectable_matched = np.zeros((grid_size, count))
    match_count = np.zeros((grid_size, count))
    matched_weight = np.zeros((grid_size, count))
    unmatched_major = np.zeros((grid_size, count))
    observed_explained = np.zeros((grid_size, count))
    # Per-candidate sums over candidate-aligned slices: every candidate's peaks are summed
    # in the same order as over the whole index, with temporaries bounded by the slice.
    # Slices fill disjoint candidate ranges, so they run on worker threads (numpy releases
    # the GIL) and every sum equals the one a serial pass gives.
    def bound_slice(first: int, stop: int) -> None:
            lo, hi = int(index.offsets[first]), int(index.offsets[stop])
            local_offsets = index.offsets[first : stop + 1] - lo
            size = stop - first
            owner = np.repeat(np.arange(size), np.diff(local_offsets))
            chunk_comparison = np.asarray(comparison[lo:hi])
            chunk_placeable = np.asarray(placeable[lo:hi])
            if observed_range is not None:
                with np.errstate(invalid="ignore"):
                    chunk_placeable = (
                        chunk_placeable
                        & (chunk_comparison >= observed_range[0])
                        & (chunk_comparison <= observed_range[1])
                    )
            chunk_tolerance = (
                np.asarray(tolerance[lo:hi]) if isinstance(tolerance, np.ndarray) else tolerance
            ) + margin
            intensity = np.asarray(index.arrays["intensity"][lo:hi], dtype=float)
            placeable_count[first:stop] = np.bincount(owner, weights=chunk_placeable.astype(float), minlength=size)
            placeable_intensity = np.where(chunk_placeable, np.maximum(intensity, 0.0), 0.0)
            total_weight[first:stop] = np.bincount(owner, weights=placeable_intensity, minlength=size)

            max_intensity = np.zeros(size)
            starts = local_offsets[:-1]
            nonempty = np.diff(local_offsets) > 0
            if nonempty.any():
                masked = np.where(chunk_placeable, intensity, -np.inf)
                max_intensity[nonempty] = np.maximum.reduceat(masked, starts[nonempty])
            owner_max = max_intensity[owner]
            threshold = major_peak_fraction * owner_max
            major = chunk_placeable & (intensity >= threshold)
            floor = detection_floor * owner_max
            detectable = chunk_placeable & (intensity >= floor - 1e-12 * np.abs(floor))
            detectable_count[first:stop] = np.bincount(owner, weights=detectable.astype(float), minlength=size)
            major_count[first:stop] = np.bincount(owner, weights=major.astype(float), minlength=size)

            # A peak that some offset matches lies within its tolerance plus that offset of an
            # unshifted observed peak, so only those peaks (about a quarter) go through the grid.
            # The sums skip only zero terms, which leaves every per-candidate sum bit-identical.
            if observed_values:
                slot = np.searchsorted(observed_sorted, chunk_comparison)
                left = observed_sorted[np.clip(slot - 1, 0, observed_sorted.size - 1)]
                right = observed_sorted[np.clip(slot, 0, observed_sorted.size - 1)]
                with np.errstate(invalid="ignore"):
                    nearest = np.minimum(np.abs(chunk_comparison - left), np.abs(right - chunk_comparison))
                    reachable = chunk_placeable & (nearest <= chunk_tolerance + reach_slack)
                near = np.flatnonzero(reachable)
            else:
                near = np.zeros(0, dtype=np.int64)
            near_owner = owner[near]
            near_comparison = chunk_comparison[near]
            near_tolerance = chunk_tolerance[near] if isinstance(chunk_tolerance, np.ndarray) else chunk_tolerance
            near_weight = placeable_intensity[near]
            near_detectable = detectable[near]
            near_major = major[near]
            # Intensity relative to the candidate's strongest in-range peak, the exact score's scale;
            # a candidate without a positive in-range peak gets no intensity cap.
            near_scale = owner_max[near]
            with np.errstate(divide="ignore", invalid="ignore"):
                near_relative = np.where(near_scale > 0.0, intensity[near] / near_scale, np.inf)
            for grid_index, offset in enumerate(offsets):
                if near.size:
                    # Matching a reference moved by +offset equals matching the scan moved by -offset.
                    shifted = observed_sorted - offset
                    slot = np.searchsorted(shifted, near_comparison)
                    left = shifted[np.clip(slot - 1, 0, shifted.size - 1)]
                    right = shifted[np.clip(slot, 0, shifted.size - 1)]
                    with np.errstate(invalid="ignore"):
                        nearest = np.minimum(np.abs(near_comparison - left), np.abs(right - near_comparison))
                        matched = nearest <= near_tolerance + 1e-9
                    # Every observed peak a reference peak can pair with gets at most the strongest
                    # such reference peak's share of the scan scale, as in the exact observed coverage.
                    first_observed = np.searchsorted(shifted, near_comparison - near_tolerance - 1e-9, side="left")
                    span = np.searchsorted(shifted, near_comparison + near_tolerance + 1e-9, side="right") - first_observed
                    best = np.zeros(size * observed_count)
                    for step in range(int(span.max(initial=0))):
                        reaches = span > step
                        np.maximum.at(
                            best,
                            near_owner[reaches] * observed_count + first_observed[reaches] + step,
                            near_relative[reaches],
                        )
                    observed_explained[grid_index, first:stop] = np.minimum(
                        best.reshape(size, observed_count) * observed_scale, observed_sorted_intensity
                    ).sum(axis=1)
                else:
                    matched = np.zeros(0, dtype=bool)
                match_count[grid_index, first:stop] = np.bincount(near_owner, weights=matched.astype(float), minlength=size)
                matched_weight[grid_index, first:stop] = np.bincount(
                    near_owner, weights=np.where(matched, near_weight, 0.0), minlength=size
                )
                detectable_matched[grid_index, first:stop] = np.bincount(
                    near_owner, weights=(near_detectable & matched).astype(float), minlength=size
                )
                unmatched_major[grid_index, first:stop] = major_count[first:stop] - np.bincount(
                    near_owner, weights=(near_major & matched).astype(float), minlength=size
                )
    _run_index_slices(bound_slice, list(index.candidate_chunks(_XRD_INDEX_CHUNK)))
    match_count = np.minimum(match_count, float(len(observed_values)))
    detectable_matched = np.minimum(detectable_matched, float(len(observed_values)))

    with np.errstate(divide="ignore", invalid="ignore"):
        coverage = np.where(
            detectable_count > 0,
            detectable_matched / np.maximum(detectable_count, float(XRD_MIN_COVERAGE_PEAKS)),
            0.0,
        )
        weighted = np.where(total_weight > 0.0, np.minimum(matched_weight / np.where(total_weight > 0.0, total_weight, 1.0), 1.0), 0.0)
        penalty = np.where(major_count > 0, unmatched_major / np.maximum(major_count, 1.0), 0.0)
    delta_weight = max(0.0, 0.45 - intensity_weight)
    delta = (match_count > 0).astype(float)
    reference_terms = (0.5 * coverage) + (intensity_weight * weighted) + (delta_weight * delta)
    bound = np.full(count, -np.inf)
    for grid_index in range(grid_size):
        observed_reach = (
            np.minimum(observed_explained[grid_index] / observed_total, 1.0)
            if observed_total > 0.0
            else np.zeros(count)
        )
        at_offset = ((1.0 - observed_coverage_weight) * reference_terms[grid_index]) + (
            observed_coverage_weight * observed_reach
        )
        at_offset -= 0.15 * penalty[grid_index]
        bound = np.maximum(bound, at_offset)
    return np.clip(bound, 0.0, 1.0)


def rank_xrd_candidates_indexed(
    *,
    observed_peaks: list[dict[str, float]],
    index: Any,
    matching_config: Mapping[str, Any],
    comparison_space: str = "two_theta",
    wavelength_angstrom: float | None = None,
    max_exact: int = _XRD_INDEXED_MAX_EXACT,
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, dict[str, Any]]]:
    """Rank every candidate in a hosted index with the same score as ``_rank_xrd_phase_candidates``.

    Candidates are scored exactly in order of their score upper bound until no
    remaining bound can reach the current top ``top_n`` (branch and bound).
    Unlike the list ranker, no candidate is dropped by a shared-peak prefilter,
    so the result is the true top ``top_n`` over the whole corpus unless
    ``max_exact`` stops the search first (reported in the returned stats).
    Returns ``(rows, stats, references_by_candidate_id)``.
    """
    tolerance_deg = _coerce_positive_float(matching_config.get("tolerance_deg"), 0.28)
    top_n = _coerce_positive_int(matching_config.get("top_n"), 5)
    minimum_score = _coerce_unit_interval(matching_config.get("minimum_score"), 0.42)
    intensity_weight = _coerce_unit_interval(matching_config.get("intensity_weight"), 0.35)
    observed_coverage_weight = _coerce_unit_interval(
        matching_config.get("observed_coverage_weight"), XRD_OBSERVED_COVERAGE_WEIGHT
    )
    major_peak_fraction = _coerce_unit_interval(matching_config.get("major_peak_fraction"), 0.4)
    metric = str(matching_config.get("metric") or "peak_overlap_weighted")
    observed_scale = max([float(item.get("intensity", 0.0)) for item in observed_peaks] + [1.0])
    observed_range = _xrd_observed_range(matching_config)
    max_shift_deg = _xrd_max_shift(matching_config, comparison_space)

    bounds = _xrd_score_upper_bounds(
        index,
        observed_peaks=observed_peaks,
        comparison_space=comparison_space,
        wavelength_angstrom=wavelength_angstrom,
        tolerance_deg=tolerance_deg,
        intensity_weight=intensity_weight,
        major_peak_fraction=major_peak_fraction,
        observed_coverage_weight=observed_coverage_weight,
        observed_range=observed_range,
        max_shift_deg=max_shift_deg,
    )
    order = np.argsort(-bounds, kind="stable")
    scored: list[dict[str, Any]] = []
    references: dict[str, dict[str, Any]] = {}
    evaluated = 0
    truncated = False
    kth_score = -1.0
    for position in order.tolist():
        bound = float(bounds[position])
        if len(scored) >= top_n and (bound + _XRD_BOUND_EPSILON < kth_score or bound <= 0.0):
            break
        if evaluated >= max_exact:
            truncated = True
            break
        evaluated += 1
        reference = index.reference(position)
        row = _score_xrd_reference(
            reference,
            observed_peaks=observed_peaks,
            observed_scale=observed_scale,
            tolerance_deg=tolerance_deg,
            intensity_weight=intensity_weight,
            major_peak_fraction=major_peak_fraction,
            minimum_score=minimum_score,
            metric=metric,
            comparison_space=comparison_space,
            wavelength_angstrom=wavelength_angstrom,
            observed_coverage_weight=observed_coverage_weight,
            observed_range=observed_range,
            max_shift_deg=max_shift_deg,
        )
        if row is None:
            continue
        scored.append(row)
        references[str(row["candidate_id"])] = reference
        if len(scored) >= top_n:
            scored.sort(key=_xrd_rank_sort_key)
            del scored[max(top_n * 4, 20):]
            kth_score = float(scored[top_n - 1]["normalized_score"])
    scored.sort(key=_xrd_rank_sort_key)
    trimmed = scored[:top_n]
    for rank, item in enumerate(trimmed, start=1):
        item["rank"] = rank
    kept_ids = {str(item["candidate_id"]) for item in trimmed}
    stats = {
        "candidate_count": len(index),
        "candidates_scored_exactly": evaluated,
        "search_truncated": truncated,
        "best_remaining_bound": round(float(bounds[order[evaluated]]), 4) if evaluated < len(order) else None,
    }
    return trimmed, stats, {key: value for key, value in references.items() if key in kept_ids}


def _xrd_summary_scalar(value: Any, *, digits: int = 4) -> float | None:
    parsed = _coerce_optional_float(value)
    if parsed is None:
        return None
    return round(float(parsed), digits)


def _xrd_match_decision(top_match: Mapping[str, Any] | None, minimum_score: float) -> dict[str, Any]:
    """Accept an XRD candidate as a phase match only in the medium or high band.

    A low-band candidate stays ranked for review but is reported as
    ``inconclusive``, as the spectral decision does: the low band starts at the
    minimum score, which a peak-dense reference can reach by coincidence.
    """
    score = float((top_match or {}).get("normalized_score") or 0.0)
    band = str((top_match or {}).get("confidence_band") or "no_match").lower()
    if not top_match or not math.isfinite(score) or score < minimum_score or band == "no_match":
        return {"matched": False, "match_status": "no_match", "confidence_band": "no_match"}
    if band == "low":
        return {"matched": False, "match_status": "inconclusive", "confidence_band": "low"}
    return {"matched": True, "match_status": "matched", "confidence_band": band}


def _xrd_reason_below_threshold(
    *,
    top_match: Mapping[str, Any] | None,
    minimum_score: float,
    dataset,
    observed_space: str,
) -> str:
    if not top_match:
        return "candidate evidence remains insufficient for an accepted qualitative match"

    evidence = dict(top_match.get("evidence") or {})
    reasons: list[str] = []
    top_score = float(_coerce_optional_float(top_match.get("normalized_score"), 0.0) or 0.0)
    shared_peak_count = _coerce_positive_int(evidence.get("shared_peak_count"), 0)
    unmatched_major_peak_count = _coerce_positive_int(evidence.get("unmatched_major_peak_count"), 0)
    weighted_overlap = _coerce_optional_float(evidence.get("weighted_overlap_score"))
    coverage_ratio = _coerce_optional_float(evidence.get("coverage_ratio"))

    if top_score < minimum_score:
        reasons.append("below minimum score threshold")
    elif str(top_match.get("confidence_band") or "").lower() == "low":
        reasons.append("low match confidence")
    if unmatched_major_peak_count > 0:
        reasons.append("unmatched major reference peaks")
    if coverage_ratio is not None and coverage_ratio < 0.5:
        reasons.append("limited reference coverage")
    if shared_peak_count <= 0:
        reasons.append("insufficient shared peaks")
    elif weighted_overlap is not None and weighted_overlap < 0.35:
        reasons.append("weak overlap after penalty")
    if observed_space == "two_theta" and _coerce_optional_float((dataset.metadata or {}).get("xrd_wavelength_angstrom")) is None:
        reasons.append("wavelength metadata missing")
    if bool((dataset.metadata or {}).get("import_review_required")):
        reasons.append("import review required")
    if not reasons:
        reasons.append("candidate exists but evidence remains insufficient for accepted qualitative match")
    return "; ".join(reasons[:3])


def _build_xrd_top_candidate_summary(
    *,
    top_match: Mapping[str, Any] | None,
    matched: bool,
    minimum_score: float,
    dataset,
    observed_space: str,
) -> dict[str, Any]:
    if not top_match:
        return {
            "top_candidate_id": None,
            "top_candidate_name": None,
            "top_candidate_display_name": None,
            "top_phase_display_name": None,
            "top_candidate_phase_name": None,
            "top_candidate_formula_pretty": None,
            "top_candidate_formula": None,
            "top_candidate_source_id": None,
            "top_candidate_score": None,
            "top_candidate_confidence_band": None,
            "top_candidate_provider": None,
            "top_candidate_package": None,
            "top_candidate_version": None,
            "top_candidate_shared_peak_count": None,
            "top_candidate_weighted_overlap_score": None,
            "top_candidate_coverage_ratio": None,
            "top_candidate_mean_delta_position": None,
            "top_candidate_unmatched_major_peak_count": None,
            "top_candidate_reason_below_threshold": "",
        }

    evidence = dict(top_match.get("evidence") or {})
    display_payload = xrd_candidate_display_payload(top_match)
    return {
        "top_candidate_id": top_match.get("candidate_id"),
        "top_candidate_name": top_match.get("candidate_name"),
        "top_candidate_display_name": display_payload.get("display_name"),
        "top_phase_display_name": display_payload.get("display_name"),
        "top_candidate_phase_name": display_payload.get("phase_name"),
        "top_candidate_formula_pretty": display_payload.get("formula_pretty"),
        "top_candidate_formula": display_payload.get("formula"),
        "top_candidate_source_id": display_payload.get("source_id"),
        "top_candidate_score": _xrd_summary_scalar(top_match.get("normalized_score")),
        "top_candidate_confidence_band": top_match.get("confidence_band"),
        "top_candidate_provider": top_match.get("library_provider") or "",
        "top_candidate_package": top_match.get("library_package") or "",
        "top_candidate_version": top_match.get("library_version") or "",
        "top_candidate_shared_peak_count": _coerce_positive_int(evidence.get("shared_peak_count"), 0),
        "top_candidate_weighted_overlap_score": _xrd_summary_scalar(evidence.get("weighted_overlap_score")),
        "top_candidate_coverage_ratio": _xrd_summary_scalar(evidence.get("coverage_ratio")),
        "top_candidate_mean_delta_position": _xrd_summary_scalar(evidence.get("mean_delta_position")),
        "top_candidate_unmatched_major_peak_count": _coerce_positive_int(evidence.get("unmatched_major_peak_count"), 0),
        "top_candidate_reason_below_threshold": ""
        if matched
        else _xrd_reason_below_threshold(
            top_match=top_match,
            minimum_score=minimum_score,
            dataset=dataset,
            observed_space=observed_space,
        ),
    }


def _execute_xrd_batch(
    *,
    local_only: bool,
    dataset_key: str,
    dataset,
    processing: dict[str, Any],
    analysis_history: list[dict[str, Any]] | None,
    analyst_name: str | None,
    app_version: str | None,
    batch_run_id: str | None,
) -> dict[str, Any]:
    axis = np.asarray(dataset.data["temperature"], dtype=float)
    signal = np.asarray(dataset.data["signal"], dtype=float)
    axis, signal = _sorted_axis_signal(axis, signal)

    axis_normalization = copy.deepcopy((processing.get("signal_pipeline") or {}).get("axis_normalization") or {})
    smoothing = copy.deepcopy((processing.get("signal_pipeline") or {}).get("smoothing") or {})
    baseline = copy.deepcopy((processing.get("signal_pipeline") or {}).get("baseline") or {})
    peak_detection = copy.deepcopy((processing.get("analysis_steps") or {}).get("peak_detection") or {})
    method_ctx_early = (processing.get("method_context") or {}) if isinstance(processing, Mapping) else {}

    axis_min = _coerce_optional_float(axis_normalization.get("axis_min"))
    axis_max = _coerce_optional_float(axis_normalization.get("axis_max"))
    if axis_min is not None or axis_max is not None:
        mask = np.ones(axis.shape[0], dtype=bool)
        if axis_min is not None:
            mask &= axis >= float(axis_min)
        if axis_max is not None:
            mask &= axis <= float(axis_max)
        if int(np.count_nonzero(mask)) >= 3:
            axis = axis[mask]
            signal = signal[mask]

    observed_space = _resolve_xrd_observed_space(dataset)
    wavelength_angstrom = _coerce_optional_float((dataset.metadata or {}).get("xrd_wavelength_angstrom"))
    if wavelength_angstrom is None:
        wavelength_angstrom = _coerce_optional_float(method_ctx_early.get("xrd_wavelength_angstrom"))
    resolve_xrd_degree_windows(
        axis,
        smoothing,
        baseline,
        peak_detection,
        observed_space=observed_space,
        wavelength_angstrom=wavelength_angstrom,
    )
    smoothed = _apply_xrd_smoothing(signal, smoothing)
    baseline_curve = _estimate_xrd_baseline(smoothed, baseline)
    corrected = np.maximum(smoothed - baseline_curve, 0.0)
    peaks, resolved_peak_detection = _detect_xrd_peaks(axis, corrected, peak_detection)
    manager = get_reference_library_manager()
    library_context = manager.library_context("XRD")
    matching_config = _resolve_xrd_matching_config(processing)
    if axis.size >= 2:
        # Reference peaks outside the scanned interval cannot be observed.
        matching_config["observed_range"] = [float(np.min(axis)), float(np.max(axis))]
    if wavelength_angstrom is not None:
        xrd_provenance_state = "complete"
        xrd_provenance_warning = ""
    else:
        xrd_provenance_state = str((dataset.metadata or {}).get("xrd_provenance_state") or "incomplete").strip()
        xrd_provenance_warning = str((dataset.metadata or {}).get("xrd_provenance_warning") or "").strip()
        if not xrd_provenance_warning:
            xrd_provenance_warning = (
                "XRD wavelength is not recorded; qualitative phase matching provenance remains incomplete."
            )

    # PR-19: Scherrer crystallite-size estimation (optional, explicit
    # assumptions). Runs on detected peaks before matching so peak rows carry
    # size estimates regardless of matching outcome.
    scherrer_config = copy.deepcopy((processing.get("analysis_steps") or {}).get("scherrer") or {})
    scherrer_result = analyze_xrd_scherrer(
        axis=axis,
        corrected_signal=corrected,
        peaks=peaks,
        observed_space=observed_space,
        wavelength_angstrom=wavelength_angstrom,
        config=scherrer_config,
    )
    scherrer_rows = list(scherrer_result.get("rows") or [])
    for peak, scherrer_row in zip(peaks, scherrer_rows):
        peak["scherrer_status"] = scherrer_row.get("status")
        peak["scherrer_withheld_reason"] = scherrer_row.get("withheld_reason") or ""
        peak["scherrer_two_theta_deg"] = scherrer_row.get("two_theta_deg")
        peak["scherrer_fwhm_deg_2theta"] = scherrer_row.get("fwhm_deg_2theta")
        peak["scherrer_fwhm_deg_2theta_observed"] = scherrer_row.get("fwhm_deg_2theta_observed")
        peak["scherrer_crystallite_size_nm"] = scherrer_row.get("crystallite_size_nm")

    # PR-19 wavelength gate: 2theta-space matching against reference peaks is
    # only physically defined when the observed radiation wavelength is known.
    # Without it there is no way to establish observed/reference wavelength
    # compatibility, so both local and cloud matching are blocked before any
    # comparison or search request runs.
    matching_blocked_reason = ""
    if observed_space == "two_theta" and wavelength_angstrom is None:
        matching_blocked_reason = "xrd_two_theta_matching_requires_observed_wavelength"
    cloud_client = None if local_only else get_library_cloud_client()
    cloud_payload: Mapping[str, Any] | None = None
    references: list[dict[str, Any]] = []
    ranked_matches: list[dict[str, Any]] = []
    library_access_mode = str(library_context.get("library_mode") or "not_configured")
    library_request_id = ""
    library_result_source = ""
    library_provider_scope: list[str] = []
    library_offline_limited_mode = True
    cloud_reference_candidate_count = 0
    cloud_provider_candidate_counts: dict[str, int] = {}
    cloud_coverage_tier = ""
    cloud_coverage_warning_code = ""
    cloud_coverage_warning_message = ""
    cloud_search_error = ""

    if cloud_client is not None and cloud_client.configured and not matching_blocked_reason:
        cloud_candidate_payload = cloud_client.search(
            analysis_type="XRD",
            payload={
                "observed_peaks": [
                    {
                        "position": float(item.get("position", 0.0)),
                        "intensity": float(item.get("intensity", 0.0)),
                        **(
                            {"d_spacing": float(item.get("d_spacing"))}
                            if item.get("d_spacing") not in (None, "")
                            else {}
                        ),
                    }
                    for item in peaks
                ],
                "axis": axis.tolist(),
                "signal": corrected.tolist(),
                "xrd_axis_role": method_ctx_early.get("xrd_axis_role") or dataset.metadata.get("xrd_axis_role"),
                "xrd_axis_unit": method_ctx_early.get("xrd_axis_unit")
                or dataset.metadata.get("xrd_axis_unit")
                or (dataset.units or {}).get("temperature"),
                "xrd_wavelength_angstrom": wavelength_angstrom,
                "preprocessing_metadata": {
                    "axis_normalization": axis_normalization,
                    "smoothing": smoothing,
                    "baseline": baseline,
                    "peak_detection": resolved_peak_detection,
                    "matching": matching_config,
                },
                "sample_metadata": {
                    "sample_name": (dataset.metadata or {}).get("sample_name"),
                    "instrument": (dataset.metadata or {}).get("instrument"),
                    "vendor": (dataset.metadata or {}).get("vendor"),
                },
                "import_metadata": {
                    "import_review_required": bool((dataset.metadata or {}).get("import_review_required")),
                },
                "top_n": int(matching_config.get("top_n") or 5),
                "minimum_score": float(matching_config.get("minimum_score") or 0.42),
            },
        )
        if isinstance(cloud_candidate_payload, Mapping):
            cloud_payload = cloud_candidate_payload
            ranked_matches = _normalize_cloud_ranked_rows(cloud_payload.get("rows"))
            library_request_id = str(cloud_payload.get("request_id") or "")
            library_access_mode = str(cloud_payload.get("library_access_mode") or "cloud_full_access")
            library_result_source = str(cloud_payload.get("library_result_source") or "cloud_search")
            cloud_summary = dict(cloud_payload.get("summary") or {})
            cloud_reference_candidate_count = max(
                0,
                int(
                    cloud_summary.get("reference_candidate_count")
                    or cloud_payload.get("reference_candidate_count")
                    or len(ranked_matches)
                ),
            )
            cloud_provider_candidate_counts = {
                str(provider_id): int(count or 0)
                for provider_id, count in dict(cloud_summary.get("xrd_provider_candidate_counts") or {}).items()
                if str(provider_id).strip()
            }
            cloud_coverage_tier = str(cloud_summary.get("xrd_coverage_tier") or "").strip()
            cloud_coverage_warning_code = str(cloud_summary.get("xrd_coverage_warning_code") or "").strip()
            cloud_coverage_warning_message = str(cloud_summary.get("xrd_coverage_warning_message") or "").strip()
            library_provider_scope = [
                str(item)
                for item in (cloud_payload.get("library_provider_scope") or [])
                if str(item or "").strip()
            ]
            if not library_provider_scope:
                library_provider_scope = _provider_scope_from_ranked_rows(ranked_matches)
            library_offline_limited_mode = bool(cloud_payload.get("library_offline_limited_mode"))
            manager.record_cloud_lookup(success=True, provider_count=len(library_provider_scope))
        elif cloud_client.last_error:
            cloud_search_error = str(cloud_client.last_error)
            manager.record_cloud_lookup(success=False, error=cloud_client.last_error)

    if cloud_payload is None:
        references = _resolve_xrd_references(dataset=dataset, processing=processing)
        matching_peaks = [dict(item) for item in peaks]
        if observed_space == "d_spacing":
            for peak in matching_peaks:
                peak["d_spacing"] = float(peak.get("position", 0.0))
                if wavelength_angstrom is not None:
                    peak["wavelength_angstrom"] = float(wavelength_angstrom)
        if matching_blocked_reason:
            ranked_matches = []
        else:
            ranked_matches = _rank_xrd_phase_candidates(
                observed_peaks=matching_peaks,
                references=references,
                matching_config=matching_config,
                comparison_space=observed_space,
                wavelength_angstrom=wavelength_angstrom,
            )
        if manager.count_installed_candidates("XRD") > 0:
            library_result_source = "limited_fallback_cache"
            library_access_mode = "limited_cached_fallback"
        elif (
            (dataset.metadata or {}).get("xrd_reference_library")
            or (dataset.metadata or {}).get("reference_library")
        ):
            library_result_source = "dataset_embedded"
            if library_access_mode == "cloud_full_access":
                library_access_mode = "not_configured"
        else:
            library_result_source = "demo_seed_reference_library" if references else "unavailable"
            if library_access_mode == "cloud_full_access":
                library_access_mode = "not_configured"
        library_provider_scope = _provider_scope_from_ranked_rows(ranked_matches)
        library_offline_limited_mode = library_result_source != "cloud_search"
    else:
        cloud_match_status = str(cloud_payload.get("match_status") or "").strip().lower()
        cloud_candidate_count = int(cloud_payload.get("candidate_count") or len(ranked_matches))
        if cloud_match_status == "not_run":
            references = []
        else:
            reference_count = max(cloud_reference_candidate_count, cloud_candidate_count, len(ranked_matches), 1)
            references = [{}] * reference_count
        if not library_result_source:
            library_result_source = "cloud_search"

    minimum_score = float(matching_config["minimum_score"])
    top_match = ranked_matches[0] if ranked_matches else None
    top_score = float(top_match["normalized_score"]) if top_match else 0.0
    decision = _xrd_match_decision(top_match, minimum_score)
    matched = decision["matched"]
    top_provider = str(top_match.get("library_provider") or "") if top_match else ""
    top_package = str(top_match.get("library_package") or "") if top_match else ""
    top_version = str(top_match.get("library_version") or "") if top_match else ""
    cloud_caution_code = str((cloud_payload or {}).get("caution_code") or "").strip()
    cloud_caution_message = str((cloud_payload or {}).get("caution_message") or "").strip()
    top_candidate_summary = _build_xrd_top_candidate_summary(
        top_match=top_match,
        matched=matched,
        minimum_score=minimum_score,
        dataset=dataset,
        observed_space=observed_space,
    )
    cloud_summary = dict((cloud_payload or {}).get("summary") or {})
    for key in (
        "top_candidate_id",
        "top_candidate_name",
        "top_candidate_score",
        "top_candidate_confidence_band",
        "top_candidate_provider",
        "top_candidate_package",
        "top_candidate_version",
        "top_candidate_shared_peak_count",
        "top_candidate_weighted_overlap_score",
        "top_candidate_coverage_ratio",
        "top_candidate_mean_delta_position",
        "top_candidate_unmatched_major_peak_count",
        "top_candidate_reason_below_threshold",
    ):
        value = cloud_summary.get(key)
        if value in (None, "", []):
            continue
        if top_candidate_summary.get(key) in (None, "", []):
            top_candidate_summary[key] = value
    if cloud_payload is not None and cloud_coverage_warning_message and not cloud_caution_message:
        cloud_caution_message = cloud_coverage_warning_message

    caution_payload = {}
    # The wavelength gate is checked first: when it blocks, no search runs, so the reference
    # list is empty by construction and must not be reported as "no library installed".
    if matching_blocked_reason:
        match_status = "not_run"
        confidence_band = "not_run"
        caution_payload = {
            "code": "xrd_matching_blocked_missing_wavelength",
            "message": (
                "Qualitative phase matching was blocked before comparison: the observed pattern is on a "
                "2theta axis but no radiation wavelength is declared (xrd_wavelength_angstrom), so "
                "wavelength compatibility with reference candidates cannot be established. Declare the "
                "radiation wavelength to enable matching."
            ),
            "minimum_score": minimum_score,
            "top_phase_score": round(top_score, 4),
            "blocked_reason": matching_blocked_reason,
            "reference_candidate_count": len(references),
        }
    elif not references and cloud_search_error:
        # The hosted library exists but this search failed (timeout, connection, auth);
        # saying "no library installed" here sent users to configure a library they have.
        match_status = "not_run"
        confidence_band = "not_run"
        caution_payload = {
            "code": "xrd_reference_library_search_failed",
            "message": (
                "The reference library search did not complete, so qualitative phase matching was not run. "
                f"Run the analysis again. Details: {cloud_search_error}"
            ),
            "minimum_score": minimum_score,
            "top_phase_score": round(top_score, 4),
        }
    elif not references:
        match_status = "not_run"
        confidence_band = "not_run"
        caution_payload = {
            "code": cloud_caution_code or "xrd_reference_library_unavailable",
            "message": cloud_caution_message
            or "No XRD reference candidates are installed or embedded; qualitative phase matching was not run.",
            "minimum_score": minimum_score,
            "top_phase_score": round(top_score, 4),
        }
    else:
        match_status = decision["match_status"]
        confidence_band = decision["confidence_band"]
        if not matched:
            candidate_label = (
                top_candidate_summary.get("top_candidate_display_name")
                or top_candidate_summary.get("top_candidate_name")
                or top_candidate_summary.get("top_candidate_id")
                or "best-ranked candidate"
            )
            shared_peak_count = int(top_candidate_summary.get("top_candidate_shared_peak_count") or 0)
            partial_agreement = shared_peak_count > 0 or float(top_candidate_summary.get("top_candidate_weighted_overlap_score") or 0.0) > 0.0
            lead_sentence = (
                f"A best-ranked candidate ({candidate_label}) was identified, but it did not meet the configured qualitative acceptance threshold."
            )
            if match_status == "inconclusive":
                lead_sentence = (
                    f"A best-ranked candidate ({candidate_label}) was identified, but its match confidence is low, "
                    "so phase identity was not confirmed."
                )
            if partial_agreement:
                detail_sentence = (
                    " The candidate shows partial peak agreement, but the current evidence remains insufficient for an accepted phase call."
                )
            else:
                detail_sentence = " Available evidence remains insufficient for an accepted phase call."
            reason_sentence = top_candidate_summary.get("top_candidate_reason_below_threshold") or ""
            if reason_sentence:
                reason_sentence = f" Primary limiting factors: {reason_sentence}."
            caution_payload = {
                "code": cloud_caution_code or ("xrd_inconclusive" if match_status == "inconclusive" else "xrd_no_match"),
                "message": cloud_caution_message
                or f"{lead_sentence}{detail_sentence}{reason_sentence} Interpret as a screening result rather than a confirmed identification.",
                "minimum_score": minimum_score,
                "top_phase_score": round(top_score, 4),
                "top_candidate_name": top_candidate_summary.get("top_candidate_name"),
                "top_candidate_display_name": top_candidate_summary.get("top_candidate_display_name"),
                "top_candidate_score": top_candidate_summary.get("top_candidate_score"),
                "top_candidate_reason_below_threshold": top_candidate_summary.get("top_candidate_reason_below_threshold"),
            }
        if len(references) <= 0 and not caution_payload:
            caution_payload = {
                "code": "xrd_reference_coverage_limited",
                "message": "Installed XRD library coverage is limited. Candidate ranking can support screening, but do not treat the top-ranked phase as confirmed without review.",
                "minimum_score": minimum_score,
                "top_phase_score": round(top_score, 4),
                "top_candidate_name": top_candidate_summary.get("top_candidate_name"),
                "top_candidate_display_name": top_candidate_summary.get("top_candidate_display_name"),
                "top_candidate_score": top_candidate_summary.get("top_candidate_score"),
            }

    resolved_axis_normalization = {
        "sort_axis": bool(axis_normalization.get("sort_axis", True)),
        "deduplicate": str(axis_normalization.get("deduplicate") or "first"),
        "axis_min": axis_min,
        "axis_max": axis_max,
    }
    effective_library_reference_package_count = library_context["reference_package_count"]
    effective_library_reference_candidate_count = library_context["reference_candidate_count"]
    if cloud_payload is not None and library_result_source == "cloud_search":
        effective_library_reference_candidate_count = max(len(references), cloud_reference_candidate_count)
        if cloud_provider_candidate_counts:
            effective_library_reference_package_count = len(cloud_provider_candidate_counts)
        elif library_provider_scope:
            effective_library_reference_package_count = len(library_provider_scope)
    processing = update_processing_step(processing, "axis_normalization", resolved_axis_normalization, analysis_type="XRD")
    processing = update_processing_step(processing, "smoothing", smoothing, analysis_type="XRD")
    processing = update_processing_step(processing, "baseline", baseline, analysis_type="XRD")
    # Keep the requested angular separation alongside this scan's point
    # count. A later scan may have a different angular increment.
    processing = update_processing_step(
        processing, "peak_detection", {**peak_detection, **resolved_peak_detection}, analysis_type="XRD",
    )
    processing = update_processing_step(
        processing,
        "scherrer",
        {
            **dict(scherrer_result.get("resolved_config") or {}),
            "status": scherrer_result.get("status"),
            "withheld_reason": scherrer_result.get("withheld_reason") or "",
            "computed_count": int(scherrer_result.get("computed_count") or 0),
        },
        analysis_type="XRD",
    )

    processing = update_method_context(
        processing,
        {
            "batch_run_id": batch_run_id or "",
            "batch_template_runner": "compare_workspace",
            "xrd_axis_role": method_ctx_early.get("xrd_axis_role") or dataset.metadata.get("xrd_axis_role") or "two_theta",
            "xrd_axis_unit": (
                method_ctx_early.get("xrd_axis_unit")
                or dataset.metadata.get("xrd_axis_unit")
                or (dataset.units or {}).get("temperature")
                or "degree_2theta"
            ),
            "xrd_wavelength_angstrom": wavelength_angstrom,
            "xrd_provenance_state": xrd_provenance_state,
            "xrd_provenance_warning": xrd_provenance_warning,
            "xrd_matching_blocked_reason": matching_blocked_reason,
            "xrd_scherrer_status": scherrer_result.get("status"),
            "xrd_scherrer_computed_count": int(scherrer_result.get("computed_count") or 0),
            "xrd_comparison_space": observed_space,
            "xrd_match_coordinate_space": (top_match or {}).get("evidence", {}).get("comparison_space") or observed_space,
            "xrd_preprocessing_order": ["axis_normalization", "smoothing", "baseline", "peak_detection"],
            "xrd_peak_detection_method": resolved_peak_detection["method"],
            "xrd_peak_prominence": resolved_peak_detection["prominence"],
            "xrd_peak_distance": resolved_peak_detection["distance"],
            "xrd_peak_width": resolved_peak_detection["width"],
            "xrd_peak_max": resolved_peak_detection["max_peaks"],
            "xrd_peak_ranking": resolved_peak_detection["peak_ranking"],
            "xrd_peak_count": len(peaks),
            "xrd_reference_candidate_count": len(references),
            "xrd_provider_candidate_counts": cloud_provider_candidate_counts,
            "xrd_coverage_tier": cloud_coverage_tier,
            "xrd_coverage_warning_code": cloud_coverage_warning_code,
            "xrd_coverage_warning_message": cloud_coverage_warning_message,
            "xrd_match_metric": matching_config["metric"],
            "xrd_match_tolerance_deg": matching_config["tolerance_deg"],
            "xrd_match_top_n": matching_config["top_n"],
            "xrd_match_minimum_score": matching_config["minimum_score"],
            "xrd_match_intensity_weight": matching_config["intensity_weight"],
            "xrd_match_major_peak_fraction": matching_config["major_peak_fraction"],
            "library_sync_mode": library_context["library_sync_mode"],
            "library_cache_status": library_context["library_cache_status"],
            "library_reference_package_count": effective_library_reference_package_count,
            "library_reference_candidate_count": effective_library_reference_candidate_count,
            "library_access_mode": library_access_mode,
            "library_request_id": library_request_id,
            "library_result_source": library_result_source,
            "library_provider_scope": library_provider_scope,
            "library_offline_limited_mode": bool(library_offline_limited_mode),
        },
        analysis_type="XRD",
    )
    validation = validate_thermal_dataset(dataset, analysis_type="XRD", processing=processing)
    provenance = build_result_provenance(
        dataset=dataset,
        dataset_key=dataset_key,
        analysis_history=analysis_history,
        app_version=app_version,
        analyst_name=analyst_name,
        extra={
            "batch_run_id": batch_run_id,
            "batch_runner": "compare_workspace",
            "analysis_type": "XRD",
            "peak_count": len(peaks),
            "match_status": match_status,
            "reference_candidate_count": len(references),
            "xrd_provider_candidate_counts": cloud_provider_candidate_counts,
            "xrd_coverage_tier": cloud_coverage_tier,
            "xrd_provenance_state": xrd_provenance_state,
            "library_provider": top_provider,
            "library_package": top_package,
            "library_version": top_version,
            "library_sync_mode": library_context["library_sync_mode"],
            "library_cache_status": library_context["library_cache_status"],
            "library_access_mode": library_access_mode,
            "library_request_id": library_request_id,
            "library_result_source": library_result_source,
            "library_provider_scope": library_provider_scope,
            "library_offline_limited_mode": bool(library_offline_limited_mode),
        },
    )

    wavelength_gate_excluded_candidates = sum(
        1
        for item in ranked_matches
        if isinstance(item, Mapping) and (item.get("evidence") or {}).get("wavelength_compatible") is False
    )
    wavelength_gate_excluded_peaks = sum(
        int((item.get("evidence") or {}).get("wavelength_excluded_peak_count") or 0)
        for item in ranked_matches
        if isinstance(item, Mapping)
    )
    scherrer_sizes = [
        float(row["crystallite_size_nm"])
        for row in scherrer_rows
        if row.get("status") == "computed" and row.get("crystallite_size_nm") is not None
    ]
    summary = {
        "peak_count": len(peaks),
        "match_status": match_status,
        "candidate_count": len(ranked_matches),
        "matching_blocked_reason": matching_blocked_reason,
        "wavelength_gate_excluded_candidates": wavelength_gate_excluded_candidates,
        "wavelength_gate_excluded_peaks": wavelength_gate_excluded_peaks,
        "scherrer_enabled": bool(scherrer_result.get("enabled")),
        "scherrer_status": scherrer_result.get("status"),
        "scherrer_withheld_reason": scherrer_result.get("withheld_reason") or "",
        "scherrer_computed_count": int(scherrer_result.get("computed_count") or 0),
        "scherrer_median_nm": scherrer_median_nm(scherrer_rows),
        "scherrer_min_nm": min(scherrer_sizes) if scherrer_sizes else None,
        "scherrer_max_nm": max(scherrer_sizes) if scherrer_sizes else None,
        "scherrer_assumptions": dict(scherrer_result.get("assumptions") or {}),
        "top_phase_id": top_match["candidate_id"] if matched and top_match else None,
        "top_phase": top_match["candidate_name"] if matched and top_match else None,
        "top_phase_score": round(top_score, 4),
        "top_match_id": top_match["candidate_id"] if matched and top_match else None,
        "top_match_name": top_match["candidate_name"] if matched and top_match else None,
        "top_match_score": round(top_score, 4),
        "confidence_band": confidence_band,
        "caution_code": str(caution_payload.get("code") or ""),
        "caution_message": str(caution_payload.get("message") or ""),
        "reference_candidate_count": len(references),
        "xrd_provider_candidate_counts": cloud_provider_candidate_counts,
        "xrd_coverage_tier": cloud_coverage_tier,
        "xrd_coverage_warning_code": cloud_coverage_warning_code,
        "xrd_coverage_warning_message": cloud_coverage_warning_message,
        "xrd_seed_coverage_only": cloud_coverage_tier == "seed_dev",
        "xrd_provenance_state": xrd_provenance_state,
        "xrd_provenance_warning": xrd_provenance_warning,
        "match_tolerance_deg": matching_config["tolerance_deg"],
        "match_metric": matching_config["metric"],
        "match_coordinate_space": (top_match or {}).get("evidence", {}).get("comparison_space") or observed_space,
        "library_provider": top_provider,
        "library_package": top_package,
        "library_version": top_version,
        "library_sync_mode": library_context["library_sync_mode"],
        "library_cache_status": library_context["library_cache_status"],
        "library_reference_package_count": effective_library_reference_package_count,
        "library_reference_candidate_count": effective_library_reference_candidate_count,
        "library_access_mode": library_access_mode,
        "library_request_id": library_request_id,
        "library_result_source": library_result_source,
        "library_provider_scope": library_provider_scope,
        "library_offline_limited_mode": bool(library_offline_limited_mode),
    }
    summary.update(top_candidate_summary)
    rows = [
        {
            "rank": item["rank"],
            "candidate_id": item["candidate_id"],
            "candidate_name": item["candidate_name"],
            "display_name": item.get("display_name"),
            "display_name_unicode": item.get("display_name_unicode"),
            "phase_name": item.get("phase_name"),
            "formula_pretty": item.get("formula_pretty"),
            "formula": item.get("formula"),
            "formula_unicode": item.get("formula_unicode"),
            "source_id": item.get("source_id"),
            "normalized_score": item["normalized_score"],
            "confidence_band": item["confidence_band"],
            "library_provider": item.get("library_provider") or "",
            "library_package": item.get("library_package") or "",
            "library_version": item.get("library_version") or "",
            "reference_metadata": copy.deepcopy(item.get("reference_metadata") or {}),
            "reference_peaks": copy.deepcopy(item.get("reference_peaks") or []),
            "structure_payload": copy.deepcopy(item.get("structure_payload") or {}),
            "source_assets": copy.deepcopy(item.get("source_assets") or []),
            "evidence": item["evidence"],
        }
        for item in ranked_matches
    ]
    validation = enrich_xrd_result_validation(
        validation,
        summary=summary,
        rows=rows,
    )
    record = serialize_xrd_result(
        dataset_key,
        dataset,
        summary=summary,
        rows=rows,
        status="stable",
        artifacts={},
        processing=processing,
        provenance=provenance,
        validation=validation,
        review={
            "commercial_scope": "stable_xrd",
            "batch_runner": "compare_workspace",
            "caution": caution_payload,
        },
    )
    state = {
        "axis": axis.tolist(),
        "smoothed": smoothed.tolist(),
        "baseline": baseline_curve.tolist(),
        "corrected": corrected.tolist(),
        "peaks": peaks,
        "matches": ranked_matches,
        "processing": processing,
    }
    return {
        "status": "saved",
        "analysis_type": "XRD",
        "dataset_key": dataset_key,
        "processing": processing,
        "validation": validation,
        "record": record,
        "state": state,
        "summary_row": _make_summary_row(
            dataset_key=dataset_key,
            dataset=dataset,
            analysis_type="XRD",
            processing=processing,
            validation=validation,
            execution_status="saved",
            record=record,
            failure_reason="",
        ),
    }


def _make_summary_row(
    *,
    dataset_key: str,
    dataset,
    analysis_type: str,
    processing: Mapping[str, Any],
    validation: Mapping[str, Any],
    execution_status: str,
    record: Mapping[str, Any] | None = None,
    failure_reason: str = "",
) -> dict[str, Any]:
    method_context = (processing.get("method_context") or {}) if isinstance(processing, Mapping) else {}
    summary = (record or {}).get("summary") or {}
    row = {
        "dataset_key": dataset_key,
        "analysis_type": analysis_type,
        "sample_name": (dataset.metadata or {}).get("sample_name") or dataset_key,
        "workflow_template_id": processing.get("workflow_template_id"),
        "workflow_template": processing.get("workflow_template"),
        "execution_status": execution_status,
        "validation_status": validation.get("status"),
        "warning_count": len(validation.get("warnings") or []),
        "issue_count": len(validation.get("issues") or []),
        "calibration_state": method_context.get("calibration_state") or (validation.get("checks") or {}).get("calibration_state"),
        "reference_state": method_context.get("reference_state") or (validation.get("checks") or {}).get("reference_state"),
        "result_id": (record or {}).get("id"),
        "failure_reason": failure_reason,
        "message": failure_reason,
        "error_id": "",
    }
    row.update(summary)
    return row


def normalize_batch_summary_rows(summary_rows: list[Mapping[str, Any]] | None) -> list[dict[str, Any]]:
    """Return backward-compatible normalized batch-summary rows."""
    normalized_rows: list[dict[str, Any]] = []
    for row in summary_rows or []:
        payload = dict(row or {})
        status = str(payload.get("execution_status") or "").strip().lower()
        if status == "error":
            status = "failed"
        if status not in _VALID_EXECUTION_STATUSES:
            status = "failed" if payload.get("error_id") else "blocked" if payload.get("issue_count") else "saved"
        failure_reason = payload.get("failure_reason")
        if failure_reason in (None, ""):
            failure_reason = payload.get("message", "")
        payload["execution_status"] = status
        payload["failure_reason"] = failure_reason or ""
        payload["message"] = payload["failure_reason"]
        payload["error_id"] = payload.get("error_id") or ""
        normalized_rows.append(payload)
    return normalized_rows


def summarize_batch_outcomes(summary_rows: list[Mapping[str, Any]] | None) -> dict[str, int]:
    """Return counts for normalized batch outcome categories."""
    rows = normalize_batch_summary_rows(summary_rows)
    return {
        "total": len(rows),
        "saved": sum(1 for row in rows if row["execution_status"] == "saved"),
        "blocked": sum(1 for row in rows if row["execution_status"] == "blocked"),
        "failed": sum(1 for row in rows if row["execution_status"] == "failed"),
    }


def filter_batch_summary_rows(
    summary_rows: list[Mapping[str, Any]] | None,
    *,
    execution_status: str = "all",
) -> list[dict[str, Any]]:
    """Filter normalized batch-summary rows by outcome label."""
    rows = normalize_batch_summary_rows(summary_rows)
    token = str(execution_status or "all").strip().lower()
    if token in {"all", ""}:
        return rows
    return [row for row in rows if row["execution_status"] == token]
