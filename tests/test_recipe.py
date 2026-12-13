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
import io

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.models import DeconvolutionInitialGuess, DeconvolutionRunRequest, KineticsManualPoint, KineticsRunRequest
from backend.recipe_check import check_recipe
from backend.store import ProjectStore
from core.batch_runner import execute_batch_template
from core.data_io import ThermalDataset, _hash_dataframe, read_thermal_data
from core.example_runs import example_run
from core.modalities import analysis_state_key
from core.processing_schema import update_method_context, update_processing_step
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


def test_replay_verifies_legacy_windows_rows_without_accepting_a_changed_sample(thermal_dataset):
    # Captured identities of the same 51-point scan on Unix and Windows.
    lf = "8593eb1081e9c35de98591a20e0d3152078c317b7d5f209efe941659531113b8"
    crlf = "70481fc3c88ef22955e749a26c17a8c964d61d05fc7eb0b1d296de1366974ec4"
    dataset = thermal_dataset.copy()
    dataset.data = pd.DataFrame({"temperature": range(30, 81), "signal": 0})
    dataset.data.loc[20, "signal"] = -1
    recipe = _run_dsc(dataset)["record"]["recipe"]
    assert recipe["dataset_content_hash"] == lf

    recipe["dataset_content_hash"] = recipe["dataset_identities"][0]["dataset_content_hash"] = crlf
    dataset.metadata["source_data_hash"] = crlf
    replayed = replay_result_recipe(recipe=recipe, dataset_key="dsc_a", dataset=dataset)
    assert replayed["record"]["recipe"]["dataset_content_hash"] == lf
    replay = replayed["record"]["provenance"]["replay"]
    assert replay["dataset_content_hash_expected"] == crlf
    assert replay["dataset_content_hash_actual"] == lf and replay["verified_legacy_crlf"]
    assert not replay["dataset_identity_mismatch"] and not replay["dataset_mismatch_overridden"]

    dataset.data.loc[20, "signal"] = -2
    with pytest.raises(RecipeDatasetMismatchError):
        replay_result_recipe(recipe=recipe, dataset_key="dsc_a", dataset=dataset)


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

    extra = copy.deepcopy(outcome["record"]["recipe"])
    extra["parameters"]["drift_correction"] = {"temperature_offset": 75}
    with pytest.raises(RecipeValidationError, match="drift_correction"):
        replay_result_recipe(recipe=extra, dataset_key="dsc_a", dataset=thermal_dataset.copy())

    for key, invalid in (("workflow_template_id", ["dsc.general"]), ("workflow_template_version", 0)):
        with pytest.raises(RecipeValidationError, match=key):
            replay_result_recipe(
                recipe={**outcome["record"]["recipe"], key: invalid}, dataset_key="dsc_a", dataset=thermal_dataset.copy(),
            )

    for field in ("method", "polyorder"):
        incomplete = copy.deepcopy(outcome["record"]["recipe"])
        del incomplete["parameters"]["signal_pipeline"]["smoothing"][field]
        with pytest.raises(RecipeValidationError, match=f"smoothing.{field}"):
            replay_result_recipe(recipe=incomplete, dataset_key="dsc_a", dataset=thermal_dataset.copy())

    # A null section used to be silently discarded by the legacy normalizer.
    broken["parameters"]["signal_pipeline"]["baseline"] = None
    with pytest.raises(RecipeValidationError, match="baseline"):
        replay_result_recipe(recipe=broken, dataset_key="dsc_a", dataset=thermal_dataset.copy())


def test_strict_spectral_replay_never_falls_back_to_a_different_smoothing_method():
    sample = example_run("FTIR")
    dataset = read_thermal_data(io.BytesIO(sample.csv), data_type="FTIR")
    saved = execute_batch_template(
        dataset_key=sample.filename, dataset=dataset, analysis_type="FTIR",
        workflow_template_id="ftir.general", local_only=True,
    )
    # All of these used to save a result, including the misspelled algorithm.
    for edit in (
        {"method": "savogl"}, {"method": "gaussian"}, {"window_lenght": 19}, {"window_length": True},
        {"window_length": -4}, {"window_length": float("inf")},
    ):
        recipe = copy.deepcopy(saved["record"]["recipe"])
        recipe["parameters"]["signal_pipeline"]["smoothing"].update(edit)
        with pytest.raises(RecipeValidationError, match="smoothing"):
            replay_result_recipe(recipe=recipe, dataset_key=sample.filename, dataset=dataset, local_only=True)


