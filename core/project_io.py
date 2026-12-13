"""Project archive save/load helpers for AxisBench.

Archive schema contract (PR-21, archive v2):

- ``archive_schema_version`` in ``manifest.json`` is the format contract and
  is independent of ``app_version`` (recorded as provenance only — it never
  gates loading).  Unversioned manifests are legacy schema v1.
- Loading a v2 archive verifies the SHA-256 of every non-manifest member
  against ``manifest.member_checksums``; a tampered, missing, or unlisted
  member raises ``ValueError``.  ``manifest.json`` never vouches for itself —
  it receives structural validation only.
- Older versions are upgraded by deterministic ordered hooks in
  ``_MIGRATIONS`` keyed on the source schema version.  Newer/unknown
  versions are rejected with a clear error, not a parse crash.
"""

from __future__ import annotations

import copy
import hashlib
import io
import json
import math
import re
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import pandas as pd

from core.data_io import ThermalDataset, canonical_frame_csv
from core.modalities import analysis_state_key, stable_analysis_types
from core.preset_store import (
    PRESETS_ARCHIVE_FORMAT,
    PRESETS_ARCHIVE_VERSION,
    PresetStoreError,
    commit_preset_restore,
    export_presets_document,
    plan_preset_restore,
)
from core.result_serialization import (
    glass_transition_from_dict,
    glass_transition_to_dict,
    mass_loss_step_from_dict,
    mass_loss_step_to_dict,
    split_valid_results,
    thermal_peak_from_dict,
    thermal_peak_to_dict,
)
from core.tga_processor import ResidualMassPoint, TGAResult
from utils.license_manager import APP_VERSION


PROJECT_EXTENSION = ".axisbench"
# Archives saved under earlier product names.  The archive format never
# depended on the file extension, so these load exactly like new archives;
# users keep access to every workspace they downloaded before the rename.
LEGACY_PROJECT_EXTENSIONS = (".scopezip", ".thermozip")
ACCEPTED_PROJECT_EXTENSIONS = (PROJECT_EXTENSION, *LEGACY_PROJECT_EXTENSIONS)
ARCHIVE_SCHEMA_VERSION = 2
LEGACY_ARCHIVE_SCHEMA_VERSION = 1

# Check ZIP budgets before decompressing any member, including unused files.
# A small upload must not expand without bound in the shared server process.
MAX_PROJECT_ARCHIVE_BYTES = 128 * 1024 * 1024
MAX_PROJECT_EXPANDED_BYTES = 512 * 1024 * 1024
MAX_PROJECT_ARCHIVE_MEMBERS = 4096

# Derived curve keys exported per analysis-state member when the caller
# opts in via ``save_project_archive(..., include_derived_curves=True)``.
_DERIVED_CURVE_KEYS = {
    "dsc": ("smoothed", "baseline", "corrected", "dtg"),
    "tga": ("smoothed", "dtg", "dtg_per_min"),
    "dta": ("axis", "smoothed", "baseline", "corrected"),
    "ftir": ("axis", "smoothed", "baseline", "corrected", "normalized"),
    "raman": ("axis", "smoothed", "baseline", "corrected", "normalized"),
    "xrd": ("axis", "smoothed", "baseline", "corrected"),
}


