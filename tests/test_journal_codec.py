"""The journal codec must round-trip the workspace without pickle."""

from __future__ import annotations

import base64
import json

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.analysis_state import resolve_analysis_state
from backend.app import create_app
from backend.journal_codec import (
    JournalCodecError,
    decode_state,
    encode_state,
)
from backend.store import ProjectStore
from core.data_io import ThermalDataset
from core.example_runs import TECHNIQUES, example_run
from core.modalities import analysis_state_key
from core.project_io import load_project_archive, save_project_archive


def _dataset(tmp_path) -> ThermalDataset:
    return ThermalDataset(
        data=pd.DataFrame({"temperature": [30.0, 40.0, 50.0], "signal": [1.0, 2.0, 3.0]}),
        metadata={"sample_name": "PET-03", "heating_rate": 10},
        data_type="DSC",
        units={"temperature": "C", "signal": "mW/mg"},
        original_columns={"temperature": "Temp/C", "signal": "DSC"},
        file_path="sample.csv",
        signal_convention="exo_up",
        raw_bytes=b"temperature,signal\n30,1\n",
    )


def test_state_round_trips_through_json(tmp_path):
    state = {
        "datasets": {"sample.csv": _dataset(tmp_path)},
        "figures": {"report": b"\x89PNG\r\n\x1a\n"},
        "branding": {"company_name": "Lab", "logo_bytes": b"\x89PNGlogo"},
        "results": {"r1": {"id": "r1", "summary": {"peak": 1.5}}},
        "analysis_history": [{"action": "Data Imported"}],
        "active_dataset": "sample.csv",
    }

    encoded = encode_state(state)
    # The whole point: the envelope is JSON, not a pickle.
    text = json.dumps(encoded)
    decoded = decode_state(json.loads(text))

    dataset = decoded["datasets"]["sample.csv"]
    assert isinstance(dataset, ThermalDataset)
    assert dataset.data["signal"].tolist() == [1.0, 2.0, 3.0]
    assert dataset.metadata == {"sample_name": "PET-03", "heating_rate": 10}
    assert dataset.data_type == "DSC"
    assert dataset.units == {"temperature": "C", "signal": "mW/mg"}
    assert dataset.original_columns == {"temperature": "Temp/C", "signal": "DSC"}
    assert dataset.file_path == "sample.csv"
    assert dataset.signal_convention == "exo_up"
    assert dataset.raw_bytes == b"temperature,signal\n30,1\n"

    assert decoded["figures"] == {"report": b"\x89PNG\r\n\x1a\n"}
    assert decoded["branding"]["logo_bytes"] == b"\x89PNGlogo"
    assert decoded["branding"]["company_name"] == "Lab"
    assert decoded["results"] == state["results"]
    assert decoded["analysis_history"] == state["analysis_history"]
    assert decoded["active_dataset"] == "sample.csv"


def test_a_dataset_without_raw_bytes_round_trips(tmp_path):
    dataset = _dataset(tmp_path)
    dataset.raw_bytes = None

    decoded = decode_state(encode_state({"datasets": {"d": dataset}}))

    assert decoded["datasets"]["d"].raw_bytes is None


def test_unknown_dataset_type_is_rejected():
    with pytest.raises(JournalCodecError):
        encode_state({"datasets": {"bad": {"not": "a dataset"}}})


def test_restart_and_archive_recover_working_signals_not_just_result_tables(tmp_path, caplog):
    store = ProjectStore(journal_dir=tmp_path)
    client = TestClient(create_app(store=store))
    project = client.post("/workspace/new").json()["project_id"]
    result_ids = []
    for technique in TECHNIQUES:
        sample = example_run(technique)
        item = client.post("/dataset/import", json={
            "project_id": project, "data_type": technique, "file_name": sample.filename,
            "file_base64": base64.b64encode(sample.csv).decode("ascii"),
            "column_mapping": {"temperature": sample.x_label, "signal": sample.y_label},
            "metadata": {"xrd_wavelength_angstrom": 1.5406, "xrd_wavelength_source": "preset"} if technique == "XRD" else {},
            "sign_convention": "exo_up" if technique in ("DSC", "DTA") else None,
        }).json()["dataset"]
        result = client.post("/analysis/run", json={
            "project_id": project, "dataset_key": item["key"], "analysis_type": technique,
        }).json()
        assert result["execution_status"] == "saved"
        result_ids.append(result["result_id"])
    before = store.get(project)
    client.put(f"/workspace/{project}/compare", json={"notes": "After analysis"}).raise_for_status()
    restored = ProjectStore(journal_dir=tmp_path).get(project)
    assert set(restored["results"]) == set(result_ids)
    assert restored["comparison_workspace"]["notes"] == "After analysis"
    assert "Autosave journal write failed" not in caplog.text
    reopened = load_project_archive(save_project_archive(restored, include_derived_curves=True))
    for technique in TECHNIQUES:
        sample = example_run(technique)
        key = analysis_state_key(technique, sample.filename)
        initial = resolve_analysis_state(before, technique, sample.filename)
        for saved in (restored, reopened):
            recovered = resolve_analysis_state(saved, technique, sample.filename)
            assert recovered.dataset.raw_bytes == sample.csv
            assert recovered.axis == initial.axis and recovered.series == initial.series, technique
            assert recovered.peaks == initial.peaks and recovered.bases == initial.bases, technique
        np.testing.assert_array_equal(reopened[key]["derived_curves"]["smoothed"], before[key]["smoothed"])
        if technique == "TGA":
            tga = reopened[key]["tga_result"]
            assert tga.steps[1].midpoint_temperature == pytest.approx(332, abs=1)
            assert tga.dtg_peaks[0].peak_temperature == before[key]["tga_result"].dtg_peaks[0].peak_temperature
            assert tga.dtg_per_min is None and tga.dtg_per_min_withheld_reason
        elif technique in ("DSC", "DTA"):
            assert reopened[key]["peaks"][0].peak_temperature == before[key]["peaks"][0].peak_temperature
