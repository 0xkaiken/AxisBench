"""PR-22: versioned analysis recipes — record, strict replay, run-diff.

Covers the acceptance checkpoints:

- every newly saved result carries a complete recipe with immutable
  execution identity (processing schema, template id+version, app version,
  dataset content hash, recipe schema version);
- strict replay re-runs the recorded parameters through
  ``execute_batch_template`` and reproduces a known result;
- missing keys, malformed recipes, unsupported schema versions, dataset
  identity mismatches, non-batch modalities and recipe-less legacy records
  all fail loudly — never with silent default back-fill;
- run-diff reports parameter-level differences only, deterministically.
"""

from __future__ import annotations

import base64
import copy

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.models import DeconvolutionInitialGuess, DeconvolutionRunRequest, KineticsManualPoint, KineticsRunRequest
from backend.store import ProjectStore
from core.batch_runner import execute_batch_template
from core.data_io import ThermalDataset, _hash_dataframe
from core.recipe import (
    RECIPE_MIGRATIONS,
    RECIPE_SCHEMA_VERSION,
    RecipeDatasetMismatchError,
    RecipeNotFoundError,
    RecipeReplayUnsupportedError,
    RecipeUnsupportedVersionError,
    RecipeValidationError,
    diff_recipe_parameters,
    diff_result_recipes,
    extract_record_recipe,
    replay_result_recipe,
)
from utils.license_manager import APP_VERSION


def _run_dsc(dataset, **overrides):
    kwargs = {
        "dataset_key": "dsc_a",
        "dataset": dataset,
        "analysis_type": "DSC",
        "workflow_template_id": "dsc.general",
        "app_version": APP_VERSION,
    }
    kwargs.update(overrides)
    return execute_batch_template(**kwargs)


def _mutated_dataset(dataset):
    clone = dataset.copy()
    clone.data = clone.data.copy()
    clone.data["signal"] = clone.data["signal"] + 0.5
    return clone


def _make_tga_dataset(temperature_range, tga_signal):
    return ThermalDataset(
        data=pd.DataFrame({"temperature": temperature_range, "signal": tga_signal}),
        metadata={
            "sample_name": "SyntheticTGA",
            "sample_mass": 10.0,
            "heating_rate": 20.0,
            "atmosphere": "Nitrogen",
            "atmosphere_status": "verified",
            "source_data_hash": "synthetic-tga-hash",
        },
        data_type="TGA",
        units={"temperature": "degC", "signal": "%"},
        original_columns={"temperature": "temperature", "signal": "signal"},
        file_path="",
    )


# ---------------------------------------------------------------------------
# Recording
# ---------------------------------------------------------------------------


def test_saved_batch_record_carries_complete_recipe(thermal_dataset):
    dataset = thermal_dataset.copy()
    outcome = _run_dsc(dataset)
    assert outcome["status"] == "saved"

    recipe = outcome["record"]["recipe"]
    assert recipe["recipe_schema_version"] == RECIPE_SCHEMA_VERSION
    assert recipe["processing_schema_version"] == 1
    assert recipe["analysis_type"] == "DSC"
    assert recipe["workflow_template_id"] == "dsc.general"
    assert recipe["workflow_template_version"] == 2
    assert recipe["workflow_template_label"]
    assert recipe["app_version"] == APP_VERSION
    assert recipe["dataset_key"] == "dsc_a"
    assert recipe["dataset_content_hash"] == _hash_dataframe(dataset.data)
    assert recipe["dataset_identities"] == [
        {
            "dataset_key": "dsc_a",
            "dataset_content_hash": _hash_dataframe(dataset.data),
            "hash_method": "sha256:standardized_dataframe_csv",
        }
    ]

    params = recipe["parameters"]
    assert set(params["signal_pipeline"]) == {"smoothing", "baseline", "normalization"}
    assert set(params["analysis_steps"]) == {"peak_detection", "glass_transition", "integration"}
    # The recorded sections match what actually executed.
    assert params["signal_pipeline"]["smoothing"] == outcome["processing"]["signal_pipeline"]["smoothing"]
    assert params["analysis_steps"]["peak_detection"]["direction"] == "both"
    # Declared context is recorded; ephemeral per-run stamps are excluded.
    assert params["method_context"]["sign_convention_id"] == "materialscope.canonical_exo_up"
    assert "batch_run_id" not in params["method_context"]
    assert "batch_template_runner" not in params["method_context"]


