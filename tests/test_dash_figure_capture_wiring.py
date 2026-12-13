"""A redraw or a late response for another run must not replace a report figure."""

from __future__ import annotations

from contextlib import nullcontext

import pytest
from fastapi.testclient import TestClient

from dash_app import api_client
from dash_app.components.run_examples import add_example, example_figure
from dash_app.server import create_combined_app


@pytest.mark.parametrize("technique", ["DSC", "TGA", "FTIR", "RAMAN", "XRD"])
def test_report_capture_requires_a_new_matching_result(monkeypatch, technique):
    # Dispatch through Dash for real trigger metadata, including the race where
    # the active dataset changes between analysis and figure delivery.
    client = TestClient(create_combined_app())
    client.get("/app/_dash-layout").raise_for_status()
    monkeypatch.setattr(api_client, "_client", lambda: nullcontext(client))
    project = api_client.workspace_new()["project_id"]
    key = add_example(project, technique, "A")["key"]
    result = api_client.analysis_run(project, key, technique)["result_id"]
    label = f"{technique} Analysis - {key}"
    slug = technique.lower()

    def dispatch(variant, selected, *, new_run):
        fig, _ = example_figure(technique, variant, "light", "en")
        graph = {"props": {"figure": fig.to_plotly_json()}}
        changed = [f"{slug}-result-figure.children"]
        if new_run:
            changed.append(f"{slug}-new-result-id.data")
        return client.post("/app/_dash-update-component", json={
            "output": f"{slug}-figure-captured.data",
            "outputs": {"id": f"{slug}-figure-captured", "property": "data"},
            "inputs": [
                {"id": f"{slug}-new-result-id", "property": "data", "value": result},
                {"id": f"{slug}-result-figure", "property": "children", "value": graph},
            ],
            "state": [
                {"id": f"{slug}-latest-result-id", "property": "data", "value": selected},
                {"id": "project-id", "property": "data", "value": project},
            ],
            "changedPropIds": changed,
        })

    initial = api_client.fetch_result_figure_png(project, result, label)
    assert dispatch("A", result, new_run=True).status_code == 200
    saved = api_client.fetch_result_figure_png(project, result, label)
    assert saved.startswith(b"\x89PNG\r\n\x1a\n") and saved != initial

    assert dispatch("B", result, new_run=False).status_code == 204
    assert dispatch("B", "other-run", new_run=True).status_code == 204
    assert api_client.fetch_result_figure_png(project, result, label) == saved