def serialize_project(
    session_state: Mapping[str, Any],
    app_version: str = APP_VERSION,
    *,
    include_derived_curves: bool = False,
) -> dict[str, Any]:
    """Serialize project state into manifest/results/history payloads."""
    datasets = session_state.get("datasets", {})
    results, _ = split_valid_results(session_state.get("results", {}))
    figures = session_state.get("figures", {}) or {}

    manifest = {
        "archive_schema_version": ARCHIVE_SCHEMA_VERSION,
        "app_version": app_version,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "active_dataset": session_state.get("active_dataset"),
        "datasets": [],
        "analysis_states": {kind.lower(): {} for kind in stable_analysis_types()},
        "figure_files": {},
        "branding": _serialize_branding(session_state.get("branding", {})),
        "comparison_workspace": copy.deepcopy(session_state.get("comparison_workspace", {})),
    }

    dataset_csv: dict[str, bytes] = {}
    raw_files: dict[str, bytes] = {}
    curve_files: dict[str, bytes] = {}
    for index, (dataset_key, dataset) in enumerate(datasets.items(), start=1):
        archive_path = f"datasets/{index:02d}_{_slugify(dataset_key)}.csv"
        dataset_csv[archive_path] = canonical_frame_csv(dataset.data).encode("utf-8")

        # Raw bytes live on the dedicated ThermalDataset.raw_bytes attribute —
        # never in dataset.metadata (which is JSON-serialized into manifest).
        raw_bytes = getattr(dataset, "raw_bytes", None)
        raw_file = None
        if raw_bytes is not None:
            suffix = Path(str(dataset.file_path or dataset.metadata.get("file_name") or "")).suffix or ".bin"
            raw_file = f"raw/{index:02d}_{_slugify(dataset_key)}{suffix}"
            raw_files[raw_file] = bytes(raw_bytes)

        manifest["datasets"].append(
            {
                "key": dataset_key,
                "archive_path": archive_path,
                "display_name": dataset.metadata.get("file_name", dataset_key),
                "data_type": dataset.data_type,
                "units": dataset.units,
                "original_columns": dataset.original_columns,
                "metadata": dataset.metadata,
                "file_path": dataset.file_path,
                # Honest provenance: 'stored' only when real source bytes were
                # captured at import; 'unavailable' when none existed.
                "raw_file": raw_file,
                "raw_state": "stored" if raw_file else "unavailable",
            }
        )

        for kind, entries in manifest["analysis_states"].items():
            live = session_state.get(analysis_state_key(kind, dataset_key))
            if live is None:
                continue
            entry = serialize_analysis_state(kind, live)
            entries[dataset_key] = entry
            if include_derived_curves:
                curve_csv = _derived_curve_csv(kind, entry)
                if curve_csv is not None:
                    curve_path = f"curves/{kind}_{index:02d}_{_slugify(dataset_key)}.csv"
                    entry["curve_file"] = curve_path
                    curve_files[curve_path] = curve_csv

    figure_bytes: dict[str, bytes] = {}
    for index, (figure_key, png_bytes) in enumerate(figures.items(), start=1):
        archive_path = f"figures/{index:02d}_{_slugify(figure_key)}.png"
        manifest["figure_files"][figure_key] = archive_path
        figure_bytes[archive_path] = png_bytes

    branding_assets: dict[str, bytes] = {}
    branding = session_state.get("branding", {}) or {}
    logo_bytes = branding.get("logo_bytes")
    if logo_bytes:
        archive_path = "branding/logo.bin"
        manifest["branding"]["logo_file"] = archive_path
        branding_assets[archive_path] = logo_bytes

    return {
        "manifest": manifest,
        "results": results,
        "history": session_state.get("analysis_history", []),
        "datasets": dataset_csv,
        "figures": figure_bytes,
        "branding_assets": branding_assets,
        "raw_files": raw_files,
        "curve_files": curve_files,
    }


