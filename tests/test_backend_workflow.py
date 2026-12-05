from __future__ import annotations

import base64
import io
import json
import zipfile

from fastapi.testclient import TestClient

from backend.app import create_app


def _headers() -> dict[str, str]:
    return {"X-MaterialScope-Token": "workflow-token"}


def _to_base64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _import_metadata(thermal_dataset) -> dict[str, object]:
    return {
        "sample_name": thermal_dataset.metadata.get("sample_name"),
        "sample_mass": thermal_dataset.metadata.get("sample_mass"),
        "heating_rate": thermal_dataset.metadata.get("heating_rate"),
        "instrument": thermal_dataset.metadata.get("instrument"),
    }


def test_workspace_import_run_ftir_analysis_with_duplicate_wavenumbers():
    app = create_app(api_token="workflow-token")
    client = TestClient(app)

    create_response = client.post("/workspace/new", headers=_headers())
    assert create_response.status_code == 200
    project_id = create_response.json()["project_id"]

    csv_text = "\n".join(
        [
            "wavenumber,absorbance",
            "4000.0,0.05",
            "3950.0,0.07",
            "3900.0,0.1",
            "3850.0,0.14",
            "3800.0,0.18",
            "3750.0,0.23",
            "3700.0,0.29",
            "3650.0,0.34",
            "3600.0,0.39",
            "3550.0,0.42",
            "3500.0,0.46",
            "3450.0,0.51",
            "3400.0,0.57",
            "3400.0,0.56",
            "3350.0,0.5",
            "3300.0,0.43",
            "3250.0,0.35",
            "3200.0,0.28",
            "3150.0,0.2",
            "3100.0,0.14",
        ]
    )

    import_response = client.post(
        "/dataset/import",
        headers=_headers(),
        json={
            "project_id": project_id,
            "file_name": "duplicate_axis_ftir.csv",
            "file_base64": _to_base64(csv_text.encode("utf-8")),
            "data_type": "FTIR",
            "metadata": {
                "sample_name": "Duplicate Axis FTIR",
                "sample_mass": 1.0,
                "heating_rate": 1.0,
                "instrument": "SpecBench",
                "vendor": "TestVendor",
            },
        },
    )
    assert import_response.status_code == 200
    dataset_key = import_response.json()["dataset"]["key"]

    run_response = client.post(
        "/analysis/run",
        headers=_headers(),
        json={
            "project_id": project_id,
            "dataset_key": dataset_key,
            "analysis_type": "FTIR",
            "workflow_template_id": "ftir.general",
        },
    )
    assert run_response.status_code == 200
    run_payload = run_response.json()
    assert run_payload["analysis_type"] == "FTIR"
    assert run_payload["execution_status"] == "saved"
    assert run_payload["result_id"].startswith("ftir_")
    assert run_payload["validation"]["status"] == "warn"
    assert run_payload["validation"]["warning_count"] >= 1


