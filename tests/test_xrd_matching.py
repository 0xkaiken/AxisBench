"""XRD phase matching against references computed from real crystal structures.

Failure modes covered (each was observed on main before the fix):
- reference peaks outside the scanned interval counted as unmatched, so the
  right phase lost coverage on any scan narrower than the reference list;
- every computed reflection, however weak, counted toward coverage, so a
  reference with dozens of sub-percent reflections could never score high;
- a constant 2theta offset (zero error / sample displacement) of 0.3 degrees
  turned the right phase into ``no_match``;
- the offset fit must not invent a shift for an aligned scan, must not shift
  on fewer than three paired peaks, and must not apply in d-spacing space;
- the indexed search's upper bound must stay above the exact score with the
  scan range and the offset in play;
- a peak-dense reference (a large-cell metal-organic, say) whose two strong
  reflections coincide with the scan's two strongest peaks took "medium"
  confidence on a mineral mixture: its 1-4 % reflections near every other
  peak counted as fully explaining them, and two detectable peaks out of two
  gave full coverage;
- with coverage over at least three peaks, a reference whose only three strong
  reflections landed on three of the scan's peaks still reached "medium"
  across the full hosted corpus; the floor is five;
- a low-band top candidate was reported as an accepted phase match.
"""

from __future__ import annotations

import math
import random
from functools import lru_cache

import pytest

from core.batch_runner import (
    _rank_xrd_phase_candidates,
    _score_xrd_reference,
    _xrd_match_decision,
    _xrd_score_upper_bounds,
    rank_xrd_candidates_indexed,
)
from tests.test_hosted_library_index import _index_for, _synthetic_references

WAVELENGTH = 1.54056
MATCHING = {
    "metric": "peak_overlap_weighted",
    "tolerance_deg": 0.28,
    "top_n": 5,
    "minimum_score": 0.42,
    "intensity_weight": 0.35,
    "major_peak_fraction": 0.4,
}


@lru_cache(maxsize=None)
def _pattern(phase: str) -> tuple[tuple[float, float, float], ...]:
    from pymatgen.analysis.diffraction.xrd import XRDCalculator
    from pymatgen.core import Lattice, Structure

    structures = {
        "corundum": Structure.from_spacegroup(
            "R-3c", Lattice.hexagonal(4.759, 12.991), ["Al", "O"], [[0, 0, 0.3523], [0.3064, 0, 0.25]]
        ),
        "quartz": Structure.from_spacegroup(
            "P3_121", Lattice.hexagonal(4.913, 5.405), ["Si", "O"], [[0.4697, 0, 0], [0.4135, 0.2669, 0.1191]]
        ),
    }
    pattern = XRDCalculator(wavelength="CuKa1").get_pattern(structures[phase], two_theta_range=(5, 90))
    return tuple(zip(pattern.x.tolist(), pattern.y.tolist(), pattern.d_hkls))


def _reference(phase: str) -> dict:
    return {
        "candidate_id": phase,
        "candidate_name": phase,
        "provider": "Fixture",
        "package_id": "fixture",
        "package_version": "1",
        "peaks": [
            {"position": x, "intensity": y, "d_spacing": d, "reference_wavelength_angstrom": WAVELENGTH}
            for x, y, d in _pattern(phase)
        ],
    }


def _observed(phase: str, scan: tuple[float, float], *, shift: float = 0.0, keep: int = 12) -> list[dict]:
    """The ``keep`` strongest reflections inside the scan, as peak detection reports them."""
    inside = [(x + shift, y) for x, y, _ in _pattern(phase) if scan[0] <= x + shift <= scan[1]]
    strongest = sorted(inside, key=lambda item: -item[1])[:keep]
    return [{"position": x, "intensity": y} for x, y in sorted(strongest)]


def _score(phase: str, observed: list[dict], **kwargs) -> dict:
    return _score_reference(_reference(phase), observed, **kwargs)