def deserialize_project(
    manifest: dict[str, Any],
    archive_members: dict[str, bytes],
    *,
    results_payload: dict[str, Any],
    history_payload: list[dict[str, Any]],
) -> dict[str, Any]:
    """Deserialize a project payload into session-state compatible data."""
    dataset_entries = manifest.get("datasets")
    if not isinstance(dataset_entries, list):
        raise ValueError("manifest.json is missing a valid 'datasets' list.")

    datasets: dict[str, ThermalDataset] = {}
    for entry in dataset_entries:
        if not isinstance(entry, dict):
            raise ValueError("manifest.json contains an invalid dataset entry.")
        dataset_key = entry.get("key")
        archive_path = entry.get("archive_path")
        if not dataset_key or not archive_path:
            raise ValueError("A dataset entry is missing 'key' or 'archive_path'.")
        if dataset_key in datasets:
            raise ValueError(f"Duplicate dataset key in project: {dataset_key}")
        if archive_path not in archive_members:
            raise ValueError(f"Missing dataset file in archive: {archive_path}")

        # Raw source bytes are a dedicated member, referenced (never inlined)
        # from the manifest entry.  A declared-but-missing member is an
        # integrity failure, identical to a missing dataset CSV.
        raw_file = entry.get("raw_file")
        raw_bytes = None
        if raw_file:
            if raw_file not in archive_members:
                raise ValueError(f"Missing raw source file in archive: {raw_file}")
            raw_bytes = archive_members[raw_file]

        data = pd.read_csv(io.BytesIO(archive_members[archive_path]), float_precision="round_trip")
        restored_metadata = entry.get("metadata", {})
        restored_raw_convention = str(restored_metadata.get("raw_signal_convention") or "").strip().lower()
        datasets[dataset_key] = ThermalDataset(
            data=data,
            metadata=restored_metadata,
            data_type=entry.get("data_type", "unknown"),
            units=entry.get("units", {}),
            original_columns=entry.get("original_columns", {}),
            file_path=entry.get("file_path", ""),
            raw_bytes=raw_bytes,
            # PR-8 canon: declared datasets were canonicalized at import,
            # so the restored working signal is in the canonical frame;
            # anything else keeps polarity unresolved.
            signal_convention=(
                "exo_up" if restored_raw_convention in {"exo_up", "endo_up"} else "unknown"
            ),
        )

    results, issues = split_valid_results(results_payload)
    if issues:
        raise ValueError("; ".join(issues))

    figures = {}
    for figure_key, archive_path in (manifest.get("figure_files") or {}).items():
        if archive_path not in archive_members:
            raise ValueError(f"Missing figure in archive: {archive_path}")
        figures[figure_key] = archive_members[archive_path]

    state: dict[str, Any] = {
        "datasets": datasets,
        "active_dataset": manifest.get("active_dataset"),
        "results": results,
        "figures": figures,
        "analysis_history": history_payload or [],
        "branding": _deserialize_branding(manifest, archive_members),
        "comparison_workspace": copy.deepcopy(manifest.get("comparison_workspace", {})),
    }

    analysis_states = manifest.get("analysis_states") or {}
    if not isinstance(analysis_states, dict):
        raise ValueError("Invalid analysis_states in project manifest.")
    for kind in stable_analysis_types():
        entries = analysis_states.get(kind.lower()) or {}
        if not isinstance(entries, dict):
            raise ValueError(f"Invalid {kind} analysis states in project manifest.")
        for dataset_key, payload in entries.items():
            if dataset_key not in datasets:
                raise ValueError(f"Missing dataset for {kind} analysis: {dataset_key}")
            restored_state = deserialize_analysis_state(kind, payload)
            _attach_derived_curves(restored_state, payload, archive_members)
            state[analysis_state_key(kind, dataset_key)] = restored_state

    restore_method_declarations(state)
    return state


def restore_method_declarations(state: Mapping[str, Any]) -> None:
    """Older snapshots kept the declared method only in the result recipe."""
    results = state.get("results")
    if not isinstance(results, dict):
        return
    for record in results.values():
        if not isinstance(record, dict) or record.get("analysis_type") not in stable_analysis_types():
            continue
        key = record.get("dataset_key")
        recipe = record.get("recipe")
        if not isinstance(recipe, dict) or recipe.get("dataset_key") != key:
            continue
        if recipe.get("analysis_type") != record["analysis_type"]:
            continue
        parameters = recipe.get("parameters")
        declared = parameters.get("method_context") if isinstance(parameters, dict) else None
        processing = record.get("processing")
        if not isinstance(declared, dict) or not isinstance(processing, dict):
            continue
        processing.setdefault("declared_method_context", copy.deepcopy(declared))
        # Replays share a dataset key, but only one execution owns its curves.
        working = state.get(analysis_state_key(record["analysis_type"], key)) or {}
        live = working.get("processing") if isinstance(working, dict) else None
        if not isinstance(live, dict) or "declared_method_context" in live:
            continue
        saved_context, live_context = processing.get("method_context"), live.get("method_context")
        if not isinstance(saved_context, dict) or not isinstance(live_context, dict):
            continue
        run = saved_context.get("batch_run_id")
        if run and run == live_context.get("batch_run_id"):
            live["declared_method_context"] = copy.deepcopy(declared)


