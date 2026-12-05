from __future__ import annotations

import json
import random
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.principal import principal_for_identity, reset_request_auth, set_request_auth
from core.batch_runner import (
    _rank_xrd_phase_candidates,
    _score_xrd_reference,
    _xrd_score_upper_bounds,
    rank_xrd_candidates_indexed,
)
from core.hosted_library import (
    HostedCandidateIndex,
    HostedLibraryCatalog,
    build_hosted_manifest,
    demo_references_allowed,
    write_hosted_dataset,
)
from core.library_cloud_client import ManagedLibraryCloudClient

WAVELENGTH = 1.5406
MATCHING = {
    "metric": "peak_overlap_weighted",
    "tolerance_deg": 0.28,
    "top_n": 5,
    "minimum_score": 0.42,
    "intensity_weight": 0.35,
    "major_peak_fraction": 0.4,
}


def _two_theta(d_spacing: float) -> float:
    return float(np.degrees(2.0 * np.arcsin(WAVELENGTH / (2.0 * d_spacing))))


def _synthetic_references(count: int, *, seed: int = 11) -> list[dict]:
    rng = random.Random(seed)
    references = []
    for index in range(count):
        peak_count = rng.randint(4, 60)
        d_values = sorted({round(rng.uniform(1.1, 9.0), 4) for _ in range(peak_count)}, reverse=True)
        peaks = [
            {"position": round(_two_theta(d), 4), "intensity": round(rng.uniform(0.02, 1.0), 4), "d_spacing": d}
            for d in d_values
        ]
        peaks[rng.randrange(len(peaks))]["intensity"] = 1.0
        references.append(
            {
                "candidate_id": f"ref_{index:04d}",
                "candidate_name": f"Phase {index}",
                "provider": "Fixture",
                "package_id": "fixture_xrd",
                "package_version": "1",
                "priority": 0,
                "peaks": peaks,
            }
        )
    return references


def _index_for(references: list[dict]) -> HostedCandidateIndex:
    rows, offsets, position, intensity, d_spacing = [], [0], [], [], []
    for reference in references:
        rows.append({key: value for key, value in reference.items() if key != "peaks"})
        for peak in reference["peaks"]:
            position.append(peak["position"])
            intensity.append(peak["intensity"])
            d_spacing.append(peak.get("d_spacing", np.nan))
        offsets.append(len(position))
    return HostedCandidateIndex(
        "XRD",
        rows,
        np.asarray(offsets),
        {"position": np.asarray(position), "intensity": np.asarray(intensity), "d_spacing": np.asarray(d_spacing)},
    )


def _observed_from(reference: dict, rng: random.Random, *, keep: int = 10) -> list[dict]:
    strongest = sorted(reference["peaks"], key=lambda peak: -peak["intensity"])[:keep]
    return [
        {"position": peak["position"] + rng.uniform(-0.05, 0.05), "intensity": peak["intensity"] * rng.uniform(0.7, 1.3)}
        for peak in strongest
    ]


@pytest.mark.parametrize(("space", "wavelength"), [("two_theta", None), ("two_theta", WAVELENGTH), ("d_spacing", WAVELENGTH)])
def test_indexed_xrd_ranking_matches_list_ranking_on_small_libraries(space, wavelength):
    # With <= 50 candidates the list ranker's prefilter keeps everything, so both must agree.
    rng = random.Random(3)
    references = _synthetic_references(40)
    for _ in range(15):
        observed = _observed_from(rng.choice(references), rng)
        if space == "d_spacing":
            observed = [
                {
                    "position": WAVELENGTH / (2 * np.sin(np.radians(peak["position"] / 2))),
                    "d_spacing": WAVELENGTH / (2 * np.sin(np.radians(peak["position"] / 2))),
                    "intensity": peak["intensity"],
                    "wavelength_angstrom": wavelength,
                }
                for peak in observed
            ]
        expected = _rank_xrd_phase_candidates(
            observed_peaks=observed, references=references, matching_config=MATCHING, comparison_space=space, wavelength_angstrom=wavelength
        )
        actual, stats, referenced = rank_xrd_candidates_indexed(
            observed_peaks=observed, index=_index_for(references), matching_config=MATCHING, comparison_space=space, wavelength_angstrom=wavelength
        )
        # Rows that actually match are identical; zero-score filler rows may differ only in tie order.
        assert [(row["candidate_id"], row["normalized_score"]) for row in actual if row["normalized_score"] > 0] == [
            (row["candidate_id"], row["normalized_score"]) for row in expected if row["normalized_score"] > 0
        ]
        assert stats["candidate_count"] == 40
        assert set(referenced) == {row["candidate_id"] for row in actual}


