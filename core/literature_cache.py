"""Shared cache for literature metadata searches.

OpenAlex bills per API key per day, and every Literature Compare can issue
several ``/works`` searches. Search results are public bibliographic metadata,
so one cache is shared by every user of the deployment: identical queries hit
the provider once per TTL window.

- Stored in ``<MATERIALSCOPE_HOME>/literature_cache.db`` (SQLite, WAL). When no
  persistence root is configured the cache is disabled, so local runs and tests
  keep live, uncached behavior.
- ``MATERIALSCOPE_LITERATURE_CACHE_TTL_SECONDS`` sets the TTL (default 7 days);
  ``0`` disables caching.
- Only the query and request shape form the key; credentials and user identity
  never enter it.
- ``single_flight`` serializes concurrent identical queries inside this process
  so a burst of users asking the same thing costs one provider call.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

CACHE_TTL_ENV = "MATERIALSCOPE_LITERATURE_CACHE_TTL_SECONDS"
DEFAULT_TTL_SECONDS = 7 * 24 * 3600
CACHE_FILENAME = "literature_cache.db"

_flight_guard = threading.Lock()
_flight_locks: dict[str, threading.Lock] = {}


def cache_key(namespace: str, params: Mapping[str, Any]) -> str:
    """Stable key from a namespace (e.g. base URL) and request parameters."""
    payload = json.dumps({"ns": namespace, "params": dict(params)}, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class LiteratureSearchCache:
    def __init__(self, path: str | Path, *, ttl_seconds: int = DEFAULT_TTL_SECONDS) -> None:
        self.path = Path(path)
        self.ttl_seconds = int(ttl_seconds)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS search_cache ("
                " key TEXT PRIMARY KEY,"
                " payload TEXT NOT NULL,"
                " created_at REAL NOT NULL)"
            )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=10)
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def get(self, key: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload, created_at FROM search_cache WHERE key = ?", (key,)
            ).fetchone()
        if row is None or time.time() - float(row[1]) > self.ttl_seconds:
            return None
        try:
            payload = json.loads(row[0])
        except ValueError:
            return None
        return payload if isinstance(payload, dict) else None

    def put(self, key: str, payload: Mapping[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO search_cache (key, payload, created_at) VALUES (?, ?, ?)",
                (key, json.dumps(dict(payload), default=str), time.time()),
            )

    def purge_expired(self) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM search_cache WHERE created_at < ?", (time.time() - self.ttl_seconds,)
            )
            return int(cur.rowcount or 0)


@contextmanager
def single_flight(key: str) -> Iterator[None]:
    """Hold a per-key lock so concurrent identical lookups run one at a time."""
    with _flight_guard:
        lock = _flight_locks.setdefault(key, threading.Lock())
    with lock:
        yield


def _ttl_from_env() -> int:
    raw = (os.getenv(CACHE_TTL_ENV) or "").strip()
    if not raw:
        return DEFAULT_TTL_SECONDS
    try:
        return max(0, int(raw))
    except ValueError:
        return DEFAULT_TTL_SECONDS


def default_literature_cache() -> LiteratureSearchCache | None:
    """The deployment-wide cache, or ``None`` when caching is not configured."""
    root = (os.getenv("MATERIALSCOPE_HOME") or os.getenv("THERMOANALYZER_HOME") or "").strip()
    ttl = _ttl_from_env()
    if not root or ttl <= 0:
        return None
    try:
        return LiteratureSearchCache(Path(root) / CACHE_FILENAME, ttl_seconds=ttl)
    except (OSError, sqlite3.Error):
        return None