def test_tga_gaussian_replays_the_chosen_width_without_inheriting_the_window(temperature_range, tga_signal):
    dataset = _make_tga_dataset(temperature_range, tga_signal)
    runs = []
    for width in ({"sigma_celsius": 7.5}, {"sigma": 1.5}):
        run = execute_batch_template(
            dataset_key="tga", dataset=dataset, analysis_type="TGA", workflow_template_id="tga.general",
            existing_processing={"smoothing": {"method": "gaussian", **width}},
        )
        recipe = run["record"]["recipe"]
        replay = replay_result_recipe(recipe=recipe, dataset_key="tga", dataset=dataset)
        np.testing.assert_array_equal(replay["state"]["smoothed"], run["state"]["smoothed"])
        runs.append(run["state"]["smoothed"])
        del recipe["parameters"]["signal_pipeline"]["smoothing"][next(iter(width))]
        with pytest.raises(RecipeValidationError, match="sigma"):
            replay_result_recipe(recipe=recipe, dataset_key="tga", dataset=dataset)
    assert not np.allclose(*runs)


def test_replay_does_not_silently_replace_a_missing_or_misspelled_tga_unit_mode(temperature_range, tga_signal):
    dataset = _make_tga_dataset(temperature_range, tga_signal)
    run = execute_batch_template(
        dataset_key="tga", dataset=dataset, analysis_type="TGA", workflow_template_id="tga.general", unit_mode="percent",
    )
    recipe = run["record"]["recipe"]
    context = recipe["parameters"]["method_context"]
    context["tga_unit_mod_declared"] = "absolute_mass"
    with pytest.raises(RecipeValidationError, match="tga_unit_mod_declared"):
        replay_result_recipe(recipe=recipe, dataset_key="tga", dataset=dataset)
    del context["tga_unit_mod_declared"]
    del context["tga_unit_mode_declared"]
    with pytest.raises(RecipeValidationError, match="tga_unit_mode_declared"):
        replay_result_recipe(recipe=recipe, dataset_key="tga", dataset=dataset)


def test_replay_rejects_contradictory_identity_even_with_an_override(thermal_dataset):
    dataset = thermal_dataset.copy()
    recipe = _run_dsc(dataset)["record"]["recipe"]
    broken = copy.deepcopy(recipe)
    broken["dataset_identities"][0]["dataset_content_hash"] = "0" * 64
    with pytest.raises(RecipeValidationError, match="dataset_content_hash"):
        replay_result_recipe(recipe=broken, dataset_key="dsc_a", dataset=dataset, allow_dataset_mismatch=True)

    broken = copy.deepcopy(recipe)
    broken["dataset_content_hash_method"] = "unrecognized"
    with pytest.raises(RecipeValidationError, match="hash_method"):
        replay_result_recipe(recipe=broken, dataset_key="dsc_a", dataset=dataset)

    # A row hash alone cannot distinguish heat flow from diffraction.
    dataset.data_type = "XRD"
    with pytest.raises(RecipeValidationError, match="XRD"):
        replay_result_recipe(recipe=recipe, dataset_key="dsc_a", dataset=dataset, allow_dataset_mismatch=True)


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

    recipe["processing_schema_version"] = 1.5
    with pytest.raises(RecipeValidationError, match="processing_schema_version"):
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