def save_project_archive(
    session_state: Mapping[str, Any],
    app_version: str = APP_VERSION,
    *,
    include_derived_curves: bool = False,
    owner_id: str | None = None,
) -> bytes:
    """Create an AxisBench project archive (``.axisbench``) from session state.

    Every member except ``manifest.json`` is hashed (SHA-256) into
    ``manifest.member_checksums`` so loads can verify integrity.  When
    ``include_derived_curves`` is True, parameter-dependent derived curves
    (smoothed/baseline/corrected/DTG as present in each analysis state) are
    additionally written as per-analysis-state CSV members referenced by
    ``curve_file`` in the manifest — never folded into the base dataset CSV.
    """
    payload = serialize_project(
        session_state,
        app_version=app_version,
        include_derived_curves=include_derived_curves,
    )
    members: dict[str, bytes] = {
        "results.json": json.dumps(payload["results"], indent=2, ensure_ascii=False).encode("utf-8"),
        "history.json": json.dumps(payload["history"], indent=2, ensure_ascii=False).encode("utf-8"),
        # PR-24: processing presets travel inside project archives.  The
        # member is a normal non-manifest member and is therefore covered by
        # member_checksums like every other payload member.
        "presets.json": json.dumps(export_presets_document(owner_id=owner_id), indent=2, ensure_ascii=False).encode("utf-8"),
    }
    for group in ("datasets", "raw_files", "figures", "branding_assets", "curve_files"):
        members.update(payload[group])

    manifest = payload["manifest"]
    manifest["member_checksums"] = {name: hashlib.sha256(data).hexdigest() for name, data in sorted(members.items())}

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False))
        for member_name, member_bytes in members.items():
            archive.writestr(member_name, member_bytes)
    return buffer.getvalue()


def is_project_archive_filename(file_name: str | None) -> bool:
    """True when ``file_name`` carries a current or legacy archive extension."""
    if not file_name:
        return False
    return str(file_name).strip().lower().endswith(ACCEPTED_PROJECT_EXTENSIONS)


def load_project_archive(source: Any, *, owner_id: str | None = None) -> dict[str, Any]:
    """Load a project archive and return session-state compatible data."""
    archive_bytes = _read_bytes(source)
    if len(archive_bytes) > MAX_PROJECT_ARCHIVE_BYTES:
        raise ValueError("Project archive exceeds the compressed size limit (128 MiB).")
    archive_members: dict[str, bytes] = {}
    with zipfile.ZipFile(io.BytesIO(archive_bytes), "r") as archive:
        members = archive.infolist()
        if len(members) > MAX_PROJECT_ARCHIVE_MEMBERS:
            raise ValueError("Project archive exceeds the member count limit (4096).")
        if sum(info.file_size for info in members) > MAX_PROJECT_EXPANDED_BYTES:
            raise ValueError("Project archive exceeds the expanded size limit (512 MiB).")
        names = {info.filename for info in members}
        if "manifest.json" not in names:
            raise ValueError("Project archive is missing required file(s): manifest.json")

        for info in members:
            archive_members[info.filename] = archive.read(info)

    try:
        manifest = json.loads(archive_members["manifest.json"].decode("utf-8"))
    except Exception as exc:
        raise ValueError(f"Could not parse manifest.json: {exc}") from exc
    if not isinstance(manifest, dict):
        raise ValueError("manifest.json must contain an object.")

    # Schema gate first: an archive newer than this build must fail with a
    # version error, never a checksum or parse complaint.  Then native v2
    # archives (and only those) verify per-member digests; v1 archives carry
    # no checksums and load through the deterministic migration hook.
    schema_version = _archive_schema_version(manifest)
    manifest = _migrate_manifest(manifest, schema_version)
    if schema_version >= 2:
        _verify_member_checksums(manifest, archive_members)

    # Only after the schema gate and integrity check are the remaining
    # required members parsed and validated.
    missing = sorted({"results.json", "history.json"} - names)
    if missing:
        raise ValueError(f"Project archive is missing required file(s): {', '.join(missing)}")

    try:
        results_payload = json.loads(archive_members["results.json"].decode("utf-8"))
    except Exception as exc:
        raise ValueError(f"Could not parse results.json: {exc}") from exc

    try:
        history_payload = json.loads(archive_members["history.json"].decode("utf-8"))
    except Exception as exc:
        raise ValueError(f"Could not parse history.json: {exc}") from exc

    if not isinstance(results_payload, dict):
        raise ValueError("results.json must contain an object.")
    if not isinstance(history_payload, list):
        raise ValueError("history.json must contain a list.")

    # PR-24 presets.json: every archived preset is parsed and validated
    # FIRST — before anything is applied — so an invalid entry aborts the
    # load with zero presets written.  The validated plan is attached to
    # the returned state and committed by the caller only after its own
    # load path (normalization + workspace store) succeeds; committing
    # here would leave global presets mutated if a later step fails.
    preset_plan = _plan_presets_member_restore(archive_members, owner_id=owner_id)

    state = deserialize_project(
        manifest,
        archive_members,
        results_payload=results_payload,
        history_payload=history_payload,
    )

    if preset_plan is not None:
        state["presets_restore_plan"] = preset_plan
    return state


