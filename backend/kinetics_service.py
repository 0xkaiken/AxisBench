"""Workspace-backed kinetics workflow for the preview Kinetics module.

Runs ``core.kinetics`` against workspace datasets (or explicit manual input)
and returns a normalized result record ready for ``state["results"]``.

Scientific-honesty contract:

- Heating rates are used only when traceable: a value typed in the request
  is recorded as ``user``-declared; otherwise the dataset metadata value is
  accepted only through ``core.units_dimensional.resolve_beta`` (``user`` or
  ``parsed`` provenance). Missing or legacy/unknown provenance blocks the run
  with an explicit reason — there is no 10 °C/min convenience default.
- Kissinger peak temperatures are explicit user input or resolved from a
  saved DSC analysis peak table (``peak_index``, or the single detected
  peak). They are never synthesized.
- DSC isoconversional methods (OFW/Friedman) require the backend's saved
  baseline-corrected DSC analysis state; there is no silent raw-signal
  fallback.
- Every temperature reaching ``core.kinetics`` is in °C: dataset axes and
  saved DSC peaks are converted from their declared unit (K, °F) here, and
  typed values are °C as the inputs label them.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from backend.models import KineticsRunRequest
from backend.workspace import add_history_event, unique_dataset_key
from core.kinetics import (
    KINETICS_DEFAULT_CONFIDENCE_LEVEL,
    EventConversion,
    _resolve_kinetic_method,
    dsc_event_conversion,
    event_extent,
    run_kinetic_analysis,
    smoothed_event_signal,
    tga_event_conversion,
)
from core.processing_schema import get_workflow_templates
from core.provenance import build_result_provenance
from core.recipe import build_result_recipe, dataset_content_identity
from core.result_serialization import (
    serialize_friedman_results,
    serialize_isoconversional_results,
    serialize_kissinger_result,
    serialize_ofw_results,
)
from core.units_dimensional import resolve_beta

KINETICS_ELIGIBLE_TYPES = {"DSC", "TGA"}
ALPHA_GRID_DEFAULTS = (0.10, 0.90, 0.05)


class KineticsValidationError(ValueError):
    """Raised when kinetics prerequisites are unmet; message lists reasons."""


def _blocked(reasons: list[str]) -> KineticsValidationError:
    return KineticsValidationError("; ".join(str(r) for r in reasons if r))


def _temperature_unit(dataset: Any) -> str:
    return str((getattr(dataset, "units", {}) or {}).get("temperature") or "°C").strip()


def _to_celsius(values: Any, unit: str) -> Any:
    """Convert a temperature (scalar or array) from ``unit`` to °C.

    ``core.kinetics`` adds 273.15 itself, so a Kelvin axis passed through
    unchanged would be counted in Kelvin twice and bend Ea by a factor of two.
    """
    if unit == "K":
        return values - 273.15
    if unit == "°F":
        return (values - 32.0) * (5.0 / 9.0)
    return values


def _dataset_temperature_signal(dataset: Any) -> tuple[np.ndarray, np.ndarray]:
    frame = getattr(dataset, "data", None)
    if frame is None or "temperature" not in frame.columns or "signal" not in frame.columns:
        raise KineticsValidationError("dataset has no temperature/signal columns.")
    temperature = _to_celsius(np.asarray(frame["temperature"], dtype=float), _temperature_unit(dataset))
    signal = np.asarray(frame["signal"], dtype=float)
    finite = np.isfinite(temperature) & np.isfinite(signal)
    return temperature[finite], signal[finite]


def _resolve_heating_rate(
    *,
    dataset_key: str,
    dataset: Any,
    declared_rate: float | None,
) -> tuple[float, str]:
    """Return ``(beta, source_label)`` or raise with an explicit reason."""
    if declared_rate is not None:
        try:
            beta = float(declared_rate)
        except (TypeError, ValueError) as exc:
            raise KineticsValidationError(
                f"dataset '{dataset_key}': declared heating rate is not numeric."
            ) from exc
        if not math.isfinite(beta) or beta <= 0.0:
            raise KineticsValidationError(
                f"dataset '{dataset_key}': declared heating rate must be positive."
            )
        return beta, "user"

    metadata = getattr(dataset, "metadata", {}) or {}
    beta, withheld_reason = resolve_beta(
        metadata.get("heating_rate"),
        metadata.get("heating_rate_source"),
    )
    if beta is None:
        raise KineticsValidationError(
            f"dataset '{dataset_key}': no traceable heating rate "
            f"({withheld_reason}); enter a value explicitly."
        )
    source = str(metadata.get("heating_rate_source") or "").strip().lower()
    return float(beta), f"metadata_{source or 'unknown'}"


def _peak_temperature_value(peak: Any) -> float | None:
    value = getattr(peak, "peak_temperature", None)
    if value is None and isinstance(peak, dict):
        value = peak.get("peak_temperature")
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) else None


def _float_array(value: Any) -> np.ndarray:
    """Coerce a stored curve payload to a float ndarray without truth-testing it.

    Saved analysis states hold raw ``numpy.ndarray`` objects; boolean-coercing
    them (``arr or []``) raises "truth value of an array is ambiguous".
    """
    if value is None:
        return np.asarray([], dtype=float)
    return np.asarray(value, dtype=float)


def _resolve_peak_temperature(
    *,
    state: dict[str, Any],
    dataset_key: str,
    data_type: str,
    declared_temp: float | None,
    peak_index: int | None,
    temperature_unit: str = "°C",
) -> tuple[float, str]:
    """Return ``(peak_temperature_c, source_label)`` or raise.

    Saved DSC peaks sit on the dataset's own axis and are converted from
    ``temperature_unit``; a declared value is °C, as the input labels it.
    """
    if declared_temp is not None:
        try:
            temp = float(declared_temp)
        except (TypeError, ValueError) as exc:
            raise KineticsValidationError(
                f"dataset '{dataset_key}': declared peak temperature is not numeric."
            ) from exc
        if not math.isfinite(temp):
            raise KineticsValidationError(
                f"dataset '{dataset_key}': declared peak temperature must be finite."
            )
        return temp, "user"

    if data_type != "DSC":
        raise KineticsValidationError(
            f"dataset '{dataset_key}': peak_temperature is required; there is no "
            "traceable saved peak to reuse."
        )

    dsc_state = state.get(f"dsc_state_{dataset_key}") or {}
    peaks = dsc_state.get("peaks")
    if isinstance(peaks, np.ndarray):
        peaks = peaks.tolist()
    if not isinstance(peaks, list):
        peaks = []
    peak_temperatures = [(idx, _peak_temperature_value(p)) for idx, p in enumerate(peaks)]
    peak_temperatures = [
        (idx, float(_to_celsius(t, temperature_unit))) for idx, t in peak_temperatures if t is not None
    ]

    if peak_index is not None:
        for idx, temp in peak_temperatures:
            if idx == int(peak_index):
                return temp, f"dsc_analysis_peak[{idx}]"
        raise KineticsValidationError(
            f"dataset '{dataset_key}': peak_index {peak_index} is not present in the "
            "saved DSC analysis peaks."
        )
    if len(peak_temperatures) == 1:
        idx, temp = peak_temperatures[0]
        return temp, f"dsc_analysis_peak[{idx}]"
    if len(peak_temperatures) > 1:
        raise KineticsValidationError(
            f"dataset '{dataset_key}': the saved DSC analysis detected "
            f"{len(peak_temperatures)} peaks; enter peak_temperature explicitly or "
            "select peak_index."
        )
    raise KineticsValidationError(
        f"dataset '{dataset_key}': peak_temperature is required; no saved DSC "
        "analysis peak exists to reuse."
    )


def _dsc_corrected_arrays(
    *,
    state: dict[str, Any],
    dataset_key: str,
    dataset: Any,
) -> tuple[np.ndarray, np.ndarray]:
    """Return ``(temperature, corrected_signal)`` from the saved DSC state."""
    dsc_state = state.get(f"dsc_state_{dataset_key}") or {}
    corrected = _float_array(dsc_state.get("corrected"))
    if corrected.size == 0:
        raise KineticsValidationError(
            f"dataset '{dataset_key}': no baseline-corrected DSC signal is stored; "
            "run the DSC analysis (baseline correction) first."
        )
    dataset_temp, _signal = _dataset_temperature_signal(dataset)
    axis_raw = dsc_state.get("axis")
    if axis_raw is None:
        axis_raw = dsc_state.get("temperature")
    state_axis = _to_celsius(_float_array(axis_raw), _temperature_unit(dataset))
    if state_axis.size == corrected.size:
        return state_axis, corrected
    if dataset_temp.size == corrected.size:
        return dataset_temp, corrected
    raise KineticsValidationError(
        f"dataset '{dataset_key}': corrected DSC signal length does not match "
        "any stored temperature axis."
    )


def _detected_dsc_events(temperature: np.ndarray, signal: np.ndarray) -> list[int]:
    """Extremum indices of the events (either sign) in a corrected DSC signal."""
    from scipy.signal import find_peaks

    if signal.size < 5:
        return []
    smoothed, noise = smoothed_event_signal(signal)
    scale = float(np.max(np.abs(smoothed)))
    if scale <= 0.0:
        return []
    prominence = max(0.1 * scale, 5.0 * noise)
    up, _ = find_peaks(smoothed, prominence=prominence)
    down, _ = find_peaks(-smoothed, prominence=prominence)
    accepted: list[tuple[int, int, int]] = []
    for index in sorted((int(i) for i in np.concatenate((up, down))), key=lambda i: -abs(smoothed[i])):
        # Noise bumps on the flank of a larger event belong to it; a noise
        # spike elsewhere has no width once its edges are held to three
        # noise levels.
        if any(lo <= index <= hi for _center, lo, hi in accepted):
            continue
        lo, hi = event_extent(signal, index)
        if hi - lo + 1 >= 5:
            accepted.append((index, lo, hi))
    return sorted(center for center, _lo, _hi in accepted)


def _tga_curves(dataset: Any) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[Any]]:
    """Smoothed mass, DTG and detected steps from the default TGA pipeline."""
    from core.tga_processor import TGAProcessor

    temperature, signal = _dataset_temperature_signal(dataset)
    order = np.argsort(temperature)
    temperature, signal = temperature[order], signal[order]
    metadata = getattr(dataset, "metadata", {}) or {}
    result = TGAProcessor(
        temperature,
        signal,
        initial_mass_mg=metadata.get("sample_mass"),
        signal_unit=(getattr(dataset, "units", {}) or {}).get("signal"),
    ).process()
    return temperature, np.asarray(result.smoothed_signal), np.asarray(result.dtg_signal), list(result.steps)


def _event_window(
    *,
    dataset_key: str,
    temperature: np.ndarray,
    event_signal: np.ndarray,
    candidates: list[tuple[int, str]],
    selection: Any,
    describe: str,
) -> tuple[tuple[float, float], str]:
    """Resolve the event window: declared bounds, the chosen event, or the only one.

    ``candidates`` are ``(center_index, label)`` pairs in the order
    ``peak_index`` refers to.  ``event_signal`` is positive across an event
    for TGA (-DTG) and keeps the event's sign for DSC.
    """
    low = getattr(selection, "event_t_min", None)
    high = getattr(selection, "event_t_max", None)
    if low is not None or high is not None:
        if low is None or high is None:
            raise KineticsValidationError(
                f"dataset '{dataset_key}': declare both event window bounds or neither."
            )
        low, high = float(low), float(high)
        if not (math.isfinite(low) and math.isfinite(high) and high > low):
            raise KineticsValidationError(
                f"dataset '{dataset_key}': the event window must be finite with T max > T min."
            )
        return (low, high), "user"

    peak_index = getattr(selection, "peak_index", None)
    if peak_index is not None:
        if not 0 <= int(peak_index) < len(candidates):
            raise KineticsValidationError(
                f"dataset '{dataset_key}': {describe} index {peak_index} does not exist "
                f"({len(candidates)} detected)."
            )
        center, label = candidates[int(peak_index)]
    elif len(candidates) == 1:
        center, label = candidates[0]
    elif not candidates:
        raise KineticsValidationError(
            f"dataset '{dataset_key}': no {describe} was detected; declare the event window."
        )
    else:
        listed = ", ".join(lbl for _idx, lbl in candidates)
        raise KineticsValidationError(
            f"dataset '{dataset_key}': {len(candidates)} {describe}s detected ({listed}); "
            "conversion must describe one event — declare its window or choose it by index."
        )
    lo, hi = event_extent(event_signal, center)
    return (float(temperature[lo]), float(temperature[hi])), f"auto:{label}"


def _conversion_input(
    *,
    state: dict[str, Any],
    dataset_key: str,
    dataset: Any,
    data_type: str,
    selection: Any = None,
) -> tuple[EventConversion, dict[str, Any]]:
    """Conversion of the one selected event, with how its window was chosen."""
    if data_type == "TGA":
        temperature, mass, dtg, steps = _tga_curves(dataset)
        candidates = [
            (
                int(np.argmin(np.abs(temperature - float(step.dtg_peak_temperature)))),
                f"step at {float(step.dtg_peak_temperature):.1f} C",
            )
            for step in steps
        ]
        window, source = _event_window(
            dataset_key=dataset_key,
            temperature=temperature,
            event_signal=-dtg,
            candidates=candidates,
            selection=selection,
            describe="mass-loss step",
        )
        try:
            conversion = tga_event_conversion(temperature, mass, dtg, window)
        except ValueError as exc:
            raise KineticsValidationError(f"dataset '{dataset_key}': {exc}") from exc
        basis = "tga_smoothed_mass_event"
    else:
        temperature, corrected = _dsc_corrected_arrays(state=state, dataset_key=dataset_key, dataset=dataset)
        order = np.argsort(temperature)
        temperature, corrected = temperature[order], corrected[order]
        candidates = [
            (index, f"event at {float(temperature[index]):.1f} C")
            for index in _detected_dsc_events(temperature, corrected)
        ]
        window, source = _event_window(
            dataset_key=dataset_key,
            temperature=temperature,
            event_signal=corrected,
            candidates=candidates,
            selection=selection,
            describe="DSC event",
        )
        try:
            conversion = dsc_event_conversion(temperature, corrected, window)
        except ValueError as exc:
            raise KineticsValidationError(f"dataset '{dataset_key}': {exc}") from exc
        basis = "dsc_corrected_signal"
    step = float(np.median(np.diff(temperature))) if temperature.size > 1 else 0.0
    truncated = (
        conversion.window[0] <= float(temperature[0]) + step
        or conversion.window[1] >= float(temperature[-1]) - step
    )
    info = {
        "signal_basis": basis,
        "event_window": [round(conversion.window[0], 3), round(conversion.window[1], 3)],
        "event_window_source": source,
        "event_window_truncated": bool(truncated),
    }
    return conversion, info


def _resolve_alpha_grid(request: KineticsRunRequest) -> tuple[list[float], dict[str, float]]:
    alpha_min = request.alpha_min if request.alpha_min is not None else ALPHA_GRID_DEFAULTS[0]
    alpha_max = request.alpha_max if request.alpha_max is not None else ALPHA_GRID_DEFAULTS[1]
    alpha_step = request.alpha_step if request.alpha_step is not None else ALPHA_GRID_DEFAULTS[2]
    alpha_min = float(alpha_min)
    alpha_max = float(alpha_max)
    alpha_step = float(alpha_step)
    if not (math.isfinite(alpha_min) and math.isfinite(alpha_max) and math.isfinite(alpha_step)):
        raise KineticsValidationError("alpha_min, alpha_max, and alpha_step must be finite numbers.")
    if not 0.0 < alpha_min < alpha_max <= 1.0:
        raise KineticsValidationError("alpha_min must be > 0 and smaller than alpha_max (<= 1).")
    if not 0.0 < alpha_step <= (alpha_max - alpha_min):
        raise KineticsValidationError("alpha_step must be positive and no larger than the alpha range.")
    # Emit only on-grid points inside the declared range. The previous
    # ``alpha_max + step/2`` upper bound let np.arange overshoot alpha_max
    # for non-even ranges (e.g. 0.10-0.85 step 0.20 emitted alpha=0.90).
    tol = 1e-9
    values = np.arange(alpha_min, alpha_max + tol, alpha_step)
    values = values[(values >= alpha_min - tol) & (values <= alpha_max + tol)]
    values = np.clip(values, alpha_min, alpha_max)
    if values.size == 0:
        raise KineticsValidationError("the requested alpha grid contains no usable conversion levels.")
    return values.tolist(), {"alpha_min": alpha_min, "alpha_max": alpha_max, "alpha_step": alpha_step}


def _collect_manual_inputs(request: KineticsRunRequest) -> tuple[list[float], list[float], list[dict[str, Any]]]:
    issues: list[str] = []
    rates: list[float] = []
    temps: list[float] = []
    inputs: list[dict[str, Any]] = []
    points = list(request.manual_points or [])
    if len(points) < 2:
        raise KineticsValidationError("Manual Kissinger input requires at least two (rate, Tp) points.")
    for idx, point in enumerate(points):
        try:
            rate = float(point.heating_rate)
        except (TypeError, ValueError):
            issues.append(f"manual point {idx + 1}: heating rate is not numeric.")
            continue
        try:
            temp = float(point.peak_temperature)
        except (TypeError, ValueError):
            issues.append(f"manual point {idx + 1}: peak temperature is not numeric.")
            continue
        if not math.isfinite(rate) or rate <= 0.0:
            issues.append(f"manual point {idx + 1}: heating rate must be positive.")
            continue
        if not math.isfinite(temp):
            issues.append(f"manual point {idx + 1}: peak temperature must be finite.")
            continue
        rates.append(rate)
        temps.append(temp)
        inputs.append(
            {
                "source": "manual_entry",
                "heating_rate": rate,
                "heating_rate_source": "user",
                "peak_temperature": temp,
                "peak_temperature_source": "user",
            }
        )
    if issues:
        raise _blocked(issues)
    if len({round(rate, 6) for rate in rates}) < 2:
        raise KineticsValidationError("Kissinger requires at least two distinct positive heating rates.")
    return rates, temps, inputs


def _collect_dataset_inputs(
    *,
    state: dict[str, Any],
    request: KineticsRunRequest,
    need_peak_temperatures: bool,
) -> tuple[list[str], list[float], list[float] | None, str, list[dict[str, Any]]]:
    """Validate dataset selections and return keys, rates, temps, data_type, inputs."""
    issues: list[str] = []
    selections = list(request.dataset_selections or [])
    if len(selections) < 2:
        raise KineticsValidationError("Select at least two datasets for the kinetic analysis.")

    keys = [str(item.dataset_key) for item in selections]
    if len(set(keys)) != len(keys):
        issues.append("Select each dataset only once.")

    datasets = state.get("datasets") or {}
    resolved: list[tuple[str, Any, str]] = []
    for key in keys:
        dataset = datasets.get(key)
        if dataset is None:
            issues.append(f"Unknown dataset_key: {key}")
            continue
        data_type = str(getattr(dataset, "data_type", "") or "").upper()
        if data_type not in KINETICS_ELIGIBLE_TYPES:
            issues.append(
                f"dataset '{key}': only DSC and TGA datasets are supported "
                f"(got {data_type or 'unknown'})."
            )
            continue
        resolved.append((key, dataset, data_type))
    if issues:
        raise _blocked(issues)

    data_types = {data_type for _key, _dataset, data_type in resolved}
    if len(data_types) != 1:
        raise KineticsValidationError("Kinetics requires datasets of the same analysis type.")
    data_type = data_types.pop()

    rates: list[float] = []
    temps: list[float] = []
    inputs: list[dict[str, Any]] = []
    input_errors: list[str] = []
    for (key, dataset, _dtype), selection in zip(resolved, selections):
        try:
            beta, beta_source = _resolve_heating_rate(
                dataset_key=key,
                dataset=dataset,
                declared_rate=selection.heating_rate,
            )
            entry: dict[str, Any] = {
                "dataset_key": key,
                "data_type": data_type,
                "heating_rate": beta,
                "heating_rate_source": beta_source,
                "temperature_unit_source": _temperature_unit(dataset),
            }
            if need_peak_temperatures:
                temp, temp_source = _resolve_peak_temperature(
                    state=state,
                    dataset_key=key,
                    data_type=data_type,
                    declared_temp=selection.peak_temperature,
                    peak_index=selection.peak_index,
                    temperature_unit=_temperature_unit(dataset),
                )
                entry["peak_temperature"] = temp
                entry["peak_temperature_source"] = temp_source
        except KineticsValidationError as exc:
            input_errors.append(str(exc))
            continue
        if need_peak_temperatures:
            temps.append(entry["peak_temperature"])
        rates.append(beta)
        inputs.append(entry)
    if input_errors:
        raise _blocked(input_errors)
    if len({round(rate, 6) for rate in rates}) < 2:
        raise KineticsValidationError("Heating rates must contain at least two distinct positive values.")
    return keys, rates, (temps if need_peak_temperatures else None), data_type, inputs


def _serialize_record(
    *,
    method_id: str,
    payload: dict[str, Any],
    processing: dict[str, Any],
    provenance: dict[str, Any],
    validation: dict[str, Any],
) -> dict[str, Any]:
    results = payload["results"]
    common = {
        "artifacts": {},
        "processing": processing,
        "provenance": provenance,
        "validation": validation,
        "review": {"commercial_scope": "preview_kinetics"},
        "scientific_context": payload["scientific_context"],
    }
    if method_id == "kissinger":
        return serialize_kissinger_result(results[0], **common)
    if method_id == "ofw":
        return serialize_ofw_results(results, **common)
    if method_id == "kas":
        return serialize_isoconversional_results(
            results, result_id="kas", analysis_type="Kissinger-Akahira-Sunose", **common
        )
    if method_id == "vyazovkin":
        return serialize_isoconversional_results(
            results, result_id="vyazovkin", analysis_type="Vyazovkin", **common
        )
    return serialize_friedman_results(results, **common)


def run_kinetics_workflow(
    *,
    state: dict[str, Any],
    request: KineticsRunRequest,
    app_version: str | None = None,
    analyst_name: str | None = None,
) -> dict[str, Any]:
    """Validate, run, and persist a kinetics result into workspace state.

    Mutates ``state`` (adds the result record and a history event); the
    caller persists the store. Returns the record plus the core payload.

    Raises ``KineticsValidationError`` for prerequisite/validation failures.
    """
    method_id, method_label = _resolve_kinetic_method(request.method)
    input_mode = str(request.input_mode or "datasets").strip().lower()
    confidence_level = (
        float(request.confidence_level)
        if request.confidence_level is not None
        else KINETICS_DEFAULT_CONFIDENCE_LEVEL
    )

    if method_id == "kissinger" and input_mode == "manual":
        rates, temps, inputs = _collect_manual_inputs(request)
        dataset_keys: list[str] = []
        data_type = "manual"
        temperature_data = conversion_data = dalpha_dt_data = None
        alpha_grid: dict[str, float] = {}
        warnings: list[str] = []
        run_kwargs: dict[str, Any] = {
            "heating_rates": rates,
            "peak_temperatures": temps,
            "confidence_level": confidence_level,
        }
    else:
        if input_mode not in {"datasets", "manual"}:
            raise KineticsValidationError(f"Unsupported kinetics input_mode: {request.input_mode}")
        keys, rates, temps, data_type, inputs = _collect_dataset_inputs(
            state=state,
            request=request,
            need_peak_temperatures=(method_id == "kissinger"),
        )
        dataset_keys = keys
        warnings = [
            f"dataset '{entry['dataset_key']}': heating rate is {entry['heating_rate_source']}-declared."
            for entry in inputs
            if entry.get("heating_rate_source") == "user"
        ]
        if method_id == "kissinger":
            run_kwargs = {
                "heating_rates": rates,
                "peak_temperatures": temps,
                "confidence_level": confidence_level,
            }
            temperature_data = conversion_data = dalpha_dt_data = None
            alpha_grid = {}
        else:
            alpha_values, alpha_grid = _resolve_alpha_grid(request)
            temperature_data = []
            conversion_data = []
            dalpha_dt_data = [] if method_id == "friedman" else None
            selection_by_key = {str(item.dataset_key): item for item in request.dataset_selections or []}
            for entry in inputs:
                dataset = state["datasets"][entry["dataset_key"]]
                conversion, info = _conversion_input(
                    state=state,
                    dataset_key=entry["dataset_key"],
                    dataset=dataset,
                    data_type=data_type,
                    selection=selection_by_key.get(entry["dataset_key"]),
                )
                entry.update(info)
                temperature_data.append(conversion.temperature)
                conversion_data.append(conversion.alpha)
                if method_id == "friedman":
                    # dα/dt [min^-1] = dα/dT [1/K] × β [K/min], with dα/dT taken
                    # from the measured signal (DSC: net heat flow / event area;
                    # TGA: -DTG / step mass loss), not by differentiating α.
                    entry["dalpha_dt_derivation"] = "event_rate_signal * heating_rate"
                    dalpha_dt_data.append(conversion.dalpha_dT * float(entry["heating_rate"]))
            run_kwargs = {
                "heating_rates": rates,
                "temperature_data": temperature_data,
                "conversion_data": conversion_data,
                "alpha_values": alpha_values,
                "confidence_level": confidence_level,
            }
            if method_id == "friedman":
                run_kwargs["dalpha_dt_data"] = dalpha_dt_data

    try:
        payload = run_kinetic_analysis(method_id, **run_kwargs)
    except ValueError as exc:
        raise KineticsValidationError(str(exc)) from exc

    results = payload.get("results") or []
    if not results:
        raise KineticsValidationError(
            f"{method_label} produced no fitted points; check the alpha grid and conversion coverage."
        )
    for entry in inputs:
        if entry.get("event_window_truncated"):
            warnings.append(
                f"dataset '{entry['dataset_key']}': the event reaches the end of the measured range "
                "({}–{} °C); its tail may be cut off, which shifts alpha and Ea.".format(*entry["event_window"])
            )
    dependence = (payload.get("summary") or {})
    if dependence.get("ea_alpha_dependence") == "multi_step_likely":
        warnings.append(
            f"Ea varies by {dependence['activation_energy_relative_spread']:.0%} of its mean across "
            "conversion (above the 20% ICTAC guide): a multi-step process is likely, so a single "
            "Ea or a single-step method such as Kissinger does not describe it."
        )

    provenance = build_result_provenance(
        dataset=None,
        dataset_key=None,
        analysis_history=state.get("analysis_history") or [],
        app_version=app_version,
        analyst_name=analyst_name,
        extra={
            "analysis_scope": "preview_kinetics",
            "input_mode": input_mode if method_id == "kissinger" else "datasets",
            "dataset_keys": dataset_keys,
            "data_type": data_type,
            "heating_rate_sources": sorted({entry.get("heating_rate_source", "") for entry in inputs}),
        },
    )
    processing: dict[str, Any] = {
        "method": method_label,
        "kinetics_method": method_id,
        "input_mode": input_mode if method_id == "kissinger" else "datasets",
        "inputs": inputs,
        "confidence_level": confidence_level,
    }
    if alpha_grid:
        processing["alpha_grid"] = alpha_grid
    if method_id == "friedman":
        processing["dalpha_dt_derivation"] = (
            "dalpha/dT from the event signal (DSC: net heat flow / event area; "
            "TGA: -DTG / step mass loss) * heating_rate (min^-1)"
        )
    if method_id != "kissinger":
        processing["conversion_definition"] = (
            "alpha over one event window per dataset: DSC cumulative area of the saved "
            "baseline-corrected signal (no second baseline inside the window); TGA mass drop "
            "between the window edges"
        )
    validation = {
        "status": "warn" if warnings else "pass",
        "warnings": warnings,
        "issues": [],
    }

    record = _serialize_record(
        method_id=method_id,
        payload=payload,
        processing=processing,
        provenance=provenance,
        validation=validation,
    )
    # The per-method serializers persist only a minimal summary; merge the
    # core's aggregate summary so ResultDetail/report consumers see the Ea
    # statistics, CI method/scope, and intercept semantics.
    record["summary"] = {
        **(record.get("summary") or {}),
        **(payload.get("summary") or {}),
    }

    results_map = state.setdefault("results", {})
    result_id = unique_dataset_key(results_map, f"kinetics_{method_id}")
    record["id"] = result_id
    record["metadata"] = {
        "dataset_keys": dataset_keys,
        "data_type": data_type,
        "input_mode": processing["input_mode"],
        "preview_module": True,
    }
    record["report_payload"] = {
        "plots": [
            dict(result.plot_data) for result in results if getattr(result, "plot_data", None)
        ],
        "inputs": inputs,
        "method_id": method_id,
        "method_label": method_label,
    }
    template_entries = get_workflow_templates(record.get("analysis_type"))
    template_entry = template_entries[0] if template_entries else {}
    record["recipe"] = build_result_recipe(
        analysis_type=str(record.get("analysis_type") or method_label),
        processing=processing,
        dataset_identities=[
            identity
            for key in dataset_keys
            if (identity := dataset_content_identity(state.get("datasets", {}).get(key), key))
        ],
        app_version=app_version,
        workflow_template_id=template_entry.get("id"),
        workflow_template_version=template_entry.get("version"),
        workflow_template_label=template_entry.get("label"),
    )
    results_map[result_id] = record

    add_history_event(
        state,
        action="Kinetic Analysis",
        details=(
            f"{method_label} run on {len(inputs)} input(s); result '{result_id}' saved."
        ),
        page="Kinetics",
        result_id=result_id,
    )

    return {
        "result_id": result_id,
        "record": record,
        "method_id": method_id,
        "method_label": method_label,
        "analysis_type": record.get("analysis_type"),
        "payload": payload,
        "validation": validation,
        "provenance": provenance,
    }
