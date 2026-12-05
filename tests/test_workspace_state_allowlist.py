"""Workspace state must only carry keys the application knows about.

A project archive is user-supplied. An unrecognised key that survives
normalisation can be read later as something with meaning, so the allowlist is
enforced once, here.
"""

from __future__ import annotations

from backend.workspace import normalize_workspace_state


def test_unknown_keys_are_dropped():
    state = normalize_workspace_state(
        {
            "diagnostics_log_path": "/etc/passwd",
            "some_future_key": {"nested": True},
            "datasets": {},
        }
    )

    assert "diagnostics_log_path" not in state
    assert "some_future_key" not in state


def test_documented_keys_survive():
    state = normalize_workspace_state(
        {
            "ui_language": "en",
            "datasets": {"sample": "placeholder"},
            "active_dataset": "sample",
        }
    )

    assert state["ui_language"] == "en"
    assert state["active_dataset"] == "sample"
    assert state["datasets"] == {"sample": "placeholder"}


def test_per_dataset_analysis_states_survive():
    state = normalize_workspace_state(
        {
            "dsc_state_sample": {"curve": [1, 2, 3]},
            "tga_state_sample": {"steps": []},
            "xrd_state_sample": {"wavelength": 1.5406},
        }
    )

    assert state["dsc_state_sample"] == {"curve": [1, 2, 3]}
    assert state["tga_state_sample"] == {"steps": []}
    assert state["xrd_state_sample"] == {"wavelength": 1.5406}


def test_missing_keys_are_filled_with_defaults():
    state = normalize_workspace_state({})

    assert state["datasets"] == {}
    assert state["results"] == {}
    assert state["figures"] == {}
    assert state["analysis_history"] == []