def test_workspace_import_run_ftir_analysis_with_mixed_axis_order():
    app = create_app(api_token="workflow-token")
    client = TestClient(app)

    create_response = client.post("/workspace/new", headers=_headers())
    assert create_response.status_code == 200
    project_id = create_response.json()["project_id"]

    csv_text = "\n".join(
        [
            "wavenumber,absorbance",
            "4000.0,0.05",
            "3950.0,0.07",
            "3900.0,0.10",
            "3825.0,0.16",
            "3875.0,0.13",
            "3800.0,0.18",
            "3750.0,0.23",
            "3700.0,0.29",
            "3650.0,0.34",
            "3600.0,0.39",
            "3550.0,0.42",
            "3500.0,0.46",
        ]
    )

    import_response = client.post(
        "/dataset/import",
        headers=_headers(),
        json={
            "project_id": project_id,
            "file_name": "mixed_axis_ftir.csv",
            "file_base64": _to_base64(csv_text.encode("utf-8")),
            "data_type": "FTIR",
            "metadata": {
                "sample_name": "Mixed Axis FTIR",
                "sample_mass": 1.0,
                "heating_rate": 1.0,
                "instrument": "SpecBench",
                "vendor": "TestVendor",
            },
        },
    )
    assert import_response.status_code == 200
    dataset_key = import_response.json()["dataset"]["key"]

    run_response = client.post(
        "/analysis/run",
        headers=_headers(),
        json={
            "project_id": project_id,
            "dataset_key": dataset_key,
            "analysis_type": "FTIR",
            "workflow_template_id": "ftir.general",
        },
    )
    assert run_response.status_code == 200
    run_payload = run_response.json()
    assert run_payload["analysis_type"] == "FTIR"
    assert run_payload["execution_status"] == "saved"
    assert run_payload["result_id"].startswith("ftir_")
    assert run_payload["validation"]["status"] == "warn"
    assert run_payload["validation"]["warning_count"] >= 1

    curves_response = client.get(
        f"/workspace/{project_id}/analysis-state/FTIR/{dataset_key}",
        headers=_headers(),
    )
    assert curves_response.status_code == 200
    curves = curves_response.json()
    assert curves["temperature"] == sorted(curves["temperature"])
    assert len(curves["temperature"]) == len(curves["raw_signal"])


def test_workspace_compare_spectral_lane_filters_incompatible_dataset_selection(thermal_dataset):
    app = create_app(api_token="workflow-token")
    client = TestClient(app)

    create_response = client.post("/workspace/new", headers=_headers())
    assert create_response.status_code == 200
    project_id = create_response.json()["project_id"]

    csv_bytes = thermal_dataset.data.to_csv(index=False).encode("utf-8")
    imported_ftir = client.post(
        "/dataset/import",
        headers=_headers(),
        json={
            "project_id": project_id,
            "file_name": "spectral_ftir.csv",
            "file_base64": _to_base64(csv_bytes),
            "data_type": "FTIR",
            "metadata": _import_metadata(thermal_dataset),
        },
    )
    imported_raman = client.post(
        "/dataset/import",
        headers=_headers(),
        json={
            "project_id": project_id,
            "file_name": "spectral_raman.csv",
            "file_base64": _to_base64(csv_bytes),
            "data_type": "RAMAN",
            "metadata": _import_metadata(thermal_dataset),
        },
    )
    assert imported_ftir.status_code == 200
    assert imported_raman.status_code == 200
    ftir_key = imported_ftir.json()["dataset"]["key"]
    raman_key = imported_raman.json()["dataset"]["key"]

    ftir_workspace = client.put(
        f"/workspace/{project_id}/compare",
        headers=_headers(),
        json={
            "analysis_type": "FTIR",
            "selected_datasets": [ftir_key, raman_key],
        },
    )
    assert ftir_workspace.status_code == 200
    payload = ftir_workspace.json()["compare_workspace"]
    assert payload["analysis_type"] == "FTIR"
    assert payload["selected_datasets"] == [ftir_key]

    raman_workspace = client.put(
        f"/workspace/{project_id}/compare",
        headers=_headers(),
        json={"analysis_type": "RAMAN"},
    )
    assert raman_workspace.status_code == 200
    assert raman_workspace.json()["compare_workspace"]["selected_datasets"] == []