def test_tga_recipe_records_declared_unit_mode(temperature_range, tga_signal):
    dataset = _make_tga_dataset(temperature_range, tga_signal)
    outcome = execute_batch_template(
        dataset_key="tga_a",
        dataset=dataset,
        analysis_type="TGA",
        workflow_template_id="tga.general",
        unit_mode="percent",
        app_version=APP_VERSION,
    )
    assert outcome["status"] == "saved"
    recipe = outcome["record"]["recipe"]
    assert recipe["analysis_type"] == "TGA"
    assert recipe["parameters"]["method_context"]["tga_unit_mode_declared"] == "percent"
    assert set(recipe["parameters"]["analysis_steps"]) == {
        "step_detection",
        "residual_mass",
        "dtg_per_min",
    }


def test_kinetics_and_deconvolution_records_carry_recipe(thermal_dataset):
    pytest.importorskip("lmfit")
    from backend.deconvolution_service import run_deconvolution_workflow
    from backend.kinetics_service import run_kinetics_workflow

    # Kinetics (manual Kissinger input — no workspace datasets).
    state = {"datasets": {}, "results": {}, "analysis_history": [], "figures": {}}
    out = run_kinetics_workflow(
        state=state,
        request=KineticsRunRequest(
            method="kissinger",
            input_mode="manual",
            manual_points=[
                KineticsManualPoint(heating_rate=5.0, peak_temperature=400.0),
                KineticsManualPoint(heating_rate=10.0, peak_temperature=410.0),
                KineticsManualPoint(heating_rate=20.0, peak_temperature=421.0),
            ],
        ),
        app_version=APP_VERSION,
    )
    recipe = out["record"]["recipe"]
    assert recipe["workflow_template_id"] == "kinetics.kissinger_general"
    assert recipe["app_version"] == APP_VERSION
    assert recipe["dataset_identities"] == []
    assert recipe["parameters"]["kinetics_method"] == "kissinger"
    assert recipe["parameters"]["inputs"]

    # Deconvolution on a workspace dataset.
    dataset = thermal_dataset.copy()
    deconv_state = {"datasets": {"d1": dataset}, "results": {}, "analysis_history": [], "figures": {}}
    deconv_out = run_deconvolution_workflow(
        state=deconv_state,
        request=DeconvolutionRunRequest(
            dataset_key="d1",
            signal_basis="raw",
            n_peaks=1,
            peak_shape="gaussian",
            initial_params=[DeconvolutionInitialGuess(center=250.0, amplitude=2.0, sigma=5.0)],
        ),
        app_version=APP_VERSION,
    )
    recipe = deconv_out["record"]["recipe"]
    assert recipe["workflow_template_id"] == "deconvolution.general"
    assert recipe["dataset_content_hash"] == _hash_dataframe(dataset.data)
    assert recipe["parameters"]["peak_shape"] == "gaussian"
    assert recipe["parameters"]["n_peaks"] == 1


# ---------------------------------------------------------------------------
# Strict replay
# ---------------------------------------------------------------------------


def test_strict_replay_reproduces_recorded_result(thermal_dataset):
    dataset = thermal_dataset.copy()
    outcome = _run_dsc(dataset)
    assert outcome["status"] == "saved"
    record = outcome["record"]

    replayed = replay_result_recipe(
        recipe=record["recipe"],
        dataset_key="dsc_a",
        dataset=dataset,
        app_version=APP_VERSION,
        source_result_id=record["id"],
    )
    assert replayed["status"] == "saved"
    replay_record = replayed["record"]
    assert replay_record["summary"]["peak_count"] == record["summary"]["peak_count"]
    assert [r["peak_temperature"] for r in replay_record["rows"]] == [r["peak_temperature"] for r in record["rows"]]
    np.testing.assert_allclose(replayed["state"]["smoothed"], outcome["state"]["smoothed"], rtol=1e-9)
    replay_meta = replay_record["provenance"]["replay"]
    assert replay_meta["replayed_from_result_id"] == record["id"]
    assert replay_meta["dataset_identity_mismatch"] is False
    assert replay_meta["dataset_mismatch_overridden"] is False
    # The replayed record carries its own complete recipe too.
    assert replay_record["recipe"]["dataset_content_hash"] == record["recipe"]["dataset_content_hash"]
    assert replay_record["recipe"]["parameters"] == record["recipe"]["parameters"]


