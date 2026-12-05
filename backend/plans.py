"""Open-source workspace entitlements, active project selection, and shared labs.

One SQLite file next to the user registry (``materialscope_users.db`` under
``get_storage_dir()``) holds per-user workspace pointers and shared lab rooms:

- ``active_projects``: the user's most recently opened personal project, so
  a new browser tab or session picks up where they left off.
- ``labs`` / ``lab_members``: optional shared lab workspaces for self-hosted
  multi-user deployments, including team membership and report branding.

AxisBench is open source under the MIT License: every user (local or
self-hosted) receives full, unrestricted access to all analysis techniques,
projects, literature filters, shared labs, and optional LLM drafting.
"""

from __future__ import annotations

import json
import re
import secrets
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from utils.license_manager import get_storage_dir

PLANS_DB_FILE = "materialscope_users.db"

OPEN = "open"
LOCAL = "local"
LAB_DEFAULT_SEATS = 50
LAB_MAX_SEATS = 500
LITERATURE_HARD_MAX = 25

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


class PlanError(Exception):
    """A workspace or lab rule was violated; ``status`` is the HTTP status to surface."""

    def __init__(self, message: str, *, status: int = 403, code: str = "plan_error") -> None:
        super().__init__(message)
        self.status = status
        self.code = code


@dataclass(frozen=True)
class Entitlements:
    plan: str
    max_active_projects: int | None
    monthly_analyses: int | None
    daily_analyses: int | None
    literature_max_results: int
    literature_customizable: bool
    llm_reporting: bool
    lab_workspace: bool
    lab_branding: bool

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


CATALOG: dict[str, Entitlements] = {
    OPEN: Entitlements(OPEN, None, None, None, LITERATURE_HARD_MAX, True, True, True, True),
    LOCAL: Entitlements(LOCAL, None, None, None, LITERATURE_HARD_MAX, True, True, True, True),
}

LAB_BRANDING_FIELDS = ("lab_name", "institution", "accent_color", "footer_text", "logo_name")
_DEFAULT_LAB_BRANDING: dict[str, Any] = {
    "lab_name": "",
    "institution": "",
    "accent_color": "#c9401a",
    "footer_text": "",
    "logo_name": "",
    "logo_b64": "",
}


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def normalize_email(email: str | None) -> str:
    return str(email or "").strip().lower()


def literature_top_k(entitlements: Entitlements, requested: Any) -> int:
    """Clamp a requested literature result count to the safe API ceiling."""
    try:
        wanted = int(requested) if requested is not None else None
    except (TypeError, ValueError):
        wanted = None
    ceiling = entitlements.literature_max_results
    if wanted is None or wanted < 1:
        return ceiling if ceiling < 5 else 5
    return max(1, min(wanted, ceiling))


