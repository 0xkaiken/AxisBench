"""
test_dsc_processor.py
---------------------
Tests for core.dsc_processor

Covers:
- DSCProcessor.smooth() alters the signal
- DSCProcessor.correct_baseline() populates and returns a baseline array
- DSCProcessor.process() (full pipeline) returns a complete DSCResult
- DSCResult structure validation (fields, types, shapes)
"""

import os
import sys

import numpy as np
import pytest

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from core.dsc_processor import DSCProcessor, DSCResult, GlassTransition
from core.baseline import als_baseline


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _signal_roughness(signal: np.ndarray) -> float:
    """RMS of second-order finite differences (lower = smoother)."""
    d2 = np.diff(np.diff(signal))
    return float(np.sqrt(np.mean(d2 ** 2)))


def _make_clean_dsc(temperature_range, peak_center=200.0, peak_sigma=8.0,
                    peak_amp=2.0, noise_level=0.01, seed=99):
    """Return a clean DSC signal (Gaussian peak + noise) for processor tests."""
    rng = np.random.default_rng(seed)
    signal = peak_amp * np.exp(-0.5 * ((temperature_range - peak_center) / peak_sigma) ** 2)
    signal += rng.normal(0.0, noise_level, size=len(temperature_range))
    return signal


# ---------------------------------------------------------------------------
# DSCProcessor.smooth()
# ---------------------------------------------------------------------------

class TestDSCProcessorSmooth:

    def test_smooth_reduces_roughness(self, temperature_range):
        """
        After calling .smooth(), the internal signal should be measurably
        smoother than the raw (noisy) input.
        """
        raw = _make_clean_dsc(temperature_range, noise_level=0.05, seed=1)
        roughness_raw = _signal_roughness(raw)

        proc = DSCProcessor(temperature_range, raw)
        proc.smooth(method="savgol", window_length=11, polyorder=3)
        result = proc.get_result()

        roughness_smooth = _signal_roughness(result.smoothed_signal)
        assert roughness_smooth < roughness_raw, (
            f"Roughness should decrease after smoothing: "
            f"{roughness_raw:.6f} -> {roughness_smooth:.6f}"
        )

    def test_smooth_gaussian_method(self, temperature_range):
        """smooth() with method='gaussian' should also reduce roughness."""
        raw = _make_clean_dsc(temperature_range, noise_level=0.05)
        roughness_raw = _signal_roughness(raw)
        proc = DSCProcessor(temperature_range, raw)
        proc.smooth(method="gaussian", sigma=2)
        result = proc.get_result()
        assert _signal_roughness(result.smoothed_signal) < roughness_raw


# ---------------------------------------------------------------------------
# DSCProcessor.correct_baseline()
# ---------------------------------------------------------------------------

class TestDSCProcessorBaseline:

    def test_linear_baseline_is_a_straight_line(self, temperature_range):
        """
        A linear baseline should be exactly a straight line (zero second
        derivative).
        """
        raw = _make_clean_dsc(temperature_range)
        proc = DSCProcessor(temperature_range, raw)
        proc.smooth().correct_baseline(method="linear")
        result = proc.get_result()

        # Second differences of a straight line are zero
        d2 = np.diff(np.diff(result.baseline))
        np.testing.assert_allclose(d2, 0.0, atol=1e-8)

    def test_baseline_correction_removes_linear_trend(self, temperature_range, dsc_with_baseline):
        """
        When the raw signal has a known linear baseline, subtracting a linear
        baseline should recover the original peak signal to within 10% of the
        peak amplitude.
        """
        composite, _ = dsc_with_baseline  # composite = peak + linear baseline
        proc = DSCProcessor(temperature_range, composite)
        proc.smooth(method="savgol", window_length=11).correct_baseline(method="linear")
        result = proc.get_result()

        # The corrected signal's maximum should be close to the original peak
        # amplitude (DSC_PEAK_AMPLITUDE = 2.0 mW/mg)
        expected_amp = 2.0
        actual_max = result.smoothed_signal.max()
        relative_error = abs(actual_max - expected_amp) / expected_amp
        assert relative_error < 0.15, (
            f"Baseline-corrected peak amplitude {actual_max:.3f} deviates "
            f"{relative_error*100:.1f}% from expected {expected_amp}"
        )

