"""In-memory project state store for tranche-1 backend routes.

PR-14 store hygiene:

- **Copy-on-read / copy-on-write**: ``get`` and ``set`` hand out and store
  deep copies, so a caller mutating nested state without ``set()`` can no
  longer silently corrupt the shared store.
- **Per-project locks**: each project id gets its own lock, so concurrent
  requests for *different* projects do not serialize on one global mutex.
  ``transaction`` holds that lock across a caller's read-modify-write so a
  slow request cannot overwrite a result another request saved meanwhile.
- **Disk autosave journal**: when a journal directory is configured, every
  successful ``set``/``put`` atomically snapshots the full state
  (``<project_id>.msjournal``, JSON) so a crash or restart can restore
  workspaces losslessly — including live ``ThermalDataset`` objects that
  the ``.axisbench`` project archive format cannot round-trip.  ``get``/``set``
  lazily restore from the journal when memory has no entry.
"""

from __future__ import annotations

import copy
import json
import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
import os
import pickle
import tempfile
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_JOURNAL_SUFFIX = ".msjournal"


def _default_journal_dir() -> Path | None:
    """Resolve the autosave journal directory from the environment.

    Explicit override: ``MATERIALSCOPE_JOURNAL_DIR``.  Otherwise the app
    home (``MATERIALSCOPE_HOME`` / legacy ``THERMOANALYZER_HOME``) gets a
    ``journal/`` subfolder.  With no configured home we do not guess a
    location — autosave simply stays off (keeps bare ``ProjectStore()``
    instances, e.g. in tests, hermetic).
    """
    explicit = (os.getenv("MATERIALSCOPE_JOURNAL_DIR") or "").strip()
    if explicit:
        return Path(explicit)
    root = (os.getenv("MATERIALSCOPE_HOME") or "").strip() or (
        os.getenv("THERMOANALYZER_HOME") or ""
    ).strip()
    if root:
        return Path(root) / "journal"
    return None


