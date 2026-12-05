"""Project page archive upload/download naming (AxisBench rename).

New downloads are ``.axisbench``; legacy ``.scopezip`` / ``.thermozip``
archives must still pass the upload filter so users keep their results.
"""

from __future__ import annotations

import base64

import pytest

from core.project_io import PROJECT_EXTENSION, save_project_archive


@pytest.fixture
def _dash_app():
    import dash
    from dash import html

    try:
        dash.get_app()
    except Exception:
        app = dash.Dash(
            __name__,
            use_pages=True,
            pages_folder="",
            suppress_callback_exceptions=True,
        )
        app.layout = html.Div(dash.page_container)
    yield


def _import_page():
    import dash_app.pages.project as mod

    return mod


def _find_component(node, component_id):
    if getattr(node, "id", None) == component_id:
        return node
    children = getattr(node, "children", None)
    if children is None:
        return None
    if not isinstance(children, (list, tuple)):
        children = [children]
    for child in children:
        found = _find_component(child, component_id)
        if found is not None:
            return found
    return None


def _data_url(raw: bytes) -> str:
    return "data:application/octet-stream;base64," + base64.b64encode(raw).decode("ascii")


def test_upload_zone_accepts_new_and_legacy_extensions(_dash_app):
    mod = _import_page()
    upload = _find_component(mod.layout, "project-upload")
    assert upload is not None
    assert upload.accept.split(",") == [".axisbench", ".scopezip", ".thermozip"]


@pytest.mark.parametrize(
    "file_name",
    ["axisbench_project.axisbench", "materialscope_project.scopezip", "old_run.thermozip"],
)
def test_stage_upload_accepts_new_and_legacy_archives(_dash_app, thermal_dataset, file_name):
    mod = _import_page()
    archive = save_project_archive({"datasets": {"run": thermal_dataset}, "results": {}})

    payload, message = mod.stage_project_upload(_data_url(archive), file_name, "en")

    assert payload["file_name"] == file_name
    assert base64.b64decode(payload["archive_base64"]) == archive
    assert file_name in message


def test_stage_upload_rejects_other_extensions(_dash_app):
    mod = _import_page()
    payload, alert = mod.stage_project_upload(_data_url(b"PK\x03\x04"), "project.zip", "en")

    assert payload is None
    assert ".axisbench" in str(alert.children)


def test_save_falls_back_to_axisbench_file_name(_dash_app, monkeypatch, thermal_dataset):
    mod = _import_page()
    archive = save_project_archive({"datasets": {"run": thermal_dataset}, "results": {}})
    monkeypatch.setattr(
        "dash_app.api_client.project_save",
        lambda _pid: {"archive_base64": base64.b64encode(archive).decode("ascii")},
    )

    _alert, download = mod._run_project_save("proj-1", {"can_prepare_archive": True}, "en")

    assert download["filename"] == f"axisbench_project{PROJECT_EXTENSION}"
    assert download["filename"].endswith(".axisbench")
