"""Upload ceilings for the dataset import path.

Base64 is decoded in memory before any parser runs, so the limit has to be
applied to the encoded length first. These tests cover the helper directly and
the endpoint through its real request path.
"""

from __future__ import annotations

import base64

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import backend.app as app_module
from backend.app import _decode_base64_field


def _headers() -> dict[str, str]:
    return {"X-MaterialScope-Token": "limits-token"}


def test_oversized_payload_is_rejected_before_decoding():
    encoded = base64.b64encode(b"x" * 64).decode("ascii")
    with pytest.raises(HTTPException) as excinfo:
        _decode_base64_field(encoded, field_name="file_base64", max_bytes=16)
    assert excinfo.value.status_code == 413
    assert "file_base64" in str(excinfo.value.detail)


def test_payload_exactly_at_the_limit_is_accepted():
    raw = b"x" * 16
    encoded = base64.b64encode(raw).decode("ascii")
    assert _decode_base64_field(encoded, field_name="file_base64", max_bytes=16) == raw


def test_no_limit_keeps_the_previous_behaviour():
    raw = b"y" * 4096
    encoded = base64.b64encode(raw).decode("ascii")
    assert _decode_base64_field(encoded, field_name="blob") == raw


def test_dataset_import_rejects_a_body_over_the_byte_limit(monkeypatch, thermal_dataset):
    monkeypatch.setattr(app_module, "MAX_DATASET_BYTES", 1024)
    app = app_module.create_app(api_token="limits-token")
    client = TestClient(app)
    project_id = client.post("/workspace/new", headers=_headers()).json()["project_id"]

    body = thermal_dataset.data.to_csv(index=False).encode("utf-8")
    assert len(body) > 1024
    response = client.post(
        "/dataset/import",
        headers=_headers(),
        json={
            "project_id": project_id,
            "file_name": "oversized.csv",
            "file_base64": base64.b64encode(body).decode("ascii"),
            "data_type": "DSC",
        },
    )
    assert response.status_code == 413
    assert "file_base64" in response.json()["detail"]


def test_oversized_body_is_refused_before_it_is_parsed(monkeypatch):
    monkeypatch.setattr(app_module, "MAX_REQUEST_BODY_BYTES", 512)
    app = app_module.create_app(api_token="limits-token")
    client = TestClient(app)

    response = client.post(
        "/dataset/import",
        headers=_headers(),
        json={"project_id": "x", "file_name": "x.csv", "file_base64": "A" * 4096},
    )
    assert response.status_code == 413
    assert response.json() == {"detail": "Request body is too large."}


def test_project_archive_keeps_its_larger_body_ceiling(monkeypatch):
    monkeypatch.setattr(app_module, "MAX_REQUEST_BODY_BYTES", 256)
    monkeypatch.setattr(app_module, "MAX_PROJECT_ARCHIVE_BODY_BYTES", 64 * 1024)
    app = app_module.create_app(api_token="limits-token")
    client = TestClient(app)

    # 1 KiB: above the general ceiling, below the archive one. It must reach
    # the endpoint and fail on the archive itself, not on the body guard.
    response = client.post("/project/load", headers=_headers(), json={"archive_base64": "A" * 1024})
    assert response.status_code == 400
    assert "archive" in response.json()["detail"].lower()


def test_dataset_import_rejects_a_row_count_over_the_limit(monkeypatch, thermal_dataset):
    monkeypatch.setattr(app_module, "MAX_DATASET_ROWS", 16)
    app = app_module.create_app(api_token="limits-token")
    client = TestClient(app)
    project_id = client.post("/workspace/new", headers=_headers()).json()["project_id"]

    body = thermal_dataset.data.to_csv(index=False).encode("utf-8")
    response = client.post(
        "/dataset/import",
        headers=_headers(),
        json={
            "project_id": project_id,
            "file_name": "too_many_rows.csv",
            "file_base64": base64.b64encode(body).decode("ascii"),
            "data_type": "DSC",
        },
    )
    assert response.status_code == 413
    assert "rows" in response.json()["detail"]