def commit_pending_preset_restore(
    state: dict[str, Any], *, owner_id: str | None = None
) -> dict[str, Any] | None:
    """Commit a validated preset restore plan produced by ``load_project_archive``.

    Deferred-commit contract: ``load_project_archive`` never mutates the
    global preset store — it attaches the validated plan under
    ``"presets_restore_plan"``.  The caller pops and commits it only after
    the rest of its load path (state normalization + workspace store) has
    succeeded, so a failed project load can never leave presets mutated.
    The commit itself remains a single all-or-nothing transaction.
    """
    plan = state.pop("presets_restore_plan", None)
    if plan is None:
        return None
    try:
        return commit_preset_restore(plan, owner_id=owner_id)
    except PresetStoreError as exc:
        raise ValueError(f"presets.json could not be restored: {exc}") from exc


# ---------------------------------------------------------------------------
# Archive schema versioning, integrity, and migrations (PR-21 archive v2)
# ---------------------------------------------------------------------------


def _archive_schema_version(manifest: Mapping[str, Any]) -> int:
    """Return the declared archive schema version; unversioned means legacy v1.

    ``app_version`` is never consulted here — it is provenance only.
    """
    raw = manifest.get("archive_schema_version")
    if raw is None:
        return LEGACY_ARCHIVE_SCHEMA_VERSION
    if isinstance(raw, bool):
        raise ValueError(f"manifest.json has an invalid archive_schema_version: {raw!r}.")
    if isinstance(raw, int):
        version = raw
    elif isinstance(raw, float) and raw.is_integer():
        version = int(raw)
    else:
        try:
            version = int(str(raw).strip())
        except (TypeError, ValueError) as exc:
            raise ValueError(f"manifest.json has an invalid archive_schema_version: {raw!r}.") from exc
    if version < 1:
        raise ValueError(f"manifest.json has an invalid archive_schema_version: {raw!r}.")
    return version


def _migrate_v1_to_v2(manifest: Mapping[str, Any]) -> dict[str, Any]:
    """Upgrade a legacy (unversioned) manifest to the v2 shape.

    v1 archives carry no raw-byte members and no ``member_checksums``; the
    migration only annotates schema state — it never fabricates provenance
    and never invents checksums for members that were never digested.
    """
    migrated = copy.deepcopy(dict(manifest))
    migrated["archive_schema_version"] = 2
    datasets = migrated.get("datasets")
    if isinstance(datasets, list):
        for entry in datasets:
            if isinstance(entry, dict):
                entry.setdefault("raw_file", None)
                entry.setdefault("raw_state", "not_recorded")
    migrated.setdefault("analysis_states", {"dsc": {}, "tga": {}})
    migrated.setdefault("figure_files", {})
    return migrated


# Ordered deterministic hooks keyed on the source schema version.  Loading
# applies them sequentially until the manifest reaches ARCHIVE_SCHEMA_VERSION.
_MIGRATIONS = {1: _migrate_v1_to_v2}


def _migrate_manifest(manifest: Mapping[str, Any], schema_version: int) -> dict[str, Any]:
    """Gate newer schemas and apply ordered migration hooks up to current."""
    if schema_version > ARCHIVE_SCHEMA_VERSION:
        raise ValueError(
            f"Unsupported archive_schema_version {schema_version}: this build "
            f"supports archive schema versions up to {ARCHIVE_SCHEMA_VERSION}."
        )
    migrated = manifest
    while schema_version < ARCHIVE_SCHEMA_VERSION:
        hook = _MIGRATIONS.get(schema_version)
        if hook is None:
            raise ValueError(
                f"No migration path from archive schema version {schema_version} to {ARCHIVE_SCHEMA_VERSION}."
            )
        migrated = hook(migrated)
        schema_version += 1
    return migrated