def test_reusing_a_processed_spectrum_only_reports_the_edited_setting():
    sample = example_run("FTIR")
    dataset = read_thermal_data(io.BytesIO(sample.csv), data_type="FTIR")
    run = dict(
        dataset_key=sample.filename, dataset=dataset, analysis_type="FTIR",
        workflow_template_id="ftir.general", local_only=True,
    )
    first = execute_batch_template(**run, batch_run_id="first")
    repeat = execute_batch_template(**run, batch_run_id="repeat", existing_processing=first["state"]["processing"])
    assert diff_result_recipes(first["record"], repeat["record"])["differences"] == []

    processing = repeat["state"]["processing"]
    matching = dict(processing["analysis_steps"]["similarity_matching"], top_n=1)
    edited = update_processing_step(processing, "similarity_matching", matching)
    final = execute_batch_template(**run, batch_run_id="edited", existing_processing=edited)
    diff = diff_result_recipes(first["record"], final["record"])
    assert [(d["path"], d["left"], d["right"]) for d in diff["differences"]] == [
        ("parameters.analysis_steps.similarity_matching.top_n", 3, 1),
    ]


def test_xrd_rerun_keeps_declarations_even_when_the_processor_reports_the_same_values():
    sample = example_run("XRD")
    source = io.BytesIO(sample.csv)
    source.name = sample.filename
    dataset = read_thermal_data(source, data_type="XRD", metadata={"xrd_wavelength_angstrom": 1.5406})
    run = dict(
        dataset_key=sample.filename, dataset=dataset, analysis_type="XRD",
        workflow_template_id="xrd.general", local_only=True,
    )
    controls = {"xrd_wavelength_angstrom": 1.5406, "xrd_provenance_state": "complete", "xrd_match_top_n": 4}
    first = execute_batch_template(**run, existing_processing={"method_context": controls})
    edited = update_method_context(first["state"]["processing"], {"xrd_match_top_n": 2})
    second = execute_batch_template(**run, existing_processing=edited)
    diff = diff_result_recipes(first["record"], second["record"])
    assert [(d["path"], d["left"], d["right"]) for d in diff["differences"]] == [
        ("parameters.method_context.xrd_match_top_n", 4, 2),
    ]

    coarser = dataset.copy()
    coarser.data = coarser.data.iloc[::2].copy()
    result = execute_batch_template(**{**run, "dataset": coarser}, existing_processing={"method_context": controls})
    first_peaks = first["processing"]["analysis_steps"]["peak_detection"]
    coarser_peaks = result["processing"]["analysis_steps"]["peak_detection"]
    assert first_peaks["distance"] != coarser_peaks["distance"]
    assert diff_result_recipes(first["record"], result["record"])["differences"] == []
    assert first_peaks["distance_deg"] == coarser_peaks["distance_deg"]


def test_xrd_replay_distinguishes_requested_points_from_resolved_angular_widths():
    sample = example_run("XRD")
    source = io.BytesIO(sample.csv)
    source.name = sample.filename
    dataset = read_thermal_data(source, data_type="XRD", metadata={"xrd_wavelength_angstrom": 1.5406})
    run = execute_batch_template(
        dataset_key="xrd", dataset=dataset, analysis_type="XRD", workflow_template_id="xrd.general", local_only=True,
    )
    recipe = run["record"]["recipe"]
    # Early v1 records included the count resolved on this grid beside the angle.
    smoothing = recipe["parameters"]["signal_pipeline"]["smoothing"]
    smoothing.update(run["processing"]["smoothing"])
    del smoothing["window_deg"]
    with pytest.raises(RecipeValidationError, match="window_deg"):
        replay_result_recipe(recipe=recipe, dataset_key="xrd", dataset=dataset, local_only=True)
    del smoothing["window_length_points_resolved"]
    replay = replay_result_recipe(recipe=recipe, dataset_key="xrd", dataset=dataset, local_only=True)
    np.testing.assert_array_equal(replay["state"]["smoothed"], run["state"]["smoothed"])
    assert "window_deg" not in replay["processing"]["smoothing"]


