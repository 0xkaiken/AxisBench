"""Processing v1: distinguish replay inputs from observations recorded beside them."""

from __future__ import annotations

import copy
import math
from collections.abc import Mapping
from typing import Any

from core.baseline import AVAILABLE_METHODS
from core.processing_schema import get_tga_unit_modes, method_context_names


# Keep these observations in the run record (and old recipe downloads), not
# in a new method or the inputs to its next execution.
_ANGULAR_WINDOWS = (
    ("window_length", "window_deg"),
    ("smoothing_window", "smoothing_window_deg"),
    ("distance", "distance_deg"),
)
_WINDOW_OUTPUTS = {"degree_window_axis", "degree_windows_skipped"}
_OUTPUTS = {
    "smoothing": _WINDOW_OUTPUTS | {"window_length_points_resolved"},
    "baseline": _WINDOW_OUTPUTS | {
        "window_length_points_resolved", "smoothing_window_points_resolved",
        "resolved_window_length", "resolved_smoothing_window", "applied", "status",
        "error", "implementation", "definition",
    },
    "peak_detection": _WINDOW_OUTPUTS | {"distance_points_resolved", "peak_ranking"},
    "normalization": {"applied", "skip_reason", "source_signal_unit", "working_signal_unit"},
    "integration": {"outcome", "integrated_count"},
    "glass_transition": {"signal", "event_count", "method_requested"},
    "scherrer": {"computed_count", "withheld_reason", "status"},
}

# Early recipes made from a previous run's working state can contain its
# diagnostics. In particular, a library request ID is not a match setting.
_CONTEXT_OUTPUTS = {
    "batch_template_runner", "batch_run_id", "calibration_acceptance", "calibration_id",
    "calibration_state", "calibration_status", "reference_acceptance", "reference_checked",
    "reference_state", "reference_temperature_c", "reference_threshold_c", "reference_candidate_count",
    "reference_event_type", "reference_standard", "measured_reference_temperature_c", "reference_delta_c",
    "canonical_signal_convention", "raw_signal_convention", "sign_convention_declared_by",
    "sign_convention_header_evidence", "signal_inverted_at_import", "tga_signal_unit_recorded",
    "tga_unit_auto_inference_used", "tga_unit_inference_basis", "tga_unit_interpretation_status",
    "tga_unit_mode_resolved", "tga_unit_mode_resolved_label", "tga_unit_reference_source",
    "tga_unit_reference_value", "tga_unit_review_reason", "matching_metric", "matching_minimum_score",
    "matching_top_n", "converted_to_absorbance", "absorbance_clipped_points", "laser_wavelength_source",
    "laser_wavelength_nm", "ftir_inverted_for_transmittance", "raman_inverted_for_transmittance",
    "ftir_signal_role", "raman_signal_role", "xrd_comparison_space", "xrd_match_coordinate_space",
    "xrd_matching_blocked_reason", "xrd_peak_count", "xrd_peak_detection_method", "xrd_peak_distance",
    "xrd_peak_max", "xrd_peak_prominence", "xrd_peak_width", "xrd_preprocessing_order",
    "xrd_provider_candidate_counts", "xrd_reference_candidate_count",
    "library_access_mode", "library_cache_status", "library_offline_limited_mode", "library_provider_scope",
    "library_reference_candidate_count", "library_reference_package_count", "library_request_id",
    "library_result_source", "library_sync_mode", "spectral_axis_conversion_basis",
    "spectral_axis_conversion_withheld_reason", "spectral_axis_role_effective", "spectral_axis_unit_effective",
    "spectral_signal_conversion_basis", "spectral_signal_conversion_withheld_reason", "spectral_signal_role_effective",
    "spectral_signal_role_provenance", "spectral_signal_unit_effective", "xrd_coverage_tier",
    "xrd_coverage_warning_code", "xrd_coverage_warning_message", "xrd_scherrer_computed_count", "xrd_scherrer_status",
}


