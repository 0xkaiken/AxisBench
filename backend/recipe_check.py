"""Verify the saved measurements on a private workspace snapshot, without committing a run."""

from __future__ import annotations

import hashlib
from typing import Any

from backend.models import RecipeCheckResponse
from core.axis_labels import canonical_unit_token
from core.modalities import analysis_state_key
from core.project_io import serialize_analysis_state
from core.recipe import (
    RecipeValidationError,
    diff_recipe_parameters,
    extract_record_recipe,
    recipe_json,
    reference_snapshot,
    replay_result_recipe,
)
from utils.license_manager import APP_VERSION


_SIGNALS = ("smoothed", "baseline", "corrected", "normalized", "dtg", "dtg_per_min")
_EVENTS = ("peaks", "glass_transitions", "steps", "dtg_peaks", "residual_mass_points", "peak_table")
_MEASUREMENTS = (
    "peak_count", "glass_transition_count", "step_count", "total_mass_loss_percent", "residue_percent",
    "residual_mass_points", "dtg_per_min_basis", "dtg_per_min_withheld_reason", "region_integrals", "peak_table",
    "working_signal_unit", "area_units", "transitions", "sign_convention", "heating_rate_source",
    "spectral_axis_unit_effective", "spectral_signal_unit_effective", "spectral_axis_role_effective",
    "spectral_signal_role_effective",
)


def _measurement_basis(record: dict) -> dict:
    # The row hash covers numbers, not their units. Thermal working arrays
    # have no unit labels of their own, including in older project archives.
    checks = (record.get("validation") or {}).get("checks") or {}
    metadata = record.get("metadata") or {}
    signal_unit = checks.get("signal_unit")
    basis = {
        "axis_unit": canonical_unit_token(checks.get("temperature_unit")),
        "signal_unit": "%T" if str(signal_unit).lower() == "%t" else canonical_unit_token(signal_unit),
    }
    if record["analysis_type"] == "XRD":
        # The template's default 2theta labels can mask a different imported
        # coordinate system. Preserve the instrument's declaration separately.
        basis["xrd_axis_role"] = metadata.get("xrd_axis_role", checks.get("xrd_axis_role"))
        basis["xrd_axis_unit"] = canonical_unit_token(metadata.get("xrd_axis_unit", checks.get("xrd_axis_unit")))
        basis["xrd_wavelength_angstrom"] = checks.get("xrd_wavelength_angstrom")
    elif record["analysis_type"] in {"FTIR", "RAMAN"}:
        basis["spectral_axis_role"] = metadata.get("spectral_axis_role")
    else:
        for name in ("sample_mass", "heating_rate"):
            if name in checks:
                basis[name] = checks[name]
    for name in ("tga_unit_mode_resolved", "tga_unit_reference_value"):
        if name in checks:
            basis[name] = checks[name]
    return basis


def _library_result(record: dict) -> dict:
    # A candidate is not an identification. Preserve the search decision and
    # compare the ordered scores, not transient request IDs or library URLs.
    return {
        **reference_snapshot(record),
        "match_status": (record.get("summary") or {}).get("match_status"),
        "ranking": [
            {key: row.get(key) for key in (
                "candidate_id", "candidate_name", "library_provider", "source_id", "normalized_score", "confidence_band",
            )}
            for row in record.get("rows") or []
        ],
    }


def _run_id(processing: dict) -> str:
    return str((processing.get("method_context") or {}).get("batch_run_id") or "")


def _method_differences(processing: dict, recipe: dict) -> list[dict]:
    # A changed threshold need not move a single peak. Compare with the saved
    # run, not the editable working state or today's template catalogue.
    saved = {
        "signal_pipeline": processing.get("signal_pipeline"),
        "analysis_steps": processing.get("analysis_steps"),
        "method_context": processing.get("declared_method_context", processing.get("method_context")),
    }
    differences = diff_recipe_parameters(saved, recipe["parameters"])
    for key in ("workflow_template_id", "workflow_template_version"):
        if processing.get(key) != recipe[key]:
            differences.append({
                "path": key, "left": processing.get(key), "right": recipe[key],
                "status": "missing_left" if key not in processing else "changed",
            })
    return differences


