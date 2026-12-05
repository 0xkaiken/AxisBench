from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from core.hosted_library import HostedLibraryCatalog, ensure_local_dev_hosted_catalog
from tools.build_reference_library_mirror import main as build_mirror_main
from tools.ingest_cod import main as ingest_cod_main
from tools.ingest_materials_project import main as ingest_materials_project_main
from tools.ingest_openspecy import main as ingest_openspecy_main
from tools.ingest_rod import main as ingest_rod_main
from tools.publish_hosted_library import main as publish_hosted_main
from tools.library_ingest.providers import normalize_openspecy_record

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures" / "reference_library_ingest"
GENERATED_AT = "2026-03-14T00:00:00Z"
DATASET_VERSION = "2026.03.fixture"


def _write_json(path: Path, payload: object) -> Path:
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _build_seed_xrd_normalized_root(tmp_path: Path) -> Path:
    pytest.importorskip("pymatgen")
    normalized_root = tmp_path / "reference_library_ingest_seed"
    job_state_root = tmp_path / "reference_library_jobs_seed"

    ingest_cod_main(
        [
            "--manifest",
            str(FIXTURE_ROOT / "cod_records.json"),
            "--output-root",
            str(normalized_root),
            "--generated-at",
            GENERATED_AT,
            "--provider-dataset-version",
            DATASET_VERSION,
            "--job-state-root",
            str(job_state_root),
        ]
    )
    ingest_materials_project_main(
        [
            "--input-json",
            str(FIXTURE_ROOT / "materials_project_records.json"),
            "--output-root",
            str(normalized_root),
            "--generated-at",
            GENERATED_AT,
            "--provider-dataset-version",
            DATASET_VERSION,
            "--job-state-root",
            str(job_state_root),
        ]
    )
    return normalized_root


@pytest.mark.usefixtures("tmp_path")
def test_cod_ingest_normalizes_cif_records(tmp_path):
    pytest.importorskip("pymatgen")
    manifest_path = _write_json(
        tmp_path / "cod_records.json",
        [
            {
                "source_id": "1002",
                "candidate_name": "Sodium Chloride",
                "formula": "NaCl",
                "cif_path": str(FIXTURE_ROOT / "cod" / "cod_nacl.cif"),
            },
            {
                "source_id": "1001",
                "candidate_name": "Silicon",
                "formula": "Si",
                "cif_path": str(FIXTURE_ROOT / "cod" / "cod_si.cif"),
            },
        ],
    )
    output_root = tmp_path / "reference_library_ingest"

    ingest_cod_main(
        [
            "--manifest",
            str(manifest_path),
            "--output-root",
            str(output_root),
            "--generated-at",
            GENERATED_AT,
            "--provider-dataset-version",
            DATASET_VERSION,
            "--chunk-size",
            "1",
        ]
    )

    provider_root = output_root / "cod"
    package_dirs = sorted(path for path in provider_root.iterdir() if path.is_dir())
    assert [path.name for path in package_dirs] == ["cod_xrd_0001", "cod_xrd_0002"]

    spec = _read_json(package_dirs[0] / "package_spec.json")
    assert spec["analysis_type"] == "XRD"
    assert spec["provider"] == "COD"
    assert spec["version"] == f"{DATASET_VERSION}-b1"

    rows = _read_jsonl(package_dirs[0] / "entries.jsonl")
    assert len(rows) == 1
    assert rows[0]["source_id"] == "1001"
    assert rows[0]["candidate_name"] == "Silicon"
    assert rows[0]["peaks"]
    assert all("d_spacing" in peak for peak in rows[0]["peaks"])


