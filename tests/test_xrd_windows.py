"""Physical-width preprocessing windows and how overrides interact with them.

Failure modes covered:
- XRD windows set in points meant a different physical width at every step
  size; a 31-point rolling minimum is 0.62 degrees at a 0.02 degree step,
  narrower than the base of a broad (nanocrystalline) peak, so the baseline
  climbed into the peak and cut its height;
- template defaults merge under an override, so a physical-width default
  (XRD ``window_deg``, TGA ``window_celsius``) outranked a point count the
  override set explicitly — a pre-v2 XRD payload or a TGA run with the
  degC field cleared silently lost its point window.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from core.batch_runner import (
    _apply_xrd_smoothing,
    _estimate_xrd_baseline,
    _template_defaults,
    execute_batch_template,
    resolve_xrd_degree_windows,
)
from core.data_io import ThermalDataset
from tests.test_batch_runner import _make_xrd_dataset


def _xrd_configs():
    defaults = _template_defaults("XRD", "xrd.general")
    return dict(defaults["smoothing"]), dict(defaults["baseline"]), dict(defaults["peak_detection"])


@pytest.mark.parametrize("step", [0.01, 0.05])
def test_degree_windows_keep_their_width_at_any_step(step):
    axis = np.arange(10.0, 80.0, step)
    smoothing, baseline, peaks = _xrd_configs()
    resolve_xrd_degree_windows(axis, smoothing, baseline, peaks)

    assert smoothing["window_length"] * step == pytest.approx(smoothing["window_deg"], abs=1.5 * step)
    assert baseline["window_length"] * step == pytest.approx(baseline["window_deg"], abs=1.5 * step)
    assert peaks["distance"] * step == pytest.approx(peaks["distance_deg"], abs=1.5 * step)


def test_baseline_does_not_eat_into_broad_peaks():
    step = 0.02
    axis = np.arange(10.0, 80.0, step)
    heights = {30.0: 1000.0, 45.0: 600.0, 62.0: 350.0}
    fwhm = 0.8
    peaks_signal = sum(
        h * (0.5 * np.exp(-4 * np.log(2) * ((axis - c) / fwhm) ** 2) + 0.5 / (1 + 4 * ((axis - c) / fwhm) ** 2))
        for c, h in heights.items()
    )
    signal = 200.0 + 2.0 * (axis - 10.0) + peaks_signal

    smoothing, baseline, peaks = _xrd_configs()
    resolve_xrd_degree_windows(axis, smoothing, baseline, peaks)
    smoothed = _apply_xrd_smoothing(signal, smoothing)
    corrected = smoothed - _estimate_xrd_baseline(smoothed, baseline)

    for center, height in heights.items():
        index = int(np.argmin(np.abs(axis - center)))
        assert corrected[index] == pytest.approx(height, rel=0.06)


def test_xrd_point_override_is_not_overruled_by_degree_default():
    outcome = execute_batch_template(
        dataset_key="xrd_points",
        dataset=_make_xrd_dataset(),
        analysis_type="XRD",
        workflow_template_id="xrd.general",
        existing_processing={
            "signal_pipeline": {"smoothing": {"method": "savgol", "window_length": 21, "polyorder": 3}}
        },
    )
    smoothing = outcome["record"]["processing"]["signal_pipeline"]["smoothing"]
    assert outcome["status"] == "saved"
    assert smoothing["window_length"] == 21
    assert "window_deg" not in smoothing


def test_tga_point_override_is_not_overruled_by_degc_default():
    t = np.linspace(30.0, 800.0, 1541)
    mass = 100.0 - 30.0 / (1.0 + np.exp(-(t - 300.0) / 8.0))
    dataset = ThermalDataset(
        data=pd.DataFrame({"temperature": t, "signal": mass}),
        metadata={"sample_name": "PointsTGA", "sample_mass": 10.0, "display_name": "Points TGA"},
        data_type="TGA",
        units={"temperature": "degC", "signal": "%"},
        original_columns={"temperature": "temperature", "signal": "signal"},
        file_path="",
    )
    outcome = execute_batch_template(
        dataset_key="tga_points",
        dataset=dataset,
        analysis_type="TGA",
        workflow_template_id="tga.general",
        existing_processing={
            "signal_pipeline": {"smoothing": {"method": "savgol", "window_length": 21, "polyorder": 3}}
        },
    )
    smooth_step = next(
        s for s in outcome["state"]["tga_result"].metadata["steps"] if s["step"] == "smooth"
    )
    assert outcome["status"] == "saved"
    assert "window_celsius" not in smooth_step
    assert outcome["record"]["processing"]["signal_pipeline"]["smoothing"].get("window_celsius") is None


def _d_spacing_dataset(wavelength):
    d = np.arange(2.0, 5.0, 0.002)
    signal = 50.0 + sum(h * np.exp(-0.5 * ((d - c) / 0.008) ** 2) for c, h in ((3.00, 500.0), (3.10, 400.0)))
    metadata = {
        "xrd_axis_role": "d_spacing",
        "xrd_axis_unit": "angstrom",
        "display_name": "d-spacing scan",
        "source_data_hash": f"d-spacing-{wavelength}",
    }
    if wavelength is not None:
        metadata["xrd_wavelength_angstrom"] = wavelength
    return ThermalDataset(
        data=pd.DataFrame({"temperature": d, "signal": signal}),
        metadata=metadata,
        data_type="XRD",
        units={"temperature": "angstrom", "signal": "counts"},
        original_columns={"temperature": "d", "signal": "intensity"},
    )


@pytest.mark.parametrize("wavelength", [1.5406, None])
def test_degree_windows_are_not_read_as_angstrom_on_a_d_spacing_axis(wavelength):
    # 0.2 degrees taken as 0.2 angstrom smoothed 3.00 and 3.10 A into one
    # peak at 3.044 A and raised a false one at 3.71 A.
    outcome = execute_batch_template(
        dataset_key="xrd_d",
        dataset=_d_spacing_dataset(wavelength),
        analysis_type="XRD",
        workflow_template_id="xrd.general",
    )
    evidence = outcome["record"]["rows"][0]["evidence"]
    assert evidence["matched_peak_pairs"] == []  # no library phase near 3 A
    observed = sorted(evidence["unmatched_observed_peaks"], key=lambda peak: -peak["intensity"])
    assert sorted(round(peak["d_spacing"], 2) for peak in observed[:2]) == [3.00, 3.10]
    assert all(peak["intensity"] < 0.02 * observed[0]["intensity"] for peak in observed[2:])
    smoothing = outcome["record"]["processing"]["signal_pipeline"]["smoothing"]
    if wavelength is None:
        assert smoothing["degree_windows_skipped"] == "d_spacing_axis_without_wavelength"
    else:
        assert smoothing["degree_window_axis"] == "two_theta_from_d_spacing"