def method_inputs(parameters: Mapping[str, Any], *, for_diff: bool = False) -> dict[str, Any]:
    """Project a recipe onto method choices without altering its recorded evidence."""
    inputs = copy.deepcopy(dict(parameters))
    context = inputs.get("method_context")
    if isinstance(context, dict):
        inputs["method_context"] = {
            key: value for key, value in context.items()
            if key not in _CONTEXT_OUTPUTS and not (key == "reference_name" and context.get("reference_checked"))
        }
        if for_diff:
            inputs["method_context"].pop("xrd_plot_settings", None)
    for group in ("signal_pipeline", "analysis_steps"):
        sections = inputs.get(group)
        if not isinstance(sections, dict):
            continue
        for name, step in sections.items():
            if not isinstance(step, dict):
                continue
            # A point count is an input in its own right on older scans.
            # Ignore it only when the processor resolved it from an angle.
            for points, degrees in _ANGULAR_WINDOWS:
                if degrees in step and f"{points}_points_resolved" in step:
                    step.pop(points, None)
            for field in _OUTPUTS.get(name, ()):
                step.pop(field, None)
    return inputs


_SPECTRAL = {"FTIR", "RAMAN"}
_SMOOTH = {"method", "window_length", "polyorder"}
_BASELINE = {"method", "region", "lam", "p"}
_THERMAL_PEAKS = {"prominence", "height", "distance", "width"}
_SWITCHES = {"enabled", "force", "allow_renormalization", "sort_axis", "snap_to_characterized",
             "detect_endothermic", "detect_exothermic"}
_COUNTS = {"window_length", "window", "polyorder", "n_anchors", "max_half_window", "half_window", "smoothing_window",
           "max_peaks", "min_distance", "top_n", "xrd_match_top_n"}
_POSITIVE = {"window_deg", "window_celsius", "sigma", "sigma_celsius", "smoothing_window_deg", "lam",
             "plateau_window_celsius", "distance_deg", "xrd_match_tolerance_deg", "xrd_wavelength_angstrom"}
_FRACTIONS = {"minimum_score", "xrd_match_minimum_score", "xrd_match_intensity_weight",
              "xrd_match_major_peak_fraction", "xrd_match_observed_coverage_weight"}


def _step_fields(kind: str) -> dict[str, set[str]]:
    fields = {
        "smoothing": _SMOOTH | {"window", "sigma"},
        "baseline": _BASELINE | {"num_std", "half_window", "poly_order", "max_half_window",
                                 "n_anchors", "anchor_x", "anchor_y"},
        "normalization": {"enabled", "force", "allow_renormalization"},
        "peak_detection": _THERMAL_PEAKS | {"direction"},
        "glass_transition": {"method", "mode", "region"},
        "integration": {"enabled", "bounds", "snap_to_characterized", "sensitivity_delta_fraction"},
        "step_detection": _THERMAL_PEAKS | {"method", "min_mass_loss", "search_half_width", "plateau_window_celsius"},
        "residual_mass": {"enabled", "targets"},
        "dtg_per_min": {"enabled"},
        "axis_conversion": {"enabled", "source_unit", "target", "laser_wavelength_nm"},
        "signal_conversion": {"enabled"},
        "similarity_matching": {"metric", "top_n", "minimum_score"},
        "region_integration": {"enabled", "regions"},
        "axis_normalization": {"sort_axis", "deduplicate", "axis_min", "axis_max"},
        "scherrer": {"enabled", "shape_factor", "instrumental_fwhm_deg"},
    }
    if kind == "DTA":
        fields["peak_detection"] = _THERMAL_PEAKS | {
            "detect_endothermic", "detect_exothermic", "min_peak_height", "min_width", "rel_height",
        }
    elif kind == "TGA":
        fields["smoothing"] |= {"window_celsius", "sigma_celsius"}
    elif kind in _SPECTRAL:
        fields["smoothing"] = _SMOOTH | {"sigma"}
        fields["baseline"] = _BASELINE
        fields["normalization"] = {"method"}
        fields["peak_detection"] = {"prominence", "distance", "min_distance", "max_peaks"}
    elif kind == "XRD":
        fields["smoothing"] = _SMOOTH | {"window_deg"}
        fields["baseline"] = {"method", "lam", "p", "window_length", "window_deg",
                              "smoothing_window", "smoothing_window_deg"}
        fields["peak_detection"] = {"method", "prominence", "distance", "distance_deg", "width", "max_peaks"}
    return fields


def _finite(value: Any) -> bool:
    return type(value) in (int, float) and -math.inf < value < math.inf