@pytest.mark.usefixtures("tmp_path")
def test_materials_project_ingest_normalizes_fixture_records(tmp_path):
    pytest.importorskip("pymatgen")
    fixture_path = _write_json(
        tmp_path / "materials_project_records.json",
        [
            {
                "material_id": "mp-22862",
                "formula_pretty": "NaCl",
                "structure_cif_path": str(FIXTURE_ROOT / "materials_project" / "mp_22862_nacl.cif"),
                "last_updated": "2026-03-10T00:00:00Z",
            },
            {
                "material_id": "mp-149",
                "formula_pretty": "Si",
                "structure_cif_path": str(FIXTURE_ROOT / "materials_project" / "mp_149_si.cif"),
                "last_updated": "2026-03-11T00:00:00Z",
            },
        ],
    )
    output_root = tmp_path / "reference_library_ingest"

    ingest_materials_project_main(
        [
            "--input-json",
            str(fixture_path),
            "--output-root",
            str(output_root),
            "--generated-at",
            GENERATED_AT,
            "--provider-dataset-version",
            DATASET_VERSION,
            "--chunk-size",
            "1",
        ]
    )

    provider_root = output_root / "materials_project"
    package_dirs = sorted(path for path in provider_root.iterdir() if path.is_dir())
    assert [path.name for path in package_dirs] == ["materials_project_xrd_0001", "materials_project_xrd_0002"]

    rows = _read_jsonl(package_dirs[0] / "entries.jsonl")
    assert len(rows) == 1
    assert rows[0]["source_id"] == "mp-149"
    assert rows[0]["candidate_id"] == "materials_project_mp_149"
    assert rows[0]["formula"] == "Si"
    assert rows[0]["source_url"].endswith("/materials/mp-149")


def test_openspecy_ingest_splits_modalities_and_normalizes_signals(tmp_path):
    output_root = tmp_path / "reference_library_ingest"

    ingest_openspecy_main(
        [
            "--input-json",
            str(FIXTURE_ROOT / "openspecy" / "records.json"),
            "--output-root",
            str(output_root),
            "--generated-at",
            GENERATED_AT,
            "--provider-dataset-version",
            DATASET_VERSION,
            "--chunk-size",
            "2",
        ]
    )

    provider_root = output_root / "openspecy"
    package_dirs = sorted(path for path in provider_root.iterdir() if path.is_dir())
    assert [path.name for path in package_dirs] == ["openspecy_ftir_0001", "openspecy_raman_0001"]

    ftir_rows = _read_jsonl(provider_root / "openspecy_ftir_0001" / "entries.jsonl")
    assert [row["source_id"] for row in ftir_rows] == ["ftir-001", "ftir-002"]
    assert ftir_rows[0]["axis"] == sorted(ftir_rows[0]["axis"])
    assert min(ftir_rows[0]["signal"]) == 0.0
    assert max(ftir_rows[0]["signal"]) == 1.0

    raman_rows = _read_jsonl(provider_root / "openspecy_raman_0001" / "entries.jsonl")
    assert len(raman_rows) == 1
    assert raman_rows[0]["candidate_name"] == "Graphite"


def test_rod_ingest_normalizes_jcamp_fixture(tmp_path):
    manifest_path = _write_json(
        tmp_path / "rod_records.json",
        [
            {
                "source_id": "2001",
                "candidate_name": "Calcite",
                "jcamp_path": str(FIXTURE_ROOT / "rod" / "calcite_2001.jdx"),
            }
        ],
    )
    output_root = tmp_path / "reference_library_ingest"

    ingest_rod_main(
        [
            "--manifest",
            str(manifest_path),
            "--output-root",
            str(output_root),
            "--generated-at",
            GENERATED_AT,
            "--provider-dataset-version",
            DATASET_VERSION,
        ]
    )

    package_dir = output_root / "rod" / "rod_raman_0001"
    spec = _read_json(package_dir / "package_spec.json")
    rows = _read_jsonl(package_dir / "entries.jsonl")

    assert spec["analysis_type"] == "RAMAN"
    assert rows[0]["candidate_name"] == "Calcite"
    assert rows[0]["axis"] == [100.0, 200.0, 300.0, 400.0, 500.0]
    assert rows[0]["signal"][2] == 1.0
    assert rows[0]["source_url"].endswith("2001.rod")


