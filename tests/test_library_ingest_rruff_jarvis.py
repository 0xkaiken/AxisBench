from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from tools.ingest_jarvis import main as ingest_jarvis_main
from tools.ingest_rruff import main as ingest_rruff_main
from tools.library_ingest.providers import (
    XRDPatternOptions,
    classify_rruff_file,
    iter_rruff_archive_records,
    normalize_rruff_dif_record,
    parse_rruff_file_name,
)

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures" / "reference_library_ingest"
RRUFF_ROOT = FIXTURE_ROOT / "rruff"
GENERATED_AT = "2026-09-28T00:00:00Z"
DATASET_VERSION = "2026.09.fixture"


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _zip_fixture_dir(source: Path, target: Path) -> Path:
    with zipfile.ZipFile(target, "w") as archive:
        for path in sorted(source.glob("*.txt")):
            archive.write(path, arcname=path.name)
    return target


def _common_args(output_root: Path, job_root: Path) -> list[str]:
    return [
        "--output-root",
        str(output_root),
        "--job-state-root",
        str(job_root),
        "--generated-at",
        GENERATED_AT,
        "--provider-dataset-version",
        DATASET_VERSION,
    ]


def test_rruff_file_names_are_classified_by_technique():
    raman = parse_rruff_file_name("Abelsonite__R070007__Raman__532______Raman_Data_Processed__cd49494835f9f72e0d7c172ad2b4.txt")
    assert raman["mineral"] == "Abelsonite"
    assert raman["sample_id"] == "R070007"
    assert raman["file_hash"] == "cd49494835f9f72e0d7c172ad2b4"

    assert classify_rruff_file(raman["file_name"]) == "RAMAN"
    assert classify_rruff_file("Abelsonite__R070007__Raman__532______Raman_Data_RAW__d75977185d1eb71b495c95091041.txt") == ""
    assert classify_rruff_file("Actinolite__R050336-1__Infrared__Infrared_Data_RAW__e4dfa4f4d11c401b7a9615d8bbc4.txt") == "FTIR"
    assert classify_rruff_file("Actinolite__R040063-1__Powder__DIF_File__2d4e3cfca6335429691913bc7ac4.txt") == "XRD"
    assert classify_rruff_file("Actinolite__R040063-1__Powder__XY_Processed__2d4e3cfca6335429691913bc7ac4.txt") == ""


def test_rruff_archive_skips_raw_raman(tmp_path):
    archive = _zip_fixture_dir(RRUFF_ROOT, tmp_path / "rruff.zip")

    records = iter_rruff_archive_records(archive)

    assert sorted(record["analysis_type"] for record in records) == ["FTIR", "RAMAN", "XRD"]
    assert records == sorted(iter_rruff_archive_records(RRUFF_ROOT), key=lambda item: item["file_name"])


def test_rruff_dif_doublet_table_is_reindexed_to_target_wavelength():
    path = next(RRUFF_ROOT.glob("Quartz__*DIF_File*.txt"))

    analysis_type, entry = normalize_rruff_dif_record(
        {"file_name": path.name, "path": str(path)},
        generated_at=GENERATED_AT,
        provider_dataset_version=DATASET_VERSION,
        options=XRDPatternOptions(wavelength_angstrom=1.5406),
    )

    assert analysis_type == "XRD"
    assert entry["candidate_id"] == "rruff_xrd_r000002_9"
    assert entry["candidate_name"] == "Quartz"
    assert entry["source_url"].endswith("/R000002")
    # The d = 0.897 Å reflection falls past 90° 2θ and is dropped.
    assert [peak["d_spacing"] for peak in entry["peaks"]] == [1.818, 3.3435, 4.255]
    strongest = max(entry["peaks"], key=lambda peak: peak["intensity"])
    assert strongest["intensity"] == 1.0
    assert strongest["position"] == pytest.approx(26.64, abs=0.01)