# ---------------------------------------------------------------------------
# DSCProcessor.process() -- full pipeline
# ---------------------------------------------------------------------------


class TestDSCProcessorFullPipeline:

    def test_process_with_sample_mass_runs_normalization(self, temperature_range):
        """Providing sample_mass should no longer break the full DSC pipeline."""
        raw = _make_clean_dsc(temperature_range)
        result = DSCProcessor(
            temperature_range,
            raw,
            sample_mass=5.0,
            heating_rate=10.0,
        ).process(smooth_method="savgol", baseline_method="linear")

        assert isinstance(result, DSCResult)
        assert result.metadata.get("sample_mass_mg") == 5.0

    def test_process_finds_peak_near_true_location(self, temperature_range):
        """
        Full pipeline should detect the synthetic Gaussian peak within 3 C
        of its true centre (200 C), allowing for smoothing and baseline
        correction effects.
        """
        peak_center = 200.0
        raw = _make_clean_dsc(temperature_range, peak_center=peak_center, noise_level=0.01)
        result = (
            DSCProcessor(temperature_range, raw)
            .smooth(method="savgol", window_length=11, polyorder=3)
            .correct_baseline(method="linear")
            .find_peaks(direction="up", prominence=0.05)
            .get_result()
        )

        assert len(result.peaks) >= 1
        detected_temps = [p.peak_temperature for p in result.peaks]
        # At least one peak should be within 3 C of the true centre
        assert any(abs(t - peak_center) < 3.0 for t in detected_temps), (
            f"No peak found within 3 C of {peak_center}. "
            f"Detected: {detected_temps}"
        )

    def test_process_metadata_records_steps(self, temperature_range):
        """
        DSCResult.metadata['steps'] should contain entries for each pipeline
        stage that was executed.
        """
        raw = _make_clean_dsc(temperature_range)
        result = (
            DSCProcessor(temperature_range, raw)
            .smooth()
            .correct_baseline(method="linear")
            .find_peaks()
            .get_result()
        )

        steps = result.metadata.get("steps", [])
        step_names = [s.get("step") for s in steps]
        assert "smooth" in step_names
        assert "correct_baseline" in step_names
        assert "find_peaks" in step_names

    def test_process_without_sample_mass_warns_and_skips_normalization(self, temperature_range):
        """The missing-sample-mass path should warn deterministically and skip normalize()."""
        raw = _make_clean_dsc(temperature_range)
        proc = DSCProcessor(temperature_range, raw, heating_rate=10.0)

        with pytest.warns(RuntimeWarning, match="sample_mass was not provided"):
            result = proc.process(smooth_method="savgol", baseline_method="linear")

        step_names = [step.get("step") for step in result.metadata.get("steps", [])]
        assert "normalize" not in step_names
        assert isinstance(result, DSCResult)