def _score_reference(reference: dict, observed: list[dict], **kwargs) -> dict:
    return _score_xrd_reference(
        reference,
        observed_peaks=observed,
        observed_scale=max(peak["intensity"] for peak in observed),
        tolerance_deg=0.28,
        intensity_weight=0.35,
        major_peak_fraction=0.4,
        minimum_score=0.42,
        metric="peak_overlap_weighted",
        comparison_space=kwargs.pop("comparison_space", "two_theta"),
        wavelength_angstrom=WAVELENGTH,
        **kwargs,
    )


def test_narrow_scan_is_not_penalised_for_reflections_it_could_not_reach():
    scan = (20.0, 60.0)
    row = _score("corundum", _observed("corundum", scan), observed_range=scan)

    assert row["confidence_band"] == "high"
    assert row["evidence"]["reference_peak_count_out_of_scan_range"] > 0
    assert row["evidence"]["unmatched_major_peak_count"] == 0


def test_weak_reflections_below_detection_do_not_cap_coverage():
    scan = (10.0, 90.0)
    row = _score("quartz", _observed("quartz", scan), observed_range=scan)

    evidence = row["evidence"]
    assert evidence["reference_peak_count"] > 2 * evidence["detectable_reference_peak_count"]
    assert evidence["coverage_ratio"] == pytest.approx(1.0)
    assert row["confidence_band"] == "high"


def test_constant_two_theta_offset_is_fitted_and_reported():
    scan = (20.0, 80.0)
    observed = _observed("corundum", scan, shift=0.3)

    unshifted = _score("corundum", observed, observed_range=scan, max_shift_deg=0.0)
    shifted = _score("corundum", observed, observed_range=scan, max_shift_deg=0.3)

    assert unshifted["confidence_band"] == "no_match"
    assert shifted["confidence_band"] == "high"
    assert shifted["evidence"]["two_theta_shift_deg"] == pytest.approx(0.3, abs=0.02)
    assert shifted["evidence"]["two_theta_shift_support"] >= 3


def test_aligned_scan_gets_exactly_zero_offset():
    scan = (20.0, 80.0)
    row = _score("corundum", _observed("corundum", scan), observed_range=scan, max_shift_deg=0.3)
    assert row["evidence"]["two_theta_shift_deg"] == 0.0


def test_offset_needs_three_paired_peaks():
    observed = _observed("corundum", (20.0, 80.0), shift=0.25, keep=2)
    row = _score("corundum", observed, max_shift_deg=0.3)
    assert row["evidence"]["two_theta_shift_deg"] == 0.0


def test_offset_is_not_applied_in_d_spacing_space():
    observed = [
        {"d_spacing": d, "position": d, "intensity": y, "wavelength_angstrom": WAVELENGTH}
        for _x, y, d in _pattern("corundum")
        if y > 20.0
    ]
    row = _score("corundum", observed, comparison_space="d_spacing", max_shift_deg=0.3)
    assert row["evidence"]["two_theta_shift_deg"] == 0.0
    assert row["evidence"]["max_shift_deg"] == 0.0


def test_reference_with_nothing_inside_the_scan_is_no_match():
    row = _score("corundum", _observed("corundum", (20.0, 80.0)), observed_range=(5.0, 10.0))
    assert row["confidence_band"] == "no_match"
    assert row["normalized_score"] == 0.0
    assert row["evidence"]["scan_range_gate_reason"]


@pytest.mark.parametrize(("observed_range", "max_shift"), [(None, 0.0), ((25.0, 55.0), 0.0), (None, 0.3), ((25.0, 55.0), 0.3)])
def test_upper_bound_holds_with_scan_range_and_offset(observed_range, max_shift):
    rng = random.Random(7)
    references = _synthetic_references(300, seed=23)
    index = _index_for(references)
    for _ in range(6):
        source = rng.choice(references)
        offset = rng.uniform(-max_shift, max_shift)
        observed = [
            {"position": peak["position"] + offset, "intensity": peak["intensity"]}
            for peak in sorted(source["peaks"], key=lambda peak: -peak["intensity"])[:10]
        ]
        bounds = _xrd_score_upper_bounds(
            index,
            observed_peaks=observed,
            comparison_space="two_theta",
            wavelength_angstrom=None,
            tolerance_deg=0.28,
            intensity_weight=0.35,
            major_peak_fraction=0.4,
            observed_range=observed_range,
            max_shift_deg=max_shift,
        )
        scale = max(peak["intensity"] for peak in observed)
        for position in range(len(references)):
            row = _score_xrd_reference(
                index.reference(position),
                observed_peaks=observed,
                observed_scale=scale,
                tolerance_deg=0.28,
                intensity_weight=0.35,
                major_peak_fraction=0.4,
                minimum_score=0.42,
                metric="peak_overlap_weighted",
                comparison_space="two_theta",
                wavelength_angstrom=None,
                observed_range=observed_range,
                max_shift_deg=max_shift,
            )
            assert row["normalized_score"] <= bounds[position] + 1e-4