def _plan_presets_member_restore(
    archive_members: Mapping[str, bytes], *, owner_id: str | None = None
) -> list[dict[str, Any]] | None:
    """Parse presets.json and return the validated restore plan, or ``None``.

    ``None`` means the archive carries no presets member — absence is not an
    error (v1 archives and v2 archives written before PR-24 simply have no
    presets to restore).  When present, the member must be a well-formed
    presets document and every entry must validate through the preset store's
    normalization path; any violation raises ``ValueError`` so nothing is
    ever partially applied.
    """
    raw = archive_members.get("presets.json")
    if raw is None:
        return None
    try:
        document = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise ValueError(f"Could not parse presets.json: {exc}") from exc
    if not isinstance(document, dict):
        raise ValueError("presets.json must contain an object.")
    fmt = str(document.get("format") or "").strip()
    if fmt != PRESETS_ARCHIVE_FORMAT:
        raise ValueError(
            f"presets.json has an unsupported format: {fmt or 'missing'!r} (expected {PRESETS_ARCHIVE_FORMAT!r})."
        )
    version = document.get("presets_export_version")
    if not isinstance(version, int) or isinstance(version, bool) or version > PRESETS_ARCHIVE_VERSION:
        raise ValueError(
            f"presets.json has an unsupported presets_export_version: {version!r} "
            f"(this build supports up to {PRESETS_ARCHIVE_VERSION})."
        )
    entries = document.get("presets")
    if not isinstance(entries, list):
        raise ValueError("presets.json is missing a valid 'presets' list.")
    try:
        return plan_preset_restore(entries, owner_id=owner_id)
    except PresetStoreError as exc:
        raise ValueError(f"presets.json is invalid: {exc}") from exc


def _verify_member_checksums(manifest: Mapping[str, Any], archive_members: Mapping[str, bytes]) -> None:
    """Verify every non-manifest member against manifest.member_checksums.

    A member never vouches for itself: ``manifest.json`` is excluded from
    coverage and is validated structurally only.  A digest mismatch, a
    listed-but-absent member, or an archive member missing from the listing
    is an explicit integrity failure.
    """
    checksums = manifest.get("member_checksums")
    if not isinstance(checksums, dict) or not checksums:
        raise ValueError("Archive schema v2 manifest.json is missing 'member_checksums'.")

    listed = set(checksums) - {"manifest.json"}
    uncovered = sorted(set(archive_members) - {"manifest.json"} - listed)
    if uncovered:
        raise ValueError("Archive member(s) not covered by manifest member_checksums: " + ", ".join(uncovered))

    for name in sorted(listed):
        if name not in archive_members:
            raise ValueError(f"Archive member missing: {name} (listed in manifest member_checksums).")
        digest = hashlib.sha256(archive_members[name]).hexdigest()
        if digest != checksums[name]:
            raise ValueError(f"Checksum mismatch for archive member '{name}'.")


def _derived_curve_csv(analysis_type: str, state_payload: Mapping[str, Any]) -> bytes | None:
    """Serialize the derived curves of one analysis-state payload to CSV bytes.

    Returns ``None`` when no known derived curve is present, or when the
    curves disagree on length — a ragged export would be dishonest, so the
    member is simply not emitted.
    """
    columns: dict[str, np.ndarray] = {}
    for name in _DERIVED_CURVE_KEYS.get(analysis_type, ()):
        values = state_payload.get(name)
        if values is not None and len(values):
            columns[name] = np.asarray(values, dtype=float)
    if not columns or columns.keys() == {"axis"}:
        return None
    if len({len(arr) for arr in columns.values()}) != 1:
        return None
    return canonical_frame_csv(pd.DataFrame(columns)).encode("utf-8")


def _attach_derived_curves(
    restored_state: dict[str, Any],
    manifest_entry: Mapping[str, Any],
    archive_members: Mapping[str, bytes],
) -> None:
    """Reattach an exported derived-curve CSV member to its owning state."""
    curve_file = manifest_entry.get("curve_file")
    if not curve_file:
        return
    if curve_file not in archive_members:
        raise ValueError(f"Missing derived-curve file in archive: {curve_file}")
    curve_frame = pd.read_csv(io.BytesIO(archive_members[curve_file]), float_precision="round_trip")
    restored_state["curve_file"] = curve_file
    restored_state["derived_curves"] = {
        column: curve_frame[column].to_numpy(dtype=float) for column in curve_frame.columns
    }


def _json_values(value: Any) -> Any:
    """Normalize nested diagnostics and NumPy values; a gap stays a gap, never zero."""
    if isinstance(value, np.ndarray):
        value = value.tolist()
    elif isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: _json_values(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_values(item) for item in value]
    return value