class ProjectStore:
    """Thread-safe project state store with copy-on-read and autosave journal.

    Parameters
    ----------
    journal_dir:
        Directory for autosave snapshots.  ``None`` resolves
        ``MATERIALSCOPE_JOURNAL_DIR`` then ``<MATERIALSCOPE_HOME>/journal``.
    autosave:
        ``True`` forces the journal on (requires a resolvable directory),
        ``False`` disables it, ``None`` (default) enables it only when a
        directory is configured.
    """

    def __init__(
        self,
        journal_dir: str | Path | None = None,
        autosave: bool | None = None,
    ) -> None:
        self._locks_guard = threading.Lock()
        self._locks: dict[str, threading.RLock] = {}
        self._projects: dict[str, dict[str, Any]] = {}
        # PR-27: every project is owned. ``_owners`` maps project_id -> owner
        # id; get/set/put resolve the caller's owner from the request
        # principal ContextVar (``backend.ownership.request_owner_id``) unless
        # an explicit owner_id is passed. Cross-owner access is
        # indistinguishable from a missing project.
        self._owners: dict[str, str] = {}
        self._created: dict[str, float] = {}
        # Legacy pickle journals are only accepted when they predate this
        # process; anything written after it must already be JSON.
        self._started_at = time.time()
        # Optional hook called with the project id before every ``set``; raises
        # to refuse the write.
        self.write_guard: Callable[[str], None] | None = None

        resolved = Path(journal_dir) if journal_dir else _default_journal_dir()
        self._journal_dir: Path | None = resolved if autosave is not False else None
        if autosave is True and self._journal_dir is None:
            raise ValueError(
                "autosave=True requires a journal directory "
                "(journal_dir, MATERIALSCOPE_JOURNAL_DIR, or MATERIALSCOPE_HOME)."
            )
        if self._journal_dir is not None:
            try:
                self._journal_dir.mkdir(parents=True, exist_ok=True)
                # Keep current and legacy journals private to the service account.
                os.chmod(self._journal_dir, 0o700)
            except OSError as exc:
                logger.warning("Autosave journal disabled: cannot create %s (%s)", self._journal_dir, exc)
                self._journal_dir = None

    # ------------------------------------------------------------------
    # Locking
    # ------------------------------------------------------------------

    def _lock_for(self, project_id: str) -> threading.RLock:
        with self._locks_guard:
            lock = self._locks.get(project_id)
            if lock is None:
                lock = threading.RLock()
                self._locks[project_id] = lock
            return lock

    @contextmanager
    def transaction(self, project_id: str) -> Iterator[None]:
        """Hold the project's lock across ``get`` -> modify -> ``set``.

        ``get`` and ``set`` each lock on their own, so without this a
        request that read the state, worked on its copy and wrote it back
        silently discarded anything saved in between (for example a new
        analysis result lost to a slower figure registration). The lock is
        re-entrant, so ``get``/``set`` inside the block work as usual.
        """
        with self._lock_for(str(project_id)):
            yield

    # ------------------------------------------------------------------
    # Ownership
    # ------------------------------------------------------------------

    @staticmethod
    def _resolve_owner(owner_id: str | None) -> str:
        if owner_id:
            return str(owner_id)
        from backend.ownership import request_owner_id

        return request_owner_id()

    def _owned(self, project_id: str, owner_id: str) -> bool:
        """True iff ``project_id`` is accessible to ``owner_id``.

        Projects created before tenancy (no recorded owner) belong to the
        local namespace so legacy state keeps working for the local user.
        """
        from backend.ownership import LOCAL_OWNER_ID

        return self._owners.get(project_id, LOCAL_OWNER_ID) == owner_id

    @staticmethod
    def _accessible_owners(owner_id: str | None) -> list[str]:
        """Namespaces the caller may reach: an explicit owner only reaches
        itself; a request-resolved caller also reaches its lab workspace."""
        if owner_id:
            return [str(owner_id)]
        from backend.ownership import request_accessible_owner_ids

        return request_accessible_owner_ids()

    def _locate(self, project_id: str, owners: list[str]) -> str | None:
        """Owner namespace holding ``project_id`` among ``owners`` (restoring
        from the journal when needed), or ``None`` if none of them owns it."""
        for owner in owners:
            self._restore_if_needed(project_id, owner)
            if project_id in self._projects and self._owned(project_id, owner):
                return owner
        return None

    # ------------------------------------------------------------------
    # Journal I/O
    # ------------------------------------------------------------------

    @property
    def journal_enabled(self) -> bool:
        return self._journal_dir is not None

    @staticmethod
    def _safe_segment(value: str) -> str:
        return "".join(c for c in value if c.isalnum() or c in "-_") or "_"

    def journal_path(self, project_id: str, owner_id: str | None = None) -> Path | None:
        if self._journal_dir is None:
            return None
        owner = self._resolve_owner(owner_id)
        safe = self._safe_segment(project_id)
        from backend.ownership import LOCAL_OWNER_ID

        if owner == LOCAL_OWNER_ID:
            # The local namespace keeps the pre-tenancy flat layout so
            # existing journals and hygiene tooling keep working unchanged.
            return self._journal_dir / f"{safe}{_JOURNAL_SUFFIX}"
        return (
            self._journal_dir / self._safe_segment(owner) / f"{safe}{_JOURNAL_SUFFIX}"
        )

    def _write_journal(self, project_id: str, state: dict[str, Any], owner_id: str) -> bool:
        path = self.journal_path(project_id, owner_id)
        if path is None:
            return True
        from backend.journal_codec import JOURNAL_FORMAT, JOURNAL_VERSION, encode_state

        payload = {
            "journal_format": JOURNAL_FORMAT,
            "journal_version": JOURNAL_VERSION,
            "project_id": project_id,
            "owner_id": owner_id,
            "saved_at_utc": datetime.now(timezone.utc).isoformat(),
        }
        tmp_name = None
        try:
            payload["state"] = encode_state(state)
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp_fd, tmp_name = tempfile.mkstemp(
                dir=str(path.parent), prefix=path.name + ".", suffix=".tmp"
            )
            with os.fdopen(tmp_fd, "w", encoding="utf-8") as tmp_file:
                json.dump(payload, tmp_file, ensure_ascii=False, separators=(",", ":"))
            os.replace(tmp_name, path)
            return True
        except Exception as exc:  # autosave is best-effort, never fatal
            logger.warning("Autosave journal write failed for %s: %s", project_id, exc)
            try:
                if tmp_name is not None:
                    os.unlink(tmp_name)
            except OSError:
                pass
            return False

    def _decode_json_journal(self, raw: bytes, path: Path) -> tuple[dict[str, Any], dict[str, Any]] | None:
        from backend.journal_codec import (
            JOURNAL_FORMAT,
            JOURNAL_VERSION,
            JournalCodecError,
            decode_state,
        )

        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            logger.warning("Autosave journal %s is not valid JSON: %s", path, exc)
            return None
        if not isinstance(payload, dict) or payload.get("journal_format") != JOURNAL_FORMAT:
            logger.warning("Autosave journal %s has an unknown format; ignored.", path)
            return None
        try:
            version = int(payload.get("journal_version") or 0)
        except (TypeError, ValueError):
            version = 0
        if version > JOURNAL_VERSION:
            logger.warning(
                "Autosave journal %s is version %s; this build reads up to %s.",
                path,
                version,
                JOURNAL_VERSION,
            )
            return None
        try:
            state = decode_state(payload.get("state"), journal_version=version)
        except (JournalCodecError, ValueError, TypeError, AttributeError) as exc:
            logger.warning("Autosave journal %s could not be decoded: %s", path, exc)
            return None
        return payload, state

    def _decode_legacy_journal(
        self, raw: bytes, path: Path
    ) -> tuple[dict[str, Any], dict[str, Any]] | None:
        """Read a pickle journal written before the JSON format.

        Only a file that predates this process is accepted: one written later
        would be an injection attempt, which is exactly the primitive the JSON
        format removes. An accepted legacy file is rewritten as JSON before it
        is returned, so pickle is read at most once per project after upgrade.
        """
        try:
            modified = path.stat().st_mtime
        except OSError as exc:
            logger.warning("Autosave journal %s cannot be stat'ed: %s", path, exc)
            return None
        if modified >= self._started_at:
            logger.warning(
                "Autosave journal %s is a pickle written after this process started; ignored.",
                path,
            )
            return None
        try:
            payload = pickle.loads(raw)
        except Exception as exc:
            logger.warning("Autosave journal unreadable for %s: %s", path, exc)
            return None
        if not isinstance(payload, dict):
            return None
        state = payload.get("state")
        if not isinstance(state, dict):
            return None
        return payload, state

    def _read_journal(self, project_id: str, owner_id: str) -> dict[str, Any] | None:
        path = self.journal_path(project_id, owner_id)
        if path is None or not path.exists():
            return None
        from backend.ownership import LOCAL_OWNER_ID

        # A symlink in the journal directory would redirect the read to a file
        # we did not write. Nothing legitimate creates one.
        if path.is_symlink():
            logger.warning("Autosave journal %s is a symlink; ignored.", path)
            return None

        try:
            raw = path.read_bytes()
        except OSError as exc:
            logger.warning("Autosave journal %s cannot be read: %s", path, exc)
            return None

        legacy = not raw.lstrip().startswith(b"{")
        decoded = (
            self._decode_legacy_journal(raw, path)
            if legacy
            else self._decode_json_journal(raw, path)
        )
        if decoded is None:
            return None
        payload, state = decoded

        if payload.get("project_id") != project_id:
            logger.warning("Autosave journal %s does not match project %s; ignored.", path, project_id)
            return None
        recorded_owner = payload.get("owner_id")
        if (
            owner_id != LOCAL_OWNER_ID
            and isinstance(recorded_owner, str)
            and recorded_owner != owner_id
        ):
            # Non-local journals always record their owner; a mismatch means
            # the file does not belong to this caller. Legacy flat journals
            # (no owner field) predate tenancy and belong to the local
            # namespace by construction.
            logger.warning("Autosave journal %s owner mismatch; ignored.", path)
            return None
        if legacy:
            logger.info("Migrating autosave journal %s from pickle to JSON.", path)
            self._write_journal(project_id, state, owner_id)
        return state

    def _restore_if_needed(self, project_id: str, owner_id: str) -> None:
        """Lazily hydrate a project from its journal after a restart."""
        if project_id in self._projects:
            return
        state = self._read_journal(project_id, owner_id)
        if state is not None:
            self._projects[project_id] = state
            self._owners[project_id] = owner_id
            logger.info("Restored project %s from autosave journal.", project_id)

    # ------------------------------------------------------------------
    # Public API (same contract as before, now with copy semantics)
    # ------------------------------------------------------------------

    def put(self, project_state: dict[str, Any], *, owner_id: str | None = None) -> str:
        project_id = uuid.uuid4().hex
        owner = self._resolve_owner(owner_id)
        with self._lock_for(project_id):
            self._projects[project_id] = copy.deepcopy(project_state)
            self._owners[project_id] = owner
            self._created[project_id] = time.time()
            self._write_journal(project_id, self._projects[project_id], owner)
        return project_id

    def get(self, project_id: str, *, owner_id: str | None = None) -> dict[str, Any] | None:
        owners = self._accessible_owners(owner_id)
        with self._lock_for(project_id):
            if self._locate(project_id, owners) is None:
                return None
            state = self._projects.get(project_id)
            return copy.deepcopy(state) if state is not None else None

    def set(
        self,
        project_id: str,
        project_state: dict[str, Any],
        *,
        owner_id: str | None = None,
    ) -> bool:
        owners = self._accessible_owners(owner_id)
        with self._lock_for(project_id):
            owner = self._locate(project_id, owners)
            if owner is None:
                return False
            if self.write_guard is not None:
                self.write_guard(project_id)
            self._projects[project_id] = copy.deepcopy(project_state)
            self._write_journal(project_id, self._projects[project_id], owner)
            return True

    def discard(self, project_id: str, *, owner_id: str | None = None) -> bool:
        """Remove a project owned by the caller (rollback/failed-load cleanup)."""
        owners = self._accessible_owners(owner_id)
        with self._lock_for(project_id):
            owner = self._locate(project_id, owners)
            if owner is None:
                return False
            self._projects.pop(project_id, None)
            self._owners.pop(project_id, None)
            path = self.journal_path(project_id, owner)
            if path is not None and path.exists():
                try:
                    path.unlink()
                except OSError:
                    pass
            return True

    # ------------------------------------------------------------------
    # Plans: project retention and lab sharing (Phase 5)
    # ------------------------------------------------------------------

    def owner_of(self, project_id: str, *, owner_id: str | None = None) -> str | None:
        """Namespace that owns ``project_id`` if the caller can reach it."""
        with self._lock_for(project_id):
            return self._locate(project_id, self._accessible_owners(owner_id))

    def project_ids_for(self, owner_id: str) -> list[str]:
        """Projects in one namespace, newest first (memory plus journal)."""
        stamps: dict[str, float] = {}
        for project_id, owner in list(self._owners.items()):
            if owner == owner_id:
                stamps[project_id] = self._created.get(project_id, 0.0)
        if self._journal_dir is not None:
            from backend.ownership import LOCAL_OWNER_ID

            folder = (
                self._journal_dir
                if owner_id == LOCAL_OWNER_ID
                else self._journal_dir / self._safe_segment(owner_id)
            )
            if folder.is_dir():
                for path in folder.glob(f"*{_JOURNAL_SUFFIX}"):
                    project_id = path.name[: -len(_JOURNAL_SUFFIX)]
                    known_owner = self._owners.get(project_id)
                    if known_owner not in (None, owner_id):
                        continue
                    try:
                        stamps.setdefault(project_id, path.stat().st_mtime)
                    except OSError:
                        continue
        return sorted(stamps, key=lambda pid: stamps[pid], reverse=True)

    def transfer(self, project_id: str, new_owner_id: str, *, owner_id: str | None = None) -> bool:
        """Move a project the caller can reach into another namespace
        (for example into a lab workspace), journal included."""
        with self._lock_for(project_id):
            current = self._locate(project_id, self._accessible_owners(owner_id))
            if current is None:
                return False
            if current == new_owner_id:
                return True
            old_path = self.journal_path(project_id, current)
            # Never discard the last recoverable copy if the new snapshot fails.
            if not self._write_journal(project_id, self._projects[project_id], new_owner_id):
                return False
            self._owners[project_id] = new_owner_id
            if old_path is not None and old_path.exists():
                try:
                    old_path.unlink()
                except OSError:
                    pass
            return True