def test_indexed_search_agrees_with_list_ranking_under_range_and_offset():
    rng = random.Random(9)
    references = _synthetic_references(40, seed=31)
    config = {**MATCHING, "observed_range": [20.0, 70.0], "max_shift_deg": 0.3}
    for _ in range(10):
        source = rng.choice(references)
        observed = [
            {"position": peak["position"] + 0.2, "intensity": peak["intensity"]}
            for peak in sorted(source["peaks"], key=lambda peak: -peak["intensity"])[:10]
        ]
        expected = _rank_xrd_phase_candidates(observed_peaks=observed, references=references, matching_config=config)
        actual, _stats, _refs = rank_xrd_candidates_indexed(
            observed_peaks=observed, index=_index_for(references), matching_config=config
        )
        assert [(row["candidate_id"], row["normalized_score"]) for row in actual if row["normalized_score"] > 0] == [
            (row["candidate_id"], row["normalized_score"]) for row in expected if row["normalized_score"] > 0
        ]


def _d_spacing(two_theta: float) -> float:
    return WAVELENGTH / (2.0 * math.sin(math.radians(two_theta / 2.0)))


def _fixture_reference(candidate_id: str, peaks: list[tuple[float, float]]) -> dict:
    return {
        "candidate_id": candidate_id,
        "candidate_name": candidate_id,
        "provider": "Fixture",
        "package_id": "fixture",
        "package_version": "1",
        "peaks": [
            {"position": x, "intensity": y, "d_spacing": _d_spacing(x), "reference_wavelength_angstrom": WAVELENGTH}
            for x, y in sorted(peaks)
        ],
    }


def _mixture_observed(scan: tuple[float, float]) -> list[dict]:
    """The 12 strongest peaks of a corundum + quartz mixture, as peak detection reports them."""
    peaks = [(x, y) for phase in ("corundum", "quartz") for x, y, _ in _pattern(phase) if scan[0] <= x <= scan[1]]
    strongest = sorted(peaks, key=lambda item: -item[1])[:12]
    return [{"position": x, "intensity": y} for x, y in sorted(strongest)]


def _dense_decoy(observed: list[dict], scan: tuple[float, float]) -> dict:
    """A peak-dense reference: two strong reflections on the scan's two strongest peaks,
    1-4 % reflections next to every other peak, and weak filler everywhere else."""
    rng = random.Random(5)
    by_strength = sorted(observed, key=lambda peak: -peak["intensity"])
    peaks = [(by_strength[0]["position"] + 0.05, 100.0), (by_strength[1]["position"] - 0.05, 76.0)]
    peaks += [(peak["position"] + rng.uniform(-0.15, 0.15), rng.uniform(1.0, 4.0)) for peak in by_strength[2:]]
    peaks += [(rng.uniform(*scan), rng.uniform(0.5, 4.0)) for _ in range(50)]
    return _fixture_reference("dense_decoy", peaks)


def test_weak_reflections_of_a_dense_reference_do_not_explain_strong_peaks():
    scan = (10.0, 80.0)
    observed = _mixture_observed(scan)
    row = _score_reference(_dense_decoy(observed, scan), observed, observed_range=scan, max_shift_deg=0.3)

    evidence = row["evidence"]
    assert evidence["shared_peak_count"] >= 10
    assert evidence["observed_coverage"] < 0.6
    assert row["confidence_band"] not in {"medium", "high"}


