"""Phase-4 stateful persistence contract (PR-27).

Authenticated production mode is *stateful*: user records, settings,
presets, project workspaces, and autosave journals all resolve to local
storage under the configured application home. That architecture supports
exactly **one** application replica — a single process on a single host
with a genuinely durable filesystem. It does not support horizontally
scaled or active-active deployments: two replicas sharing nothing would
split user state, and two replicas sharing a filesystem would race on
SQLite and journal files.

This module enforces the deployable half of that contract at startup:

- ``MATERIALSCOPE_HOME`` (or legacy ``THERMOANALYZER_HOME``) must be set
  explicitly — the operator must point at a mounted volume, never rely on
  the ``~/.materialscope`` fallback or a directory baked into a container
  image (a Dockerfile ``mkdir`` produces ephemeral image storage, not a
  persistent volume).
- The resolved root must be an absolute, writable path; a lightweight
  create/write/read/delete probe proves it before the app serves traffic.
  ``MATERIALSCOPE_JOURNAL_DIR``, when set, is probed the same way so
  journals cannot silently land on ephemeral storage.
- Runtimes known to provide no durable local disk (Vercel's container
  service, detected via its injected ``VERCEL`` env var) are rejected
  outright for authenticated production.
- A non-blocking advisory lock on ``<root>/.ms-instance.lock`` is held for
  the process lifetime: a second replica pointed at the same filesystem
  fails fast instead of silently racing the stores.

Local and test runs are unaffected: the check only applies to production
configurations with authentication enabled.
"""

from __future__ import annotations

import logging
import os
import secrets
from pathlib import Path

logger = logging.getLogger(__name__)

ENV_HOME = "MATERIALSCOPE_HOME"
ENV_HOME_LEGACY = "THERMOANALYZER_HOME"
ENV_JOURNAL_DIR = "MATERIALSCOPE_JOURNAL_DIR"

_PROBE_NAME = ".ms-write-probe"
_INSTANCE_LOCK = ".ms-instance.lock"

# File descriptors held for the process lifetime so the advisory locks are
# never released by GC. One entry per locked root.
_INSTANCE_LOCK_FDS: list[int] = []


def configured_storage_root(env: dict[str, str] | None = None) -> Path | None:
    """The explicitly configured persistence root, or ``None`` if unset."""
    e = os.environ if env is None else env
    raw = (e.get(ENV_HOME) or e.get(ENV_HOME_LEGACY) or "").strip()
    return Path(raw) if raw else None


def _check_supported_platform(env: dict[str, str]) -> None:
    if (env.get("VERCEL") or "").strip():
        raise RuntimeError(
            "Vercel's container runtime is not a supported stateful "
            "authenticated deployment for Phase 4: it provides no durable "
            "local-disk contract, so users, settings, presets, workspaces, "
            "and journals would be lost on every redeploy. Deploy to a host "
            "with a mounted volume at MATERIALSCOPE_HOME, or run the "
            "unauthenticated demo profile."
        )


def _check_root_path(root: Path, env_name: str) -> None:
    if not root.is_absolute():
        raise RuntimeError(
            f"{env_name} must be an absolute path in production "
            f"(got {root}); relative paths resolve against an unpredictable "
            "working directory."
        )
    if root == Path(root.anchor):
        raise RuntimeError(
            f"{env_name} must not be the filesystem root ({root}); "
            "configure a dedicated directory or mounted volume."
        )


def _probe_writable(root: Path, env_name: str) -> None:
    try:
        root.mkdir(parents=True, exist_ok=True)
        probe = root / f"{_PROBE_NAME}-{os.getpid()}-{secrets.token_hex(4)}"
        probe.write_text("ok", encoding="utf-8")
        if probe.read_text(encoding="utf-8") != "ok":
            raise OSError("write/read probe returned unexpected content")
        probe.unlink()
    except OSError as exc:
        raise RuntimeError(
            f"Configured persistence root {root} ({env_name}) is not "
            f"writable: {exc}. Authenticated production mode requires a "
            "mounted volume the process can write to."
        ) from exc


def _hold_instance_lock(root: Path) -> None:
    """Exclusive advisory lock so a second replica on this filesystem fails
    fast instead of silently splitting sessions and racing the stores."""
    lock_path = root / _INSTANCE_LOCK
    try:
        fd = os.open(str(lock_path), os.O_RDWR | os.O_CREAT, 0o644)
    except OSError as exc:
        raise RuntimeError(
            f"Cannot create instance lock {lock_path}: {exc}"
        ) from exc
    try:
        try:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except ImportError:  # Windows
            import msvcrt

            if os.path.getsize(lock_path) == 0:
                os.write(fd, b"\0")
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    except OSError as exc:
        os.close(fd)
        raise RuntimeError(
            f"Another MaterialScope process holds the instance lock at "
            f"{lock_path}. Phase 4 supports exactly one stateful replica; "
            "refusing to start a second one on the same persistence root."
        ) from exc
    _INSTANCE_LOCK_FDS.append(fd)


def require_durable_storage_root(env: dict[str, str] | None = None) -> Path:
    """Fail startup unless a durable, writable persistence root is configured.

    Raises RuntimeError when running on a known-ephemeral platform, when no
    root is explicitly configured, when it is not an absolute dedicated
    directory, when a write/read/delete probe fails, or when another
    replica already holds the instance lock — an authenticated production
    deployment must never boot onto storage it cannot durably write, and
    must never silently fall back to ``~/.materialscope`` or ephemeral
    image storage.
    """
    e = os.environ if env is None else env
    _check_supported_platform(e)
    root = configured_storage_root(e)
    if root is None:
        raise RuntimeError(
            f"Authenticated production mode requires a durable persistence "
            f"root: set {ENV_HOME} to a mounted volume path (not a directory "
            "inside the container image). Users, settings, presets, project "
            "workspaces, and journals all live under this root; without a "
            "durable mount every restart loses them."
        )
    _check_root_path(root, ENV_HOME)
    _probe_writable(root, ENV_HOME)

    journal_raw = (e.get(ENV_JOURNAL_DIR) or "").strip()
    if journal_raw:
        journal_root = Path(journal_raw)
        _check_root_path(journal_root, ENV_JOURNAL_DIR)
        _probe_writable(journal_root, ENV_JOURNAL_DIR)

    _hold_instance_lock(root)
    return root