def serialize_analysis_state(analysis_type: str, state: Mapping[str, Any]) -> dict[str, Any]:
    """One JSON representation for archive entries and crash recovery."""
    kind = analysis_type.upper()
    # A previous export's extra CSV is not the current processing state.
    excluded = {"processor", "tga_result", "curve_file", "derived_curves"}
    payload = {key: value for key, value in state.items() if key not in excluded}
    if kind in {"DSC", "DTA"}:
        payload.update(_serialize_dsc_state(state))
    elif kind == "TGA":
        payload.update(_serialize_tga_state(state))
    return _json_values(payload)


def deserialize_analysis_state(analysis_type: str, payload: Mapping[str, Any]) -> dict[str, Any]:
    """Restore thermal events and arrays, keeping the effective axis and processing context."""
    if not isinstance(payload, Mapping):
        raise ValueError(f"Invalid {analysis_type} analysis state.")
    kind = analysis_type.upper()
    excluded = {"processor", "tga_result", "curve_file", "derived_curves"}
    if kind == "TGA":
        excluded.update({
            "steps", "summary", "dtg_peaks", "result_metadata", "residual_mass_points",
            "dtg_per_min_basis", "dtg_per_min_withheld_reason",
        })
    try:
        if kind in {"DSC", "DTA"}:
            restored = _deserialize_dsc_state(payload)
        elif kind == "TGA":
            restored = _deserialize_tga_state(payload)
        else:
            restored = {}
        for key, value in payload.items():
            if key not in excluded and key not in restored:
                restored[key] = copy.deepcopy(value)
    except (KeyError, AttributeError, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid {analysis_type} analysis state.") from exc
    return restored


def _serialize_dsc_state(state: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "smoothed": _array_to_list(state.get("smoothed")),
        "baseline": _array_to_list(state.get("baseline")),
        "corrected": _array_to_list(state.get("corrected")),
        "peaks": [thermal_peak_to_dict(peak) for peak in state.get("peaks") or []],
        "glass_transitions": [
            glass_transition_to_dict(tg) for tg in state.get("glass_transitions") or []
        ],
        "processing": copy.deepcopy(state.get("processing", {})),
    }


def _deserialize_dsc_state(payload: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "smoothed": _list_to_array(payload.get("smoothed")),
        "baseline": _list_to_array(payload.get("baseline")),
        "corrected": _list_to_array(payload.get("corrected")),
        "dtg": _list_to_array(payload.get("dtg")),
        "peaks": [thermal_peak_from_dict(item) for item in payload.get("peaks", [])],
        "glass_transitions": [
            glass_transition_from_dict(item)
            for item in payload.get("glass_transitions", [])
        ],
        "processor": None,
        "processing": copy.deepcopy(payload.get("processing", {})),
    }


def _serialize_tga_state(state: Mapping[str, Any]) -> dict[str, Any]:
    result = state.get("tga_result")
    steps = []
    summary = {}
    residual_mass_points = []
    dtg_per_min = _array_to_list(state.get("dtg_per_min"))
    dtg_per_min_basis = "not_computed"
    dtg_per_min_withheld_reason = None
    if result is not None:
        steps = [mass_loss_step_to_dict(step) for step in result.steps]
        summary = {
            "total_mass_loss_percent": result.total_mass_loss_percent,
            "residue_percent": result.residue_percent,
        }
        residual_mass_points = [
            {
                "target_temperature": point.target_temperature,
                "residual_mass_percent": point.residual_mass_percent,
                "residual_mass_mg": point.residual_mass_mg,
                "withheld_reason": point.withheld_reason,
            }
            for point in getattr(result, "residual_mass_points", []) or []
        ]
        dtg_per_min = _array_to_list(getattr(result, "dtg_per_min", None))
        dtg_per_min_basis = getattr(result, "dtg_per_min_basis", "not_computed")
        dtg_per_min_withheld_reason = getattr(result, "dtg_per_min_withheld_reason", None)
    return {
        "smoothed": _array_to_list(state.get("smoothed", getattr(result, "smoothed_signal", None))),
        "dtg": _array_to_list(state.get("dtg", getattr(result, "dtg_signal", None))),
        "dtg_peaks": [thermal_peak_to_dict(peak) for peak in getattr(result, "dtg_peaks", [])],
        "result_metadata": getattr(result, "metadata", {}),
        "steps": steps,
        "summary": summary,
        "processing": copy.deepcopy(state.get("processing", {})),
        "residual_mass_points": residual_mass_points,
        "dtg_per_min": dtg_per_min,
        "dtg_per_min_basis": dtg_per_min_basis,
        "dtg_per_min_withheld_reason": dtg_per_min_withheld_reason,
    }


def _deserialize_tga_state(payload: Mapping[str, Any]) -> dict[str, Any]:
    smoothed = _list_to_array(payload.get("smoothed"))
    dtg = _list_to_array(payload.get("dtg"))
    steps = [mass_loss_step_from_dict(item) for item in payload.get("steps", [])]
    summary = payload.get("summary") or {}
    dtg_per_min = _list_to_array(payload.get("dtg_per_min"))
    residual_mass_points = [
        ResidualMassPoint(
            target_temperature=float(item["target_temperature"]) if item.get("target_temperature") is not None else float("nan"),
            residual_mass_percent=(
                float(item["residual_mass_percent"])
                if item.get("residual_mass_percent") is not None
                else None
            ),
            residual_mass_mg=(
                float(item["residual_mass_mg"])
                if item.get("residual_mass_mg") is not None
                else None
            ),
            withheld_reason=item.get("withheld_reason"),
        )
        for item in payload.get("residual_mass_points", []) or []
    ]
    tga_result = None
    if smoothed is not None and dtg is not None and summary:
        tga_result = TGAResult(
            steps=steps,
            dtg_peaks=[thermal_peak_from_dict(item) for item in payload.get("dtg_peaks", [])],
            dtg_signal=dtg,
            smoothed_signal=smoothed,
            total_mass_loss_percent=float(summary.get("total_mass_loss_percent", 0.0)),
            residue_percent=float(summary.get("residue_percent", 0.0)),
            metadata=copy.deepcopy(payload.get("result_metadata") or {}),
            residual_mass_points=residual_mass_points,
            dtg_per_min=dtg_per_min,
            dtg_per_min_basis=str(payload.get("dtg_per_min_basis") or "not_computed"),
            dtg_per_min_withheld_reason=payload.get("dtg_per_min_withheld_reason"),
        )
    return {
        "smoothed": smoothed,
        "dtg": dtg,
        "dtg_per_min": dtg_per_min,
        "tga_result": tga_result,
        "processing": copy.deepcopy(payload.get("processing", {})),
    }


def _read_bytes(source: Any) -> bytes:
    if hasattr(source, "seek"):
        source.seek(0)
    if hasattr(source, "read"):
        raw = source.read()
        if isinstance(raw, str):
            return raw.encode("utf-8")
        return raw
    if isinstance(source, bytes):
        return source
    raise TypeError(f"Unsupported archive source type: {type(source)}")


def _array_to_list(value: Any) -> list[float] | None:
    if value is None:
        return None
    return np.asarray(value, dtype=float).tolist()


def _list_to_array(value: Any) -> np.ndarray | None:
    if value is None:
        return None
    return np.asarray(value, dtype=float)


def _slugify(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip())
    return slug.strip("_") or "item"


def _serialize_branding(branding: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "report_title": branding.get("report_title", "AxisBench Report"),
        "company_name": branding.get("company_name", ""),
        "lab_name": branding.get("lab_name", ""),
        "analyst_name": branding.get("analyst_name", ""),
        "report_notes": branding.get("report_notes", ""),
        "logo_name": branding.get("logo_name", ""),
    }


def _deserialize_branding(manifest: Mapping[str, Any], archive_members: dict[str, bytes]) -> dict[str, Any]:
    branding = copy.deepcopy(manifest.get("branding", {}))
    logo_file = branding.pop("logo_file", None)
    if logo_file:
        if logo_file not in archive_members:
            raise ValueError(f"Missing branding asset in archive: {logo_file}")
        branding["logo_bytes"] = archive_members[logo_file]
    else:
        branding["logo_bytes"] = None
    branding.setdefault("logo_name", "")
    branding.setdefault("report_title", "AxisBench Report")
    branding.setdefault("company_name", "")
    branding.setdefault("lab_name", "")
    branding.setdefault("analyst_name", "")
    branding.setdefault("report_notes", "")
    return branding
