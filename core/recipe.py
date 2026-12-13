"""Versioned analysis recipes: record, strict replay, and run-diff.

A recipe captures the immutable execution identity of a saved result plus
the ordered parameterized pipeline that produced it:

- ``processing_schema_version`` — the schema generation of the recorded
  processing payload (``core.processing_schema.PROCESSING_SCHEMA_VERSION``);
- ``workflow_template_id`` + ``workflow_template_version`` — which workflow
  template the pipeline was recorded under;
- ``app_version`` — the application version that produced the result
  (single source: ``utils.license_manager.APP_VERSION``);
- dataset content identity — the ``core.data_io._hash_dataframe`` SHA-256
  over the standardized dataset frame;
- ``parameters`` — the recorded ``signal_pipeline`` / ``analysis_steps``
  sections plus the declared method context.

Strict replay re-runs the recorded parameters through
``execute_batch_template``.  Recorded parameters are authoritative: absent
required keys are never back-filled from current template defaults, and the
only permitted transformation is a declared, schema-versioned migration
hook (``RECIPE_MIGRATIONS`` / ``PROCESSING_PAYLOAD_MIGRATIONS``).
"""

from __future__ import annotations

import copy
import json
import math
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from core.data_io import dataset_content_hash
from core.processing_schema import PROCESSING_SCHEMA_VERSION, get_workflow_templates, parameter_section_names
from core.recipe_steps import method_inputs, validate_recorded_steps
from utils.license_manager import APP_VERSION


RECIPE_SCHEMA_VERSION = 1

# Identity of the standardized rows, distinct from the original file bytes.
DATASET_HASH_METHOD = "sha256:standardized_dataframe_csv"

# Declared, schema-versioned migration hooks.  Each entry maps a *source*
# schema version to a callable producing the next version's payload:
# ``RECIPE_MIGRATIONS[v](recipe) -> recipe`` upgrades the whole recipe from
# v to v+1; ``PROCESSING_PAYLOAD_MIGRATIONS[v](parameters) -> parameters``
# upgrades the recorded parameter block from processing-schema v to v+1.
# Empty by design: no migrations exist yet, and inventing implicit
# transformations is exactly what strict replay must never do.
RECIPE_MIGRATIONS: dict[int, Callable[[dict[str, Any]], dict[str, Any]]] = {}
PROCESSING_PAYLOAD_MIGRATIONS: dict[int, Callable[[dict[str, Any]], dict[str, Any]]] = {}

# Keys present on every complete recipe.  ``dataset_identities`` may hold an
# empty list only for inputs that genuinely have no workspace dataset
# (e.g. manual kinetics input); strict replay additionally requires a
# populated ``dataset_content_hash``.
_REQUIRED_RECIPE_KEYS = (
    "recipe_schema_version",
    "processing_schema_version",
    "analysis_type",
    "workflow_template_id",
    "workflow_template_version",
    "app_version",
    "dataset_identities",
    "parameters",
)

_ABSENT = object()


class RecipeError(ValueError):
    """Base class for recipe record/replay/diff failures."""


class RecipeNotFoundError(RecipeError):
    """Raised when a result carries no recorded recipe."""


class RecipeValidationError(RecipeError):
    """Raised when a recorded recipe is malformed or missing required keys."""


class RecipeUnsupportedVersionError(RecipeError):
    """Raised when a recipe schema version has no declared migration."""


class RecipeReplayUnsupportedError(RecipeError):
    """Raised when a recipe's analysis type cannot replay through the batch runner."""


class RecipeDatasetMismatchError(RecipeError):
    """Raised when the supplied dataset's content hash differs from the recipe's."""


def dataset_content_identity(dataset: Any, dataset_key: str | None = None) -> dict[str, Any] | None:
    """Return the dataset content-identity block for a recipe, or None.

    The identity is the ``_hash_dataframe`` SHA-256 over the standardized
    dataset frame, recomputed from the live object — never inherited from
    metadata, which could be stale or absent on legacy imports.
    """
    content_hash = dataset_content_hash(dataset)
    if not content_hash:
        return None
    return {
        "dataset_key": dataset_key,
        "dataset_content_hash": content_hash,
        "hash_method": DATASET_HASH_METHOD,
    }


