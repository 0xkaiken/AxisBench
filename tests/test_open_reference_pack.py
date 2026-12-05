"""The free Open Specy reference pack is built from exactly what the hosted library searches."""

from __future__ import annotations

import csv
import io
import json
import threading
import zipfile
from pathlib import Path

import numpy as np
import pytest

from core.hosted_library import HostedLibraryCatalog, build_hosted_manifest, write_hosted_dataset
from core.open_reference_pack import OpenReferencePack, build_openspecy_pack


def _dataset(root: Path, *, provider_id: str, modality: str, entries: list[dict]) -> dict:
    relative = f"datasets/{modality.lower()}/{provider_id}/fixture"
    payload = write_hosted_dataset(
        output_dir=root / relative,
        dataset_metadata={
            "dataset_id": f"{provider_id}_{modality.lower()}_fixture",
            "provider_id": provider_id,
            "provider": provider_id,
            "modality": modality,
            "dataset_version": "fixture",
            "published_at": "2026-09-28T00:00:00Z",
        },
        entries=entries,
    )
    return {**payload, "path": relative, "active": True}


def _spectrum(candidate_id: str, axis: list[float], signal: list[float], **extra) -> dict:
    return {"candidate_id": candidate_id, "candidate_name": candidate_id.title(), "axis": axis, "signal": signal, **extra}


@pytest.fixture
def catalog(tmp_path: Path) -> HostedLibraryCatalog:
    root = tmp_path / "hosted"
    datasets = [
        _dataset(
            root,
            provider_id="openspecy",
            modality="FTIR",
            entries=[
                _spectrum("pe", [600.0, 900.0, 1200.0], [0.1, 1.0, 0.2], organization="Lab A", record_license="CC BY 4.0", citation="Lab A et al. (2023)"),
                _spectrum("pp", [600.0, 900.0], [0.5, 1.0], organization="Lab B"),
            ],
        ),
        _dataset(
            root,
            provider_id="openspecy",
            modality="RAMAN",
            entries=[_spectrum("calcite", [100.0, 200.0, 300.0, 400.0], [0.0, 0.3, 1.0, 0.1], record_license="CC BY 4.0")],
        ),
        _dataset(root, provider_id="rod", modality="RAMAN", entries=[_spectrum("rod_only", [1.0, 2.0, 3.0], [0.0, 1.0, 0.0])]),
    ]
    (root / "manifest.json").write_text(
        json.dumps(build_hosted_manifest(generated_at="2026-09-28T00:00:00Z", datasets=datasets)), encoding="utf-8"
    )
    return HostedLibraryCatalog(root)


def _member_array(archive: zipfile.ZipFile, name: str) -> np.ndarray:
    return np.load(io.BytesIO(archive.read(name)))


def test_pack_holds_only_openspecy_spectra_with_attribution(catalog, tmp_path):
    target = tmp_path / "pack.zip"
    summary = build_openspecy_pack(catalog, target)

    assert summary["counts"] == {"FTIR": 2, "RAMAN": 1}
    assert summary["record_licenses"] == {"CC BY 4.0": 2, "not stated": 1}
    with zipfile.ZipFile(target) as archive:
        rows = list(csv.DictReader(io.StringIO(archive.read("ftir/records.csv").decode("utf-8"))))
        assert [row["candidate_id"] for row in rows] == ["pe", "pp"]
        assert rows[0]["organization"] == "Lab A" and rows[0]["record_license"] == "CC BY 4.0"
        assert rows[0]["citation"] == "Lab A et al. (2023)" and rows[1]["citation"] == ""
        offsets = _member_array(archive, "ftir/offsets.npy")
        x = _member_array(archive, "ftir/wavenumber.npy")
        y = _member_array(archive, "ftir/intensity.npy")
        assert offsets.tolist() == [0, 3, 5]
        assert x[offsets[1] : offsets[2]].tolist() == [600.0, 900.0]
        assert y[offsets[0] : offsets[1]] == pytest.approx([0.1, 1.0, 0.2])
        raman = list(csv.DictReader(io.StringIO(archive.read("raman/records.csv").decode("utf-8"))))
        assert [row["candidate_id"] for row in raman] == ["calcite"]  # ROD stays out
        readme = archive.read("README.md").decode("utf-8")
        assert "10.1021/acs.analchem.1c00123" in readme
        assert {"manifest.json", "export_csv.py"} <= set(archive.namelist())


def test_missing_values_from_r_are_blanked(tmp_path):
    root = tmp_path / "hosted"
    datasets = [
        _dataset(
            root,
            provider_id="openspecy",
            modality="RAMAN",
            entries=[_spectrum("anatase", [1.0, 2.0, 3.0], [0.0, 1.0, 0.5], record_license="<NA>", source_url="<NA>")],
        )
    ]
    (root / "manifest.json").write_text(
        json.dumps(build_hosted_manifest(generated_at="2026-09-28T00:00:00Z", datasets=datasets)), encoding="utf-8"
    )
    target = tmp_path / "pack.zip"
    summary = build_openspecy_pack(HostedLibraryCatalog(root), target)
    assert summary["record_licenses"] == {"not stated": 1}
    with zipfile.ZipFile(target) as archive:
        row = next(csv.DictReader(io.StringIO(archive.read("raman/records.csv").decode("utf-8"))))
        readme = archive.read("README.md").decode("utf-8")
    assert row["record_license"] == "" and row["source_url"] == ""
    assert "treated as\nnon-commercial" in readme


def test_pack_is_built_in_background_and_then_served(catalog, tmp_path):
    pack = OpenReferencePack(catalog, cache_dir=tmp_path / "open-data")
    assert pack.ready_path() is None  # the first request starts the build
    thread = pack.build_in_background()
    if thread is not None:
        thread.join(timeout=30)
    path = pack.ready_path()
    assert path is not None and path.is_file()
    assert path.name.startswith("axisbench-openspecy-reference-pack-")


def test_download_route_is_public_even_when_auth_is_required(catalog, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from backend.app import create_app

    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("MATERIALSCOPE_LIBRARY_HOSTED_ROOT", str(catalog.root))
    monkeypatch.setenv("MATERIALSCOPE_LIBRARY_INDEX_CACHE", str(tmp_path / "cache"))
    client = TestClient(create_app(api_token="test-token", principal_required=True))

    first = client.get("/open-data/openspecy.zip")
    assert first.status_code in {200, 503}
    for thread in threading.enumerate():
        if thread.name == "openspecy-pack-build":
            thread.join(timeout=30)
    response = client.get("/open-data/openspecy.zip")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert "axisbench-openspecy-reference-pack.zip" in response.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert "ftir/records.csv" in archive.namelist()


def test_pack_is_rebuilt_when_entries_are_enriched_in_place(catalog):
    from core.open_reference_pack import pack_signature

    before = pack_signature(catalog)
    entries = catalog.root / "datasets/ftir/openspecy/fixture/entries.jsonl"
    entries.write_text(entries.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    assert pack_signature(catalog) != before