def _valid_value(name: str, value: Any) -> bool:
    if name in _SWITCHES:
        return isinstance(value, bool)
    if name in {"bounds", "region"}:
        return value is None or (
            isinstance(value, (list, tuple)) and len(value) == 2 and all(map(_finite, value)) and value[0] != value[1]
        )
    if name == "regions":
        return isinstance(value, (list, tuple)) and all(
            isinstance(item, Mapping) and not set(item) - {"lo", "hi", "label"}
            and _finite(item.get("lo")) and _finite(item.get("hi")) and item["lo"] != item["hi"]
            for item in value
        )
    if name in {"targets", "anchor_x", "anchor_y"}:
        return isinstance(value, (list, tuple)) and all(map(_finite, value))
    if name in {"method", "metric", "mode", "direction", "deduplicate", "target", "source_unit"}:
        return isinstance(value, str) or (name == "source_unit" and value is None)
    if value is None:
        return name in {
            "prominence", "height", "distance", "width", "min_peak_height", "min_width", "rel_height",
            "window_celsius", "sigma_celsius", "half_window", "plateau_window_celsius", "laser_wavelength_nm",
            "axis_min", "axis_max", "instrumental_fwhm_deg", "xrd_wavelength_angstrom",
        }
    if not _finite(value):
        return False
    if name in _COUNTS:
        return type(value) is int and value > 0
    if name in _POSITIVE:
        return value > 0
    if name in _FRACTIONS:
        return 0 <= value <= 1
    if name == "p":
        return 0 < value < 1
    if name == "sensitivity_delta_fraction":
        return 0 < value < 0.5
    if name in {"distance", "min_mass_loss", "prominence", "xrd_match_max_shift_deg"}:
        return value >= 0
    return True


def _validate_context(kind: str, context: Mapping[str, Any]) -> None:
    required = set(method_context_names(kind))
    optional = {"reference_required", "calibration_required", "reference_name"}
    if kind == "XRD":
        required.update({
            "xrd_match_metric", "xrd_match_top_n", "xrd_match_tolerance_deg", "xrd_match_minimum_score",
            "xrd_match_intensity_weight", "xrd_match_major_peak_fraction",
        })
        optional.update({
            "xrd_match_max_shift_deg", "xrd_match_observed_coverage_weight", "xrd_wavelength_angstrom",
            "xrd_axis_mapping_review_required", "xrd_stable_matching_blocked", "xrd_provenance_state",
            "xrd_provenance_warning", "xrd_plot_settings",
        })
    missing = required - context.keys()
    if missing:
        raise ValueError(f"Missing parameters.method_context.{min(missing)}.")
    for key, value in context.items():
        if key in _CONTEXT_OUTPUTS:
            continue
        if key not in required | optional:
            raise ValueError(f"Unknown parameters.method_context.{key}.")
        if key == "xrd_plot_settings":
            valid = isinstance(value, Mapping)
        elif key == "default_pipeline_order":
            valid = isinstance(value, (list, tuple)) and value and all(isinstance(s, str) for s in value)
        elif key in {"reference_required", "calibration_required", "xrd_stable_matching_blocked",
                     "xrd_axis_mapping_review_required"}:
            valid = isinstance(value, bool)
        elif key in _FRACTIONS | _POSITIVE | _COUNTS | {"xrd_match_max_shift_deg"}:
            valid = _valid_value(key, value)
        else:
            valid = isinstance(value, str) and (key not in required or value.strip())
        if not valid:
            raise ValueError(f"Invalid parameters.method_context.{key}.")
    if kind == "TGA" and context["tga_unit_mode_declared"] not in [mode["id"] for mode in get_tga_unit_modes()]:
        raise ValueError("Unsupported parameters.method_context.tga_unit_mode_declared.")
    if kind == "XRD" and context["xrd_match_metric"] != "peak_overlap_weighted":
        raise ValueError("Unsupported parameters.method_context.xrd_match_metric.")


