"""User text must never reach a spreadsheet as an executable formula.

A dataset key, sample name or peak label beginning with ``=`` is stored by
openpyxl as a formula cell and read by Excel as one. These tests pin both
halves of the mitigation: CSV gets a text prefix, XLSX keeps its value but
loses the formula cell type.
"""

from __future__ import annotations

import base64
import csv
import io

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from backend.app import create_app
from core.export_safety import (
    force_text_cells_in_workbook,
    looks_like_formula,
    neutralize_csv_value,
)

PAYLOAD = '=HYPERLINK("http://evil.example","click")'


def _headers() -> dict[str, str]:
    return {"X-MaterialScope-Token": "export-injection-token"}


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("=1+1", True),
        ('=HYPERLINK("http://evil.example","click")', True),
        ("@SUM(1,1)", True),
        ("+1+1", True),
        ("-2+3", True),
        ("\tleading tab", True),
        ("-0.5", False),
        ("+12.5", False),
        ("normal sample name", False),
        ("", False),
        (None, False),
        (12.5, False),
    ],
)
def test_looks_like_formula(value, expected):
    assert looks_like_formula(value) is expected


def test_csv_values_get_a_text_prefix_only_when_needed():
    assert neutralize_csv_value("=1+1") == "'=1+1"
    assert neutralize_csv_value(PAYLOAD) == "'" + PAYLOAD
    assert neutralize_csv_value("-0.5") == "-0.5"
    assert neutralize_csv_value("sample A") == "sample A"


def test_export_safety_rewrites_formula_cells():
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        pd.DataFrame({"sample": [PAYLOAD, "safe"]}).to_excel(writer, index=False)
        assert force_text_cells_in_workbook(writer.book) >= 1
    buffer.seek(0)

    sheet = load_workbook(buffer).active
    assert [cell.data_type for row in sheet.iter_rows() for cell in row] == ["s", "s", "s"]
    assert sheet["A2"].value == PAYLOAD


def test_exported_artifacts_keep_user_text_out_of_formulas(thermal_dataset):
    app = create_app(api_token="export-injection-token")
    client = TestClient(app)

    project_id = client.post("/workspace/new", headers=_headers()).json()["project_id"]
    csv_bytes = thermal_dataset.data.to_csv(index=False).encode("utf-8")
    imported = client.post(
        "/dataset/import",
        headers=_headers(),
        json={
            "project_id": project_id,
            "file_name": f"{PAYLOAD}.csv",
            "file_base64": base64.b64encode(csv_bytes).decode("ascii"),
            "data_type": "DSC",
        },
    )
    assert imported.status_code == 200, imported.text
    dataset_key = imported.json()["dataset"]["key"]
    assert dataset_key.startswith("=HYPERLINK")

    run = client.post(
        "/analysis/run",
        headers=_headers(),
        json={
            "project_id": project_id,
            "dataset_key": dataset_key,
            "analysis_type": "DSC",
            "workflow_template_id": "dsc.general",
        },
    )
    assert run.status_code == 200, run.text

    xlsx = client.post(
        f"/workspace/{project_id}/exports/results-xlsx", headers=_headers(), json={}
    )
    assert xlsx.status_code == 200, xlsx.text
    workbook = load_workbook(io.BytesIO(base64.b64decode(xlsx.json()["artifact_base64"])))

    formula_cells = [
        cell.coordinate
        for sheet in workbook.worksheets
        for row in sheet.iter_rows()
        for cell in row
        if cell.data_type == "f"
    ]
    assert formula_cells == [], f"formula cells survived export: {formula_cells}"

    strings = {
        cell.value
        for sheet in workbook.worksheets
        for row in sheet.iter_rows()
        for cell in row
        if isinstance(cell.value, str)
    }
    assert dataset_key in strings, "the dataset key should still be readable as text"

    csv_artifact = client.post(
        f"/workspace/{project_id}/exports/results-csv", headers=_headers(), json={}
    )
    assert csv_artifact.status_code == 200, csv_artifact.text
    csv_text = base64.b64decode(csv_artifact.json()["artifact_base64"]).decode("utf-8")
    rows = list(csv.DictReader(io.StringIO(csv_text)))
    assert rows, "the CSV export should contain at least one row"
    assert {row["dataset_key"] for row in rows} == {"'" + dataset_key}