def check_recipe(workspace: dict[str, Any], record: dict[str, Any]) -> RecipeCheckResponse:
    recipe = extract_record_recipe(record)
    key, kind = record["dataset_key"], record["analysis_type"]
    if key != recipe.get("dataset_key") or kind != recipe.get("analysis_type"):
        raise RecipeValidationError("The saved recipe does not belong to this result.")
    dataset = (workspace.get("datasets") or {}).get(key)
    if dataset is None:
        raise RecipeValidationError("The recorded input is no longer in the project.")

    replay = replay_result_recipe(
        recipe=recipe, dataset_key=key, dataset=dataset, app_version=APP_VERSION, local_only=True,
    )
    if replay["status"] != "saved":
        raise RecipeValidationError("The recorded method did not pass validation on this input.")
    fresh = replay["record"]
    identity = fresh["provenance"]["replay"]
    run_id = _run_id(record["processing"])
    working = workspace.get(analysis_state_key(kind, key)) or {}
    new = serialize_analysis_state(kind, replay["state"])
    changed: list[str] = []
    unavailable: list[str] = []
    first_difference: dict[str, int] = {}
    curves = [name for name in _SIGNALS if new.get(name)]

    recorded_basis, local_basis = _measurement_basis(record), _measurement_basis(fresh)
    for name in sorted(recorded_basis.keys() | local_basis.keys()):
        if name not in recorded_basis or name not in local_basis:
            unavailable.append(name)
        elif name in {"axis_unit", "signal_unit"} and any(
            basis[name] in {"", "unspecified", "unknown", "not recorded"} for basis in (recorded_basis, local_basis)
        ):
            unavailable.append(name)
        elif recorded_basis[name] != local_basis[name]:
            changed.append(name)

    # There is just one working state per technique/file. After a replay,
    # the previous result's table still exists but its arrays no longer do.
    if not run_id or run_id != _run_id(working.get("processing") or {}):
        unavailable.append("working_curves")
    else:
        saved = serialize_analysis_state(kind, working)
        for name in ("axis", *_SIGNALS):
            left, right = saved.get(name), new.get(name)
            if name != "axis" and not left and not right:
                continue
            if not left or not right or None in left or None in right:
                unavailable.append(name)
            elif left != right:
                changed.append(name)
                # One-based position in the processed array, not an instrument file row.
                first_difference[name] = next(
                    (i for i, (a, b) in enumerate(zip(left, right), 1) if a != b), min(len(left), len(right)) + 1,
                )
        for name in (*_EVENTS, "axis_role", "signal_role"):
            if saved.get(name) != new.get(name):
                changed.append(name)
        for name in ("axis_unit", "signal_unit"):
            if saved.get(name) != new.get(name):
                changed.append(f"working_curves.{name}")
    if not curves:
        unavailable.append("signals")

    before, after = record["summary"], fresh["summary"]
    for field in (*_MEASUREMENTS, *(k for k in after if k.startswith("scherrer_"))):
        if before.get(field) != after.get(field):
            changed.append(f"summary.{field}")

    library = None
    if kind in {"FTIR", "RAMAN", "XRD"}:
        original, local = _library_result(record), _library_result(fresh)
        rankings_equal = None
        if original["ranking"] and local["ranking"]:
            rankings_equal = original["ranking"] == local["ranking"] and original["match_status"] == local["match_status"]
        library = {"recorded": original, "local": local, "rankings_equal": rankings_equal}
    elif record["rows"] != fresh["rows"]:
        changed.append("event_rows")

    method_differences = _method_differences(record["processing"], recipe)
    measurements = "different" if changed else "unavailable" if unavailable else "exact"
    return RecipeCheckResponse(
        result_id=record["id"], batch_run_id=run_id, analysis_type=kind, dataset_key=key,
        recorded_app_version=recipe["app_version"], app_version=APP_VERSION,
        recipe_sha256=hashlib.sha256(recipe_json(recipe).encode("utf-8")).hexdigest(),
        workflow_template_id=recipe["workflow_template_id"], workflow_template_version=recipe["workflow_template_version"],
        dataset_content_hash=identity["dataset_content_hash_actual"],
        recorded_content_hash=identity["dataset_content_hash_expected"],
        verified_legacy_crlf=identity["verified_legacy_crlf"],
        status="different" if method_differences else measurements,
        measurement_status=measurements, method_differences=method_differences,
        sample_count=len(new.get("axis") or []), curve_names=curves,
        event_count=len(new.get("steps" if kind == "TGA" else "peaks") or []),
        changed_fields=changed, unavailable_fields=unavailable, first_different_sample=first_difference,
        measurement_basis={"recorded": recorded_basis, "local": local_basis},
        library=library,
    )
