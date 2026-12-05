"""Operator admin panel: who is an admin, and what the panel reads and changes.

Admins are listed by email in ``MATERIALSCOPE_ADMIN_EMAILS`` (comma or
whitespace separated, case-insensitive). A request is an admin request only
when all of these hold:

- it carries a verified user principal (never the local namespace, never the
  service token, which produces no principal at all);
- the identity provider verified the email address (``email_verified``);
- that address is on the list.

Production only runs the Google provider (``dash_app.auth.config``), so the
address is one Google has verified. An empty or missing list means nobody is
an admin. ``MATERIALSCOPE_ADMIN_TITLE`` is the label shown next to an admin's
name (default ``Admin``).

Everything the panel reads already lives in the user registry database
(``materialscope_users.db``); the only table this module adds is
``admin_audit``, one row per change an admin makes.
"""

from __future__ import annotations

import os
import re
import sqlite3
import threading
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from backend.principal import Principal
from utils.license_manager import get_storage_dir

ENV_ADMIN_EMAILS = "MATERIALSCOPE_ADMIN_EMAILS"
ENV_ADMIN_TITLE = "MATERIALSCOPE_ADMIN_TITLE"
DEFAULT_ADMIN_TITLE = "Admin"
ADMIN_DB_FILE = "materialscope_users.db"


def admin_emails() -> frozenset[str]:
    raw = os.environ.get(ENV_ADMIN_EMAILS) or ""
    return frozenset(e.strip().lower() for e in re.split(r"[,\s]+", raw) if e.strip())


def admin_title() -> str:
    return (os.environ.get(ENV_ADMIN_TITLE) or "").strip()[:40] or DEFAULT_ADMIN_TITLE


def is_admin(principal: Principal | None) -> bool:
    if principal is None or not principal.user_id or principal.provider == "local":
        return False
    if not principal.email_verified or not principal.email:
        return False
    return principal.email.strip().lower() in admin_emails()


def _now() -> datetime:
    return datetime.now(UTC)


class AdminStore:
    """Read-side joins over the user registry plus the admin audit log."""

    _lock = threading.Lock()

    def __init__(self, db_path: str | Path | None = None) -> None:
        if db_path is None:
            root = get_storage_dir()
            root.mkdir(parents=True, exist_ok=True)
            db_path = root / ADMIN_DB_FILE
        self._path = Path(db_path)
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS admin_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    actor_user_id TEXT NOT NULL,
                    actor_email TEXT,
                    action TEXT NOT NULL,
                    target_user_id TEXT NOT NULL,
                    detail TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self._path))
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _user_rows(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            has_users = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'users'"
            ).fetchone()
            if not has_users:
                return []
            return [
                dict(r)
                for r in conn.execute(
                    "SELECT user_id, provider, email, name, created_at, last_login_at FROM users"
                    " ORDER BY created_at DESC"
                ).fetchall()
            ]

    def user_exists(self, user_id: str) -> bool:
        return any(row["user_id"] == user_id for row in self._user_rows())

    def users(self) -> list[dict[str, Any]]:
        """Every registered user with profile answers and AI spend."""
        from backend.ai_credits import credit_summary
        from backend.plans import PlanStore
        from backend.profiles import ProfileStore

        plans = PlanStore(self._path)
        profiles = ProfileStore(self._path)
        out = []
        for row in self._user_rows():
            uid = row["user_id"]
            state = plans.plan_state(uid, row["email"])
            profile = profiles.get(uid)
            out.append(
                {
                    **row,
                    "role": profile.get("role"),
                    "sector": profile.get("sector"),
                    "material": profile.get("material"),
                    "ai_spent_usd": credit_summary(state, uid)["spent_usd"],
                }
            )
        return out

    @staticmethod
    def metrics(users: list[dict[str, Any]], *, now: datetime | None = None) -> dict[str, Any]:
        now = now or _now()

        def since(field: str, days: int) -> int:
            cutoff = now - timedelta(days=days)
            return sum(
                1 for u in users if u.get(field) and datetime.fromisoformat(u[field]) >= cutoff
            )

        return {
            "total_users": len(users),
            "signups_7d": since("created_at", 7),
            "signups_30d": since("created_at", 30),
            "active_7d": since("last_login_at", 7),
            "active_30d": since("last_login_at", 30),
            "survey": {
                field: dict(Counter(u.get(field) or "unanswered" for u in users))
                for field in ("role", "sector", "material")
            },
        }

    def record(self, actor: Principal, action: str, target_user_id: str, detail: str = "") -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO admin_audit (actor_user_id, actor_email, action, target_user_id, detail, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (actor.user_id, actor.email, action, target_user_id, detail,
                 _now().isoformat(timespec="seconds")),
            )

    def audit(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            return [
                dict(r)
                for r in conn.execute(
                    "SELECT actor_email, action, target_user_id, detail, created_at FROM admin_audit"
                    " ORDER BY id DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
            ]