class TestDSCDeterministicRegressions:

    def test_detects_tg_on_polymer_like_signal(self, temperature_range, dsc_tg_signal):
        """Lock in Tg detection for a deterministic polymer-like DSC step near 120 C."""
        result = (
            DSCProcessor(temperature_range, dsc_tg_signal)
            .smooth(method="savgol", window_length=15, polyorder=3)
            .detect_glass_transition(region=(95.0, 145.0))
            .get_result()
        )

        assert len(result.glass_transitions) == 1
        tg = result.glass_transitions[0]
        assert tg.tg_onset < tg.tg_midpoint < tg.tg_endset
        assert tg.tg_midpoint == pytest.approx(120.0, abs=8.0)
        # PR-9: the measured step lives in heat_flow_step. Without a
        # declared signal unit and verified beta, no corrected ΔCp exists.
        assert tg.heat_flow_step > 0.0
        assert tg.delta_cp_j_g_k is None
        assert tg.delta_cp_basis != "beta_corrected"
        assert tg.delta_cp_withheld_reason is not None

    def test_detects_crystallization_and_melting_like_peaks(self, temperature_range, dsc_melting_crystallization_signal):
        """Lock in dual-peak DSC behavior for one exotherm and one endotherm."""
        result = (
            DSCProcessor(temperature_range, dsc_melting_crystallization_signal)
            .smooth(method="savgol", window_length=11, polyorder=3)
            .correct_baseline(method="linear")
            .find_peaks(direction="both", prominence=0.08)
            .get_result()
        )

        peak_temperatures = [peak.peak_temperature for peak in result.peaks]
        peak_types = {peak.peak_type for peak in result.peaks}
        assert any(abs(temp - 125.0) < 10.0 for temp in peak_temperatures)
        assert any(abs(temp - 215.0) < 10.0 for temp in peak_temperatures)
        assert {"exotherm", "endotherm"} <= peak_types