def test_strict_replay_uses_recorded_params_not_current_defaults(thermal_dataset):
    dataset = thermal_dataset.copy()
    overridden = _run_dsc(
        dataset,
        existing_processing={"signal_pipeline": {"smoothing": {"window_length": 25, "polyorder": 3}}},
    )
    assert overridden["status"] == "saved"
    recipe = overridden["record"]["recipe"]
    assert recipe["parameters"]["signal_pipeline"]["smoothing"]["window_length"] == 25

    replayed = replay_result_recipe(recipe=recipe, dataset_key="dsc_a", dataset=dataset, app_version=APP_VERSION)
    assert replayed["status"] == "saved"
    assert replayed["processing"]["signal_pipeline"]["smoothing"]["window_length"] == 25


def test_replay_missing_recipe_key_fails_loudly(thermal_dataset):
    outcome = _run_dsc(thermal_dataset.copy())
    recipe = outcome["record"]["recipe"]

    for key in ("app_version", "workflow_template_id", "dataset_identities"):
        broken = copy.deepcopy(recipe)
        del broken[key]
        with pytest.raises(RecipeValidationError, match=key):
            replay_result_recipe(recipe=broken, dataset_key="dsc_a", dataset=thermal_dataset.copy())


def test_replay_missing_parameter_section_fails_loudly(thermal_dataset):
    outcome = _run_dsc(thermal_dataset.copy())
    broken = copy.deepcopy(outcome["record"]["recipe"])
    del broken["parameters"]["signal_pipeline"]["baseline"]
    with pytest.raises(RecipeValidationError, match="baseline"):
        replay_result_recipe(recipe=broken, dataset_key="dsc_a", dataset=thermal_dataset.copy())

    broken2 = copy.deepcopy(outcome["record"]["recipe"])
    del broken2["parameters"]["analysis_steps"]
    with pytest.raises(RecipeValidationError, match="analysis_steps"):
        replay_result_recipe(recipe=broken2, dataset_key="dsc_a", dataset=thermal_dataset.copy())

    broken3 = copy.deepcopy(outcome["record"]["recipe"])
    broken3["parameters"]["signal_pipeline"]["bogus_section"] = {"x": 1}
    with pytest.raises(RecipeValidationError, match="bogus_section"):
        replay_result_recipe(recipe=broken3, dataset_key="dsc_a", dataset=thermal_dataset.copy())


def test_replay_unsupported_schema_versions_fail(thermal_dataset):
    dataset = thermal_dataset.copy()
    outcome = _run_dsc(dataset)

    recipe = copy.deepcopy(outcome["record"]["recipe"])
    recipe["recipe_schema_version"] = RECIPE_SCHEMA_VERSION + 5
    with pytest.raises(RecipeUnsupportedVersionError):
        replay_result_recipe(recipe=recipe, dataset_key="dsc_a", dataset=dataset)

    recipe = copy.deepcopy(outcome["record"]["recipe"])
    recipe["recipe_schema_version"] = 0  # older, no declared migration
    with pytest.raises(RecipeUnsupportedVersionError, match="no declared migration"):
        replay_result_recipe(recipe=recipe, dataset_key="dsc_a", dataset=dataset)

    recipe = copy.deepcopy(outcome["record"]["recipe"])
    recipe["processing_schema_version"] = 999
    with pytest.raises(RecipeUnsupportedVersionError):
        replay_result_recipe(recipe=recipe, dataset_key="dsc_a", dataset=dataset)


def test_replay_declared_migration_hook_is_applied(thermal_dataset, monkeypatch):
    dataset = thermal_dataset.copy()
    outcome = _run_dsc(dataset)
    recipe = copy.deepcopy(outcome["record"]["recipe"])
    recipe["recipe_schema_version"] = 0
    recipe["migrated_by_test"] = False

    def _migrate_v0(payload):
        payload = dict(payload)
        payload["migrated_by_test"] = True
        return payload

    monkeypatch.setitem(RECIPE_MIGRATIONS, 0, _migrate_v0)
    replayed = replay_result_recipe(recipe=recipe, dataset_key="dsc_a", dataset=dataset)
    assert replayed["status"] == "saved"


