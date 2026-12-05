"""Open Specy citations are added to a published library without touching its spectra."""

from __future__ import annotations

import json
from pathlib import Path

from core.hosted_library import build_hosted_manifest, write_hosted_dataset
from tools.add_openspecy_citations import add_openspecy_citations


def _library(root: Path) -> Path:
    datasets = []
    for provider_id, relative in (("openspecy", "datasets/ftir/openspecy/v1"), ("rruff", "datasets/ftir/rruff/v1")):
        payload = write_hosted_dataset(
            output_dir=root / relative,
            dataset_metadata={"dataset_id": f"{provider_id}_ftir", "provider_id": provider_id, "modality": "FTIR"},
            entries=[
                {"candidate_id": f"{provider_id}_a", "source_id": "a", "axis": [1.0, 2.0, 3.0], "signal": [0.0, 1.0, 0.0]},
                {"candidate_id": f"{provider_id}_b", "source_id": "b", "axis": [1.0, 2.0, 3.0], "signal": [1.0, 0.0, 1.0]},
            ],
        )
        datasets.append({**payload, "path": relative, "active": True})
    (root / "manifest.json").write_text(json.dumps(build_hosted_manifest(generated_at="2026-10-08T00:00:00Z", datasets=datasets)))
    return root


def _entries(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_report_only_changes_nothing(tmp_path):
    root = _library(tmp_path)
    entries = root / "datasets/ftir/openspecy/v1/entries.jsonl"
    before = entries.read_bytes()
    report = add_openspecy_citations(root, {"a": "Lenz et al. (2023)"})
    assert report["datasets"] == [{"dataset": "openspecy_ftir", "entries": 2, "citations_added": 1}]
    assert entries.read_bytes() == before


def test_write_adds_citations_to_openspecy_only(tmp_path):
    root = _library(tmp_path)
    add_openspecy_citations(root, {"a": "Lenz et al. (2023)"}, write=True)
    openspecy = _entries(root / "datasets/ftir/openspecy/v1/entries.jsonl")
    assert [entry.get("citation") for entry in openspecy] == ["Lenz et al. (2023)", None]
    assert [entry["array_index"] for entry in openspecy] == [0, 1]
    assert all("citation" not in entry for entry in _entries(root / "datasets/ftir/rruff/v1/entries.jsonl"))
    # A second run finds nothing left to add.
    again = add_openspecy_citations(root, {"a": "Lenz et al. (2023)"}, write=True)
    assert again["datasets"][0]["citations_added"] == 0


def test_report_only_works_on_a_read_only_library(tmp_path, monkeypatch):
    root = _library(tmp_path)

    def _refuse(*_args, **_kwargs):
        raise OSError(30, "Read-only file system")

    monkeypatch.setattr(Path, "unlink", _refuse)
    monkeypatch.setattr(Path, "open", lambda self, mode="r", *a, **k: _refuse() if "w" in mode else open(self, mode, *a, **k))
    report = add_openspecy_citations(root, {"a": "Lenz et al. (2023)"})
    assert report["datasets"][0]["citations_added"] == 1
