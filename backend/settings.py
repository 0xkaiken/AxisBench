"""Durable per-user settings (PR-28).

Versioned preferences keyed by owner id — the same resolution and storage
contract as presets/users (SQLite under ``MATERIALSCOPE_HOME``). The
authenticated principal's ``user_id`` owns the row; the local namespace
(``u_local``) keeps preferences for desktop/local mode.

Schema v1::

    {"theme": "light" | "dark", "locale": "en" | "tr"}

Deterministic first-login defaults are returned when no row exists; a
``schema_version`` column lets future fields migrate in place. Invalid
values are rejected with :class:`SettingsStoreError` — callers get a 400,
never a silently-poisoned row.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from utils.license_manager import get_storage_dir

SETTINGS_DB_FILE = "materialscope_settings.db"
SETTINGS_SCHEMA_VERSION = 1

VALID_THEMES = frozenset({"light", "dark"})
VALID_LOCALES = frozenset({"en", "tr"})
VALID_KEYS = frozenset({"theme", "locale"})

DEFAULT_SETTINGS: dict[str, Any] = {
    "theme": "light",
    "locale": "en",
}


class SettingsStoreError(ValueError):
    """Raised for malformed or invalid settings payloads."""


def _db_path() -> Path:
    root = get_storage_dir()
    root.mkdir(parents=True, exist_ok=True)
    return root / SETTINGS_DB_FILE


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(_db_path()))
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS user_settings (
            user_id TEXT PRIMARY KEY,
            schema_version INTEGER NOT NULL,
            payload_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    return conn


def _normalize_owner(owner_id: str | None) -> str:
    token = str(owner_id or "").strip()
    if not token:
        from backend.ownership import LOCAL_OWNER_ID

        return LOCAL_OWNER_ID
    return token


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _validate_updates(updates: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(updates, dict):
        raise SettingsStoreError("settings payload must be an object.")
    validated: dict[str, Any] = {}
    for key, value in updates.items():
        if key not in VALID_KEYS:
            # Unknown keys are ignored rather than stored, so a newer client
            # never pollutes the row for older readers.
            continue
        if key == "theme":
            token = str(value or "").strip().lower()
            if token not in VALID_THEMES:
                raise SettingsStoreError(
                    f"theme must be one of {sorted(VALID_THEMES)}."
                )
            validated[key] = token
        elif key == "locale":
            token = str(value or "").strip().lower().split("-", 1)[0]
            if token not in VALID_LOCALES:
                raise SettingsStoreError(
                    f"locale must be one of {sorted(VALID_LOCALES)}."
                )
            validated[key] = token
    return validated


def get_user_settings(owner_id: str | None = None) -> dict[str, Any]:
    """Effective settings for *owner_id* — stored values over defaults."""
    owner = _normalize_owner(owner_id)
    with _connect() as conn:
        row = conn.execute(
            "SELECT payload_json, updated_at FROM user_settings WHERE user_id = ?",
            (owner,),
        ).fetchone()
    stored: dict[str, Any] = {}
    updated_at = None
    if row is not None:
        try:
            payload = json.loads(row["payload_json"])
            if isinstance(payload, dict):
                stored = payload
        except (ValueError, TypeError):
            stored = {}
        updated_at = row["updated_at"]
    effective = dict(DEFAULT_SETTINGS)
    # Only known-valid stored values override defaults — a row can never
    # surface a value the schema would reject on write.
    for key in VALID_KEYS:
        value = stored.get(key)
        if key == "theme" and value in VALID_THEMES:
            effective[key] = value
        elif key == "locale" and value in VALID_LOCALES:
            effective[key] = value
    return {
        "schema_version": SETTINGS_SCHEMA_VERSION,
        **effective,
        "updated_at": updated_at,
    }


def update_user_settings(
    updates: dict[str, Any], *, owner_id: str | None = None
) -> dict[str, Any]:
    """Merge validated *updates* into the owner's settings row."""
    validated = _validate_updates(updates)
    owner = _normalize_owner(owner_id)
    current = get_user_settings(owner_id=owner)
    merged = {key: current[key] for key in VALID_KEYS}
    merged.update(validated)
    now = _now()
    with _connect() as conn:
        with conn:
            conn.execute(
                """
                INSERT INTO user_settings (user_id, schema_version, payload_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    schema_version = excluded.schema_version,
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                (
                    owner,
                    SETTINGS_SCHEMA_VERSION,
                    json.dumps(merged, ensure_ascii=False, sort_keys=True),
                    now,
                ),
            )
    return get_user_settings(owner_id=owner)