def test_replay_dataset_identity_mismatch_named_and_overridable(thermal_dataset):
    dataset = thermal_dataset.copy()
    outcome = _run_dsc(dataset)
    recipe = outcome["record"]["recipe"]

    other = _mutated_dataset(dataset)
    expected = recipe["dataset_content_hash"]
    actual = _hash_dataframe(other.data)
    with pytest.raises(RecipeDatasetMismatchError) as excinfo:
        replay_result_recipe(recipe=recipe, dataset_key="dsc_a", dataset=other)
    assert expected in str(excinfo.value)
    assert actual in str(excinfo.value)

    overridden = replay_result_recipe(
        recipe=recipe,
        dataset_key="dsc_a",
        dataset=other,
        allow_dataset_mismatch=True,
        source_result_id="orig",
    )
    assert overridden["status"] == "saved"
    replay_meta = overridden["record"]["provenance"]["replay"]
    assert replay_meta["dataset_identity_mismatch"] is True
    assert replay_meta["dataset_mismatch_overridden"] is True
    assert replay_meta["dataset_content_hash_expected"] == expected
    assert replay_meta["dataset_content_hash_actual"] == actual


def test_replay_recipe_less_and_malformed_fail_clearly(thermal_dataset):
    dataset = thermal_dataset.copy()
    record = _run_dsc(dataset)["record"]
    record.pop("recipe", None)
    with pytest.raises(RecipeNotFoundError, match="no recorded recipe"):
        extract_record_recipe(record)

    for malformed in (None, {}, "junk", {"recipe_schema_version": 1}):
        with pytest.raises(RecipeValidationError):
            replay_result_recipe(recipe=malformed, dataset_key="dsc_a", dataset=dataset)


def test_replay_preview_modality_is_rejected(thermal_dataset):
    outcome = _run_dsc(thermal_dataset.copy())
    recipe = copy.deepcopy(outcome["record"]["recipe"])
    recipe["analysis_type"] = "KISSINGER"
    with pytest.raises(RecipeReplayUnsupportedError, match="KISSINGER"):
        replay_result_recipe(recipe=recipe, dataset_key="dsc_a", dataset=thermal_dataset.copy())


# ---------------------------------------------------------------------------
# Run-diff
# ---------------------------------------------------------------------------


def test_run_diff_reports_parameter_differences_only(thermal_dataset):
    dataset = thermal_dataset.copy()
    left = _run_dsc(dataset)["record"]
    right = _run_dsc(
        dataset,
        existing_processing={
            "signal_pipeline": {"smoothing": {"window_length": 25}},
            "analysis_steps": {"peak_detection": {"direction": "positive"}},
        },
    )["record"]

    payload = diff_result_recipes(left, right)
    paths = {d["path"]: d for d in payload["differences"]}
    assert "parameters.signal_pipeline.smoothing.window_length" in paths
    assert paths["parameters.signal_pipeline.smoothing.window_length"]["left"] == 11
    assert paths["parameters.signal_pipeline.smoothing.window_length"]["right"] == 25
    assert "parameters.analysis_steps.peak_detection.direction" in paths
    # Only actual parameter differences — identity fields and runtime
    # annotations are not parameter diffs.
    for entry in payload["differences"]:
        assert entry["path"].startswith("parameters.")
        assert entry["status"] in {"changed", "missing_left", "missing_right"}
    # Deterministic ordering.
    assert [d["path"] for d in payload["differences"]] == sorted(d["path"] for d in payload["differences"])


def test_run_diff_identical_recipes_and_missing_sides(thermal_dataset):
    dataset = thermal_dataset.copy()
    left = _run_dsc(dataset)["record"]
    right = _run_dsc(dataset)["record"]
    payload = diff_result_recipes(left, right)
    assert payload["identical_parameters"] is True
    assert payload["differences"] == []
    assert payload["difference_count"] == 0
    assert payload["left_recipe"]["workflow_template_id"] == "dsc.general"

    # Asymmetric keys surface as missing_* entries, not invented defaults.
    diffs = diff_recipe_parameters(
        {"signal_pipeline": {"smoothing": {"window_length": 11, "extra_only_left": 1}}},
        {"signal_pipeline": {"smoothing": {"window_length": 11}}},
    )
    assert diffs == [
        {
            "path": "parameters.signal_pipeline.smoothing.extra_only_left",
            "left": 1,
            "right": None,
            "status": "missing_right",
        }
    ]

    # Nested list differences get index paths.
    diffs = diff_recipe_parameters({"a": {"b": [1, 2, 3]}}, {"a": {"b": [1, 9]}})
    assert diffs == [
        {"path": "parameters.a.b[1]", "left": 2, "right": 9, "status": "changed"},
        {"path": "parameters.a.b[2]", "left": 3, "right": None, "status": "missing_right"},
    ]


