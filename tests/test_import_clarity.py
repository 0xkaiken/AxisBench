"""Regression: a clean XRD file imported through the wizard read as broken.

Reported 2026-10-13 by a new lab user: a whitespace ``.txt`` XRD pattern with
no wavelength line, imported with the Cu Kα1 tube kept in the mapping step,
landed in the dataset list as ``fail`` with a "wavelength not found" warning
— although the wavelength had just been chosen and no analysis had run yet.

Ways this could regress, each pinned below:
- the preset wavelength sent at import does not clear "not found";
- a generic ``.txt`` extension keeps the import at "medium" confidence even
  though the user declared XRD, re-adding "partially inferred";
- the dataset list/detail run the analysis-time workflow checks, so every
  XRD/FTIR/Raman file is "fail" until its first run;
- XRD validation asks for a sample mass and heating rate;
- a header that states no unit raises "unit '' is not in the allowed set";
- the on-screen translation hides a warning it does not recognise.
"""

from __future__ import annotations

import base64

import numpy as np
import pytest

from core.modality_specs import check_suspicious_unit_combo


def _xrd_txt() -> bytes:
    x = np.arange(5.0, 60.0, 0.0131)
    y = 900 + 3000 * np.exp(-0.5 * ((x - 26.64) / 0.1) ** 2)
    lines = ["Angle Intensity"] + [f"{a:.5f} {b:.0f}" for a, b in zip(x, y)]
    return ("\n".join(lines) + "\n").encode("utf-8")


@pytest.fixture
def imported_xrd():
    from fastapi.testclient import TestClient

    from backend.app import create_app
    from backend.store import ProjectStore

    client = TestClient(create_app(store=ProjectStore()))
    project_id = client.post("/workspace/new").json()["project_id"]
    response = client.post(
        "/dataset/import",
        json={
            "project_id": project_id,
            "file_name": "ornek faz.txt",
            "file_base64": base64.b64encode(_xrd_txt()).decode("ascii"),
            "data_type": "XRD",
            "column_mapping": {"temperature": "2theta (deg)", "signal": "intensity (counts)"},
            # What the wizard sends when the Cu Kα1 tube default is kept.
            "metadata": {
                "sample_name": "Unknown",
                "xrd_wavelength_angstrom": 1.5406,
                "xrd_wavelength_source": "preset",
            },
        },
    )
    assert response.is_success, response.text
    key = response.json()["dataset"]["key"]
    return client, project_id, key, response.json()["dataset"]


def test_preset_wavelength_clears_not_found_warning(imported_xrd):
    _client, _project_id, _key, dataset = imported_xrd
    assert not any("wavelength" in str(w).lower() for w in dataset["import_warnings"])


def test_fresh_xrd_dataset_is_not_listed_as_fail(imported_xrd):
    client, project_id, key, _dataset = imported_xrd
    listed = client.get(f"/workspace/{project_id}/datasets").json()["datasets"]
    row = next(item for item in listed if item["key"] == key)
    assert row["validation_status"] != "fail"

    detail = client.get(f"/workspace/{project_id}/datasets/{key}").json()
    validation = detail["validation"]
    assert validation["status"] != "fail", validation
    assert validation["issues"] == []
    assert detail["metadata"]["xrd_wavelength_angstrom"] == pytest.approx(1.5406)
    assert detail["metadata"]["xrd_wavelength_source"] == "preset"
    assert detail["metadata"]["import_confidence"] == "high"
    joined = " ".join(validation["warnings"])
    assert "sample_mass" not in joined and "heating_rate" not in joined
    assert "partially inferred" not in joined


def test_unstated_unit_is_not_reported_as_disallowed():
    assert check_suspicious_unit_combo("XRD", "", "") == []
    assert check_suspicious_unit_combo("XRD", "unknown", "unknown") == []
    # A stated unit that does not fit still warns.
    assert check_suspicious_unit_combo("XRD", "furlong", "counts")


def test_readable_messages_never_hide_unknown_warnings():
    from dash_app.components.import_messages import friendly_messages

    unknown = "Dropped 3 non-numeric row(s) during import."
    shown = friendly_messages(
        [
            unknown,
            "XRD processing context is required for stable reporting.",
            "Import review: XRD wavelength metadata was not found in the source; "
            "set xrd_wavelength_angstrom before phase matching.",
        ],
        "tr",
    )
    assert unknown in shown
    assert len(shown) == 2
    assert not any("processing context" in item for item in shown)
