"""Tests for the `/presets/{analysis_type}` FastAPI routes (Phase 3b).

These tests isolate the preset SQLite store from the real user storage dir by
pointing ``MATERIALSCOPE_HOME`` at a pytest ``tmp_path``. They cover the full
CRUD happy path plus the three explicit error paths the Dash-side UI relies on
(`PresetLimitError` -> 409, `PresetStoreError` -> 400, missing preset -> 404).
"""

from __future__ import annotations

import base64
import io

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.store import ProjectStore
from core.preset_store import (
    MAX_PRESETS_PER_ANALYSIS,
    PRESET_EXPORT_FORMAT,
    PRESET_EXPORT_VERSION,
)


TOKEN = "phase3b-token"
HEADERS = {"X-TA-Token": TOKEN}


def _dta_processing_payload(template: str = "dta.general") -> dict:
    """Minimal processing payload the preset store will accept for DTA."""
    return {
        "smoothing": {"method": "savgol", "window_length": 11, "polyorder": 3},
        "baseline": {"method": "asls", "lam": 1e7, "p": 0.001},
        "peak_detection": {"min_prominence": 0.01, "min_distance_c": 5.0},
    }


@pytest.fixture
def client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))
    app = create_app(api_token=TOKEN)
    return TestClient(app)


def test_presets_save_and_list_roundtrip(client: TestClient) -> None:
    save_response = client.post(
        "/presets/DTA",
        headers=HEADERS,
        json={
            "preset_name": "dta-baseline-slow",
            "workflow_template_id": "dta.general",
            "processing": _dta_processing_payload(),
        },
    )
    assert save_response.status_code == 200, save_response.text
    save_body = save_response.json()
    assert save_body["analysis_type"] == "DTA"
    assert save_body["preset_name"] == "dta-baseline-slow"
    assert save_body["workflow_template_id"] == "dta.general"
    assert save_body["updated_at"]

    list_response = client.get("/presets/DTA", headers=HEADERS)
    assert list_response.status_code == 200
    list_body = list_response.json()
    assert list_body["count"] == 1
    names = [item["preset_name"] for item in list_body["presets"]]
    assert names == ["dta-baseline-slow"]
    assert list_body["presets"][0]["workflow_template_id"] == "dta.general"


def test_presets_save_upserts_same_name_without_consuming_slot(client: TestClient) -> None:
    for index in range(MAX_PRESETS_PER_ANALYSIS):
        ok = client.post(
            "/presets/DTA",
            headers=HEADERS,
            json={
                "preset_name": f"dta-{index}",
                "workflow_template_id": "dta.general",
                "processing": _dta_processing_payload(),
            },
        )
        assert ok.status_code == 200

    upsert = client.post(
        "/presets/DTA",
        headers=HEADERS,
        json={
            "preset_name": "dta-0",
            "workflow_template_id": "dta.thermal_events",
            "processing": _dta_processing_payload("dta.thermal_events"),
        },
    )
    assert upsert.status_code == 200, upsert.text
    assert upsert.json()["workflow_template_id"] == "dta.thermal_events"

    count = client.get("/presets/DTA", headers=HEADERS).json()["count"]
    assert count == MAX_PRESETS_PER_ANALYSIS


def test_presets_save_rejects_overflow_with_409(client: TestClient) -> None:
    for index in range(MAX_PRESETS_PER_ANALYSIS):
        client.post(
            "/presets/DTA",
            headers=HEADERS,
            json={
                "preset_name": f"dta-{index}",
                "workflow_template_id": "dta.general",
                "processing": _dta_processing_payload(),
            },
        )

    overflow = client.post(
        "/presets/DTA",
        headers=HEADERS,
        json={
            "preset_name": "dta-overflow",
            "workflow_template_id": "dta.general",
            "processing": _dta_processing_payload(),
        },
    )
    assert overflow.status_code == 409, overflow.text
    assert "limit" in overflow.json()["detail"].lower()


def test_presets_save_rejects_empty_name_with_400(client: TestClient) -> None:
    response = client.post(
        "/presets/DTA",
        headers=HEADERS,
        json={
            "preset_name": "   ",
            "workflow_template_id": "dta.general",
            "processing": _dta_processing_payload(),
        },
    )
    assert response.status_code == 400, response.text
    assert "name" in response.json()["detail"].lower()