def test_run_diff_recipe_less_side_fails_clearly(thermal_dataset):
    left = _run_dsc(thermal_dataset.copy())["record"]
    right = copy.deepcopy(left)
    right.pop("recipe")
    right["id"] = "legacy_result"
    with pytest.raises(RecipeNotFoundError, match="legacy_result"):
        diff_result_recipes(left, right)


# ---------------------------------------------------------------------------
# Backend endpoints
# ---------------------------------------------------------------------------


def _csv_b64() -> str:
    temps = np.linspace(30.0, 300.0, 400)
    signal = 2.0 * np.exp(-0.5 * ((temps - 180.0) / 6.0) ** 2)
    text = "temperature,signal\n" + "\n".join(f"{t:.4f},{s:.6f}" for t, s in zip(temps, signal))
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def _make_workspace_with_dsc_result(client: TestClient) -> tuple[str, str, str]:
    ws = client.post("/workspace/new")
    assert ws.status_code == 200
    project_id = ws.json()["project_id"]
    imp = client.post(
        "/dataset/import",
        json={
            "project_id": project_id,
            "file_name": "recipe_dsc.csv",
            "file_base64": _csv_b64(),
            "data_type": "DSC",
            "metadata": {"heating_rate": 10.0, "sample_mass": 5.0},
        },
    )
    assert imp.status_code == 200, imp.text
    dataset_key = imp.json()["dataset"]["key"]
    run = client.post(
        "/analysis/run",
        json={
            "project_id": project_id,
            "dataset_key": dataset_key,
            "analysis_type": "DSC",
            "workflow_template_id": "dsc.general",
        },
    )
    assert run.status_code == 200, run.text
    assert run.json()["execution_status"] == "saved"
    return project_id, dataset_key, run.json()["result_id"]


def test_recipe_endpoints_roundtrip():
    store = ProjectStore()
    client = TestClient(create_app(store=store))
    project_id, dataset_key, result_id = _make_workspace_with_dsc_result(client)

    # GET recipe
    resp = client.get(f"/workspace/{project_id}/results/{result_id}/recipe")
    assert resp.status_code == 200
    recipe = resp.json()["recipe"]
    assert recipe["workflow_template_id"] == "dsc.general"
    assert recipe["dataset_key"] == dataset_key
    assert recipe["app_version"] == APP_VERSION

    # Result detail and list surfaces expose the recipe / indicator.
    detail = client.get(f"/workspace/{project_id}/results/{result_id}")
    assert detail.status_code == 200
    assert detail.json()["recipe"]["recipe_schema_version"] == RECIPE_SCHEMA_VERSION
    listing = client.get(f"/workspace/{project_id}/results")
    assert listing.json()["results"][0]["has_recipe"] is True

    # POST replay — same dataset → saved, identity match.
    replay = client.post(f"/workspace/{project_id}/results/{result_id}/replay", json={})
    assert replay.status_code == 200, replay.text
    body = replay.json()
    assert body["execution_status"] == "saved"
    assert body["result_id"] and body["result_id"] != result_id
    assert body["dataset_identity_match"] is True
    assert body["dataset_mismatch_overridden"] is False
    assert body["replay"]["replayed_from_result_id"] == result_id

    # The replayed result itself carries a recipe and replays again.
    replayed_recipe = client.get(f"/workspace/{project_id}/results/{body['result_id']}/recipe")
    assert replayed_recipe.status_code == 200

    # POST recipes/diff — identical parameters.
    diff = client.post(
        f"/workspace/{project_id}/recipes/diff",
        json={"left_result_id": result_id, "right_result_id": body["result_id"]},
    )
    assert diff.status_code == 200, diff.text
    assert diff.json()["identical_parameters"] is True
    assert diff.json()["differences"] == []


