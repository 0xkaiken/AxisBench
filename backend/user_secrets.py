"""Per-user secrets: a user's own provider API keys (BYOK).

OpenAlex allows a user to bring their own key, so a literature search can run
on the user's budget instead of the deployment's shared one. Keys live next to
the user settings (``materialscope_settings.db``) in their own table:

- Encrypted at rest with Fernet. The encryption key is derived from
  ``MATERIALSCOPE_SECRETS_KEY`` or, when that is unset,
  ``MATERIALSCOPE_SESSION_SECRET``. Rotating that secret makes stored keys
  unreadable; they then read as absent and the user enters theirs again.
- Without either secret (local/desktop mode) storage is unavailable and
  callers raise :class:`UserSecretsUnavailable`; the deployment key from the
  environment covers that case.
- The plaintext never leaves this module except through :func:`get_user_secret`,
  which only the literature request path calls. Status reads expose the last
  four characters and nothing else.
"""

from __future__ import annotations

import base64
import hashlib
import os
import sqlite3
from datetime import UTC, datetime
from typing import Any

from backend.settings import _connect, _normalize_owner

OPENALEX_API_KEY = "openalex_api_key"
VALID_SECRET_NAMES = frozenset({OPENALEX_API_KEY})
MAX_SECRET_LENGTH = 256

ENV_SECRETS_KEY = "MATERIALSCOPE_SECRETS_KEY"
ENV_SESSION_SECRET = "MATERIALSCOPE_SESSION_SECRET"
_KDF_CONTEXT = b"materialscope:user-secrets:v1:"


class UserSecretsUnavailable(RuntimeError):
    """No server secret is configured, so user secrets cannot be stored."""


class UserSecretError(ValueError):
    """Raised for an unknown secret name or a malformed value."""


def _fernet():
    master = (os.getenv(ENV_SECRETS_KEY) or os.getenv(ENV_SESSION_SECRET) or "").strip()
    if not master:
        raise UserSecretsUnavailable(
            f"Set {ENV_SECRETS_KEY} or {ENV_SESSION_SECRET} to store per-user API keys."
        )
    from cryptography.fernet import Fernet

    digest = hashlib.sha256(_KDF_CONTEXT + master.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def user_secrets_available() -> bool:
    try:
        _fernet()
    except UserSecretsUnavailable:
        return False
    return True


def _table(conn: sqlite3.Connection) -> sqlite3.Connection:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS user_secrets (
            user_id TEXT NOT NULL,
            name TEXT NOT NULL,
            ciphertext TEXT NOT NULL,
            hint TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (user_id, name)
        )
        """
    )
    return conn


def _check_name(name: str) -> str:
    if name not in VALID_SECRET_NAMES:
        raise UserSecretError(f"Unknown secret: {name!r}")
    return name


def clean_secret_value(value: Any) -> str:
    token = str(value or "").strip()
    if not token or len(token) > MAX_SECRET_LENGTH or any(ch.isspace() for ch in token):
        raise UserSecretError("API key must be a single token without spaces.")
    return token


def set_user_secret(name: str, value: Any, *, owner_id: str | None = None) -> dict[str, Any]:
    _check_name(name)
    token = clean_secret_value(value)
    ciphertext = _fernet().encrypt(token.encode("utf-8")).decode("ascii")
    owner = _normalize_owner(owner_id)
    now = datetime.now(UTC).isoformat(timespec="seconds")
    with _connect() as conn:
        with _table(conn):
            conn.execute(
                """
                INSERT INTO user_secrets (user_id, name, ciphertext, hint, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id, name) DO UPDATE SET
                    ciphertext = excluded.ciphertext,
                    hint = excluded.hint,
                    updated_at = excluded.updated_at
                """,
                (owner, name, ciphertext, token[-4:], now),
            )
    return user_secret_status(name, owner_id=owner)


def delete_user_secret(name: str, *, owner_id: str | None = None) -> None:
    _check_name(name)
    with _connect() as conn:
        with _table(conn):
            conn.execute(
                "DELETE FROM user_secrets WHERE user_id = ? AND name = ?",
                (_normalize_owner(owner_id), name),
            )


def _read_row(name: str, owner_id: str | None) -> sqlite3.Row | None:
    _check_name(name)
    with _connect() as conn:
        return _table(conn).execute(
            "SELECT ciphertext, hint, updated_at FROM user_secrets WHERE user_id = ? AND name = ?",
            (_normalize_owner(owner_id), name),
        ).fetchone()


def get_user_secret(name: str, *, owner_id: str | None = None) -> str | None:
    """Plaintext secret for *owner_id*, or ``None`` when absent or unreadable."""
    row = _read_row(name, owner_id)
    if row is None:
        return None
    try:
        fernet = _fernet()
    except UserSecretsUnavailable:
        return None
    from cryptography.fernet import InvalidToken

    try:
        return fernet.decrypt(row["ciphertext"].encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        return None


def user_secret_status(name: str, *, owner_id: str | None = None) -> dict[str, Any]:
    """Whether a usable secret is stored, with its last four characters."""
    available = user_secrets_available()
    row = _read_row(name, owner_id)
    configured = row is not None and available and get_user_secret(name, owner_id=owner_id) is not None
    return {
        "available": available,
        "configured": configured,
        "hint": row["hint"] if configured else None,
        "updated_at": row["updated_at"] if configured else None,
    }