def test_presets_load_returns_404_for_unknown_name(client: TestClient) -> None:
    response = client.get("/presets/DTA/does-not-exist", headers=HEADERS)
    assert response.status_code == 404
    assert "does-not-exist" in response.json()["detail"]


def test_presets_load_returns_normalized_payload(client: TestClient) -> None:
    client.post(
        "/presets/DTA",
        headers=HEADERS,
        json={
            "preset_name": "dta-loadable",
            "workflow_template_id": "dta.general",
            "processing": _dta_processing_payload(),
        },
    )
    response = client.get("/presets/DTA/dta-loadable", headers=HEADERS)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["preset_name"] == "dta-loadable"
    assert body["workflow_template_id"] == "dta.general"
    processing = body["processing"]
    assert processing["workflow_template_id"] == "dta.general"
    assert processing["smoothing"]["method"] == "savgol"
    assert processing["baseline"]["method"] == "asls"


def test_presets_delete_then_idempotent_404(client: TestClient) -> None:
    client.post(
        "/presets/DTA",
        headers=HEADERS,
        json={
            "preset_name": "dta-delete-me",
            "workflow_template_id": "dta.general",
            "processing": _dta_processing_payload(),
        },
    )
    first = client.delete("/presets/DTA/dta-delete-me", headers=HEADERS)
    assert first.status_code == 200, first.text
    assert first.json() == {
        "analysis_type": "DTA",
        "preset_name": "dta-delete-me",
        "deleted": True,
    }

    second = client.delete("/presets/DTA/dta-delete-me", headers=HEADERS)
    assert second.status_code == 404


def test_presets_routes_require_api_token(client: TestClient) -> None:
    unauth = client.get("/presets/DTA")
    assert unauth.status_code == 401

    bad_token = client.post(
        "/presets/DTA",
        headers={"X-TA-Token": "wrong"},
        json={
            "preset_name": "dta-anything",
            "workflow_template_id": "dta.general",
            "processing": _dta_processing_payload(),
        },
    )
    assert bad_token.status_code == 401


def test_presets_unsupported_analysis_type_returns_400(client: TestClient) -> None:
    response = client.get("/presets/FOO", headers=HEADERS)
    assert response.status_code == 400
    assert "analysis type" in response.json()["detail"].lower()


# ---------------------------------------------------------------------------
# PR-24: portable preset export/import endpoints
# ---------------------------------------------------------------------------


def _save_dta_preset(client: TestClient, name: str = "dta-portable", template: str = "dta.general") -> None:
    response = client.post(
        "/presets/DTA",
        headers=HEADERS,
        json={
            "preset_name": name,
            "workflow_template_id": template,
            "processing": _dta_processing_payload(template),
        },
    )
    assert response.status_code == 200, response.text


def test_preset_export_returns_self_describing_document(client: TestClient) -> None:
    _save_dta_preset(client)

    response = client.get("/presets/DTA/dta-portable/export", headers=HEADERS)
    assert response.status_code == 200, response.text
    document = response.json()
    assert document["format"] == PRESET_EXPORT_FORMAT
    assert document["preset_export_version"] == PRESET_EXPORT_VERSION
    assert document["analysis_type"] == "DTA"
    assert document["preset_name"] == "dta-portable"
    assert document["workflow_template_id"] == "dta.general"
    assert document["processing"]["smoothing"]["method"] == "savgol"
    assert document["exported_at"]
    assert document["app_version"]


def test_preset_export_returns_404_for_unknown_name(client: TestClient) -> None:
    response = client.get("/presets/DTA/nothing-here/export", headers=HEADERS)
    assert response.status_code == 404
    assert "nothing-here" in response.json()["detail"]


def test_preset_export_import_roundtrip_lossless(client: TestClient) -> None:
    _save_dta_preset(client)
    document = client.get("/presets/DTA/dta-portable/export", headers=HEADERS).json()
    original = client.get("/presets/DTA/dta-portable", headers=HEADERS).json()

    deleted = client.delete("/presets/DTA/dta-portable", headers=HEADERS)
    assert deleted.status_code == 200

    response = client.post("/presets/import", headers=HEADERS, json=document)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["analysis_type"] == "DTA"
    assert body["requested_name"] == "dta-portable"
    assert body["preset_name"] == "dta-portable"
    assert body["renamed"] is False
    assert body["workflow_template_id"] == "dta.general"

    reloaded = client.get("/presets/DTA/dta-portable", headers=HEADERS).json()
    assert reloaded["processing"] == original["processing"]