def test_recipe_endpoints_error_paths():
    store = ProjectStore()
    client = TestClient(create_app(store=store))
    project_id, dataset_key, result_id = _make_workspace_with_dsc_result(client)

    # Unknown result → 404 on all three surfaces.
    assert client.get(f"/workspace/{project_id}/results/nope/recipe").status_code == 404
    assert client.post(f"/workspace/{project_id}/results/nope/replay", json={}).status_code == 404
    assert (
        client.post(
            f"/workspace/{project_id}/recipes/diff",
            json={"left_result_id": "nope", "right_result_id": result_id},
        ).status_code
        == 404
    )

    # Recipe-less legacy record stays valid; replay and diff fail clearly.
    state = store.get(project_id)
    legacy = copy.deepcopy(state["results"][result_id])
    legacy.pop("recipe", None)
    legacy["id"] = "legacy_dsc"
    state["results"]["legacy_dsc"] = legacy
    store.set(project_id, state)

    assert client.get(f"/workspace/{project_id}/results/legacy_dsc/recipe").status_code == 404
    replay = client.post(f"/workspace/{project_id}/results/legacy_dsc/replay", json={})
    assert replay.status_code == 400
    assert "no recorded recipe" in replay.json()["detail"]
    diff = client.post(
        f"/workspace/{project_id}/recipes/diff",
        json={"left_result_id": result_id, "right_result_id": "legacy_dsc"},
    )
    assert diff.status_code == 400
    assert "no recorded recipe" in diff.json()["detail"]

    # Malformed recipe → explicit 400, not a crash.
    state = store.get(project_id)
    state["results"][result_id]["recipe"] = {"broken": True}
    store.set(project_id, state)
    replay = client.post(f"/workspace/{project_id}/results/{result_id}/replay", json={})
    assert replay.status_code == 400
    assert "missing required key" in replay.json()["detail"]


def test_replay_endpoint_dataset_mismatch_conflict_and_override():
    store = ProjectStore()
    client = TestClient(create_app(store=store))
    project_id, dataset_key, result_id = _make_workspace_with_dsc_result(client)

    state = store.get(project_id)
    dataset = state["datasets"][dataset_key]
    dataset.data = dataset.data.copy()
    dataset.data["signal"] = dataset.data["signal"] + 0.25
    store.set(project_id, state)

    replay = client.post(f"/workspace/{project_id}/results/{result_id}/replay", json={})
    assert replay.status_code == 409
    detail = replay.json()["detail"]
    assert "mismatch" in detail.lower()

    replay = client.post(
        f"/workspace/{project_id}/results/{result_id}/replay",
        json={"allow_dataset_mismatch": True},
    )
    assert replay.status_code == 200, replay.text
    body = replay.json()
    assert body["execution_status"] == "saved"
    assert body["dataset_identity_match"] is False
    assert body["dataset_mismatch_overridden"] is True
    assert body["replay"]["dataset_identity_mismatch"] is True


def test_diff_endpoint_reports_changed_parameters():
    store = ProjectStore()
    client = TestClient(create_app(store=store))
    project_id, dataset_key, first_id = _make_workspace_with_dsc_result(client)

    # Second result on a second dataset so both result ids persist.
    imp = client.post(
        "/dataset/import",
        json={
            "project_id": project_id,
            "file_name": "recipe_dsc_b.csv",
            "file_base64": _csv_b64(),
            "data_type": "DSC",
            "metadata": {"heating_rate": 10.0, "sample_mass": 5.0},
        },
    )
    assert imp.status_code == 200, imp.text
    dataset_key_b = imp.json()["dataset"]["key"]
    run = client.post(
        "/analysis/run",
        json={
            "project_id": project_id,
            "dataset_key": dataset_key_b,
            "analysis_type": "DSC",
            "workflow_template_id": "dsc.general",
            "processing_overrides": {"smoothing": {"window_length": 25}},
        },
    )
    assert run.status_code == 200, run.text
    second_id = run.json()["result_id"]
    assert second_id != first_id

    diff = client.post(
        f"/workspace/{project_id}/recipes/diff",
        json={"left_result_id": first_id, "right_result_id": second_id},
    )
    assert diff.status_code == 200, diff.text
    payload = diff.json()
    assert payload["identical_parameters"] is False
    paths = {d["path"]: d for d in payload["differences"]}
    key = "parameters.signal_pipeline.smoothing.window_length"
    assert key in paths
    assert paths[key]["left"] == 11
    assert paths[key]["right"] == 25
    assert paths[key]["status"] == "changed"