class PlanStore:
    """SQLite-backed active project pointers and shared lab workspaces."""

    _lock = threading.Lock()

    def __init__(self, db_path: str | Path | None = None) -> None:
        if db_path is None:
            root = get_storage_dir()
            root.mkdir(parents=True, exist_ok=True)
            db_path = root / PLANS_DB_FILE
        self._path = Path(db_path)
        self._create_schema()

    def _create_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS labs (
                    lab_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    owner_user_id TEXT NOT NULL UNIQUE,
                    seats INTEGER NOT NULL,
                    branding_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS lab_members (
                    lab_id TEXT NOT NULL,
                    email TEXT NOT NULL,
                    user_id TEXT,
                    role TEXT NOT NULL,
                    added_at TEXT NOT NULL,
                    PRIMARY KEY (lab_id, email)
                );
                CREATE INDEX IF NOT EXISTS lab_members_email ON lab_members(email);
                CREATE TABLE IF NOT EXISTS active_projects (
                    user_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """One short-lived connection per operation: commits on success,
        rolls back on error, and always closes (no leaked file handles)."""
        conn = sqlite3.connect(str(self._path))
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def plan_state(self, user_id: str, email: str | None = None) -> dict[str, Any]:
        """Open entitlements and optional lab membership for ``user_id``."""
        lab = self.lab_for_user(user_id, email)
        return {
            "plan": OPEN,
            "entitlements": CATALOG[OPEN],
            "lab": lab,
        }

    # ------------------------------------------------------------------
    # Active project pointer
    # ------------------------------------------------------------------

    def active_project(self, user_id: str) -> str | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT project_id FROM active_projects WHERE user_id = ?", (user_id,)
            ).fetchone()
        return row["project_id"] if row else None

    def set_active_project(self, user_id: str, project_id: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO active_projects (user_id, project_id, updated_at) VALUES (?, ?, ?)"
                " ON CONFLICT(user_id) DO UPDATE SET project_id = excluded.project_id,"
                " updated_at = excluded.updated_at",
                (user_id, project_id, _iso(_now())),
            )

    # ------------------------------------------------------------------
    # Shared lab workspaces
    # ------------------------------------------------------------------

    def lab_for_user(self, user_id: str, email: str | None = None) -> dict[str, Any] | None:
        """The lab this user owns or belongs to (one lab per user)."""
        email_key = normalize_email(email)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT l.*, m.role AS role FROM labs l JOIN lab_members m ON m.lab_id = l.lab_id"
                " WHERE m.user_id = ? OR (m.email = ? AND ? != '')"
                " ORDER BY CASE m.role WHEN 'owner' THEN 0 ELSE 1 END LIMIT 1",
                (user_id, email_key, email_key),
            ).fetchone()
            if row is None:
                return None
            if email_key:
                conn.execute(
                    "UPDATE lab_members SET user_id = ? WHERE lab_id = ? AND email = ? AND user_id IS NULL",
                    (user_id, row["lab_id"], email_key),
                )
        return self._lab_payload(dict(row))

    def _lab_payload(self, row: dict[str, Any]) -> dict[str, Any]:
        branding = dict(_DEFAULT_LAB_BRANDING)
        try:
            branding.update(json.loads(row.get("branding_json") or "{}"))
        except json.JSONDecodeError:
            pass
        return {
            "lab_id": row["lab_id"],
            "name": row["name"],
            "owner_user_id": row["owner_user_id"],
            "seats": int(row["seats"]),
            "role": row.get("role") or "member",
            "branding": branding,
        }

    def get_lab(self, lab_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM labs WHERE lab_id = ?", (lab_id,)).fetchone()
        return self._lab_payload(dict(row)) if row else None

    def members(self, lab_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT email, user_id, role, added_at FROM lab_members WHERE lab_id = ?"
                " ORDER BY CASE role WHEN 'owner' THEN 0 ELSE 1 END, added_at",
                (lab_id,),
            ).fetchall()
        return [
            {**dict(r), "status": "active" if r["user_id"] else "invited"}
            for r in rows
        ]

    def create_lab(self, owner_user_id: str, owner_email: str | None, name: str) -> dict[str, Any]:
        name = str(name or "").strip()[:120]
        if not name:
            raise PlanError("A lab needs a name.", status=400, code="invalid_lab")
        if self.lab_for_user(owner_user_id, owner_email) is not None:
            raise PlanError("You already belong to a lab.", status=409, code="lab_exists")
        lab_id = f"lab_{secrets.token_hex(8)}"
        now = _iso(_now())
        branding = dict(_DEFAULT_LAB_BRANDING, lab_name=name)
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO labs (lab_id, name, owner_user_id, seats, branding_json, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (lab_id, name, owner_user_id, LAB_DEFAULT_SEATS, json.dumps(branding), now),
            )
            conn.execute(
                "INSERT INTO lab_members (lab_id, email, user_id, role, added_at) VALUES (?, ?, ?, 'owner', ?)",
                (lab_id, normalize_email(owner_email) or f"owner:{owner_user_id}", owner_user_id, now),
            )
        return self.lab_for_user(owner_user_id, owner_email) or {}

    def _require_owner(self, lab_id: str, actor_user_id: str) -> dict[str, Any]:
        lab = self.get_lab(lab_id)
        if lab is None or lab["owner_user_id"] != actor_user_id:
            raise PlanError("Only the lab owner can manage the lab.", code="not_lab_owner")
        return lab

    def add_member(self, lab_id: str, actor_user_id: str, email: str) -> None:
        self._require_owner(lab_id, actor_user_id)
        email_key = normalize_email(email)
        if not _EMAIL_RE.match(email_key):
            raise PlanError("Enter a valid email address.", status=400, code="invalid_email")
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT lab_id FROM lab_members WHERE email = ?", (email_key,)
            ).fetchone()
            count = conn.execute(
                "SELECT COUNT(*) AS n FROM lab_members WHERE lab_id = ?", (lab_id,)
            ).fetchone()["n"]
        if existing is not None:
            raise PlanError("This person already belongs to a lab.", status=409, code="member_exists")
        if count >= LAB_MAX_SEATS:
            raise PlanError(
                f"A lab can have at most {LAB_MAX_SEATS} members.",
                status=400,
                code="lab_full",
            )
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO lab_members (lab_id, email, user_id, role, added_at) VALUES (?, ?, NULL, 'member', ?)",
                (lab_id, email_key, _iso(_now())),
            )

    def remove_member(self, lab_id: str, actor_user_id: str, email: str) -> None:
        self._require_owner(lab_id, actor_user_id)
        email_key = normalize_email(email)
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM lab_members WHERE lab_id = ? AND email = ? AND role != 'owner'",
                (lab_id, email_key),
            )
        if cur.rowcount == 0:
            raise PlanError("No such member.", status=404, code="no_member")

    def rename_lab(self, lab_id: str, actor_user_id: str, name: str) -> None:
        self._require_owner(lab_id, actor_user_id)
        name = str(name or "").strip()[:120]
        if not name:
            raise PlanError("A lab needs a name.", status=400, code="invalid_lab")
        with self._lock, self._connect() as conn:
            conn.execute("UPDATE labs SET name = ? WHERE lab_id = ?", (name, lab_id))

    def update_branding(self, lab_id: str, actor_user_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        lab = self._require_owner(lab_id, actor_user_id)
        branding = dict(lab["branding"])
        for key in LAB_BRANDING_FIELDS:
            if key in updates and updates[key] is not None:
                branding[key] = str(updates[key]).strip()[:200]
        if "logo_b64" in updates and updates["logo_b64"] is not None:
            logo = str(updates["logo_b64"])
            if len(logo) > 700_000:
                raise PlanError("Logo must be smaller than 500 KB.", status=400, code="logo_too_large")
            branding["logo_b64"] = logo
        if not _HEX_COLOR_RE.match(branding.get("accent_color") or ""):
            raise PlanError("Accent colour must look like #1a2b3c.", status=400, code="invalid_color")
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE labs SET branding_json = ? WHERE lab_id = ?", (json.dumps(branding), lab_id)
            )
        return branding


# ----------------------------------------------------------------------
# Request helpers
# ----------------------------------------------------------------------


def request_plan_state() -> dict[str, Any] | None:
    """Workspace state for the current authenticated principal, ``None`` for local."""
    from backend.principal import get_request_principal

    principal = get_request_principal()
    if principal is None or not principal.user_id or principal.provider == "local":
        return None
    return PlanStore().plan_state(principal.user_id, principal.email)


def request_entitlements() -> Entitlements:
    state = request_plan_state()
    return CATALOG[LOCAL] if state is None else state["entitlements"]


def request_lab_owner_ids() -> list[str]:
    """Lab namespaces the current principal may read and write."""
    state = request_plan_state()
    if not state or not state.get("lab"):
        return []
    return [state["lab"]["lab_id"]]
