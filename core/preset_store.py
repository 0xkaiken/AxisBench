"""Local processing-preset store backed by SQLite.

PR-27: presets are owner-scoped. Every row carries ``owner_id``; the primary
key is ``(owner_id, analysis_type, preset_name)``. Rows written before
tenancy are migrated to the ``LOCAL_OWNER`` namespace so existing local
installs keep their presets. The backend resolves the owner from the
verified request principal; callers outside a request (scripts, tests) keep
working via the ``LOCAL_OWNER`` default.
"""

from __future__ import annotations

import copy
import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from core.processing_schema import ensure_processing_payload
from utils.license_manager import APP_VERSION, get_storage_dir


MAX_PRESETS_PER_ANALYSIS = 10
PRESET_DB_FILE = "analysis_presets.db"
VALID_ANALYSIS_TYPES = frozenset({"DSC", "TGA", "DTA", "FTIR", "RAMAN", "XRD"})
PRESET_NAME_MAX_LENGTH = 80

# Portable single-preset export document (PR-24).
PRESET_EXPORT_FORMAT = "materialscope.processing-preset"
PRESET_EXPORT_VERSION = 1

# Multi-preset document used for the ``presets.json`` project-archive member.
PRESETS_ARCHIVE_FORMAT = "materialscope.processing-presets"
PRESETS_ARCHIVE_VERSION = 1

# Deterministic non-destructive collision rename: ``<name> (imported)``,
# then ``<name> (imported N)`` while still colliding.
IMPORTED_NAME_SUFFIX = " (imported)"

# Owner namespace for local/single-user installs and for rows written before
# tenancy existed. Mirrors ``backend.ownership.LOCAL_OWNER_ID`` — duplicated
# here because ``core`` must not depend on ``backend``.
LOCAL_OWNER = "u_local"


class PresetStoreError(ValueError):
    """Raised when preset payload or identity is invalid."""


class PresetLimitError(PresetStoreError):
    """Raised when the per-analysis preset limit is reached."""


def _timestamp_utc() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _normalize_analysis_type(analysis_type: str) -> str:
    token = str(analysis_type or "").strip().upper()
    if token not in VALID_ANALYSIS_TYPES:
        raise PresetStoreError(f"Unsupported analysis type: {analysis_type!r}")
    return token


def _normalize_preset_name(preset_name: str) -> str:
    token = str(preset_name or "").strip()
    if not token:
        raise PresetStoreError("Preset name cannot be empty.")
    if len(token) > PRESET_NAME_MAX_LENGTH:
        raise PresetStoreError(f"Preset name cannot exceed {PRESET_NAME_MAX_LENGTH} characters.")
    return token


def _normalize_owner(owner_id: str | None) -> str:
    token = str(owner_id or "").strip()
    return token or LOCAL_OWNER


def _db_path() -> Path:
    root = get_storage_dir()
    root.mkdir(parents=True, exist_ok=True)
    return root / PRESET_DB_FILE


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    """One short-lived connection per operation: commits on success,
    rolls back on error, and always closes (no leaked file handles)."""
    conn = sqlite3.connect(str(_db_path()))
    conn.row_factory = sqlite3.Row
    try:
        try:
            _ensure_schema(conn)
        except sqlite3.OperationalError:
            # One-shot retry: a concurrent first connect may observe the legacy
            # table mid-migration; by the time it runs again the winner committed.
            _ensure_schema(conn)
        with conn:
            yield conn
    finally:
        conn.close()


