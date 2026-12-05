"""Spectral matching range, spectral/thermal smoothing and peak thresholds.

Failure modes covered (each seen on main before the fix):
- np.interp extends a reference's end values across the query, so a
  reference measured only at 1000-1800 cm-1 scored 0.80 ("medium") against
  a 500-800 cm-1 scan with no peak in common;
- spectral smoothing ran a moving average whatever method was chosen:
  Savitzky-Golay flattened a peak to 0.45 of its SG height, and Gaussian
  sigma 0.5 and 5 gave the same curve;
- the thermal moving average padded with zeros, so a flat 100 % TGA trace
  dropped toward 0 at both ends and read as a mass-loss step;
- a peak below the configured prominence was accepted under the lower
  scale-adjusted threshold without saying so.
"""

from __future__ import annotations

import numpy as np
import pytest
from scipy.ndimage import gaussian_filter1d
from scipy.signal import savgol_filter

from core.batch_runner import _apply_spectral_smoothing, _detect_spectral_peaks, _rank_spectral_matches
from core.preprocessing import smooth_signal

PEAK_CONFIG = {"prominence": 0.035, "min_distance": 5, "max_peaks": 14}


def _bands(axis, centers, width=8.0):
    return sum(np.exp(-0.5 * ((axis - c) / width) ** 2) for c in centers)


def _rank(axis, query, references):
    query = query / np.linalg.norm(query)
    observed, _, _ = _detect_spectral_peaks(axis, query, PEAK_CONFIG)
    return _rank_spectral_matches(
        axis=axis,
        query_signal=query,
        observed_peaks=observed,
        references=references,
        matching_config={"metric": "cosine", "top_n": 3, "minimum_score": 0.45},
        peak_config=PEAK_CONFIG,
    )


def _reference(candidate_id, axis, signal):
    return {"candidate_id": candidate_id, "candidate_name": candidate_id, "axis": axis, "signal": signal}


def test_reference_outside_the_scan_range_does_not_match():
    axis = np.arange(500.0, 800.0, 1.0)
    query = 0.05 + _bands(axis, (560.0, 690.0))
    ref_axis = np.arange(1000.0, 1800.0, 1.0)
    ranked = _rank(axis, query, [_reference("elsewhere", ref_axis, 0.05 + _bands(ref_axis, (1100.0, 1600.0)))])
    assert ranked == []


def test_reference_covering_part_of_the_scan_is_scored_for_that_part_only():
    axis = np.arange(500.0, 800.0, 1.0)
    query = 0.05 + _bands(axis, (560.0, 690.0))
    full_axis = np.arange(400.0, 900.0, 1.0)
    half_axis = np.arange(650.0, 900.0, 1.0)
    ranked = _rank(
        axis,
        query,
        [
            _reference("full", full_axis, 0.05 + _bands(full_axis, (560.0, 690.0))),
            _reference("half", half_axis, 0.05 + _bands(half_axis, (560.0, 690.0))),
        ],
    )
    scores = {row["candidate_id"]: row for row in ranked}
    assert scores["full"]["normalized_score"] == pytest.approx(1.0, abs=1e-3)
    assert scores["full"]["evidence"]["axis_coverage"] == pytest.approx(1.0)
    assert scores["half"]["evidence"]["axis_coverage"] == pytest.approx(149.0 / 299.0, abs=1e-3)
    assert scores["half"]["normalized_score"] <= scores["half"]["evidence"]["axis_coverage"] + 1e-6


def test_spectral_smoothing_runs_the_chosen_method():
    rng = np.random.default_rng(0)
    axis = np.arange(0.0, 400.0, 1.0)
    signal = np.exp(-0.5 * ((axis - 200.0) / 3.0) ** 2) + rng.normal(0.0, 0.01, axis.size)

    sg = _apply_spectral_smoothing(signal, {"method": "savgol", "window_length": 11, "polyorder": 3})
    assert np.allclose(sg, savgol_filter(signal, 11, 3, mode="interp"))
    moving = _apply_spectral_smoothing(signal, {"method": "moving_average", "window_length": 11})
    assert sg.max() > moving.max() + 0.2

    narrow = _apply_spectral_smoothing(signal, {"method": "gaussian", "sigma": 0.5})
    wide = _apply_spectral_smoothing(signal, {"method": "gaussian", "sigma": 5.0})
    assert np.allclose(wide, gaussian_filter1d(signal, 5.0, mode="nearest"))
    assert narrow.max() > wide.max() + 0.3


@pytest.mark.parametrize("key", ["window", "window_length"])
def test_thermal_moving_average_keeps_a_flat_trace_flat(key):
    flat = np.full(500, 100.0)
    assert np.allclose(smooth_signal(flat, method="moving_average", **{key: 51}), 100.0)
    ramp = np.linspace(0.0, 10.0, 500)
    smoothed = smooth_signal(ramp, method="moving_average", **{key: 51})
    assert smoothed.shape == ramp.shape
    assert np.allclose(smoothed[30:-30], ramp[30:-30])


def test_window_length_reaches_the_thermal_moving_average():
    step = np.r_[np.zeros(100), np.ones(100)]
    narrow = smooth_signal(step, method="moving_average", window_length=3)
    wide = smooth_signal(step, method="moving_average", window_length=41)
    assert np.count_nonzero((narrow > 0.01) & (narrow < 0.99)) < np.count_nonzero((wide > 0.01) & (wide < 0.99))


def test_peak_below_the_configured_prominence_is_reported():
    axis = np.arange(0.0, 300.0, 1.0)
    signal = 1.0 * np.exp(-0.5 * ((axis - 80.0) / 4.0) ** 2) + 0.6 * np.exp(-0.5 * ((axis - 200.0) / 4.0) ** 2)
    peaks, relaxed, reason = _detect_spectral_peaks(axis, signal, {"prominence": 1.0, "min_distance": 5})
    assert [round(p["position"]) for p in peaks] == [80, 200]
    assert relaxed is True
    assert "below the configured prominence (1)" in reason

    peaks, relaxed, reason = _detect_spectral_peaks(axis, signal, {"prominence": 0.5, "min_distance": 5})
    assert len(peaks) == 2 and relaxed is False and reason == ""