def test_stable_compare_batch_report_and_project_roundtrip_smoke(thermal_dataset):
    app = create_app(api_token="workflow-token")
    client = TestClient(app)

    create_response = client.post("/workspace/new", headers=_headers())
    assert create_response.status_code == 200
    project_id = create_response.json()["project_id"]

    first_csv = thermal_dataset.data.to_csv(index=False).encode("utf-8")
    first_import = client.post(
        "/dataset/import",
        headers=_headers(),
        json={
            "project_id": project_id,
            "file_name": "stable_smoke_a.csv",
            "file_base64": _to_base64(first_csv),
            "data_type": "DSC",
            "metadata": _import_metadata(thermal_dataset),
        },
    )
    assert first_import.status_code == 200
    first_key = first_import.json()["dataset"]["key"]

    second_dataset = thermal_dataset.copy()
    second_dataset.data["signal"] = second_dataset.data["signal"] * 1.015
    second_csv = second_dataset.data.to_csv(index=False).encode("utf-8")
    second_import = client.post(
        "/dataset/import",
        headers=_headers(),
        json={
            "project_id": project_id,
            "file_name": "stable_smoke_b.csv",
            "file_base64": _to_base64(second_csv),
            "data_type": "DSC",
            "metadata": _import_metadata(second_dataset),
        },
    )
    assert second_import.status_code == 200
    second_key = second_import.json()["dataset"]["key"]

    replace_selection = client.post(
        f"/workspace/{project_id}/compare/selection",
        headers=_headers(),
        json={"operation": "replace", "dataset_keys": [first_key, second_key]},
    )
    assert replace_selection.status_code == 200
    assert replace_selection.json()["compare_workspace"]["selected_datasets"] == [first_key, second_key]

    compare_config = client.put(
        f"/workspace/{project_id}/compare",
        headers=_headers(),
        json={
            "analysis_type": "DSC",
            "selected_datasets": [first_key, second_key],
            "notes": "Stable smoke workflow",
        },
    )
    assert compare_config.status_code == 200
    compare_payload = compare_config.json()["compare_workspace"]
    assert compare_payload["analysis_type"] == "DSC"
    assert compare_payload["notes"] == "Stable smoke workflow"

    batch_response = client.post(
        f"/workspace/{project_id}/batch/run",
        headers=_headers(),
        json={"analysis_type": "DSC", "workflow_template_id": "dsc.general"},
    )
    assert batch_response.status_code == 200
    batch_payload = batch_response.json()
    assert batch_payload["outcomes"] == {"total": 2, "saved": 2, "blocked": 0, "failed": 0}
    result_ids = list(batch_payload["saved_result_ids"])
    assert len(result_ids) == 2
    assert batch_payload["batch_run_id"]

    export_prep_response = client.get(f"/workspace/{project_id}/exports/preparation", headers=_headers())
    assert export_prep_response.status_code == 200
    export_prep = export_prep_response.json()
    assert export_prep["compare_workspace"]["analysis_type"] == "DSC"
    assert export_prep["compare_workspace"]["selected_datasets"] == [first_key, second_key]
    assert export_prep["compare_workspace"]["notes"] == "Stable smoke workflow"
    assert {item["id"] for item in export_prep["exportable_results"]} == set(result_ids)

    report_response = client.post(
        f"/workspace/{project_id}/exports/report-docx",
        headers=_headers(),
        json={"selected_result_ids": result_ids},
    )
    assert report_response.status_code == 200
    report_payload = report_response.json()
    assert set(report_payload["included_result_ids"]) == set(result_ids)
    report_docx = base64.b64decode(report_payload["artifact_base64"].encode("ascii"))
    with zipfile.ZipFile(io.BytesIO(report_docx), "r") as archive:
        xml = archive.read("word/document.xml").decode("utf-8")
    assert "Stable Analyses" in xml
    assert "Experimental Analyses" not in xml
    assert "stable_smoke_a" in xml
    assert "stable_smoke_b" in xml

    save_response = client.post(
        "/project/save",
        headers=_headers(),
        json={"project_id": project_id},
    )
    assert save_response.status_code == 200
    archive_base64 = save_response.json()["archive_base64"]

    load_response = client.post(
        "/project/load",
        headers=_headers(),
        json={"archive_base64": archive_base64},
    )
    assert load_response.status_code == 200
    loaded_project_id = load_response.json()["project_id"]

    loaded_compare_response = client.get(f"/workspace/{loaded_project_id}/compare", headers=_headers())
    assert loaded_compare_response.status_code == 200
    loaded_compare = loaded_compare_response.json()["compare_workspace"]
    assert loaded_compare["analysis_type"] == "DSC"
    assert loaded_compare["selected_datasets"] == [first_key, second_key]
    assert loaded_compare["notes"] == "Stable smoke workflow"
    assert loaded_compare["batch_run_id"] == batch_payload["batch_run_id"]
    assert set(loaded_compare["batch_result_ids"]) == set(result_ids)
    assert len(loaded_compare["batch_summary"]) == 2

    loaded_results_response = client.get(f"/workspace/{loaded_project_id}/results", headers=_headers())
    assert loaded_results_response.status_code == 200
    loaded_results = loaded_results_response.json()["results"]
    assert {item["id"] for item in loaded_results} == set(result_ids)