def _ensure_schema(conn: sqlite3.Connection) -> None:
    columns = {
        str(row[1])
        for row in conn.execute("PRAGMA table_info(analysis_presets)").fetchall()
    }
    if columns and "owner_id" not in columns:
        # Pre-tenancy table: rebuild with the owner-scoped primary key and
        # carry existing rows into the local owner's namespace. Guard the
        # one-time migration against concurrent first connects — a racing
        # loser sees the table mid-rebuild; it retries and observes the
        # finished schema.
        try:
            with conn:
                conn.execute("ALTER TABLE analysis_presets RENAME TO analysis_presets_legacy")
                conn.execute(
                    """
                    CREATE TABLE analysis_presets (
                        owner_id TEXT NOT NULL,
                        analysis_type TEXT NOT NULL,
                        preset_name TEXT NOT NULL,
                        payload_json TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        PRIMARY KEY (owner_id, analysis_type, preset_name)
                    )
                    """
                )
                conn.execute(
                    """
                    INSERT INTO analysis_presets (
                        owner_id, analysis_type, preset_name, payload_json, created_at, updated_at
                    )
                    SELECT ?, analysis_type, preset_name, payload_json, created_at, updated_at
                    FROM analysis_presets_legacy
                    """,
                    (LOCAL_OWNER,),
                )
                conn.execute("DROP TABLE analysis_presets_legacy")
        except sqlite3.OperationalError:
            columns = {
                str(row[1])
                for row in conn.execute("PRAGMA table_info(analysis_presets)").fetchall()
            }
            if "owner_id" not in columns:
                raise
        return
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS analysis_presets (
            owner_id TEXT NOT NULL,
            analysis_type TEXT NOT NULL,
            preset_name TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (owner_id, analysis_type, preset_name)
        )
        """
    )


def _normalize_payload(analysis_type: str, processing_payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(processing_payload, dict):
        raise PresetStoreError("processing_payload must be a dict.")

    if "processing" in processing_payload and isinstance(processing_payload.get("processing"), dict):
        raw_processing = dict(processing_payload.get("processing") or {})
        workflow_template_id = str(processing_payload.get("workflow_template_id") or raw_processing.get("workflow_template_id") or "").strip()
    else:
        raw_processing = dict(processing_payload)
        workflow_template_id = str(raw_processing.get("workflow_template_id") or "").strip()

    normalized_processing = ensure_processing_payload(
        raw_processing,
        analysis_type=analysis_type,
        workflow_template=workflow_template_id or None,
    )
    resolved_template_id = str(normalized_processing.get("workflow_template_id") or workflow_template_id or "").strip()
    if not resolved_template_id:
        raise PresetStoreError("workflow_template_id is required in preset payload.")

    payload = {
        "workflow_template_id": resolved_template_id,
        "processing": normalized_processing,
    }
    # Validate JSON serialization eagerly.
    json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return payload


def list_presets(analysis_type: str, *, owner_id: str | None = None) -> list[dict[str, Any]]:
    normalized_type = _normalize_analysis_type(analysis_type)
    owner = _normalize_owner(owner_id)
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT analysis_type, preset_name, payload_json, created_at, updated_at
            FROM analysis_presets
            WHERE owner_id = ? AND analysis_type = ?
            ORDER BY updated_at DESC, preset_name ASC
            """,
            (owner, normalized_type),
        ).fetchall()

    items: list[dict[str, Any]] = []
    for row in rows:
        workflow_template_id = ""
        try:
            payload = json.loads(str(row["payload_json"]))
            workflow_template_id = str(payload.get("workflow_template_id") or "")
        except Exception:
            workflow_template_id = ""
        items.append(
            {
                "analysis_type": str(row["analysis_type"]),
                "preset_name": str(row["preset_name"]),
                "workflow_template_id": workflow_template_id,
                "created_at": str(row["created_at"]),
                "updated_at": str(row["updated_at"]),
            }
        )
    return items


def count_presets(analysis_type: str, *, owner_id: str | None = None) -> int:
    normalized_type = _normalize_analysis_type(analysis_type)
    owner = _normalize_owner(owner_id)
    with _connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS count_value FROM analysis_presets WHERE owner_id = ? AND analysis_type = ?",
            (owner, normalized_type),
        ).fetchone()
    return int((row or {"count_value": 0})["count_value"] or 0)


def load_preset(
    analysis_type: str, preset_name: str, *, owner_id: str | None = None
) -> dict[str, Any] | None:
    normalized_type = _normalize_analysis_type(analysis_type)
    normalized_name = _normalize_preset_name(preset_name)
    owner = _normalize_owner(owner_id)
    with _connect() as conn:
        row = conn.execute(
            """
            SELECT payload_json
            FROM analysis_presets
            WHERE owner_id = ? AND analysis_type = ? AND preset_name = ?
            """,
            (owner, normalized_type, normalized_name),
        ).fetchone()
    if row is None:
        return None

    try:
        payload = json.loads(str(row["payload_json"]))
    except Exception as exc:
        raise PresetStoreError(f"Stored preset payload is invalid JSON: {exc}") from exc
    return _normalize_payload(normalized_type, payload)