def test_dsc_normalization_outcome_is_not_a_method_change(thermal_dataset):
    already_specific = _run_dsc(thermal_dataset.copy())["record"]
    power = thermal_dataset.copy()
    power.units["signal"] = "mW"
    normalized = _run_dsc(power)["record"]
    assert normalized["processing"]["normalization"]["applied"]
    assert not already_specific["processing"]["normalization"]["applied"]
    assert diff_result_recipes(already_specific, normalized)["differences"] == []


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

    # Even identical curves cannot be attributed to an older execution.
    old = client.post(f"/workspace/{project_id}/results/{result_id}/verify").json()
    assert old["status"] == "unavailable" and "working_curves" in old["unavailable_fields"]
    assert client.post(f"/workspace/{project_id}/results/{body['result_id']}/verify").json()["status"] == "exact"

    # POST recipes/diff — identical parameters.
    diff = client.post(
        f"/workspace/{project_id}/recipes/diff",
        json={"left_result_id": result_id, "right_result_id": body["result_id"]},
    )
    assert diff.status_code == 200, diff.text
    assert diff.json()["identical_parameters"] is True
    assert diff.json()["differences"] == []


def test_verification_detects_a_changed_tga_threshold_even_if_no_step_crosses_it():
    sample = example_run("TGA")
    dataset = read_thermal_data(io.BytesIO(sample.csv), data_type="TGA")
    run = execute_batch_template(
        dataset_key="tga", dataset=dataset, analysis_type="TGA", workflow_template_id="tga.general", batch_run_id="tga-1",
    )
    workspace = {"datasets": {"tga": dataset}, analysis_state_key("TGA", "tga"): run["state"]}
    record = run["record"]
    assert check_recipe(workspace, record).status == "exact"

    record["recipe"]["parameters"]["analysis_steps"]["step_detection"]["min_mass_loss"] = 0.501
    report = check_recipe(workspace, record)
    assert report.status == "different"
    assert report.measurement_status == "exact" and report.event_count == 3
    assert [(d.path, d.left, d.right) for d in report.method_differences] == [
        ("parameters.analysis_steps.step_detection.min_mass_loss", 0.5, 0.501),
    ]


def test_recipe_check_catches_relabeled_dta_with_identical_samples():
    sample = example_run("DTA")
    dataset = read_thermal_data(io.BytesIO(sample.csv), data_type="DTA")
    result = execute_batch_template(
        dataset_key="dta", dataset=dataset, analysis_type="DTA", workflow_template_id="dta.general", batch_run_id="dta-1",
    )
    workspace = {"datasets": {"dta": dataset}, analysis_state_key("DTA", "dta"): result["state"]}
    record = result["record"]
    assert check_recipe(workspace, record).status == "exact"

    relabeled = sample.csv.replace(sample.y_label.encode(), b"Delta T (mV)")
    workspace["datasets"]["dta"] = read_thermal_data(io.BytesIO(relabeled), data_type="DTA")
    report = check_recipe(workspace, record)
    assert report.status == "different" and report.changed_fields == ["signal_unit"]
    assert report.measurement_basis["recorded"]["signal_unit"] == "uV"
    assert report.measurement_basis["local"]["signal_unit"] == "mV"
    assert not report.first_different_sample

    del record["validation"]["checks"]["signal_unit"]
    report = check_recipe(workspace, record)
    assert report.status == "unavailable" and "signal_unit" in report.unavailable_fields


def test_verification_checks_the_xrd_acquisition_not_just_the_templates_angle_unit():
    sample = example_run("XRD")
    source = io.BytesIO(sample.csv)
    source.name = sample.filename
    dataset = read_thermal_data(source, data_type="XRD", metadata={"xrd_wavelength_angstrom": 1.5406})
    result = execute_batch_template(
        dataset=dataset, dataset_key="scan", analysis_type="XRD", workflow_template_id="xrd.general",
        local_only=True, batch_run_id="scan-1",
    )
    workspace = {"datasets": {"scan": dataset}, analysis_state_key("XRD", "scan"): result["state"]}
    assert check_recipe(workspace, result["record"]).status == "exact"
    for key, value in (("xrd_axis_unit", "angstrom"), ("xrd_wavelength_angstrom", 1.789)):
        altered = dataset.copy()
        altered.metadata[key] = value
        workspace["datasets"]["scan"] = altered
        report = check_recipe(workspace, result["record"])
        assert report.status == "different" and key in report.changed_fields
        assert report.measurement_basis["local"][key] == value