def build_result_recipe(
    *,
    analysis_type: str,
    processing: Mapping[str, Any] | None = None,
    dataset_key: str | None = None,
    dataset_identities: Sequence[Mapping[str, Any]] | None = None,
    app_version: str | None = None,
    workflow_template_id: str | None = None,
    workflow_template_version: int | None = None,
    workflow_template_label: str | None = None,
    declared_method_context: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the versioned recipe block stamped onto a saved result record.

    For standardized processing payloads the recipe's ``parameters`` hold the
    inputs of the ``signal_pipeline``/``analysis_steps`` sections plus the
    declared method context, not per-run observations. Preview-module
    payloads that are not section-shaped are
    recorded verbatim as the parameter block.
    """
    normalized_type = str(analysis_type or "UNKNOWN").upper()
    payload = copy.deepcopy(dict(processing or {}))

    identities: list[dict[str, Any]] = []
    for item in dataset_identities or []:
        if not isinstance(item, Mapping):
            continue
        content_hash = str(item.get("dataset_content_hash") or "").strip()
        if not content_hash:
            continue
        identities.append(
            {
                "dataset_key": item.get("dataset_key"),
                "dataset_content_hash": content_hash,
                "hash_method": str(item.get("hash_method") or DATASET_HASH_METHOD),
            }
        )
    primary_hash = identities[0]["dataset_content_hash"] if len(identities) == 1 else None
    primary_key = dataset_key or (identities[0]["dataset_key"] if len(identities) == 1 else None)

    if isinstance(payload.get("signal_pipeline"), Mapping) or isinstance(payload.get("analysis_steps"), Mapping):
        context = declared_method_context if declared_method_context is not None else payload.get("method_context")
        parameters = method_inputs({
            "signal_pipeline": dict(payload.get("signal_pipeline") or {}),
            "analysis_steps": dict(payload.get("analysis_steps") or {}),
            "method_context": dict(context or {}),
        })
    else:
        parameters = payload

    template_id = workflow_template_id or payload.get("workflow_template_id")
    template_label = (
        workflow_template_label or payload.get("workflow_template_label") or payload.get("workflow_template")
    )
    template_version = (
        workflow_template_version if workflow_template_version is not None else payload.get("workflow_template_version")
    )
    try:
        template_version = int(template_version) if template_version is not None else None
    except (TypeError, ValueError):
        template_version = None

    try:
        processing_schema_version = int(payload.get("schema_version") or PROCESSING_SCHEMA_VERSION)
    except (TypeError, ValueError):
        processing_schema_version = PROCESSING_SCHEMA_VERSION

    return {
        "recipe_schema_version": RECIPE_SCHEMA_VERSION,
        "processing_schema_version": processing_schema_version,
        "analysis_type": normalized_type,
        "workflow_template_id": str(template_id) if template_id else None,
        "workflow_template_label": str(template_label) if template_label else None,
        "workflow_template_version": template_version,
        "app_version": str(app_version or APP_VERSION),
        "dataset_key": primary_key,
        "dataset_identities": identities,
        "dataset_content_hash": primary_hash,
        "dataset_content_hash_method": DATASET_HASH_METHOD,
        "parameters": parameters,
    }


def extract_record_recipe(record: Mapping[str, Any] | None, *, result_id: str | None = None) -> dict[str, Any]:
    """Return the recorded recipe of a result record or raise clearly."""
    label = str(result_id or (record or {}).get("id") or "").strip()
    recipe = record.get("recipe") if isinstance(record, Mapping) else None
    if not isinstance(recipe, Mapping) or not recipe:
        raise RecipeNotFoundError(
            f"Result '{label or 'unknown'}' has no recorded recipe; replay and run-diff are unavailable."
        )
    return dict(recipe)


def recipe_json(recipe: Mapping[str, Any]) -> str:
    """The exact UTF-8 document identified by the verification receipt."""
    return json.dumps(recipe, indent=2, ensure_ascii=False, sort_keys=True)


def reference_snapshot(record: Mapping[str, Any]) -> dict[str, Any]:
    """Catalog provenance belongs beside the method, never in its replay inputs."""
    if record.get("analysis_type") not in {"FTIR", "RAMAN", "XRD"}:
        return {}
    summary = record.get("summary") or {}
    context = (record.get("processing") or {}).get("method_context") or {}
    return {
        key: copy.deepcopy(summary.get(key, context.get(key)))
        for key in (
            "library_result_source", "library_access_mode", "library_offline_limited_mode",
            "library_provider_scope", "library_provider", "library_package", "library_version",
        )
    }


def _recorded_version(recipe: Mapping[str, Any], key: str) -> int:
    value = recipe[key]
    # int() alone also accepts True and silently truncates 1.5 to schema 1.
    if type(value) is not int and not (isinstance(value, str) and value.isdecimal()):
        raise RecipeValidationError(f"{key} '{value}' is not an integer.")
    return int(value)


def _migrate_recipe(recipe: dict[str, Any]) -> dict[str, Any]:
    """Apply declared recipe-schema migrations or fail with the uncovered version."""
    version = _recorded_version(recipe, "recipe_schema_version")
    while version != RECIPE_SCHEMA_VERSION:
        if version > RECIPE_SCHEMA_VERSION:
            raise RecipeUnsupportedVersionError(
                f"recipe_schema_version {version} is newer than this application supports "
                f"({RECIPE_SCHEMA_VERSION}); the recipe cannot be replayed."
            )
        migrate = RECIPE_MIGRATIONS.get(version)
        if migrate is None:
            raise RecipeUnsupportedVersionError(
                f"recipe_schema_version {version} is unsupported and no declared migration "
                f"covers it (current: {RECIPE_SCHEMA_VERSION}); the recipe cannot be replayed."
            )
        migrated = migrate(copy.deepcopy(recipe))
        if not isinstance(migrated, Mapping):
            raise RecipeValidationError(
                f"Declared recipe migration for schema version {version} did not return an object."
            )
        recipe = dict(migrated)
        version += 1
        recipe["recipe_schema_version"] = version
    return recipe


def _migrate_parameters(recipe: dict[str, Any]) -> None:
    """Apply declared processing-schema migrations to the parameter block."""
    version = _recorded_version(recipe, "processing_schema_version")
    while version != PROCESSING_SCHEMA_VERSION:
        if version > PROCESSING_SCHEMA_VERSION:
            raise RecipeUnsupportedVersionError(
                f"processing_schema_version {version} is newer than this application supports "
                f"({PROCESSING_SCHEMA_VERSION}); the recipe cannot be replayed."
            )
        migrate = PROCESSING_PAYLOAD_MIGRATIONS.get(version)
        if migrate is None:
            raise RecipeUnsupportedVersionError(
                f"processing_schema_version {version} is unsupported and no declared migration "
                f"covers it (current: {PROCESSING_SCHEMA_VERSION}); the recipe cannot be replayed."
            )
        migrated = migrate(copy.deepcopy(dict(recipe["parameters"])))
        if not isinstance(migrated, Mapping):
            raise RecipeValidationError(
                f"Declared processing-payload migration for schema version {version} did not return an object."
            )
        recipe["parameters"] = dict(migrated)
        version += 1
        recipe["processing_schema_version"] = version


def resolve_replay_recipe(recipe: Any, *, dataset_type: str | None = None) -> dict[str, Any]:
    """Validate and migrate a recorded recipe for strict replay.

    Required keys are never back-filled: anything absent is reported by name.
    """
    if not isinstance(recipe, Mapping) or not dict(recipe):
        raise RecipeValidationError("The recorded recipe is missing or malformed (expected a non-empty object).")
    resolved = copy.deepcopy(dict(recipe))

    missing = [key for key in _REQUIRED_RECIPE_KEYS if resolved.get(key) in (None, "")]
    if not missing and not isinstance(resolved["dataset_identities"], list):
        missing.append("dataset_identities")
    if not missing and not isinstance(resolved["parameters"], Mapping):
        missing.append("parameters")
    if missing:
        raise RecipeValidationError("The recorded recipe is missing required key(s): " + ", ".join(missing) + ".")

    resolved = _migrate_recipe(resolved)
    _migrate_parameters(resolved)
    if _recorded_version(resolved, "workflow_template_version") < 1:
        raise RecipeValidationError("workflow_template_version must be a positive integer.")
    for key in ("workflow_template_id", "app_version", "analysis_type", "dataset_key"):
        if not isinstance(resolved.get(key), str) or not resolved[key].strip():
            raise RecipeValidationError(f"{key} must be non-empty text.")

    analysis_type = str(resolved["analysis_type"]).strip().upper()
    resolved["analysis_type"] = analysis_type
    # Deferred import: core.modalities -> core.batch_runner -> core.recipe.
    from core.modalities import get_modality, stable_analysis_types

    modality = get_modality(analysis_type)
    if modality is None:
        raise RecipeReplayUnsupportedError(
            f"Strict replay is supported only for stable batch modalities "
            f"({', '.join(stable_analysis_types())}); the recorded analysis_type "
            f"'{analysis_type or 'UNKNOWN'}' cannot be replayed through execute_batch_template."
        )
    if dataset_type is not None and not modality.adapter.is_dataset_eligible(dataset_type):
        raise RecipeValidationError(f"A {dataset_type} dataset is not eligible for a {analysis_type} recipe.")
    if not resolved["workflow_template_id"].lower().startswith(analysis_type.lower() + "."):
        raise RecipeValidationError(f"workflow_template_id is inconsistent with {analysis_type}.")

    parameters = resolved["parameters"]
    signal_pipeline = parameters.get("signal_pipeline")
    analysis_steps = parameters.get("analysis_steps")
    missing_parameters: list[str] = []
    if not isinstance(signal_pipeline, Mapping):
        missing_parameters.append("parameters.signal_pipeline")
    if not isinstance(analysis_steps, Mapping):
        missing_parameters.append("parameters.analysis_steps")
    if not isinstance(parameters.get("method_context"), Mapping) or not parameters["method_context"]:
        missing_parameters.append("parameters.method_context")
    if missing_parameters:
        raise RecipeValidationError(
            "The recorded recipe is missing required key(s): " + ", ".join(missing_parameters) + "."
        )

    signal_sections, analysis_sections = parameter_section_names(analysis_type)
    missing_sections = [
        f"parameters.signal_pipeline.{name}" for name in signal_sections if name not in signal_pipeline
    ] + [f"parameters.analysis_steps.{name}" for name in analysis_sections if name not in analysis_steps]
    if missing_sections:
        raise RecipeValidationError(
            "The recorded recipe is missing required parameter section(s): "
            + ", ".join(missing_sections)
            + ". Recorded parameters are authoritative and are never back-filled from "
            "current template defaults."
        )
    unknown_sections = [
        f"parameters.{name}" for name in parameters if name not in {"signal_pipeline", "analysis_steps", "method_context"}
    ] + [
        f"parameters.signal_pipeline.{name}" for name in signal_pipeline if name not in signal_sections
    ] + [f"parameters.analysis_steps.{name}" for name in analysis_steps if name not in analysis_sections]
    if unknown_sections:
        raise RecipeValidationError(
            "The recorded recipe contains parameter section(s) unknown to "
            f"{analysis_type}: " + ", ".join(unknown_sections) + "."
        )

    try:
        validate_recorded_steps(analysis_type, parameters)
    except ValueError as exc:
        raise RecipeValidationError(str(exc)) from exc

    digest = resolved.get("dataset_content_hash")
    if not isinstance(digest, str) or not digest.strip():
        raise RecipeValidationError(
            "The recorded recipe carries no dataset content identity (dataset_content_hash); strict replay requires it."
        )
    identities = resolved["dataset_identities"]
    if len(identities) != 1 or not isinstance(identities[0], Mapping):
        raise RecipeValidationError("A single-run recipe requires exactly one entry in dataset_identities.")
    identity = identities[0]
    if digest != identity.get("dataset_content_hash") or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise RecipeValidationError("The recorded dataset_content_hash is invalid or contradicts dataset_identities.")
    if resolved.get("dataset_content_hash_method") != DATASET_HASH_METHOD or identity.get("hash_method") != DATASET_HASH_METHOD:
        raise RecipeValidationError("The recorded dataset_content_hash_method is missing, inconsistent or unsupported.")
    if identity.get("dataset_key") != resolved["dataset_key"]:
        raise RecipeValidationError("The recorded dataset_key contradicts dataset_identities.")
    return resolved


def replay_result_recipe(
    *,
    recipe: Mapping[str, Any],
    dataset_key: str,
    dataset: Any,
    analysis_history: list[dict[str, Any]] | None = None,
    analyst_name: str | None = None,
    app_version: str | None = None,
    batch_run_id: str | None = None,
    allow_dataset_mismatch: bool = False,
    source_result_id: str | None = None,
    local_only: bool = False,
) -> dict[str, Any]:
    """Strictly re-run a recorded recipe on its dataset via ``execute_batch_template``.

    The recorded parameters are the only inputs — no current template default
    is merged in.  A dataset content-identity mismatch raises
    ``RecipeDatasetMismatchError`` naming expected vs actual hashes unless the
    caller explicitly opts in with ``allow_dataset_mismatch``; the override is
    recorded in the replayed result's provenance either way.
    """
    resolved = resolve_replay_recipe(recipe, dataset_type=getattr(dataset, "data_type", "UNKNOWN"))
    analysis_type = resolved["analysis_type"]
    parameters = resolved["parameters"]

    expected_hash = str(resolved["dataset_content_hash"])
    actual_hash = dataset_content_hash(dataset) or ""
    # Older Windows recipes used pandas' native CRLF separators. Verify that
    # exact serialization of the live frame, never a cached metadata hash.
    verified_legacy_crlf = (
        bool(actual_hash)
        and expected_hash != actual_hash
        and expected_hash == dataset_content_hash(dataset, legacy_crlf=True)
    )
    mismatch = expected_hash != actual_hash and not verified_legacy_crlf
    if mismatch and not allow_dataset_mismatch:
        raise RecipeDatasetMismatchError(
            f"Dataset identity mismatch for '{dataset_key}': the recipe expects dataset "
            f"content hash {expected_hash} but the supplied dataset hashes to "
            f"{actual_hash or '<unhashable>'}. Re-run on the recorded dataset or pass "
            "allow_dataset_mismatch=True."
        )

    from core.batch_runner import execute_batch_template  # deferred: batch_runner imports this module

    existing_processing = {
        "schema_version": resolved["processing_schema_version"],
        "analysis_type": analysis_type,
        "workflow_template_id": resolved["workflow_template_id"],
        "workflow_template_label": resolved.get("workflow_template_label"),
        "workflow_template_version": resolved["workflow_template_version"],
        **method_inputs(parameters),
    }
    outcome = execute_batch_template(
        dataset_key=dataset_key,
        dataset=dataset,
        analysis_type=analysis_type,
        workflow_template_id=str(resolved["workflow_template_id"]),
        existing_processing=existing_processing,
        analysis_history=analysis_history,
        analyst_name=analyst_name,
        app_version=app_version,
        batch_run_id=batch_run_id,
        strict_replay=True,
        local_only=local_only,
    )

    current_template_version: int | None = None
    for entry in get_workflow_templates(analysis_type):
        if entry.get("id") == resolved["workflow_template_id"]:
            current_template_version = entry.get("version")
            break

    record = outcome.get("record")
    if isinstance(record, dict):
        provenance = record.setdefault("provenance", {})
        provenance["replay"] = {
            "replayed_from_result_id": source_result_id,
            "recipe_schema_version": resolved["recipe_schema_version"],
            "dataset_content_hash_expected": expected_hash,
            "dataset_content_hash_actual": actual_hash or None,
            "verified_legacy_crlf": verified_legacy_crlf,
            "dataset_identity_mismatch": mismatch,
            "dataset_mismatch_overridden": bool(mismatch and allow_dataset_mismatch),
            "workflow_template_version_recorded": resolved["workflow_template_version"],
            "workflow_template_version_current": current_template_version,
            "app_version_recorded": resolved.get("app_version"),
        }
    return outcome


def _is_sequence(value: Any) -> bool:
    return isinstance(value, (list, tuple))


def _values_equal(left: Any, right: Any) -> bool:
    try:
        if isinstance(left, float) and isinstance(right, float) and math.isnan(left) and math.isnan(right):
            return True
        equal = left == right
        return bool(equal) if isinstance(equal, bool) else False
    except Exception:
        return False


def _diff_values(left: Any, right: Any, path: str, out: list[dict[str, Any]]) -> None:
    if isinstance(left, Mapping) and isinstance(right, Mapping):
        for key in sorted({*left, *right}, key=str):
            child_path = f"{path}.{key}" if path else str(key)
            _diff_values(left.get(key, _ABSENT), right.get(key, _ABSENT), child_path, out)
        return
    if _is_sequence(left) and _is_sequence(right):
        for index in range(max(len(left), len(right))):
            _diff_values(
                left[index] if index < len(left) else _ABSENT,
                right[index] if index < len(right) else _ABSENT,
                f"{path}[{index}]",
                out,
            )
        return
    if left is _ABSENT:
        out.append({"path": path, "left": None, "right": right, "status": "missing_left"})
    elif right is _ABSENT:
        out.append({"path": path, "left": left, "right": None, "status": "missing_right"})
    elif not _values_equal(left, right):
        out.append({"path": path, "left": left, "right": right, "status": "changed"})


def diff_recipe_parameters(
    left_parameters: Mapping[str, Any] | None,
    right_parameters: Mapping[str, Any] | None,
) -> list[dict[str, Any]]:
    """Return the deterministic, parameter-level diff of two recipe parameter blocks."""
    out: list[dict[str, Any]] = []
    _diff_values(
        method_inputs(left_parameters, for_diff=True) if isinstance(left_parameters, Mapping) else _ABSENT,
        method_inputs(right_parameters, for_diff=True) if isinstance(right_parameters, Mapping) else _ABSENT,
        "parameters",
        out,
    )
    out.sort(key=lambda item: item["path"])
    return out


def _recipe_identity(recipe: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "analysis_type": recipe.get("analysis_type"),
        "recipe_schema_version": recipe.get("recipe_schema_version"),
        "processing_schema_version": recipe.get("processing_schema_version"),
        "workflow_template_id": recipe.get("workflow_template_id"),
        "workflow_template_label": recipe.get("workflow_template_label"),
        "workflow_template_version": recipe.get("workflow_template_version"),
        "app_version": recipe.get("app_version"),
        "dataset_key": recipe.get("dataset_key"),
        "dataset_content_hash": recipe.get("dataset_content_hash"),
    }


def diff_result_recipes(
    left_record: Mapping[str, Any] | None,
    right_record: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Parameter-level run-diff of two result records' recorded recipes.

    Raises ``RecipeNotFoundError`` naming the side that has no recipe.
    Differences cover recorded parameters only — nothing is invented or
    defaulted on either side.
    """
    left_recipe = extract_record_recipe(left_record)
    right_recipe = extract_record_recipe(right_record)
    differences = diff_recipe_parameters(
        left_recipe.get("parameters") if isinstance(left_recipe.get("parameters"), Mapping) else None,
        right_recipe.get("parameters") if isinstance(right_recipe.get("parameters"), Mapping) else None,
    )
    return {
        "left_recipe": _recipe_identity(left_recipe),
        "right_recipe": _recipe_identity(right_recipe),
        "differences": differences,
        "difference_count": len(differences),
        "identical_parameters": not differences,
    }