def test_two_detectable_reflections_cannot_claim_full_coverage():
    observed = [{"position": 30.0, "intensity": 100.0}, {"position": 45.0, "intensity": 60.0}]
    reference = _fixture_reference("two_lines", [(30.0, 100.0), (45.0, 60.0)])
    row = _score_reference(reference, observed, observed_range=(10.0, 80.0))

    assert row["evidence"]["detectable_reference_peak_count"] == 2
    assert row["evidence"]["coverage_ratio"] == pytest.approx(2.0 / 5.0, abs=1e-4)


def test_three_coincident_strong_reflections_cannot_reach_medium():
    # Over a ~780k-candidate corpus some reference always has its only three strong
    # reflections on three of the scan's twelve peaks; that alone must not read as a phase.
    scan = (10.0, 80.0)
    observed = _mixture_observed(scan)
    by_strength = sorted(observed, key=lambda peak: -peak["intensity"])
    rng = random.Random(13)
    peaks = [(peak["position"] + 0.05, peak["intensity"]) for peak in by_strength[:3]]
    peaks += [(rng.uniform(*scan), rng.uniform(0.5, 4.0)) for _ in range(40)]
    row = _score_reference(_fixture_reference("three_lines", peaks), observed, observed_range=scan, max_shift_deg=0.3)

    evidence = row["evidence"]
    assert evidence["detectable_reference_peak_count"] == 3
    assert evidence["coverage_ratio"] == pytest.approx(3.0 / 5.0, abs=1e-4)
    assert row["confidence_band"] not in {"medium", "high"}


@pytest.mark.parametrize("phase", ["corundum", "quartz"])
def test_right_phase_keeps_full_observed_coverage(phase):
    # Its reflections carry the scan's own relative intensities, so the intensity cap takes nothing away.
    scan = (10.0, 80.0)
    row = _score(phase, _observed(phase, scan), observed_range=scan, max_shift_deg=0.3)

    assert row["evidence"]["observed_coverage"] == pytest.approx(1.0)
    assert row["confidence_band"] == "high"


@pytest.mark.parametrize(
    ("score", "band", "status", "matched"),
    [
        (0.90, "high", "matched", True),
        (0.70, "medium", "matched", True),
        (0.50, "low", "inconclusive", False),
        (0.30, "no_match", "no_match", False),
    ],
)
def test_low_band_top_candidate_is_inconclusive(score, band, status, matched):
    decision = _xrd_match_decision({"normalized_score": score, "confidence_band": band}, 0.42)
    assert decision["match_status"] == status
    assert decision["matched"] is matched
    assert decision["confidence_band"] == band


def test_no_candidate_is_no_match():
    assert _xrd_match_decision(None, 0.42) == {"matched": False, "match_status": "no_match", "confidence_band": "no_match"}


@pytest.mark.parametrize("max_shift", [0.0, 0.3])
def test_upper_bound_is_tight_enough_to_prune_a_dense_decoy(max_shift):
    scan = (10.0, 80.0)
    observed = _mixture_observed(scan)
    decoy = _dense_decoy(observed, scan)
    for peak in decoy["peaks"]:
        peak.pop("reference_wavelength_angstrom")
    references = [decoy, *_synthetic_references(60, seed=41)]
    index = _index_for(references)
    bounds = _xrd_score_upper_bounds(
        index,
        observed_peaks=observed,
        comparison_space="two_theta",
        wavelength_angstrom=None,
        tolerance_deg=0.28,
        intensity_weight=0.35,
        major_peak_fraction=0.4,
        observed_range=scan,
        max_shift_deg=max_shift,
    )
    scale = max(peak["intensity"] for peak in observed)
    for position in range(len(references)):
        row = _score_xrd_reference(
            index.reference(position),
            observed_peaks=observed,
            observed_scale=scale,
            tolerance_deg=0.28,
            intensity_weight=0.35,
            major_peak_fraction=0.4,
            minimum_score=0.42,
            metric="peak_overlap_weighted",
            comparison_space="two_theta",
            wavelength_angstrom=None,
            observed_range=scan,
            max_shift_deg=max_shift,
        )
        assert row["normalized_score"] <= bounds[position] + 1e-4
    # The decoy's bound stays below the medium band, so a medium candidate prunes it.
    assert bounds[0] < 0.65