def test_recipe_check_distinguishes_one_changed_sample_missing_derivative_and_edited_table():
    store = ProjectStore()
    client = TestClient(create_app(store=store))
    project, key, rid = _make_workspace_with_dsc_result(client)
    url = f"/workspace/{project}/results/{rid}/verify"
    initial = store.get(project)
    state_key = analysis_state_key("DSC", key)

    changed = copy.deepcopy(initial)
    changed[state_key]["corrected"][17] += 0.0001
    store.set(project, changed)
    check = client.post(url).json()
    assert check["status"] == "different"
    assert check["first_different_sample"] == {"corrected": 18}
    assert check["changed_fields"] == ["corrected"]

    incomplete = copy.deepcopy(initial)
    incomplete[state_key].pop("dtg")
    store.set(project, incomplete)
    check = client.post(url).json()
    assert check["status"] == "unavailable" and "dtg" in check["unavailable_fields"]

    initial["results"][rid]["rows"][0]["peak_temperature"] += 1
    store.set(project, initial)
    check = client.post(url).json()
    assert check["status"] == "different" and check["changed_fields"] == ["event_rows"]


def test_recipe_check_separates_changed_library_ranking_without_cloud_access_or_writes(monkeypatch):
    store = ProjectStore()
    client = TestClient(create_app(store=store))
    project = client.post("/workspace/new").json()["project_id"]
    sample = example_run("FTIR")
    key = client.post("/dataset/import", json={
        "project_id": project, "file_name": sample.filename, "data_type": "FTIR",
        "file_base64": base64.b64encode(sample.csv).decode("ascii"),
    }).json()["dataset"]["key"]
    rid = client.post("/analysis/run", json={
        "project_id": project, "dataset_key": key, "analysis_type": "FTIR",
    }).json()["result_id"]
    # Simulate a past catalog that ranked the same candidates differently.
    state = store.get(project)
    rows = state["results"][rid]["rows"]
    assert len(rows) >= 2
    rows.reverse()
    store.set(project, state)
    monkeypatch.setattr("core.batch_runner.get_library_cloud_client", lambda: pytest.fail("unexpected cloud access"))
    monkeypatch.setattr(store, "write_guard", lambda _: pytest.fail("verification tried to save a run"))
    report = client.post(f"/workspace/{project}/results/{rid}/verify").json()
    assert report["status"] == "exact" and report["sample_count"] == len(sample.x)
    assert report["library"]["rankings_equal"] is False
    assert report["library"]["recorded"]["ranking"][0]["candidate_id"] == rows[0]["candidate_id"]
    after = store.get(project)
    for field in ("results", "figures", "analysis_history"):
        assert after[field] == state[field]


def test_reimport_after_replay_preserves_both_results():
    """A repeated filename and a replay used to compete for the same `_2` slot."""
    client = TestClient(create_app(store=ProjectStore()))
    project, dataset, original = _make_workspace_with_dsc_result(client)
    base = f"/workspace/{project}/results"
    replay = client.post(f"{base}/{original}/replay", json={}).json()["result_id"]
    duplicate = client.post("/dataset/import", json={
        "project_id": project, "file_name": dataset, "file_base64": _csv_b64(),
        "data_type": "DSC", "metadata": {"heating_rate": 10.0, "sample_mass": 5.0},
    }).json()["dataset"]["key"]
    run = client.post("/analysis/run", json={
        "project_id": project, "dataset_key": duplicate, "analysis_type": "DSC",
        "processing_overrides": {"smoothing": {"window_length": 25}},
    }).json()
    assert run["execution_status"] == "saved"
    assert len({original, replay, run["result_id"]}) == 3
    retained = client.get(f"{base}/{replay}").json()
    assert retained["result"]["dataset_key"] == dataset
    assert retained["provenance"]["replay"]["source_result_id"] == original
    assert retained["recipe"]["parameters"]["signal_pipeline"]["smoothing"]["window_length"] == 11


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

    assert client.post(f"/workspace/{project_id}/results/{result_id}/verify").status_code == 409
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