def test_analysis_run_auto_registers_figure_for_dta_and_persists_into_exports_and_project(monkeypatch, thermal_dataset):
    valid_png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+tmfUAAAAASUVORK5CYII=")
    monkeypatch.setattr("backend.app.render_plotly_figure_png", lambda *_a, **_k: (valid_png, "test"))

    app = create_app(api_token="workflow-token")
    client = TestClient(app)

    create_response = client.post("/workspace/new", headers=_headers())
    assert create_response.status_code == 200
    project_id = create_response.json()["project_id"]

    csv_bytes = thermal_dataset.data.to_csv(index=False).encode("utf-8")
    imported = client.post(
        "/dataset/import",
        headers=_headers(),
        json={
            "project_id": project_id,
            "file_name": "auto_dta.csv",
            "file_base64": _to_base64(csv_bytes),
            "data_type": "DTA",
            "metadata": _import_metadata(thermal_dataset),
        },
    )
    assert imported.status_code == 200
    dataset_key = imported.json()["dataset"]["key"]

    run_response = client.post(
        "/analysis/run",
        headers=_headers(),
        json={
            "project_id": project_id,
            "dataset_key": dataset_key,
            "analysis_type": "DTA",
            "workflow_template_id": "dta.general",
        },
    )
    assert run_response.status_code == 200
    run_payload = run_response.json()
    result_id = run_payload["result_id"]
    assert run_payload["execution_status"] == "saved"
    assert run_payload["summary"]["figure_count"] >= 1

    expected_label = f"DTA Analysis - {dataset_key}"

    docx_export = client.post(
        f"/workspace/{project_id}/exports/report-docx",
        headers=_headers(),
        json={"selected_result_ids": [result_id], "include_figures": True},
    )
    assert docx_export.status_code == 200
    docx_bytes = base64.b64decode(docx_export.json()["artifact_base64"].encode("ascii"))
    with zipfile.ZipFile(io.BytesIO(docx_bytes), "r") as archive:
        media_files = [name for name in archive.namelist() if name.startswith("word/media/")]
    assert media_files, "DOCX export should include at least one embedded figure image."

    save_response = client.post("/project/save", headers=_headers(), json={"project_id": project_id})
    assert save_response.status_code == 200
    archive_bytes = base64.b64decode(save_response.json()["archive_base64"].encode("ascii"))
    with zipfile.ZipFile(io.BytesIO(archive_bytes), "r") as archive:
        results_payload = json.loads(archive.read("results.json").decode("utf-8"))
    artifacts = (results_payload.get(result_id) or {}).get("artifacts") or {}
    assert artifacts.get("report_figure_key") == expected_label
    assert expected_label in (artifacts.get("figure_keys") or [])
    assert artifacts.get("report_figure_status") == "captured"

    load_response = client.post(
        "/project/load",
        headers=_headers(),
        json={"archive_base64": save_response.json()["archive_base64"]},
    )
    assert load_response.status_code == 200
    loaded_project_id = load_response.json()["project_id"]
    loaded_summary = client.get(f"/workspace/{loaded_project_id}", headers=_headers())
    assert loaded_summary.status_code == 200
    assert loaded_summary.json()["summary"]["figure_count"] >= 1


