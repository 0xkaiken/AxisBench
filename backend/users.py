"""Durable MaterialScope user persistence (PR-27).

SQLite under ``get_storage_dir()`` — the same storage root the preset store
already uses (``MATERIALSCOPE_HOME`` / ``THERMOANALYZER_HOME``, else
``~/.materialscope``). Durability is a *deployment* property, not a code
one: the data survives restarts only when that root is a real mounted
volume — see ``backend.persistence`` for the startup contract that
production enforces. A directory created inside a container image is
ephemeral and is not a persistent volume.

One row per stable ``(provider, subject)`` identity; the ``user_id`` is the
derived ``u_<sha256>`` key that owns all user-scoped resources. ``subject``
(Google ``sub``) is the immutable identity key — email is stored for
display only and may change without touching ownership.
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path

from backend.principal import Principal
from utils.license_manager import get_storage_dir

USERS_DB_FILE = "materialscope_users.db"


def _db_path() -> Path:
    root = get_storage_dir()
    root.mkdir(parents=True, exist_ok=True)
    return root / USERS_DB_FILE


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class UserStore:
    """SQLite-backed user registry keyed on immutable provider identity."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self._path = Path(db_path) if db_path else _db_path()
        self._lock = threading.Lock()
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id TEXT PRIMARY KEY,
                    provider TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    email TEXT,
                    name TEXT,
                    picture TEXT,
                    email_verified INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    last_login_at TEXT NOT NULL,
                    UNIQUE (provider, subject)
                )
                """
            )

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._path))
        conn.row_factory = sqlite3.Row
        return conn

    def upsert_from_principal(self, principal: Principal) -> dict:
        """Create or refresh the durable user for an authenticated identity."""
        now = _now()
        with self._lock, self._connect() as conn:
            with conn:
                conn.execute(
                    """
                    INSERT INTO users (
                        user_id, provider, subject, email, name, picture,
                        email_verified, created_at, last_login_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(provider, subject) DO UPDATE SET
                        email = excluded.email,
                        name = excluded.name,
                        picture = excluded.picture,
                        email_verified = excluded.email_verified,
                        last_login_at = excluded.last_login_at
                    """,
                    (
                        principal.user_id,
                        principal.provider,
                        principal.subject,
                        principal.email,
                        principal.name,
                        principal.picture,
                        1 if principal.email_verified else 0,
                        now,
                        now,
                    ),
                )
                row = conn.execute(
                    "SELECT * FROM users WHERE provider = ? AND subject = ?",
                    (principal.provider, principal.subject),
                ).fetchone()
        return dict(row) if row else {}

    def get(self, user_id: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
        return dict(row) if row else None
