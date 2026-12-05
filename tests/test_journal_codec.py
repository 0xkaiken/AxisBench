"""The journal codec must round-trip the workspace without pickle."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from backend.journal_codec import (
    JournalCodecError,
    decode_state,
    encode_state,
)
from core.data_io import ThermalDataset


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