def test_preset_import_rejects_invalid_documents(client: TestClient) -> None:
    bad_format = client.post(
        "/presets/import",
        headers=HEADERS,
        json={
            "format": "not.a.preset",
            "preset_export_version": PRESET_EXPORT_VERSION,
            "analysis_type": "DTA",
            "preset_name": "x",
            "workflow_template_id": "dta.general",
            "processing": {},
        },
    )
    assert bad_format.status_code == 400
    assert "format" in bad_format.json()["detail"].lower()

    # Non-dict processing is rejected at the request schema (explicit 422).
    bad_payload = client.post(
        "/presets/import",
        headers=HEADERS,
        json={
            "format": PRESET_EXPORT_FORMAT,
            "preset_export_version": PRESET_EXPORT_VERSION,
            "analysis_type": "DTA",
            "preset_name": "x",
            "workflow_template_id": "dta.general",
            "processing": "not-a-dict",
        },
    )
    assert bad_payload.status_code == 422

    # Store-level validation failures map to explicit 400s.
    bad_name = client.post(
        "/presets/import",
        headers=HEADERS,
        json={
            "format": PRESET_EXPORT_FORMAT,
            "preset_export_version": PRESET_EXPORT_VERSION,
            "analysis_type": "DTA",
            "preset_name": "   ",
            "workflow_template_id": "dta.general",
            "processing": {},
        },
    )
    assert bad_name.status_code == 400
    assert "name" in bad_name.json()["detail"].lower()

    # Nothing was applied by the rejected imports.
    assert client.get("/presets/DTA", headers=HEADERS).json()["count"] == 0


def test_preset_import_collision_renames_instead_of_overwriting(client: TestClient) -> None:
    _save_dta_preset(client, name="dup", template="dta.general")
    document = client.get("/presets/DTA/dup/export", headers=HEADERS).json()
    document["workflow_template_id"] = "dta.thermal_events"
    document["processing"] = _dta_processing_payload("dta.thermal_events")

    response = client.post("/presets/import", headers=HEADERS, json=document)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["renamed"] is True
    assert body["requested_name"] == "dup"
    assert body["preset_name"] == "dup (imported)"

    # Original preset untouched.
    kept = client.get("/presets/DTA/dup", headers=HEADERS).json()
    assert kept["workflow_template_id"] == "dta.general"
    imported = client.get("/presets/DTA/dup (imported)", headers=HEADERS).json()
    assert imported["workflow_template_id"] == "dta.thermal_events"


def test_preset_import_respects_limit_with_409(client: TestClient) -> None:
    for index in range(MAX_PRESETS_PER_ANALYSIS):
        _save_dta_preset(client, name=f"dta-{index}")
    document = {
        "format": PRESET_EXPORT_FORMAT,
        "preset_export_version": PRESET_EXPORT_VERSION,
        "analysis_type": "DTA",
        "preset_name": "dta-overflow",
        "workflow_template_id": "dta.general",
        "processing": _dta_processing_payload(),
    }
    response = client.post("/presets/import", headers=HEADERS, json=document)
    assert response.status_code == 409


def test_preset_export_import_require_token(client: TestClient) -> None:
    assert client.get("/presets/DTA/any/export").status_code == 401
    assert client.post("/presets/import", json={}).status_code == 401


def test_project_load_reports_presets_restore_summary(client: TestClient) -> None:
    _save_dta_preset(client, name="archived-preset")

    # Save a project archive — presets travel inside as presets.json.
    workspace = client.post("/workspace/new", headers=HEADERS).json()
    save_response = client.post(
        "/project/save",
        headers=HEADERS,
        json={"project_id": workspace["project_id"]},
    )
    assert save_response.status_code == 200, save_response.text
    archive_base64 = save_response.json()["archive_base64"]

    # Remove the preset locally so the archive restore has something to apply.
    assert client.delete("/presets/DTA/archived-preset", headers=HEADERS).status_code == 200

    load_response = client.post(
        "/project/load",
        headers=HEADERS,
        json={"archive_base64": archive_base64},
    )
    assert load_response.status_code == 200, load_response.text
    summary = load_response.json().get("presets_restore")
    assert summary is not None
    assert summary["restored"] == 1
    assert summary["collisions"] == []
    assert summary["applied"][0]["preset_name"] == "archived-preset"

    # Preset is live in the store again.
    assert client.get("/presets/DTA", headers=HEADERS).json()["count"] == 1