def test_xrd_score_upper_bound_is_never_exceeded():
    rng = random.Random(5)
    references = _synthetic_references(400, seed=19)
    index = _index_for(references)
    for _ in range(10):
        observed = _observed_from(rng.choice(references), rng)
        bounds = _xrd_score_upper_bounds(
            index,
            observed_peaks=observed,
            comparison_space="two_theta",
            wavelength_angstrom=None,
            tolerance_deg=0.28,
            intensity_weight=0.35,
            major_peak_fraction=0.4,
        )
        scale = max([peak["intensity"] for peak in observed] + [1.0])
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
            )
            assert row["normalized_score"] <= bounds[position] + 1e-4


def test_disk_backed_chunked_search_matches_in_memory_search_and_releases_old_layouts(tmp_path, monkeypatch):
    # Failure modes: a candidate split across a slice boundary (wrong per-candidate sums or
    # max intensity), a derived array reused across layouts, and evicted layouts piling up
    # on disk. A 37-peak slice puts boundaries inside almost every few candidates.
    import core.batch_runner as batch_runner

    rng = random.Random(23)
    references = _synthetic_references(300, seed=29)
    in_memory = _index_for(references)
    spilled = _index_for(references)
    spilled.spill_dir = tmp_path
    layouts = [("two_theta", WAVELENGTH), ("two_theta", None), ("d_spacing", WAVELENGTH), ("two_theta", 0.7093)]
    for round_index in range(8):
        space, wavelength = layouts[round_index % len(layouts)]
        observed = _observed_from(rng.choice(references), rng)
        if space == "d_spacing":
            observed = [{**peak, "position": WAVELENGTH / (2 * np.sin(np.radians(peak["position"] / 2)))} for peak in observed]
        kwargs = dict(observed_peaks=observed, comparison_space=space, wavelength_angstrom=wavelength)
        bound_kwargs = dict(tolerance_deg=0.28, intensity_weight=0.35, major_peak_fraction=0.4)
        monkeypatch.setattr(batch_runner, "_XRD_INDEX_CHUNK", 10**9)
        expected_bounds = _xrd_score_upper_bounds(in_memory, **kwargs, **bound_kwargs)
        expected_rows, _, _ = rank_xrd_candidates_indexed(index=in_memory, matching_config=MATCHING, **kwargs)
        monkeypatch.setattr(batch_runner, "_XRD_INDEX_CHUNK", 37)
        actual_bounds = _xrd_score_upper_bounds(spilled, **kwargs, **bound_kwargs)
        actual_rows, _, _ = rank_xrd_candidates_indexed(index=spilled, matching_config=MATCHING, **kwargs)
        assert np.array_equal(actual_bounds, expected_bounds)
        assert [(row["candidate_id"], row["normalized_score"]) for row in actual_rows] == [
            (row["candidate_id"], row["normalized_score"]) for row in expected_rows
        ]
    live = {Path(name).name for value in spilled.memo.values() for name in spilled.filenames(value)}
    on_disk = {path.name for path in (tmp_path / "derived").iterdir()} - {"owner.npy"}
    assert on_disk == live
    assert len([name for name in on_disk if name.startswith("cmp-")]) <= 2


def _references_with_unreachable_peaks(count: int, *, seed: int) -> list[dict]:
    # A few peaks a reflection cannot reach at Cu or Mo (d <= wavelength / 2), plus
    # unplaceable (0, NaN) and negative d-spacings: all must keep their raw positions.
    rng = random.Random(seed)
    references = _synthetic_references(count, seed=seed)
    for reference in references[::7]:
        for d_spacing in (0.31, 0.52, 0.0, float("nan"), -1.0):
            reference["peaks"].append({"position": round(rng.uniform(5.0, 150.0), 4), "intensity": 0.3, "d_spacing": d_spacing})
    return references


