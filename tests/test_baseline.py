"""Regression tests for core.baseline.

Rubberband failure modes covered:
- the line runs over an upward peak and erases it (it interpolated through
  every convex-hull vertex, upper hull included);
- the baseline rises above the signal;
- an unsorted axis scrambles the returned baseline.
"""

import numpy as np
import pytest

from core.baseline import correct_baseline


def _peak(t, center, area, sigma):
    return area / (sigma * np.sqrt(2.0 * np.pi)) * np.exp(-0.5 * ((t - center) / sigma) ** 2)


T = np.linspace(30.0, 250.0, 2201)
SIGNAL = 0.2 + 0.002 * (T - 30.0) + _peak(T, 150.0, 20.0, 3.0)


def test_rubberband_keeps_upward_peak_area():
    corrected, _ = correct_baseline(T, SIGNAL, method="rubberband")
    window = (T > 130.0) & (T < 170.0)
    assert np.trapezoid(corrected[window], T[window]) == pytest.approx(20.0, rel=0.01)


def test_rubberband_never_exceeds_signal():
    _, baseline = correct_baseline(T, SIGNAL, method="rubberband")
    assert np.all(baseline <= SIGNAL + 1e-12)


def test_rubberband_on_unsorted_axis_matches_sorted():
    order = np.random.default_rng(0).permutation(T.size)
    _, sorted_bl = correct_baseline(T, SIGNAL, method="rubberband")
    _, shuffled_bl = correct_baseline(T[order], SIGNAL[order], method="rubberband")
    np.testing.assert_allclose(shuffled_bl, sorted_bl[order], atol=1e-12)


def test_default_baseline_on_noise_free_curve_keeps_the_peak():
    """Regression: on noise-free data with exactly flat stretches the
    std_distribution noise estimate is zero, nothing is classified as a peak
    and the baseline traced the signal, erasing the event."""
    t = np.arange(40.0, 220.5, 0.5)
    signal = _peak(t, 130.0, -4.0, 7.0)
    corrected, _ = correct_baseline(t, signal)
    assert np.trapezoid(corrected, t) == pytest.approx(-4.0, rel=0.01)