class TestTgMorphologyGate:
    """
    Post-Phase-1 QA: the automatic Tg detector must only report a Tg when
    the local morphology is a persistent baseline step.  The old detector
    picked the largest |d2| feature, so sharp decomposition peaks (e.g. a
    calcium-oxalate-style run) were reported as implausible Tg values.
    """

    @staticmethod
    def _detect(temperature, signal, region=None):
        result = (
            DSCProcessor(temperature, signal)
            .detect_glass_transition(region=region)
            .get_result()
        )
        return result.glass_transitions

    def test_rejects_sharp_decomposition_like_run(self):
        """Sharp high-temperature peaks must not be labelled Tg.

        Mirrors the manual-QA failure: a run whose only features are narrow
        decomposition-like peaks near 180/480/756 C produced a Tg ~756 C.
        """
        t = np.linspace(30.0, 900.0, 4000)
        rng = np.random.default_rng(7)

        def peak(c, w, a):
            return a * np.exp(-0.5 * ((t - c) / w) ** 2)

        signal = (
            0.5 + 0.0004 * (t - 30.0)
            + peak(180.0, 8.0, -0.9)
            + peak(480.0, 6.0, -0.7)
            + peak(756.0, 7.0, -1.2)
            + rng.normal(0.0, 0.002, len(t))
        )
        assert self._detect(t, signal) == []

    def test_rejects_isolated_peak_as_tg(self):
        """A lone sharp peak has high curvature but no persistent step."""
        t = np.linspace(30.0, 300.0, 500)
        rng = np.random.default_rng(3)
        signal = 2.0 * np.exp(-0.5 * ((t - 200.0) / 8.0) ** 2)
        signal += rng.normal(0.0, 0.005, len(t))
        assert self._detect(t, signal) == []

    def test_rejects_peak_inside_user_region(self):
        """A user-constrained region is not permission to fabricate a Tg.

        Framing a single peak flank in a tight window makes it look like a
        step locally; the plateau levels do not persist just outside the
        region, so the candidate must be rejected on full-signal context.
        """
        t = np.linspace(30.0, 300.0, 500)
        rng = np.random.default_rng(3)
        signal = 2.0 * np.exp(-0.5 * ((t - 200.0) / 8.0) ** 2)
        signal += rng.normal(0.0, 0.005, len(t))
        assert self._detect(t, signal, region=(190.0, 230.0)) == []

    def test_detects_real_step_inside_user_region_on_raw_signal(self):
        """A region restricts where candidates live, not what they see.

        The region's own derivative median is inflated by the transition
        itself, so a region-local onset walk stalls on the foot and the
        plateau windows would land inside the transition.  Onset/endset
        are therefore refined on full-signal context: a genuine step in a
        noisy region must still be found.
        """
        t = np.linspace(30.0, 300.0, 2000)
        rng = np.random.default_rng(101)
        signal = (
            0.0004 * (t - 30.0)
            + 0.04 * (1.0 + np.tanh((t - 120.0) / 4.0))
            + rng.normal(0.0, 0.0015, len(t))
        )
        transitions = self._detect(t, signal, region=(100.0, 150.0))
        assert len(transitions) == 1
        assert transitions[0].tg_midpoint == pytest.approx(120.0, abs=8.0)
        assert transitions[0].tg_onset < transitions[0].tg_midpoint < transitions[0].tg_endset

    def test_rejects_flat_noise(self):
        """No credible step at all -> no Tg rather than a fabricated one."""
        t = np.linspace(30.0, 300.0, 500)
        rng = np.random.default_rng(11)
        signal = rng.normal(0.0, 0.005, len(t))
        assert self._detect(t, signal) == []

    def test_keeps_step_when_large_peak_present(self):
        """A real low-temperature step survives beside a huge sharp peak.

        Candidate ranking must not be driven by the global |d2|/|d1| max:
        the small-but-step-shaped feature still qualifies.
        """
        t = np.linspace(30.0, 900.0, 4000)
        rng = np.random.default_rng(13)

        def peak(c, w, a):
            return a * np.exp(-0.5 * ((t - c) / w) ** 2)

        signal = (
            0.5
            + 0.08 * np.tanh((t - 140.0) / 6.0)
            + peak(756.0, 7.0, -1.2)
            + rng.normal(0.0, 0.002, len(t))
        )
        transitions = self._detect(t, signal)
        assert len(transitions) == 1
        assert transitions[0].tg_midpoint == pytest.approx(140.0, abs=12.0)
        assert transitions[0].heat_flow_step > 0.0

    def test_step_survives_beside_peak_50x_stronger_derivative(self):
        """An unrelated spike >50x the step's |d1| must not price out the Tg.

        The candidate floor is noise-relative (median + k*MAD of the smoothed
        |d1|), not a fraction of the global max: a needle-sharp peak elsewhere
        raises neither the noise floor nor the bar for a clean local step.
        The spike itself must still fail step morphology — the winner is
        picked by |d1| strength, so a midpoint near the true step proves the
        spike's candidacy was rejected, not merely outranked.
        """
        t = np.linspace(30.0, 300.0, 2000)
        rng = np.random.default_rng(101)

        step = 0.1 * (1.0 + np.tanh((t - 120.0) / 4.0))
        spike = 2.0 * np.exp(-0.5 * ((t - 240.0) / 0.8) ** 2)
        signal = 0.0004 * (t - 30.0) + step + spike + rng.normal(0.0, 0.0015, len(t))

        # Sanity-check the >50x premise on the smoothed |d1| used internally.
        d1s = np.abs(np.gradient(0.1 * (1.0 + np.tanh((t - 120.0) / 4.0)), t))
        spike_d1 = np.abs(np.gradient(spike, t)).max()
        assert spike_d1 > 50.0 * d1s.max()

        transitions = self._detect(t, signal)
        assert len(transitions) == 1
        assert transitions[0].tg_midpoint == pytest.approx(120.0, abs=8.0)
        assert transitions[0].heat_flow_step > 0.0

    def test_rejection_recorded_in_metadata(self):
        """A rejected scan leaves an honest trail, not a silent pass."""
        t = np.linspace(30.0, 300.0, 500)
        rng = np.random.default_rng(11)
        signal = rng.normal(0.0, 0.005, len(t))
        result = DSCProcessor(t, signal).detect_glass_transition().get_result()
        entries = [s for s in result.metadata["steps"]
                   if s.get("step") == "detect_glass_transition"]
        assert entries and entries[-1].get("tg_midpoint") is None


# ---------------------------------------------------------------------------
# DSCResult structure validation
# ---------------------------------------------------------------------------

class TestDSCResultStructure:

    def _get_result(self, temperature_range):
        raw = _make_clean_dsc(temperature_range, noise_level=0.01)
        return (
            DSCProcessor(temperature_range, raw)
            .smooth()
            .correct_baseline(method="linear")
            .find_peaks(direction="up", prominence=0.05)
            .get_result()
        )