@pytest.mark.usefixtures("tmp_path")
def test_mirror_builder_consumes_normalized_root_before_legacy_source(tmp_path):
    pytest.importorskip("pymatgen")
    normalized_root = tmp_path / "reference_library_ingest"

    ingest_cod_main(
        [
            "--manifest",
            str(
                _write_json(
                    tmp_path / "cod_records.json",
                    [
                        {
                            "source_id": "1001",
                            "candidate_name": "Silicon",
                            "cif_path": str(FIXTURE_ROOT / "cod" / "cod_si.cif"),
                        },
                        {
                            "source_id": "1002",
                            "candidate_name": "Sodium Chloride",
                            "cif_path": str(FIXTURE_ROOT / "cod" / "cod_nacl.cif"),
                        },
                    ],
                )
            ),
            "--output-root",
            str(normalized_root),
            "--generated-at",
            GENERATED_AT,
            "--provider-dataset-version",
            DATASET_VERSION,
            "--chunk-size",
            "1",
        ]
    )
    ingest_materials_project_main(
        [
            "--input-json",
            str(
                _write_json(
                    tmp_path / "mp_records.json",
                    [
                        {
                            "material_id": "mp-149",
                            "formula_pretty": "Si",
                            "structure_cif_path": str(FIXTURE_ROOT / "materials_project" / "mp_149_si.cif"),
                        },
                        {
                            "material_id": "mp-22862",
                            "formula_pretty": "NaCl",
                            "structure_cif_path": str(FIXTURE_ROOT / "materials_project" / "mp_22862_nacl.cif"),
                        },
                    ],
                )
            ),
            "--output-root",
            str(normalized_root),
            "--generated-at",
            GENERATED_AT,
            "--provider-dataset-version",
            DATASET_VERSION,
            "--chunk-size",
            "1",
        ]
    )
    ingest_openspecy_main(
        [
            "--input-json",
            str(FIXTURE_ROOT / "openspecy" / "records.json"),
            "--output-root",
            str(normalized_root),
            "--generated-at",
            GENERATED_AT,
            "--provider-dataset-version",
            DATASET_VERSION,
            "--chunk-size",
            "2",
        ]
    )
    ingest_rod_main(
        [
            "--manifest",
            str(
                _write_json(
                    tmp_path / "rod_records.json",
                    [
                        {
                            "source_id": "2001",
                            "candidate_name": "Calcite",
                            "jcamp_path": str(FIXTURE_ROOT / "rod" / "calcite_2001.jdx"),
                        }
                    ],
                )
            ),
            "--output-root",
            str(normalized_root),
            "--generated-at",
            GENERATED_AT,
            "--provider-dataset-version",
            DATASET_VERSION,
        ]
    )

    mirror_root = tmp_path / "mirror"
    build_mirror_main(
        [
            "--normalized-root",
            str(normalized_root),
            "--source",
            str(FIXTURE_ROOT / "legacy_seed.json"),
            "--output",
            str(mirror_root),
        ]
    )

    manifest = _read_json(mirror_root / "manifest.json")
    assert {provider["name"] for provider in manifest["providers"]} == {"COD", "Materials Project", "OpenSpecy", "ROD"}
    assert len(manifest["packages"]) == 7
    assert {package["package_id"] for package in manifest["packages"]} >= {
        "cod_xrd_0001",
        "materials_project_xrd_0001",
        "openspecy_ftir_0001",
        "openspecy_raman_0001",
        "rod_raman_0001",
    }
    assert all((mirror_root / "packages" / package["archive_name"]).exists() for package in manifest["packages"])
    assert "legacy_ftir_fixture" not in {package["package_id"] for package in manifest["packages"]}


def test_mirror_builder_falls_back_to_legacy_seed_when_normalized_root_is_empty(tmp_path):
    mirror_root = tmp_path / "mirror"
    build_mirror_main(
        [
            "--normalized-root",
            str(tmp_path / "missing-normalized-root"),
            "--source",
            str(FIXTURE_ROOT / "legacy_seed.json"),
            "--output",
            str(mirror_root),
        ]
    )

    manifest = _read_json(mirror_root / "manifest.json")
    assert [package["package_id"] for package in manifest["packages"]] == ["legacy_ftir_fixture"]
    assert (mirror_root / "packages" / "legacy_ftir_fixture-2026.03.fixture.zip").exists()