@pytest.mark.parametrize("wavelength", [WAVELENGTH, 0.7093, 2.2897])
def test_xrd_score_upper_bound_holds_with_unreachable_and_odd_d_spacings(wavelength):
    # Peaks a wavelength cannot reach, and zero, NaN or negative d-spacings, are not placeable:
    # they must neither break the bound nor let it fall below the exact score.
    rng = random.Random(int(wavelength * 1000))
    references = _references_with_unreachable_peaks(150, seed=43)
    index = _index_for(references)
    for _ in range(4):
        observed = _observed_from(rng.choice(references), rng)
        kwargs = dict(observed_peaks=observed, comparison_space="two_theta", wavelength_angstrom=wavelength)
        bounds = _xrd_score_upper_bounds(index, tolerance_deg=0.28, intensity_weight=0.35, major_peak_fraction=0.4, **kwargs)
        scale = max([float(peak["intensity"]) for peak in observed] + [1.0])
        for position in range(len(references)):
            row = _score_xrd_reference(
                index.reference(position),
                observed_scale=scale,
                tolerance_deg=0.28,
                intensity_weight=0.35,
                major_peak_fraction=0.4,
                minimum_score=0.42,
                metric="peak_overlap_weighted",
                **kwargs,
            )
            if row is not None:
                assert row["normalized_score"] <= bounds[position] + 1e-4


def test_indexed_xrd_ranking_finds_a_match_the_list_prefilter_drops():
    # Many dense references share more loose peaks with the query than the true phase does,
    # so the list ranker's shared-peak prefilter (top 50) never scores the true phase.
    target_d = [4.255, 3.3435, 2.4568, 2.2814, 2.1277, 1.8180, 1.5415]
    target = {
        "candidate_id": "target",
        "candidate_name": "Quartz-like",
        "provider": "Fixture",
        "package_id": "fixture_xrd",
        "package_version": "1",
        "priority": 0,
        "peaks": [{"position": _two_theta(d), "intensity": 1.0 if d == 3.3435 else 0.3, "d_spacing": d} for d in target_d],
    }
    dense = []
    for index in range(80):
        d_values = sorted({*target_d, *np.linspace(1.2, 8.0, 150 + index).round(4).tolist()}, reverse=True)
        dense.append(
            {
                "candidate_id": f"dense_{index:03d}",
                "candidate_name": f"Dense {index}",
                "provider": "Fixture",
                "package_id": "fixture_xrd",
                "package_version": "1",
                "priority": 0,
                "peaks": [{"position": _two_theta(d), "intensity": 0.5, "d_spacing": d} for d in d_values],
            }
        )
    references = [*dense, target]
    observed = [{"position": _two_theta(d), "intensity": 1.0 if d == 3.3435 else 0.3} for d in target_d]

    legacy = _rank_xrd_phase_candidates(observed_peaks=observed, references=references, matching_config=MATCHING)
    indexed, stats, _ = rank_xrd_candidates_indexed(observed_peaks=observed, index=_index_for(references), matching_config=MATCHING)

    assert "target" not in {row["candidate_id"] for row in legacy}
    assert indexed[0]["candidate_id"] == "target"
    assert indexed[0]["normalized_score"] > 0.9
    assert stats["search_truncated"] is False