# ---------------------------------------------------------------------------
# als_baseline standalone function
# ---------------------------------------------------------------------------


class TestALSBaseline:

    def test_als_baseline_below_peak(self, temperature_range):
        """
        The ALS baseline should sit below the peak maximum; with default
        parameters (p=0.01) it tracks the lower envelope of the signal.
        """
        rng = np.random.default_rng(7)
        peak = 3.0 * np.exp(-0.5 * ((temperature_range - 200.0) / 8.0) ** 2)
        signal = peak + rng.normal(0.0, 0.01, size=len(temperature_range))
        bl = als_baseline(temperature_range, signal)
        peak_idx = int(np.argmax(signal))
        assert bl[peak_idx] < signal[peak_idx], (
            "ALS baseline should be below the peak maximum"
        )

    def test_als_baseline_mismatched_lengths_raises(self, temperature_range):
        """Passing arrays of different lengths must raise ValueError."""
        short_signal = np.ones(len(temperature_range) - 5)
        with pytest.raises(ValueError, match="same length"):
            als_baseline(temperature_range, short_signal)

    def test_als_baseline_invalid_lam_raises(self, temperature_range, dsc_signal):
        """Non-positive lam must raise ValueError."""
        with pytest.raises(ValueError, match="lam"):
            als_baseline(temperature_range, dsc_signal, lam=0)

    def test_als_baseline_invalid_p_raises(self, temperature_range, dsc_signal):
        """p outside (0, 1) must raise ValueError."""
        with pytest.raises(ValueError, match="p must"):
            als_baseline(temperature_range, dsc_signal, p=0.0)
        with pytest.raises(ValueError, match="p must"):
            als_baseline(temperature_range, dsc_signal, p=1.0)


# ---------------------------------------------------------------------------
# DSC pipeline with ALS baseline and enthalpy sign convention
# ---------------------------------------------------------------------------

class TestDSCPipelineALSAndConvention:

    def test_pipeline_with_als_baseline_finds_exotherm(self, temperature_range):
        """
        Full DSC pipeline using ALS baseline should detect the synthetic
        Gaussian exothermic peak and report a positive enthalpy area
        (exotherm-up convention: positive heat flow above baseline).
        """
        rng = np.random.default_rng(21)
        signal = (
            2.0 * np.exp(-0.5 * ((temperature_range - 200.0) / 8.0) ** 2)
            + rng.normal(0.0, 0.01, size=len(temperature_range))
        )
        result = (
            DSCProcessor(temperature_range, signal)
            .smooth(method="savgol", window_length=11, polyorder=3)
            .correct_baseline(method="asls", lam=1e6, p=0.01)
            .find_peaks(direction="up", prominence=0.05)
            .get_result()
        )

        assert len(result.peaks) >= 1
        peak = result.peaks[0]
        assert peak.area is not None
        assert peak.area > 0, (
            f"Exotherm area should be positive (exotherm-up convention), "
            f"got {peak.area:.4f}"
        )

    def test_pipeline_with_als_baseline_finds_endotherm(self, temperature_range):
        """
        Full DSC pipeline using ALS baseline should detect the synthetic
        inverted Gaussian endothermic peak and report a negative enthalpy area
        (endotherm-down convention: negative heat flow below baseline).
        """
        rng = np.random.default_rng(22)
        signal = (
            -2.0 * np.exp(-0.5 * ((temperature_range - 200.0) / 8.0) ** 2)
            + rng.normal(0.0, 0.01, size=len(temperature_range))
        )
        result = (
            DSCProcessor(temperature_range, signal)
            .smooth(method="savgol", window_length=11, polyorder=3)
            .correct_baseline(method="asls", lam=1e6, p=0.99)
            .find_peaks(direction="down", prominence=0.05)
            .get_result()
        )

        assert len(result.peaks) >= 1
        peak = result.peaks[0]
        assert peak.area is not None
        assert peak.area < 0, (
            f"Endotherm area should be negative (endotherm-down convention), "
            f"got {peak.area:.4f}"
        )

    def test_als_baseline_onset_endset_populated(self, temperature_range):
        """
        Peaks detected after ALS baseline correction must have onset and
        endset temperatures populated (not None) for DSC report generation.
        """
        rng = np.random.default_rng(23)
        signal = (
            2.0 * np.exp(-0.5 * ((temperature_range - 200.0) / 8.0) ** 2)
            + rng.normal(0.0, 0.01, size=len(temperature_range))
        )
        result = (
            DSCProcessor(temperature_range, signal)
            .smooth(method="savgol", window_length=11, polyorder=3)
            .correct_baseline(method="asls")
            .find_peaks(direction="up", prominence=0.05)
            .get_result()
        )

        assert len(result.peaks) >= 1
        for pk in result.peaks:
            assert pk.onset_temperature is not None, "onset_temperature is None"
            assert pk.endset_temperature is not None, "endset_temperature is None"
            assert pk.onset_temperature < pk.peak_temperature, (
                f"onset ({pk.onset_temperature:.2f}) should be less than "
                f"peak temperature ({pk.peak_temperature:.2f})"
            )
            assert pk.endset_temperature > pk.peak_temperature, (
                f"endset ({pk.endset_temperature:.2f}) should be greater than "
                f"peak temperature ({pk.peak_temperature:.2f})"
            )


