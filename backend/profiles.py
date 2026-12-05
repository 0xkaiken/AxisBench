"""First sign-in profile survey and the user's IANA time zone.

Signed-in web users answer three dropdown questions once — their role,
the sector they work in, and their main material family — so product
metrics can be read by segment. Answers are fixed option codes, never free
text, which keeps them groupable. The browser's IANA time zone is stored
alongside so exported reports format dates in the user's local zone.

Rows live in ``user_profiles`` inside the user registry database
(``materialscope_users.db``). Inspect them with::

    python -m backend.profiles stats
    python -m backend.profiles export --out profiles.csv
"""

from __future__ import annotations

import argparse
import csv
import sqlite3
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from core.export_safety import neutralize_csv_rows
from utils.license_manager import get_storage_dir

PROFILES_DB_FILE = "materialscope_users.db"

# Option codes are the stored values; labels live in utils.i18n under
# ``onboarding.<field>.<code>``. Append new codes, never rename old ones.
ROLE_OPTIONS: tuple[str, ...] = (
    "undergrad",
    "masters",
    "phd",
    "postdoc",
    "faculty_pi",
    "research_scientist",
    "lab_manager",
    "rd_engineer",
    "qc_analyst",
    "process_engineer",
    "consultant",
    "other",
)
SECTOR_OPTIONS: tuple[str, ...] = (
    "academia",
    "government_lab",
    "research_institute",
    "industry_rd",
    "industry_qc",
    "contract_lab",
    "startup",
    "other",
)
MATERIAL_OPTIONS: tuple[str, ...] = (
    "polymers",
    "metals",
    "ceramics_glass",
    "composites",
    "pharma",
    "energy",
    "semiconductors",
    "chemicals",
    "minerals",
    "food",
    "other",
)
SURVEY_FIELDS: dict[str, tuple[str, ...]] = {
    "role": ROLE_OPTIONS,
    "sector": SECTOR_OPTIONS,
    "material": MATERIAL_OPTIONS,
}


class ProfileError(ValueError):
    """Invalid survey answer or time zone."""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def valid_timezone(name: str | None) -> str | None:
    """Return ``name`` when it is a known IANA zone, else ``None``."""
    token = str(name or "").strip()
    if not token or len(token) > 64:
        return None
    try:
        ZoneInfo(token)
    except (ZoneInfoNotFoundError, ValueError):
        return None
    return token


class ProfileStore:
    _lock = threading.Lock()

    def __init__(self, db_path: str | Path | None = None) -> None:
        if db_path is None:
            root = get_storage_dir()
            root.mkdir(parents=True, exist_ok=True)
            db_path = root / PROFILES_DB_FILE
        self._path = Path(db_path)
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS user_profiles (
                    user_id TEXT PRIMARY KEY,
                    role TEXT,
                    sector TEXT,
                    material TEXT,
                    timezone TEXT,
                    completed_at TEXT,
                    updated_at TEXT NOT NULL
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

    def get(self, user_id: str) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM user_profiles WHERE user_id = ?", (user_id,)).fetchone()
        if row is None:
            return {"user_id": user_id, "role": None, "sector": None, "material": None,
                    "timezone": None, "completed_at": None}
        return dict(row)

    def timezone(self, user_id: str) -> str | None:
        return valid_timezone(self.get(user_id).get("timezone"))

    def set_timezone(self, user_id: str, name: str | None) -> None:
        tz = valid_timezone(name)
        if tz is None:
            raise ProfileError("Unknown time zone.")
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO user_profiles (user_id, timezone, updated_at) VALUES (?, ?, ?)"
                " ON CONFLICT(user_id) DO UPDATE SET timezone = excluded.timezone,"
                " updated_at = excluded.updated_at",
                (user_id, tz, _now()),
            )

    def complete_survey(self, user_id: str, answers: dict[str, Any]) -> dict[str, Any]:
        """Record all three answers at once; each must be a known option code."""
        clean: dict[str, str] = {}
        for field, options in SURVEY_FIELDS.items():
            value = str(answers.get(field) or "").strip()
            if value not in options:
                raise ProfileError(f"{field} must be one of {list(options)}.")
            clean[field] = value
        now = _now()
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO user_profiles (user_id, role, sector, material, completed_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?)"
                " ON CONFLICT(user_id) DO UPDATE SET role = excluded.role, sector = excluded.sector,"
                " material = excluded.material,"
                " completed_at = COALESCE(user_profiles.completed_at, excluded.completed_at),"
                " updated_at = excluded.updated_at",
                (user_id, clean["role"], clean["sector"], clean["material"], now, now),
            )
        return self.get(user_id)

    def rows(self) -> list[dict[str, Any]]:
        """Completed surveys joined with the account email and sign-up time."""
        with self._connect() as conn:
            has_users = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'users'"
            ).fetchone()
            if has_users:
                query = (
                    "SELECT p.user_id, u.email, u.created_at AS signed_up_at, p.role, p.sector,"
                    " p.material, p.timezone, p.completed_at FROM user_profiles p"
                    " LEFT JOIN users u ON u.user_id = p.user_id"
                    " WHERE p.completed_at IS NOT NULL ORDER BY p.completed_at"
                )
            else:
                query = (
                    "SELECT user_id, NULL AS email, NULL AS signed_up_at, role, sector, material,"
                    " timezone, completed_at FROM user_profiles"
                    " WHERE completed_at IS NOT NULL ORDER BY completed_at"
                )
            return [dict(r) for r in conn.execute(query).fetchall()]


# ----------------------------------------------------------------------
# Admin CLI
# ----------------------------------------------------------------------


def _print_stats(rows: list[dict[str, Any]]) -> None:
    print(f"Completed surveys: {len(rows)}")
    for field in SURVEY_FIELDS:
        counts: dict[str, int] = {}
        for row in rows:
            key = row.get(field) or "-"
            counts[key] = counts.get(key, 0) + 1
        print(f"\n{field}")
        for key, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
            share = 100.0 * n / len(rows) if rows else 0.0
            print(f"  {key:<22} {n:>5}  {share:5.1f}%")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m backend.profiles")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("stats", help="Answer counts per survey question.")
    ex = sub.add_parser("export", help="Write completed surveys as CSV.")
    ex.add_argument("--out", help="CSV path (default: stdout).")
    args = parser.parse_args(argv)

    rows = ProfileStore().rows()
    if args.cmd == "stats":
        _print_stats(rows)
        return 0
    fields = ["user_id", "email", "signed_up_at", "role", "sector", "material", "timezone", "completed_at"]
    handle = open(args.out, "w", newline="", encoding="utf-8") if args.out else sys.stdout
    try:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(neutralize_csv_rows(rows))
    finally:
        if args.out:
            handle.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