def test_analysis_run_auto_registers_figure_for_dsc_and_persists_into_exports_and_project(monkeypatch, thermal_dataset):
    valid_png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+tmfUAAAAASUVORK5CYII=")
    monkeypatch.setattr("backend.app.render_plotly_figure_png", lambda *_a, **_k: (valid_png, "test"))

    app = create_app(api_token="workflow-token")
    client = TestClient(app)

    create_response = client.post("/workspace/new", headers=_headers())
    assert create_response.status_code == 200
    project_id = create_response.json()["project_id"]

    csv_bytes = thermal_dataset.data.to_csv(index=False).encode("utf-8")
    imported = client.post(
        "/dataset/import",
        headers=_headers(),
        json={
            "project_id": project_id,
            "file_name": "auto_dsc.csv",
            "file_base64": _to_base64(csv_bytes),
            "data_type": "DSC",
            "metadata": _import_metadata(thermal_dataset),
        },
    )
    assert imported.status_code == 200
    dataset_key = imported.json()["dataset"]["key"]

    run_response = client.post(
        "/analysis/run",
        headers=_headers(),
        json={
            "project_id": project_id,
            "dataset_key": dataset_key,
            "analysis_type": "DSC",
            "workflow_template_id": "dsc.general",
        },
    )
    assert run_response.status_code == 200
    run_payload = run_response.json()
    result_id = run_payload["result_id"]
    assert run_payload["execution_status"] == "saved"
    assert run_payload["summary"]["figure_count"] >= 1

    expected_label = f"DSC Analysis - {dataset_key}"

    docx_export = client.post(
        f"/workspace/{project_id}/exports/report-docx",
        headers=_headers(),
        json={"selected_result_ids": [result_id], "include_figures": True},
    )
    assert docx_export.status_code == 200
    docx_payload = docx_export.json()
    assert docx_payload.get("export_warnings") == []
    docx_bytes = base64.b64decode(docx_payload["artifact_base64"].encode("ascii"))
    with zipfile.ZipFile(io.BytesIO(docx_bytes), "r") as archive:
        media_files = [name for name in archive.namelist() if name.startswith("word/media/")]
    assert media_files, "DOCX export should include at least one embedded figure image."

    save_response = client.post("/project/save", headers=_headers(), json={"project_id": project_id})
    assert save_response.status_code == 200
    archive_bytes = base64.b64decode(save_response.json()["archive_base64"].encode("ascii"))
    with zipfile.ZipFile(io.BytesIO(archive_bytes), "r") as archive:
        results_payload = json.loads(archive.read("results.json").decode("utf-8"))
    artifacts = (results_payload.get(result_id) or {}).get("artifacts") or {}
    assert artifacts.get("report_figure_key") == expected_label
    assert artifacts.get("report_figure_status") == "captured"


