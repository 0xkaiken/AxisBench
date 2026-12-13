"""Small independent checks of interpolation boundaries and unsafe subtraction."""

from dataclasses import replace

import pytest

from core.signal_comparison import ComparisonError, Curve, align_curves


def test_descending_spectrum_uses_only_measured_reference_positions_inside_overlap():
    flat = Curve("blank", "FTIR", [500, 450, 400, 350], [10] * 4, "cm^-1", "%T", "wavenumber", "transmittance")
    scan = replace(flat, key="sample", x=[370, 430, 490], y=[4, 10, 16], x_unit="cm-1")
    aligned = align_curves([scan, flat], "blank")
    assert aligned.x.tolist() == [450, 400]
    assert aligned.differences.tolist() == [[2, -3]]
    assert aligned.metrics()[0]["at"] == 400
    assert aligned.sd.tolist() == pytest.approx([1.41421356, 2.12132034])
    # Reversing reference changes both the sign and which positions were sampled.
    reverse = align_curves([flat, scan], "sample")
    assert reverse.x.tolist() == [370, 430, 490]
    assert reverse.differences.tolist() == [[6, 0, -6]]
    assert reverse.metrics()[0]["r"] is None
    with pytest.raises(ComparisonError, match="overlap"):
        align_curves([flat, scan], "sample", lower=450)


@pytest.mark.parametrize("change,reason", [
    ({"x": [20, 40, 35]}, "axis"), ({"x": [20, 20, 30]}, "axis"),
    ({"y": [5, None, 9]}, "samples"), ({"x": [50, 60, 70]}, "overlap"),
    ({"y_unit": "mW/mg"}, "unit"), ({"x_unit": "K"}, "unit"),
    ({"convention": "unknown"}, "polarity"), ({"basis": "corrected"}, "basis"),
])
def test_incompatible_thermal_runs_do_not_produce_differences(change, reason):
    run = Curve("one", "DSC", [20, 30, 40], [1, 2, 3], "\u00b0C", "mW", "temperature", "heat_flow", convention="exo_up")
    with pytest.raises(ComparisonError, match=reason):
        align_curves([run, replace(run, key="two", **change)], "one")


def test_constant_offset_keeps_a_finite_rmse_when_the_sum_of_squares_overflows():
    blank = Curve("zero", "RAMAN", [520, 521, 522], [0] * 3, "cm^-1", "a.u.", "raman_shift", "intensity")
    shifted = replace(blank, key="offset", y=[1e154] * 3)
    assert align_curves([blank, shifted], "zero").metrics()[0]["rmse"] == pytest.approx(1e154)
    with pytest.raises(ComparisonError, match="samples"):
        align_curves([blank, replace(shifted, y=[1e308] * 3)], "zero")


def test_matching_angle_grids_do_not_substitute_for_a_valid_common_wavelength():
    run = Curve("A", "XRD", [20, 21, 22], [10, 50, 10], "deg", "counts", "two_theta", "intensity", wavelength=1.5406)
    second = replace(run, key="B", wavelength=1.789)
    with pytest.raises(ComparisonError, match="wavelength"):
        align_curves([run, second], "A")
    unknown = replace(run, wavelength=float("inf"))
    with pytest.raises(ComparisonError, match="wavelength"):
        align_curves([unknown, replace(unknown, key="B")], "A")