def test_project_load_reports_collision_renames(client: TestClient) -> None:
    _save_dta_preset(client, name="collide")
    workspace = client.post("/workspace/new", headers=HEADERS).json()
    archive_base64 = client.post(
        "/project/save",
        headers=HEADERS,
        json={"project_id": workspace["project_id"]},
    ).json()["archive_base64"]

    # "collide" still exists in the store -> incoming preset must be renamed.
    load_response = client.post(
        "/project/load",
        headers=HEADERS,
        json={"archive_base64": archive_base64},
    )
    assert load_response.status_code == 200, load_response.text
    summary = load_response.json()["presets_restore"]
    assert summary["restored"] == 1
    assert summary["applied"][0]["preset_name"] == "collide (imported)"
    assert summary["collisions"] == [
        {
            "analysis_type": "DTA",
            "requested_name": "collide",
            "preset_name": "collide (imported)",
            "reason": "name_conflict",
        }
    ]

    # Pre-existing preset was not overwritten.
    kept = client.get("/presets/DTA/collide", headers=HEADERS).json()
    assert kept["workflow_template_id"] == "dta.general"


def test_project_load_rejects_archive_with_invalid_presets_member(client: TestClient) -> None:
    _save_dta_preset(client, name="valid-one")
    workspace = client.post("/workspace/new", headers=HEADERS).json()
    archive_base64 = client.post(
        "/project/save",
        headers=HEADERS,
        json={"project_id": workspace["project_id"]},
    ).json()["archive_base64"]

    # Corrupt presets.json (invalid payload) while keeping checksums honest.
    import json as _json
    import zipfile

    raw = base64.b64decode(archive_base64)
    members: dict[str, bytes] = {}
    with zipfile.ZipFile(io.BytesIO(raw), "r") as archive:
        for name in archive.namelist():
            members[name] = archive.read(name)
    manifest = _json.loads(members["manifest.json"].decode("utf-8"))
    document = _json.loads(members["presets.json"].decode("utf-8"))
    document["presets"][0]["processing"] = "not-a-dict"  # fails entry validation
    members["presets.json"] = _json.dumps(document).encode("utf-8")
    import hashlib

    manifest["member_checksums"]["presets.json"] = hashlib.sha256(members["presets.json"]).hexdigest()
    members["manifest.json"] = _json.dumps(manifest).encode("utf-8")

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in members.items():
            archive.writestr(name, data)

    count_before = client.get("/presets/DTA", headers=HEADERS).json()["count"]
    response = client.post(
        "/project/load",
        headers=HEADERS,
        json={"archive_base64": base64.b64encode(buffer.getvalue()).decode("ascii")},
    )
    assert response.status_code == 400
    assert "presets" in response.json()["detail"].lower()
    # Nothing applied — the valid preset situation is unchanged.
    assert client.get("/presets/DTA", headers=HEADERS).json()["count"] == count_before


def test_project_load_late_failure_never_mutates_presets(tmp_path, monkeypatch) -> None:
    """A failure in normalize/store AFTER archive load must not leave the
    global preset store mutated — the plan commits only on full success."""
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))
    store = ProjectStore()
    client = TestClient(create_app(api_token=TOKEN, store=store), raise_server_exceptions=False)

    _save_dta_preset(client, name="archived")
    workspace = client.post("/workspace/new", headers=HEADERS).json()
    archive_base64 = client.post(
        "/project/save",
        headers=HEADERS,
        json={"project_id": workspace["project_id"]},
    ).json()["archive_base64"]
    assert client.delete("/presets/DTA/archived", headers=HEADERS).status_code == 200
    assert client.get("/presets/DTA", headers=HEADERS).json()["count"] == 0

    def _failing_put(state):
        raise RuntimeError("simulated workspace-store failure")

    monkeypatch.setattr(store, "put", _failing_put)

    response = client.post(
        "/project/load",
        headers=HEADERS,
        json={"archive_base64": archive_base64},
    )
    assert response.status_code == 500

    # The archived preset must NOT have been committed: the store failed
    # after archive load, so the deferred plan was never applied.
    assert client.get("/presets/DTA", headers=HEADERS).json()["count"] == 0