def test_openspecy_ingest_resume_uses_job_state_pending_buffer(tmp_path):
    output_root = tmp_path / "reference_library_ingest"
    state_root = tmp_path / "reference_library_jobs"
    records = _read_json(FIXTURE_ROOT / "openspecy" / "records.json")
    _, first_entry = normalize_openspecy_record(
        records[0],
        generated_at=GENERATED_AT,
        provider_dataset_version=DATASET_VERSION,
    )
    state_path = state_root / "openspecy" / f"{DATASET_VERSION.replace('.', '_')}.json"
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(
        json.dumps(
            {
                "provider_id": "openspecy",
                "provider_dataset_version": DATASET_VERSION,
                "cursor": 1,
                "processed_count": 1,
                "failed_count": 0,
                "last_successful_ingest_at": GENERATED_AT,
                "sampled_failures": [],
                "next_chunk_index_by_analysis_type": {"FTIR": 1},
                "pending_entries_by_analysis_type": {"FTIR": [first_entry]},
                "emitted_package_ids": [],
                "completed": False,
                "completed_at": "",
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    ingest_openspecy_main(
        [
            "--input-json",
            str(FIXTURE_ROOT / "openspecy" / "records.json"),
            "--output-root",
            str(output_root),
            "--generated-at",
            GENERATED_AT,
            "--provider-dataset-version",
            DATASET_VERSION,
            "--chunk-size",
            "2",
            "--resume",
            "--job-state-root",
            str(state_root),
        ]
    )

    ftir_rows = _read_jsonl(output_root / "openspecy" / "openspecy_ftir_0001" / "entries.jsonl")
    assert [row["source_id"] for row in ftir_rows] == ["ftir-001", "ftir-002"]
    state = _read_json(state_path)
    assert state["processed_count"] == 3
    assert state["pending_entries_by_analysis_type"]["FTIR"] == []
    assert state["completed"] is True


@pytest.mark.usefixtures("tmp_path")
def test_publish_hosted_library_builds_hosted_manifest_and_coverage(tmp_path):
    pytest.importorskip("pymatgen")
    normalized_root = tmp_path / "reference_library_ingest"
    job_state_root = tmp_path / "reference_library_jobs"

    ingest_cod_main(
        [
            "--manifest",
            str(
                _write_json(
                    tmp_path / "cod_records.json",
                    [
                        {
                            "source_id": "1001",
                            "candidate_name": "Silicon",
                            "cif_path": str(FIXTURE_ROOT / "cod" / "cod_si.cif"),
                        },
                        {
                            "source_id": "1002",
                            "candidate_name": "Sodium Chloride",
                            "cif_path": str(FIXTURE_ROOT / "cod" / "cod_nacl.cif"),
                        },
                    ],
                )
            ),
            "--output-root",
            str(normalized_root),
            "--generated-at",
            GENERATED_AT,
            "--provider-dataset-version",
            DATASET_VERSION,
            "--job-state-root",
            str(job_state_root),
        ]
    )
    ingest_materials_project_main(
        [
            "--input-json",
            str(
                _write_json(
                    tmp_path / "mp_records.json",
                    [
                        {
                            "material_id": "mp-149",
                            "formula_pretty": "Si",
                            "structure_cif_path": str(FIXTURE_ROOT / "materials_project" / "mp_149_si.cif"),
                        },
                        {
                            "material_id": "mp-22862",
                            "formula_pretty": "NaCl",
                            "structure_cif_path": str(FIXTURE_ROOT / "materials_project" / "mp_22862_nacl.cif"),
                        },
                    ],
                )
            ),
            "--output-root",
            str(normalized_root),
            "--generated-at",
            GENERATED_AT,
            "--provider-dataset-version",
            DATASET_VERSION,
            "--job-state-root",
            str(job_state_root),
        ]
    )
    ingest_openspecy_main(
        [
            "--input-json",
            str(FIXTURE_ROOT / "openspecy" / "records.json"),
            "--output-root",
            str(normalized_root),
            "--generated-at",
            GENERATED_AT,
            "--provider-dataset-version",
            DATASET_VERSION,
            "--job-state-root",
            str(job_state_root),
        ]
    )
    ingest_rod_main(
        [
            "--manifest",
            str(
                _write_json(
                    tmp_path / "rod_records.json",
                    [
                        {
                            "source_id": "2001",
                            "candidate_name": "Calcite",
                            "jcamp_path": str(FIXTURE_ROOT / "rod" / "calcite_2001.jdx"),
                        }
                    ],
                )
            ),
            "--output-root",
            str(normalized_root),
            "--generated-at",
            GENERATED_AT,
            "--provider-dataset-version",
            DATASET_VERSION,
            "--job-state-root",
            str(job_state_root),
        ]
    )

    hosted_root = tmp_path / "reference_library_hosted"
    publish_hosted_main(
        [
            "--normalized-root",
            str(normalized_root),
            "--output-root",
            str(hosted_root),
            "--job-state-root",
            str(job_state_root),
        ]
    )

    manifest = _read_json(hosted_root / "manifest.json")
    assert len(manifest["datasets"]) == 5
    assert sum(1 for item in manifest["datasets"] if item["active"]) == 5
    catalog = HostedLibraryCatalog(hosted_root)
    coverage = catalog.coverage()
    assert coverage["FTIR"]["total_candidate_count"] == 2
    assert coverage["FTIR"]["providers"]["openspecy"]["dataset_version"] == DATASET_VERSION
    assert coverage["RAMAN"]["total_candidate_count"] == 2
    assert set(coverage["RAMAN"]["providers"]) == {"openspecy", "rod"}
    assert coverage["XRD"]["total_candidate_count"] == 4
    assert set(coverage["XRD"]["providers"]) == {"cod", "materials_project"}
    assert coverage["XRD"]["coverage_tier"] == "seed_dev"
    assert coverage["XRD"]["coverage_warning_code"] == "xrd_seed_coverage_only"
    raman_entries = catalog.load_entries("RAMAN")
    assert raman_entries[0]["package_version"] == DATASET_VERSION
    assert raman_entries[0]["provider_dataset_version"] == DATASET_VERSION
    assert raman_entries[0]["canonical_material_key"]


def test_publish_hosted_library_defaults_to_generated_build_corpus(tmp_path, monkeypatch):
    normalized_root = _build_seed_xrd_normalized_root(tmp_path)
    hosted_root = tmp_path / "reference_library_hosted"
    build_root = tmp_path / "build"
    default_root = build_root / "reference_library_ingest"
    default_root.parent.mkdir(parents=True, exist_ok=True)
    # Windows file watchers (indexer/AV) can transiently hold the freshly
    # written seed tree; os.rename then fails with WinError 5. Retry briefly —
    # the lock is a momentary scan, not a real conflict.
    for _attempt in range(10):
        try:
            normalized_root.rename(default_root)
            break
        except PermissionError:
            time.sleep(0.2)
    else:
        normalized_root.rename(default_root)
    monkeypatch.chdir(tmp_path)
    # Sandbox PROJECT_ROOT/build discovery so a developer machine's real
    # build/ corpus cannot outrank (or mask) this test's generated corpus.
    monkeypatch.setattr("core.hosted_library.PROJECT_ROOT", tmp_path)

    publish_hosted_main(
        [
            "--output-root",
            str(hosted_root),
            "--job-state-root",
            str(tmp_path / "reference_library_jobs_publish"),
        ]
    )

    coverage = HostedLibraryCatalog(hosted_root).coverage()
    assert coverage["XRD"]["total_candidate_count"] == 4
    assert coverage["XRD"]["providers"]["cod"]["candidate_count"] == 2
    assert coverage["XRD"]["providers"]["materials_project"]["candidate_count"] == 2
    assert coverage["XRD"]["coverage_tier"] == "seed_dev"
    assert coverage["XRD"]["coverage_warning_code"] == "xrd_seed_coverage_only"


def test_ensure_local_dev_keeps_seed_manifest_without_richer_corpus(tmp_path):
    normalized_root = _build_seed_xrd_normalized_root(tmp_path)
    hosted_root = tmp_path / "reference_library_hosted"
    hosted_root.mkdir(parents=True, exist_ok=True)

    # Create a minimal seed manifest with only 6 XRD entries
    seed_manifest = {
        "version": "1.0",
        "datasets": [
            {
                "dataset_id": "xrd_cod_seed",
                "modality": "XRD",
                "provider_id": "cod",
                "candidate_count": 4,
                "active": True,
            },
            {
                "dataset_id": "xrd_mp_seed",
                "modality": "XRD",
                "provider_id": "materials_project",
                "candidate_count": 2,
                "active": True,
            },
        ],
    }
    (hosted_root / "manifest.json").write_text(
        json.dumps(seed_manifest, indent=2), encoding="utf-8"
    )

    result = ensure_local_dev_hosted_catalog(
        hosted_root=hosted_root,
        normalized_root=normalized_root,
        job_state_root=tmp_path / "reference_library_jobs_ensure",
        dev_mode=True,
    )

    assert result["state"] == "already_present"
    assert result["upgrade_reason"] == "candidate_not_richer"
    assert result["previous_coverage_tier"] == "seed_dev"
    assert result["previous_xrd_count"] == 6

    coverage = HostedLibraryCatalog(hosted_root).coverage()
    assert coverage["XRD"]["total_candidate_count"] == 6
    assert coverage["XRD"]["coverage_tier"] == "seed_dev"


def test_hosted_catalog_refresh_reloads_generated_xrd_corpus_after_republish(tmp_path):
    seed_root = _build_seed_xrd_normalized_root(tmp_path)
    refreshed_root = _build_seed_xrd_normalized_root(tmp_path / "refreshed")
    hosted_root = tmp_path / "reference_library_hosted"

    publish_hosted_main(
        [
            "--normalized-root",
            str(seed_root),
            "--output-root",
            str(hosted_root),
            "--job-state-root",
            str(tmp_path / "reference_library_jobs_publish_a"),
            "--clean",
        ]
    )
    catalog = HostedLibraryCatalog(hosted_root)
    assert catalog.coverage()["XRD"]["total_candidate_count"] == 4
    assert catalog.coverage()["XRD"]["coverage_tier"] == "seed_dev"

    publish_hosted_main(
        [
            "--normalized-root",
            str(refreshed_root),
            "--output-root",
            str(hosted_root),
            "--job-state-root",
            str(tmp_path / "reference_library_jobs_publish_b"),
            "--clean",
        ]
    )

    refreshed_manifest = catalog.refresh()
    assert refreshed_manifest["datasets"]
    refreshed_coverage = catalog.coverage()["XRD"]
    assert refreshed_coverage["total_candidate_count"] == 4
    assert refreshed_coverage["providers"]["cod"]["candidate_count"] == 2
    assert refreshed_coverage["providers"]["materials_project"]["candidate_count"] == 2
    assert refreshed_coverage["coverage_tier"] == "seed_dev"


def _publish_seed_catalog(tmp_path: Path) -> tuple[HostedLibraryCatalog, Path]:
    normalized_root = _build_seed_xrd_normalized_root(tmp_path)
    hosted_root = tmp_path / "reference_library_hosted"
    publish_hosted_main(
        [
            "--normalized-root",
            str(normalized_root),
            "--output-root",
            str(hosted_root),
            "--job-state-root",
            str(tmp_path / "reference_library_jobs_publish"),
        ]
    )
    return HostedLibraryCatalog(hosted_root), hosted_root


def test_coverage_tolerates_manifest_only_dataset_without_artifacts(tmp_path):
    catalog, hosted_root = _publish_seed_catalog(tmp_path)
    baseline = catalog.coverage()["XRD"]["total_candidate_count"]
    assert baseline == 4

    manifest_path = hosted_root / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["datasets"].append(
        {
            # Manifest-only stub: declared counts, no bundle artifacts at all.
            "dataset_id": "cod_xrd_manifest_only",
            "provider_id": "cod",
            "provider": "COD",
            "modality": "XRD",
            "dataset_version": "2026.03.stub",
            "published_at": GENERATED_AT,
            "candidate_count": 5,
            "deduped_candidate_count": 0,
            "active": True,
        }
    )
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    refreshed_catalog = HostedLibraryCatalog(hosted_root)
    xrd = refreshed_catalog.coverage()["XRD"]
    assert xrd["total_candidate_count"] == baseline + 5

    # A published dataset whose peak arrays and entry rows were truncated away is tolerated too.
    dataset_dir = next((hosted_root / "datasets").rglob("2026.03.fixture"))
    artifact = dataset_dir / "arrays" / "position.npy"
    assert artifact.exists()
    artifact.unlink()
    (dataset_dir / "entries.jsonl").unlink()
    truncation_catalog = HostedLibraryCatalog(hosted_root)
    assert truncation_catalog.coverage()["XRD"]["total_candidate_count"] == baseline + 5


def test_coverage_propagates_unrelated_io_errors(tmp_path, monkeypatch):
    catalog, _hosted_root = _publish_seed_catalog(tmp_path)

    def _denied(self, dataset):
        raise PermissionError(f"denied: {dataset.get('dataset_id')}")

    monkeypatch.setattr(HostedLibraryCatalog, "_dataset_rows", _denied)
    with pytest.raises(PermissionError):
        catalog.coverage()