def _validate_smoothing(step: Mapping[str, Any], path: str) -> None:
    method = step["method"]
    if method in {"off", "none"}:
        return
    if method == "gaussian":
        if not (step.get("sigma") or step.get("sigma_celsius")):
            raise ValueError(f"{path} requires sigma or sigma_celsius.")
        if step.get("window_celsius") is not None:
            raise ValueError(f"{path}.window_celsius is incompatible with Gaussian smoothing.")
        return
    if step.get("sigma_celsius") is not None:
        raise ValueError(f"{path}.sigma_celsius requires Gaussian smoothing.")
    if method in {"savgol", "savitzky_golay"} and "polyorder" not in step:
        raise ValueError(f"Missing {path}.polyorder.")
    if not any(step.get(k) for k in ("window_length", "window_deg", "window_celsius")):
        if method != "moving_average" or not step.get("window"):
            raise ValueError(f"{path} requires a window.")


def validate_recorded_steps(kind: str, parameters: Mapping[str, Any]) -> None:
    """Reject ambiguous processor choices before the interactive runner can coerce them."""
    fields = _step_fields(kind)
    methods = {
        "smoothing": {"savgol", "moving_average", "gaussian"},
        "baseline": set(AVAILABLE_METHODS),
        "glass_transition": {"step", "iso"},
        "step_detection": {"dtg_peaks"},
    }
    if kind in _SPECTRAL:
        methods.update(
            smoothing=methods["smoothing"] | {"savitzky_golay", "off", "none"},
            baseline={"asls", "rubberband", "linear", "off", "none"},
            normalization={"vector", "max", "snv"},
        )
    elif kind == "XRD":
        methods.update(
            smoothing={"savgol", "moving_average", "mean", "off", "none"},
            baseline={"rolling_minimum", "linear", "asls", "off", "none"},
            peak_detection={"scipy_find_peaks"},
        )
    required = {
        "similarity_matching": {"metric", "minimum_score", "top_n"},
        "step_detection": {"min_mass_loss"}, "residual_mass": {"targets"},
        "region_integration": {"regions"}, "axis_normalization": {"sort_axis", "deduplicate"},
        "scherrer": {"shape_factor"},
        "peak_detection": {
            "DSC": {"direction"}, "DTA": {"detect_endothermic", "detect_exothermic"},
            "XRD": {"prominence", "width", "max_peaks"},
        }.get(kind, {"prominence", "max_peaks"}),
    }
    for group in ("signal_pipeline", "analysis_steps"):
        for name, step in parameters[group].items():
            path = f"parameters.{group}.{name}"
            if not isinstance(step, Mapping) or not step:
                raise ValueError(f"{path} must be a non-empty object.")
            for key, value in step.items():
                if key in _OUTPUTS.get(name, ()):
                    continue
                if key not in fields[name] or not _valid_value(key, value):
                    raise ValueError(f"{path}.{key} is unknown or invalid for {kind}.")
            if name in methods and step.get("method") not in methods[name]:
                raise ValueError(f"{path}.method is missing or unsupported for {kind}.")
            missing = required.get(name, set()) - step.keys()
            if missing:
                raise ValueError(f"Missing {path}.{min(missing)}.")
            if "enabled" in fields[name] and "enabled" not in step:
                raise ValueError(f"{path}.enabled is required.")
            if kind == "XRD":
                for points, degrees in _ANGULAR_WINDOWS:
                    if f"{points}_points_resolved" in step and degrees not in step:
                        raise ValueError(f"Missing {path}.{degrees}; the resolved count is not a requested width.")
                if name == "baseline" and step["method"] == "rolling_minimum":
                    for points, degrees in _ANGULAR_WINDOWS[:2]:
                        if not (step.get(points) or step.get(degrees)):
                            raise ValueError(f"{path} requires {points} or {degrees}.")
            if name == "smoothing":
                _validate_smoothing(step, path)
            if name == "peak_detection":
                if kind == "DSC" and step["direction"] not in {"up", "down", "both"}:
                    raise ValueError(f"Unsupported {path}.direction.")
                if kind in _SPECTRAL | {"XRD"} and not any(step.get(k) for k in ("distance", "min_distance", "distance_deg")):
                    raise ValueError(f"{path} requires a peak separation.")
            if name == "axis_normalization" and step["deduplicate"] not in {"first", "last", "mean"}:
                raise ValueError(f"Unsupported {path}.deduplicate.")
            if name == "similarity_matching" and step.get("metric") not in {
                "cosine", "pearson", "cosine_prerank_then_pearson_peak_overlap",
            }:
                raise ValueError(f"{path}.metric is missing or unsupported.")
    _validate_context(kind, parameters["method_context"])
