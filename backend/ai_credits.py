"""LLM usage ledger for optional self-hosted monthly budget caps.

Every LLM call is recorded with its token usage and estimated provider cost
so self-hosted deployments can enforce ``MATERIALSCOPE_LLM_MONTHLY_BUDGET_USD``.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from backend.llm import LLMResult
from utils.license_manager import get_storage_dir

LEDGER_DB_FILE = "materialscope_users.db"


def _period(now: datetime | None = None) -> str:
    return (now or datetime.now(UTC)).strftime("%Y-%m")


class CreditLedger:
    _lock = threading.Lock()

    def __init__(self, db_path: str | Path | None = None) -> None:
        if db_path is None:
            root = get_storage_dir()
            root.mkdir(parents=True, exist_ok=True)
            db_path = root / LEDGER_DB_FILE
        self._path = Path(db_path)
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS ai_credit_ledger (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    period TEXT NOT NULL,
                    purpose TEXT NOT NULL,
                    model TEXT NOT NULL,
                    input_tokens INTEGER NOT NULL,
                    output_tokens INTEGER NOT NULL,
                    cache_write_tokens INTEGER NOT NULL,
                    cache_read_tokens INTEGER NOT NULL,
                    usd REAL NOT NULL,
                    request_id TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS ai_credit_ledger_account ON ai_credit_ledger(account_id, period);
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

    def spent_usd(self, account_id: str, *, now: datetime | None = None) -> float:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(usd), 0) AS s FROM ai_credit_ledger WHERE account_id = ? AND period = ?",
                (account_id, _period(now)),
            ).fetchone()
        return round(float(row["s"]), 6)

    def org_spent_usd(self, *, now: datetime | None = None) -> float:
        """Spend across every account this month (organisation budget cap)."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(usd), 0) AS s FROM ai_credit_ledger WHERE period = ?", (_period(now),)
            ).fetchone()
        return round(float(row["s"]), 6)

    def record(self, *, account_id: str, user_id: str, purpose: str, result: LLMResult) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO ai_credit_ledger (account_id, user_id, period, purpose, model, input_tokens,"
                " output_tokens, cache_write_tokens, cache_read_tokens, usd, request_id, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    account_id,
                    user_id,
                    _period(),
                    purpose,
                    result.model,
                    result.usage.input_tokens,
                    result.usage.output_tokens,
                    result.usage.cache_write_tokens,
                    result.usage.cache_read_tokens,
                    result.cost_usd,
                    result.request_id,
                    datetime.now(UTC).isoformat(timespec="seconds"),
                ),
            )

    def recent(self, account_id: str, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT user_id, purpose, model, input_tokens, output_tokens, usd, created_at"
                " FROM ai_credit_ledger WHERE account_id = ? ORDER BY id DESC LIMIT ?",
                (account_id, int(limit)),
            ).fetchall()
        return [dict(r) for r in rows]


def credit_account(plan_state: dict[str, Any], user_id: str) -> str:
    """Lab members share the lab's usage bucket; everyone else has their own."""
    lab = plan_state.get("lab")
    if lab:
        return lab["lab_id"]
    return user_id


def credit_summary(plan_state: dict[str, Any], user_id: str) -> dict[str, Any]:
    account = credit_account(plan_state, user_id)
    spent = CreditLedger().spent_usd(account)
    return {
        "account_id": account,
        "spent_usd": round(spent, 4),
    }