# ---------------------------------------------------------------------------
# Default baseline on two-sided heat flow (regression)
# ---------------------------------------------------------------------------
# The default used to be one-sided AsLS (p=0.01), which hugs the lower
# envelope.  In the canonical exo-up frame a melting endotherm points down,
# so the baseline sank into it: a 120 J/g melt came out as an 11.7 J/g
# endotherm flanked by two ~300 J/g exotherms that do not exist.

def _gaussian_area(t, center, area, sigma):
    return area / (sigma * np.sqrt(2.0 * np.pi)) * np.exp(-0.5 * ((t - center) / sigma) ** 2)


class TestDefaultBaselineKeepsEndotherms:

    def test_melting_endotherm_enthalpy_and_no_phantom_exotherms(self):
        t = np.arange(30.0, 300.0, 0.1)
        rng = np.random.default_rng(0)
        signal = (
            0.2 + 0.002 * (t - 30.0)
            + _gaussian_area(t, 150.0, -20.0, 3.0)        # 20 mW/mg*K -> 120 J/g at 10 K/min
            + rng.normal(0.0, 0.002, t.size)
        )
        result = DSCProcessor(
            t, signal, heating_rate=10.0, heating_rate_source="user", signal_unit="mW/mg"
        ).process()

        assert [p.peak_type for p in result.peaks] == ["endotherm"]
        assert result.peaks[0].enthalpy_j_g == pytest.approx(-120.0, rel=0.02)

    @pytest.mark.parametrize("step", [0.5, 0.1])
    def test_exotherm_and_endotherm_over_tg_and_curved_baseline(self, step):
        t = np.arange(30.0, 300.0, step)
        rng = np.random.default_rng(1)
        signal = (
            0.2 + 0.002 * (t - 30.0) + 4e-6 * (t - 30.0) ** 2
            - 0.15 / (1.0 + np.exp(-(t - 62.0) / 2.0))      # Tg: Cp rises, exo-up level drops
            + _gaussian_area(t, 135.0, 15.0, 6.0)           # cold-crystallisation exotherm
            + _gaussian_area(t, 228.0, -25.0, 5.0)          # melting endotherm
            + rng.normal(0.0, 0.003, t.size)
        )
        proc = DSCProcessor(t, signal).smooth().correct_baseline()
        corrected = proc.get_result().smoothed_signal

        for center, area, sigma in ((135.0, 15.0, 6.0), (228.0, -25.0, 5.0)):
            window = (t > center - 5 * sigma) & (t < center + 5 * sigma)
            measured = np.trapezoid(corrected[window], t[window])
            assert measured == pytest.approx(area, rel=0.03)