def test_analysis_run_auto_registers_figure_for_tga_and_persists_into_exports_and_project(monkeypatch, thermal_dataset):
    valid_png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+tmfUAAAAASUVORK5CYII=")
    monkeypatch.setattr("backend.app.render_plotly_figure_png", lambda *_a, **_k: (valid_png, "test"))

    app = create_app(api_token="workflow-token")
    client = TestClient(app)

    create_response = client.post("/workspace/new", headers=_headers())
    assert create_response.status_code == 200
    project_id = create_response.json()["project_id"]

    csv_bytes = thermal_dataset.data.to_csv(index=False).encode("utf-8")
    imported = client.post(
        "/dataset/import",
        headers=_headers(),
        json={
            "project_id": project_id,
            "file_name": "auto_tga.csv",
            "file_base64": _to_base64(csv_bytes),
            "data_type": "TGA",
            "metadata": _import_metadata(thermal_dataset),
        },
    )
    assert imported.status_code == 200
    dataset_key = imported.json()["dataset"]["key"]

    run_response = client.post(
        "/analysis/run",
        headers=_headers(),
        json={
            "project_id": project_id,
            "dataset_key": dataset_key,
            "analysis_type": "TGA",
            "workflow_template_id": "tga.general",
        },
    )
    assert run_response.status_code == 200
    run_payload = run_response.json()
    result_id = run_payload["result_id"]
    assert run_payload["execution_status"] == "saved"
    assert run_payload["summary"]["figure_count"] >= 1

    expected_label = f"TGA Analysis - {dataset_key}"

    docx_export = client.post(
        f"/workspace/{project_id}/exports/report-docx",
        headers=_headers(),
        json={"selected_result_ids": [result_id], "include_figures": True},
    )
    assert docx_export.status_code == 200
    docx_payload = docx_export.json()
    assert docx_payload.get("export_warnings") == []
    docx_bytes = base64.b64decode(docx_payload["artifact_base64"].encode("ascii"))
    with zipfile.ZipFile(io.BytesIO(docx_bytes), "r") as archive:
        media_files = [name for name in archive.namelist() if name.startswith("word/media/")]
    assert media_files, "DOCX export should include at least one embedded figure image."

    save_response = client.post("/project/save", headers=_headers(), json={"project_id": project_id})
    assert save_response.status_code == 200
    archive_bytes = base64.b64decode(save_response.json()["archive_base64"].encode("ascii"))
    with zipfile.ZipFile(io.BytesIO(archive_bytes), "r") as archive:
        results_payload = json.loads(archive.read("results.json").decode("utf-8"))
    artifacts = (results_payload.get(result_id) or {}).get("artifacts") or {}
    assert artifacts.get("report_figure_key") == expected_label
    assert artifacts.get("report_figure_status") == "captured"


def test_analysis_run_auto_registers_figure_for_ftir(monkeypatch):
    valid_png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+tmfUAAAAASUVORK5CYII=")
    monkeypatch.setattr("backend.app.render_plotly_figure_png", lambda *_a, **_k: (valid_png, "test"))

    app = create_app(api_token="workflow-token")
    client = TestClient(app)

    create_response = client.post("/workspace/new", headers=_headers())
    assert create_response.status_code == 200
    project_id = create_response.json()["project_id"]

    csv_text = "\n".join(
        [
            "wavenumber,absorbance",
            "4000.0,0.08",
            "3900.0,0.11",
            "3800.0,0.19",
            "3700.0,0.24",
            "3600.0,0.17",
            "3500.0,0.09",
        ]
    )
    imported = client.post(
        "/dataset/import",
        headers=_headers(),
        json={
            "project_id": project_id,
            "file_name": "auto_ftir.csv",
            "file_base64": _to_base64(csv_text.encode("utf-8")),
            "data_type": "FTIR",
            "metadata": {"sample_name": "Auto FTIR"},
        },
    )
    assert imported.status_code == 200
    dataset_key = imported.json()["dataset"]["key"]

    run_response = client.post(
        "/analysis/run",
        headers=_headers(),
        json={
            "project_id": project_id,
            "dataset_key": dataset_key,
            "analysis_type": "FTIR",
            "workflow_template_id": "ftir.general",
        },
    )
    assert run_response.status_code == 200
    run_payload = run_response.json()
    result_id = run_payload["result_id"]
    assert run_payload["execution_status"] == "saved"
    assert run_payload["summary"]["figure_count"] >= 1

    save_response = client.post("/project/save", headers=_headers(), json={"project_id": project_id})
    assert save_response.status_code == 200
    archive_bytes = base64.b64decode(save_response.json()["archive_base64"].encode("ascii"))
    with zipfile.ZipFile(io.BytesIO(archive_bytes), "r") as archive:
        results_payload = json.loads(archive.read("results.json").decode("utf-8"))
    artifacts = (results_payload.get(result_id) or {}).get("artifacts") or {}
    expected_label = f"FTIR Analysis - {dataset_key}"
    assert artifacts.get("report_figure_key") == expected_label
    assert expected_label in (artifacts.get("figure_keys") or [])
