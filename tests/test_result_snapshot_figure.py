"""The report figure captured at analysis time (backend snapshot).

A processed FTIR/Raman spectrum is converted, inverted or normalised, so the
imported signal is in another unit. Drawn on one axis it pins the processed
curve to the floor, and the axis title must name the processed signal.
"""

from __future__ import annotations

from types import SimpleNamespace

import pandas as pd

from backend.app import _build_result_snapshot_figure

AXIS = [400.0, 500.0, 600.0, 700.0]


def _dataset(raw_signal: list[float], signal_unit: str) -> SimpleNamespace:
    frame = pd.DataFrame({"temperature": AXIS, "signal": raw_signal})
    return SimpleNamespace(data=frame, units={"temperature": "cm^-1", "signal": signal_unit}, metadata={})


def _figure(analysis_type: str, dataset: SimpleNamespace, payload: dict):
    return _build_result_snapshot_figure(
        analysis_type=analysis_type, dataset_key="sample.csv", dataset=dataset, state_payload=payload
    )


def test_ftir_absorbance_conversion_drops_raw_percent_t_and_titles_absorbance():
    payload = {
        "axis": AXIS,
        "signal_role": "absorbance",
        "signal_unit": "absorbance",
        "smoothed": [0.01, 0.05, 0.02, 0.01],
        "baseline": [0.0, 0.0, 0.0, 0.0],
        "corrected": [0.01, 0.05, 0.02, 0.01],
        "diagnostics": {"signal_role": "absorbance", "inverted_for_transmittance": False},
    }
    fig = _figure("FTIR", _dataset([95.0, 82.0, 99.0, 101.0], "%"), payload)
    names = [trace.name for trace in fig.data]
    assert "Raw Signal" not in names
    assert "Corrected" in names
    assert fig.layout.yaxis.title.text == "Absorbance (a.u.)"


def test_ftir_inverted_transmittance_titles_the_processed_signal():
    payload = {
        "axis": AXIS,
        "signal_role": "transmittance",
        "signal_unit": "%T",
        "smoothed": [5.0, 18.0, 1.0, 0.0],
        "corrected": [5.0, 18.0, 1.0, 0.0],
        "diagnostics": {"signal_role": "transmittance", "inverted_for_transmittance": True},
    }
    fig = _figure("FTIR", _dataset([95.0, 82.0, 99.0, 101.0], "%T"), payload)
    assert "Raw Signal" not in [trace.name for trace in fig.data]
    assert fig.layout.yaxis.title.text == "Processed inverted transmittance (%)"


def test_ftir_without_processed_curves_still_shows_the_imported_signal():
    payload = {"axis": AXIS, "signal_role": "absorbance", "diagnostics": {"signal_role": "absorbance"}}
    fig = _figure("FTIR", _dataset([0.1, 0.4, 0.2, 0.1], "absorbance"), payload)
    assert [trace.name for trace in fig.data] == ["Raw Signal"]


def test_thermal_snapshot_keeps_the_raw_signal_overlay():
    payload = {"axis": AXIS, "smoothed": [1.0, 2.0, 3.0, 2.0], "corrected": [1.0, 2.0, 3.0, 2.0]}
    fig = _figure("DSC", _dataset([1.1, 2.1, 3.1, 2.1], "mW"), payload)
    assert "Raw Signal" in [trace.name for trace in fig.data]