def test_hosted_dataset_round_trips_through_flat_arrays(tmp_path):
    references = _synthetic_references(12)
    dataset_dir = tmp_path / "hosted" / "datasets" / "xrd" / "fixture" / "1"
    dataset = write_hosted_dataset(
        output_dir=dataset_dir,
        dataset_metadata={"dataset_id": "fixture_xrd_1", "provider_id": "fixture", "provider": "Fixture", "modality": "XRD", "dataset_version": "1", "published_at": "2026-09-28T00:00:00Z"},
        entries=references,
    )
    assert dataset["artifact_format"] == 2
    assert sorted(path.name for path in (dataset_dir / "arrays").iterdir()) == ["d_spacing.npy", "intensity.npy", "offsets.npy", "position.npy"]
    manifest = build_hosted_manifest(generated_at="2026-09-28T00:00:00Z", datasets=[{**dataset, "path": "datasets/xrd/fixture/1", "active": True}])
    (tmp_path / "hosted" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    catalog = HostedLibraryCatalog(tmp_path / "hosted")
    index = catalog.candidate_index("XRD")
    assert len(index) == 12
    by_id = {row["candidate_id"]: row for row in catalog.load_entries("XRD")}
    for reference in references:
        loaded = by_id[reference["candidate_id"]]
        assert [peak["d_spacing"] for peak in loaded["peaks"]] == [peak["d_spacing"] for peak in reference["peaks"]]
        assert [peak["position"] for peak in loaded["peaks"]] == [peak["position"] for peak in reference["peaks"]]
        assert loaded["provider"] == "Fixture"
    assert catalog.candidate_index("XRD") is index  # cached until a dataset changes


def test_catalog_still_reads_artifact_format_1(tmp_path):
    dataset_dir = tmp_path / "hosted" / "datasets" / "raman" / "legacy" / "1"
    dataset_dir.mkdir(parents=True)
    np.savez_compressed(
        dataset_dir / "signals.npz",
        axis_entry_000001=np.asarray([100.0, 200.0, 300.0]),
        signal_entry_000001=np.asarray([0.0, 1.0, 0.2]),
    )
    (dataset_dir / "entries.jsonl").write_text(
        json.dumps({"candidate_id": "legacy_1", "candidate_name": "Legacy", "signal_key": "entry_000001"}) + "\n", encoding="utf-8"
    )
    dataset = {"dataset_id": "legacy_raman_1", "provider_id": "legacy", "provider": "Legacy", "modality": "RAMAN", "dataset_version": "1", "artifact_file": "signals.npz"}
    (dataset_dir / "dataset.json").write_text(json.dumps(dataset), encoding="utf-8")
    manifest = build_hosted_manifest(generated_at="", datasets=[{**dataset, "path": "datasets/raman/legacy/1", "active": True}])
    (tmp_path / "hosted" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    (entry,) = HostedLibraryCatalog(tmp_path / "hosted").load_entries("RAMAN")
    assert entry["candidate_id"] == "legacy_1"
    assert entry["signal"].tolist() == [0.0, 1.0, 0.2]


def test_demo_references_are_never_used_in_production(monkeypatch):
    monkeypatch.delenv("MATERIALSCOPE_LIBRARY_ALLOW_DEMO", raising=False)
    monkeypatch.setenv("MATERIALSCOPE_ENV", "production")
    assert demo_references_allowed() is False
    monkeypatch.setenv("MATERIALSCOPE_ENV", "development")
    assert demo_references_allowed() is True
    monkeypatch.setenv("MATERIALSCOPE_LIBRARY_ALLOW_DEMO", "0")
    assert demo_references_allowed() is False


def test_library_client_forwards_the_signed_principal_through_the_auth_gate(tmp_path, monkeypatch):
    """Co-located deployments put /v1/library behind web auth; the self-call must carry the user."""
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("MATERIALSCOPE_LIBRARY_CLOUD_ENABLED", "true")
    monkeypatch.delenv("MATERIALSCOPE_LIBRARY_DEV_CLOUD_AUTH", raising=False)
    secret = "test-session-secret-0123456789abcdef"
    app = TestClient(create_app(session_secret=secret, principal_required=True))

    def _post(url: str, *, headers=None, timeout=None):
        return app.post(url.replace("http://127.0.0.1:8050", ""), headers=headers)

    monkeypatch.setattr("core.library_cloud_client._http_post", _post)

    anonymous = ManagedLibraryCloudClient(base_url="http://127.0.0.1:8050")
    # The rejection is reported either as the 401 body or as httpx's status error, by httpx version.
    assert anonymous._acquire_token() is None
    assert "auth/token" in anonymous.last_error

    principal = principal_for_identity(provider="google", subject="user-1", email="user@example.test")
    token = set_request_auth(principal, secret)
    try:
        signed_in = ManagedLibraryCloudClient(base_url="http://127.0.0.1:8050")
        assert signed_in._acquire_token()
    finally:
        reset_request_auth(token)


def test_phase_explaining_every_observed_peak_beats_a_sparse_reference():
    # Quartz-like pattern: a sparse reference sits on the strongest peaks only, the true
    # phase explains all of them. The observed-coverage term must rank the true phase first.
    quartz_d = [4.255, 3.3435, 2.4568, 2.2814, 2.1277, 1.9799, 1.8180, 1.6717, 1.5415, 1.3718, 1.3819, 1.2558]
    intensities = [0.21, 1.0, 0.08, 0.08, 0.06, 0.04, 0.13, 0.04, 0.09, 0.06, 0.07, 0.03]
    observed = [{"position": _two_theta(d), "intensity": i} for d, i in zip(quartz_d, intensities, strict=True)]

    def reference(candidate_id, d_values, peak_intensities):
        return {
            "candidate_id": candidate_id,
            "candidate_name": candidate_id,
            "provider": "Fixture",
            "package_id": "fixture_xrd",
            "package_version": "1",
            "priority": 0,
            "peaks": [{"position": _two_theta(d), "intensity": i, "d_spacing": d} for d, i in zip(d_values, peak_intensities, strict=True)],
        }

    true_phase = reference("quartz", quartz_d + [1.1840, 1.0816], intensities + [0.02, 0.02])
    sparse = reference("sparse", [3.3435, 4.255, 1.818], [1.0, 0.2, 0.1])
    references = [true_phase, sparse]

    rows, _stats, _refs = rank_xrd_candidates_indexed(observed_peaks=observed, index=_index_for(references), matching_config=MATCHING)

    assert rows[0]["candidate_id"] == "quartz"
    assert rows[0]["evidence"]["observed_coverage"] == 1.0
    sparse_row = next(row for row in rows if row["candidate_id"] == "sparse")
    assert sparse_row["evidence"]["observed_coverage"] < 1.0


def test_library_search_uses_its_own_longer_timeout(tmp_path, monkeypatch):
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("MATERIALSCOPE_LIBRARY_CLOUD_ENABLED", "true")
    captured = {}

    class _Token:
        def raise_for_status(self):
            return None

        def json(self):
            return {"access_token": "t", "expires_at": "2099-01-01T00:00:00+00:00"}

    class _Search(_Token):
        headers = {"content-type": "application/json"}

        def json(self):
            return {"rows": []}

    def _request(method, url, *, json=None, headers=None, timeout=None):
        captured["timeout"] = timeout
        return _Search()

    monkeypatch.setattr("core.library_cloud_client._http_post", lambda url, *, headers=None, timeout=None: _Token())
    monkeypatch.setattr("core.library_cloud_client._http_request", _request)
    client = ManagedLibraryCloudClient(base_url="http://127.0.0.1:8050")

    monkeypatch.delenv("MATERIALSCOPE_LIBRARY_SEARCH_TIMEOUT_SECONDS", raising=False)
    client.search(analysis_type="XRD", payload={})
    assert captured["timeout"] == 180.0
    monkeypatch.setenv("MATERIALSCOPE_LIBRARY_SEARCH_TIMEOUT_SECONDS", "45")
    client.search(analysis_type="XRD", payload={})
    assert captured["timeout"] == 45.0


def _spectral_index(references: list[dict]) -> HostedCandidateIndex:
    rows, offsets, axis, signal = [], [0], [], []
    for reference in references:
        rows.append({key: value for key, value in reference.items() if key not in {"axis", "signal"}})
        axis.extend(reference["axis"])
        signal.extend(reference["signal"])
        offsets.append(len(axis))
    return HostedCandidateIndex(
        "RAMAN", rows, np.asarray(offsets), {"axis": np.asarray(axis, dtype=float), "signal": np.asarray(signal, dtype=float)}
    )


def _awkward_spectral_references(seed: int) -> list[dict]:
    """Spectra built to break a bulk prerank: ties, duplicates, odd axes, partial overlap, flat and NaN signals."""
    rng = np.random.default_rng(seed)
    references = []

    def add(axis, signal, *, priority=0):
        references.append(
            {
                "candidate_id": f"ref_{len(references):04d}",
                "candidate_name": f"Ref {len(references)}",
                "provider": "Fixture",
                "package_id": "fixture_raman",
                "package_version": "1",
                "priority": priority,
                "axis": list(map(float, axis)),
                "signal": list(map(float, signal)),
            }
        )

    for _ in range(260):
        start = rng.uniform(50.0, 900.0)
        axis = np.sort(rng.uniform(start, start + rng.uniform(200.0, 1600.0), int(rng.integers(20, 400))))
        axis = np.unique(axis)
        centers = rng.uniform(axis[0], axis[-1], int(rng.integers(1, 6)))
        signal = sum(np.exp(-0.5 * ((axis - c) / rng.uniform(4.0, 40.0)) ** 2) for c in centers)
        add(axis, signal + rng.normal(0.0, 0.01, axis.size), priority=int(rng.integers(0, 3)))
    for source in range(0, 40, 4):  # exact duplicates: ties settle on priority and id
        add(references[source]["axis"], references[source]["signal"], priority=references[source]["priority"])
    add(np.linspace(1200.0, 200.0, 80), rng.random(80))  # descending axis
    add([300.0, 300.0, 400.0, 500.0], [0.1, 0.5, 0.2, 0.9])  # repeated axis value
    add([300.0, np.nan, 500.0, 600.0], [0.1, 0.5, 0.2, 0.9])  # NaN on the axis
    add([700.0], [1.0])  # one point
    add(np.linspace(100.0, 1500.0, 50), np.full(50, 3.0))  # flat signal
    add(np.linspace(100.0, 1500.0, 50), np.where(np.arange(50) == 7, np.nan, 1.0))  # NaN in the signal
    add(np.linspace(1499.0, 1500.5, 4), [0.0, 1.0, 0.5, 0.2])  # under three shared points
    add(np.linspace(5000.0, 6000.0, 30), np.ones(30))  # no overlap
    return references


@pytest.mark.parametrize("seed", [3, 17])
@pytest.mark.parametrize("metric", ["cosine", "pearson", "cosine_prerank_then_pearson_peak_overlap"])
@pytest.mark.parametrize("top_n", [1, 5, 25])
def test_spectral_prerank_shortlist_ranks_like_the_full_library(seed, metric, top_n):
    from core.batch_runner import _rank_spectral_matches, spectral_prerank_shortlist
    from core.hosted_library import _hosted_row_sort_key

    references = _awkward_spectral_references(seed)
    index = _spectral_index(references)
    rng = np.random.default_rng(seed + 1)
    axis = np.linspace(150.0, 1500.0, 700)
    query = np.interp(axis, references[5]["axis"], references[5]["signal"]) + rng.normal(0.0, 0.02, axis.size)
    query = query / np.linalg.norm(query)
    peaks = [{"position": float(axis[i]), "intensity": float(query[i])} for i in (100, 300, 500)]
    config = {"metric": metric, "top_n": top_n, "minimum_score": 0.0}
    peak_config = {"prominence": 0.05, "min_distance": 6, "max_peaks": 12}

    materialized = sorted((index.reference(i) for i in range(len(index))), key=_hosted_row_sort_key)
    expected = _rank_spectral_matches(
        axis=axis, query_signal=query, observed_peaks=peaks, references=materialized,
        matching_config=config, peak_config=peak_config,
    )
    picked = spectral_prerank_shortlist(index, axis=axis, query_signal=query, matching_config=config)
    subset = sorted((index.reference(int(i)) for i in picked), key=_hosted_row_sort_key)
    actual = _rank_spectral_matches(
        axis=axis, query_signal=query, observed_peaks=peaks, references=subset,
        matching_config=config, peak_config=peak_config,
    )

    assert len(picked) < len(index)
    assert actual == expected


@pytest.mark.parametrize("metric", ["cosine", "pearson"])
def test_spectral_prerank_scores_match_the_exact_prerank(metric):
    from core.batch_runner import (
        _apply_spectral_smoothing,
        _normalize_spectral_signal,
        _spectral_prerank_scores,
        _spectral_similarity,
    )

    references = _awkward_spectral_references(5)
    index = _spectral_index(references)
    axis = np.linspace(150.0, 1500.0, 700)
    query = np.interp(axis, references[9]["axis"], references[9]["signal"])
    query = query / np.linalg.norm(query)
    scores = _spectral_prerank_scores(index, axis=axis, query_signal=query, metric=metric)

    for position, reference in enumerate(references):
        ref_axis = np.asarray(reference["axis"])
        regular = ref_axis.size >= 2 and np.all(np.isfinite(ref_axis)) and np.all(np.diff(ref_axis) > 0)
        if not regular:
            assert np.isnan(scores[position]), reference["candidate_id"]
            continue
        low, high = max(axis[0], ref_axis[0]), min(axis[-1], ref_axis[-1])
        inside = (axis >= low) & (axis <= high)
        if inside.sum() < 3 or high <= low:
            assert scores[position] == -np.inf, reference["candidate_id"]
            continue
        interpolated = np.interp(axis[inside], ref_axis, reference["signal"])
        normalized, _, _ = _normalize_spectral_signal(_apply_spectral_smoothing(interpolated, {"method": "none"}), {"method": "vector"})
        exact = ((high - low) / (axis[-1] - axis[0])) * _spectral_similarity(query[inside], normalized, metric)
        if np.isnan(exact):
            assert np.isnan(scores[position]), reference["candidate_id"]
        else:
            assert scores[position] == pytest.approx(exact, abs=1e-9), reference["candidate_id"]


@pytest.mark.parametrize("metric", ["cosine", "pearson"])
def test_spectral_similarity_never_scores_a_nan_spectrum_as_a_match(metric):
    from core.batch_runner import _spectral_similarity

    observed = np.asarray([0.1, 0.4, 0.9, 0.3])
    broken = np.asarray([0.1, np.nan, 0.8, 0.2])
    assert _spectral_similarity(observed, broken, metric) == 0.0