def test_rruff_ingest_emits_one_package_per_modality(tmp_path):
    archive = _zip_fixture_dir(RRUFF_ROOT, tmp_path / "rruff.zip")
    output_root = tmp_path / "reference_library_ingest"

    ingest_rruff_main(["--archive", str(archive), *_common_args(output_root, tmp_path / "jobs")])

    provider_root = output_root / "rruff"
    assert sorted(path.name for path in provider_root.iterdir()) == ["rruff_ftir_0001", "rruff_raman_0001", "rruff_xrd_0001"]

    raman_spec = _read_json(provider_root / "rruff_raman_0001" / "package_spec.json")
    assert raman_spec["provider"] == "RRUFF"
    assert raman_spec["analysis_type"] == "RAMAN"
    assert "Lafuente" in raman_spec["license_text"]

    (raman,) = _read_jsonl(provider_root / "rruff_raman_0001" / "entries.jsonl")
    assert raman["candidate_name"] == "Calcite"
    assert raman["candidate_id"] == "rruff_raman_r000001_532_00000000"
    assert raman["source_url"] == "https://example.invalid/rruff/R000001"
    assert raman["formula"] == "Ca(CO3)"
    assert raman["laser_wavelength_nm"] == "532"
    assert raman["axis"][raman["signal"].index(1.0)] == 1086.0

    (ftir,) = _read_jsonl(provider_root / "rruff_ftir_0001" / "entries.jsonl")
    assert ftir["source_id"] == "R000001-1"
    assert ftir["axis"] == [700.0, 876.0, 1394.0, 1800.0]
    assert ftir["axis"][ftir["signal"].index(1.0)] == 1394.0
    assert ftir["source_url"].endswith("/R000001")


def test_jarvis_ingest_filters_unstable_structures(tmp_path):
    pytest.importorskip("pymatgen")
    output_root = tmp_path / "reference_library_ingest"

    ingest_jarvis_main(
        [
            "--input-json",
            str(FIXTURE_ROOT / "jarvis" / "dft_3d_records.json"),
            *_common_args(output_root, tmp_path / "jobs"),
        ]
    )

    package_dir = output_root / "jarvis" / "jarvis_xrd_0001"
    spec = _read_json(package_dir / "package_spec.json")
    rows = _read_jsonl(package_dir / "entries.jsonl")

    assert spec["provider"] == "JARVIS-DFT"
    assert spec["license_name"] == "CC-BY-4.0"
    # JVASP-99999 sits 0.45 eV/atom above the hull and is skipped; "na" ehull is kept.
    assert [row["source_id"] for row in rows] == ["JVASP-1002", "JVASP-23862"]

    silicon, rock_salt = rows
    assert silicon["candidate_name"] == "Si (Fd-3m)"
    assert silicon["energy_above_hull_ev_per_atom"] == 0.0
    assert silicon["source_url"].endswith("/JVASP-1002.xml")
    # Fixture lattice a = 5.468 Å (DFT-relaxed): d(111) = 3.157 Å -> 28.25° 2θ at Cu Kα.
    si_111 = max(silicon["peaks"], key=lambda peak: peak["intensity"])
    assert si_111["position"] == pytest.approx(28.25, abs=0.02)

    assert "energy_above_hull_ev_per_atom" not in rock_salt
    assert max(rock_salt["peaks"], key=lambda peak: peak["intensity"])["position"] == pytest.approx(31.7, abs=0.2)


def test_jarvis_ingest_can_select_single_jid(tmp_path):
    pytest.importorskip("pymatgen")
    output_root = tmp_path / "reference_library_ingest"

    ingest_jarvis_main(
        [
            "--input-json",
            str(FIXTURE_ROOT / "jarvis" / "dft_3d_records.json"),
            "--jid",
            "JVASP-99999",
            "--max-ehull",
            "-1",
            *_common_args(output_root, tmp_path / "jobs"),
        ]
    )

    rows = _read_jsonl(output_root / "jarvis" / "jarvis_xrd_0001" / "entries.jsonl")
    assert [row["source_id"] for row in rows] == ["JVASP-99999"]


def test_cod_record_with_site_occupancy_over_one_still_parses():
    pytest.importorskip("pymatgen")
    from tools.library_ingest.providers import normalize_cod_xrd_record

    cif = (FIXTURE_ROOT / "cod" / "cod_overoccupied.cif").read_text(encoding="utf-8")
    analysis_type, entry = normalize_cod_xrd_record(
        {"source_id": "9999999", "structure_cif": cif},
        generated_at=GENERATED_AT,
        provider_dataset_version=DATASET_VERSION,
        options=XRDPatternOptions(),
    )

    assert analysis_type == "XRD"
    assert entry["candidate_name"] == "Fixture halite"
    assert entry["peaks"]


def test_cod_record_given_only_a_cif_path_reads_it_in_the_worker():
    pytest.importorskip("pymatgen")
    from tools.library_ingest.providers import normalize_cod_xrd_record

    _analysis_type, entry = normalize_cod_xrd_record(
        {"source_id": "9999998", "cif_path": str(FIXTURE_ROOT / "cod" / "cod_overoccupied.cif")},
        generated_at=GENERATED_AT,
        provider_dataset_version=DATASET_VERSION,
        options=XRDPatternOptions(),
    )

    # The mineral name comes from the CIF text, so the file must have been read, not just parsed.
    assert entry["candidate_name"] == "Fixture halite"
    assert entry["peaks"]