def save_preset(
    analysis_type: str,
    preset_name: str,
    processing_payload: dict[str, Any],
    *,
    owner_id: str | None = None,
) -> dict[str, Any]:
    normalized_type = _normalize_analysis_type(analysis_type)
    normalized_name = _normalize_preset_name(preset_name)
    owner = _normalize_owner(owner_id)
    payload = _normalize_payload(normalized_type, processing_payload)
    payload_json = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    now = _timestamp_utc()

    with _connect() as conn:
        with conn:
            existing = conn.execute(
                """
                SELECT 1
                FROM analysis_presets
                WHERE owner_id = ? AND analysis_type = ? AND preset_name = ?
                """,
                (owner, normalized_type, normalized_name),
            ).fetchone()
            if existing is None:
                count_row = conn.execute(
                    "SELECT COUNT(*) AS count_value FROM analysis_presets WHERE owner_id = ? AND analysis_type = ?",
                    (owner, normalized_type),
                ).fetchone()
                current_count = int((count_row or {"count_value": 0})["count_value"] or 0)
                if current_count >= MAX_PRESETS_PER_ANALYSIS:
                    raise PresetLimitError(
                        f"{normalized_type} preset limit reached ({MAX_PRESETS_PER_ANALYSIS})."
                    )
                conn.execute(
                    """
                    INSERT INTO analysis_presets (
                        owner_id, analysis_type, preset_name, payload_json, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (owner, normalized_type, normalized_name, payload_json, now, now),
                )
            else:
                conn.execute(
                    """
                    UPDATE analysis_presets
                    SET payload_json = ?, updated_at = ?
                    WHERE owner_id = ? AND analysis_type = ? AND preset_name = ?
                    """,
                    (payload_json, now, owner, normalized_type, normalized_name),
                )

    return {
        "analysis_type": normalized_type,
        "preset_name": normalized_name,
        "workflow_template_id": payload["workflow_template_id"],
        "updated_at": now,
    }


def delete_preset(analysis_type: str, preset_name: str, *, owner_id: str | None = None) -> bool:
    normalized_type = _normalize_analysis_type(analysis_type)
    normalized_name = _normalize_preset_name(preset_name)
    owner = _normalize_owner(owner_id)
    with _connect() as conn:
        with conn:
            cursor = conn.execute(
                """
                DELETE FROM analysis_presets
                WHERE owner_id = ? AND analysis_type = ? AND preset_name = ?
                """,
                (owner, normalized_type, normalized_name),
            )
    return bool(cursor.rowcount)


# ---------------------------------------------------------------------------
# Portable preset export/import + archive restore (PR-24)
# ---------------------------------------------------------------------------


def export_preset(
    analysis_type: str, preset_name: str, *, owner_id: str | None = None
) -> dict[str, Any] | None:
    """Return a self-describing portable JSON document for a stored preset.

    Returns ``None`` when the preset does not exist (mirrors ``load_preset``).
    The document carries format/version markers plus export provenance; it is
    re-validated through ``ensure_processing_payload`` on import.
    """
    normalized_type = _normalize_analysis_type(analysis_type)
    normalized_name = _normalize_preset_name(preset_name)
    owner = _normalize_owner(owner_id)
    payload = load_preset(normalized_type, normalized_name, owner_id=owner)
    if payload is None:
        return None
    return {
        "format": PRESET_EXPORT_FORMAT,
        "preset_export_version": PRESET_EXPORT_VERSION,
        "analysis_type": normalized_type,
        "preset_name": normalized_name,
        "workflow_template_id": str(payload.get("workflow_template_id") or ""),
        "processing": copy.deepcopy(payload.get("processing") or {}),
        "exported_at": _timestamp_utc(),
        "app_version": APP_VERSION,
    }


def export_presets_document(*, owner_id: str | None = None) -> dict[str, Any]:
    """Serialize the caller's presets (all analysis types) for ``presets.json``.

    Each entry carries only the portable identity + normalized payload —
    the same shape ``restore_presets``/``import_preset`` consume.
    """
    owner = _normalize_owner(owner_id)
    presets: list[dict[str, Any]] = []
    for analysis_type in sorted(VALID_ANALYSIS_TYPES):
        for item in list_presets(analysis_type, owner_id=owner):
            payload = load_preset(analysis_type, item["preset_name"], owner_id=owner)
            if payload is None:
                continue
            presets.append(
                {
                    "analysis_type": analysis_type,
                    "preset_name": str(item["preset_name"]),
                    "workflow_template_id": str(payload.get("workflow_template_id") or ""),
                    "processing": copy.deepcopy(payload.get("processing") or {}),
                }
            )
    return {
        "format": PRESETS_ARCHIVE_FORMAT,
        "presets_export_version": PRESETS_ARCHIVE_VERSION,
        "app_version": APP_VERSION,
        "exported_at": _timestamp_utc(),
        "presets": presets,
    }


def _validate_restore_entry(entry: Any, index: int) -> dict[str, Any]:
    """Validate one portable preset entry; never silently coerces."""
    label = f"presets[{index}]"
    if not isinstance(entry, dict):
        raise PresetStoreError(f"{label} must be a JSON object.")
    if not isinstance(entry.get("processing"), dict):
        raise PresetStoreError(f"{label}: 'processing' must be a JSON object.")
    try:
        analysis_type = _normalize_analysis_type(entry.get("analysis_type"))
        preset_name = _normalize_preset_name(entry.get("preset_name"))
        payload = _normalize_payload(
            analysis_type,
            {
                "workflow_template_id": entry.get("workflow_template_id"),
                "processing": entry.get("processing"),
            },
        )
    except PresetStoreError as exc:
        raise PresetStoreError(f"{label}: {exc}") from exc
    return {
        "analysis_type": analysis_type,
        "preset_name": preset_name,
        "payload": payload,
    }


def _resolve_imported_name(requested_name: str, taken_names: set[str]) -> str:
    """Return the deterministic collision-free name for an incoming preset.

    ``<name> (imported)`` first, then ``<name> (imported N)`` for N = 2, 3, …
    while still colliding.  The base is truncated so the applied name never
    exceeds the 80-character preset-name limit.
    """

    def _candidate(suffix: str) -> str:
        base = requested_name[: PRESET_NAME_MAX_LENGTH - len(suffix)].rstrip()
        return f"{base}{suffix}"

    name = _candidate(IMPORTED_NAME_SUFFIX)
    if name not in taken_names:
        return name
    index = 2
    while True:
        name = _candidate(f" (imported {index})")
        if name not in taken_names:
            return name
        index += 1


def plan_preset_restore(entries: list[Any], *, owner_id: str | None = None) -> list[dict[str, Any]]:
    """Validate every entry and compute the deterministic apply plan.

    Pure with respect to writes: any invalid entry raises ``PresetStoreError``
    before a single row is touched.  ``(analysis_type, preset_name)`` that
    already exist are never overwritten — the incoming preset is renamed via
    ``_resolve_imported_name``.  ``MAX_PRESETS_PER_ANALYSIS`` is enforced
    against the whole plan; when it cannot be satisfied even with renames the
    restore fails atomically with ``PresetLimitError``.
    """
    if not isinstance(entries, list):
        raise PresetStoreError("presets entries must be a list.")

    # Reject absurdly large restore sets up front — per-entry validation is
    # comparatively expensive, and the limit check below would fail anyway.
    if len(entries) > MAX_PRESETS_PER_ANALYSIS * len(VALID_ANALYSIS_TYPES):
        raise PresetLimitError(
            f"restore set has {len(entries)} preset(s); the maximum is "
            f"{MAX_PRESETS_PER_ANALYSIS} per analysis type."
        )

    validated: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for index, entry in enumerate(entries):
        item = _validate_restore_entry(entry, index)
        key = (item["analysis_type"], item["preset_name"])
        if key in seen:
            raise PresetStoreError(f"presets[{index}]: duplicate preset identity {key[0]}/{key[1]} in restore set.")
        seen.add(key)
        validated.append(item)

    if not validated:
        return []

    validated.sort(key=lambda item: (item["analysis_type"], item["preset_name"]))

    owner = _normalize_owner(owner_id)
    with _connect() as conn:
        existing_names: dict[str, set[str]] = {}
        for item in validated:
            analysis_type = item["analysis_type"]
            if analysis_type not in existing_names:
                rows = conn.execute(
                    "SELECT preset_name FROM analysis_presets WHERE owner_id = ? AND analysis_type = ?",
                    (owner, analysis_type),
                ).fetchall()
                existing_names[analysis_type] = {str(row["preset_name"]) for row in rows}

    planned_names: dict[str, set[str]] = {key: set() for key in existing_names}
    plan: list[dict[str, Any]] = []
    for item in validated:
        analysis_type = item["analysis_type"]
        requested = item["preset_name"]
        taken = existing_names[analysis_type] | planned_names[analysis_type]
        applied = requested
        renamed = False
        if applied in taken:
            applied = _resolve_imported_name(requested, taken)
            renamed = True
        planned_names[analysis_type].add(applied)
        plan.append(
            {
                "analysis_type": analysis_type,
                "requested_name": requested,
                "preset_name": applied,
                "renamed": renamed,
                "payload": item["payload"],
            }
        )

    for analysis_type, names in planned_names.items():
        existing_count = len(existing_names[analysis_type])
        if existing_count + len(names) > MAX_PRESETS_PER_ANALYSIS:
            raise PresetLimitError(
                f"{analysis_type} preset limit ({MAX_PRESETS_PER_ANALYSIS}) cannot be satisfied: "
                f"restore would add {len(names)} preset(s) on top of {existing_count} existing."
            )
    return plan


def commit_preset_restore(
    plan: list[dict[str, Any]], *, owner_id: str | None = None
) -> dict[str, Any]:
    """Apply a validated restore plan in a single transaction (all-or-nothing).

    Returns the restore outcome: every applied name plus the collision
    renames that were required, so callers can report them honestly.
    """
    applied: list[dict[str, Any]] = []
    collisions: list[dict[str, Any]] = []
    if not plan:
        return {"restored": 0, "applied": applied, "collisions": collisions}

    owner = _normalize_owner(owner_id)
    now = _timestamp_utc()
    try:
        with _connect() as conn:
            with conn:
                for item in plan:
                    payload_json = json.dumps(item["payload"], ensure_ascii=False, sort_keys=True)
                    conn.execute(
                        """
                        INSERT INTO analysis_presets (
                            owner_id, analysis_type, preset_name, payload_json, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (owner, item["analysis_type"], item["preset_name"], payload_json, now, now),
                    )
    except sqlite3.IntegrityError as exc:
        # Plan-then-commit TOCTOU: a concurrent same-owner write claimed a
        # planned name between plan and commit. Surface a domain error (the
        # transaction already rolled back — nothing was applied).
        raise PresetStoreError(
            "preset restore conflicted with a concurrent write; retry the import"
        ) from exc

    for item in plan:
        applied.append(
            {
                "analysis_type": item["analysis_type"],
                "requested_name": item["requested_name"],
                "preset_name": item["preset_name"],
                "renamed": item["renamed"],
                "workflow_template_id": str(item["payload"].get("workflow_template_id") or ""),
                "updated_at": now,
            }
        )
        if item["renamed"]:
            collisions.append(
                {
                    "analysis_type": item["analysis_type"],
                    "requested_name": item["requested_name"],
                    "preset_name": item["preset_name"],
                    "reason": "name_conflict",
                }
            )
    return {"restored": len(applied), "applied": applied, "collisions": collisions}


def restore_presets(entries: list[Any], *, owner_id: str | None = None) -> dict[str, Any]:
    """Validate + apply portable preset entries atomically (plan then commit)."""
    owner = _normalize_owner(owner_id)
    return commit_preset_restore(plan_preset_restore(entries, owner_id=owner), owner_id=owner)


def _validate_export_document(document: Any) -> dict[str, Any]:
    """Validate the portable single-preset document envelope.

    Returns the member-style entry consumed by ``restore_presets``; payload
    fields themselves are re-validated downstream by ``_normalize_payload``.
    """
    if not isinstance(document, dict):
        raise PresetStoreError("Preset import document must be a JSON object.")
    fmt = str(document.get("format") or "").strip()
    if fmt != PRESET_EXPORT_FORMAT:
        raise PresetStoreError(
            f"Unsupported preset document format: {fmt or 'missing'!r} (expected {PRESET_EXPORT_FORMAT!r})."
        )
    version = document.get("preset_export_version")
    if version != PRESET_EXPORT_VERSION:
        raise PresetStoreError(f"Unsupported preset_export_version: {version!r} (expected {PRESET_EXPORT_VERSION}).")
    return {
        "analysis_type": document.get("analysis_type"),
        "preset_name": document.get("preset_name"),
        "workflow_template_id": document.get("workflow_template_id"),
        "processing": document.get("processing"),
    }


def import_preset(document: Any, *, owner_id: str | None = None) -> dict[str, Any]:
    """Import one portable preset document into the store.

    The payload is re-validated through ``ensure_processing_payload`` (via
    ``_normalize_payload``); invalid documents are rejected with explicit
    errors.  A ``(analysis_type, preset_name)`` collision never overwrites the
    existing preset — the incoming preset is renamed deterministically and
    the applied identity is returned to the caller.
    """
    entry = _validate_export_document(document)
    summary = restore_presets([entry], owner_id=owner_id)
    applied = summary["applied"][0]
    return {
        "analysis_type": applied["analysis_type"],
        "requested_name": applied["requested_name"],
        "preset_name": applied["preset_name"],
        "renamed": applied["renamed"],
        "workflow_template_id": applied["workflow_template_id"],
        "updated_at": applied["updated_at"],
    }
