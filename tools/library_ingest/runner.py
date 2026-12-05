"""Checkpointed ingest loop shared by provider CLIs."""

from __future__ import annotations

import gc
import itertools
import json
import multiprocessing
import shutil
import signal
import warnings
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any

from .common import (
    ChunkedPackageEmitter,
    default_ingest_job_state,
    load_ingest_job_state,
    provider_output_root,
    save_ingest_job_state,
    utcnow_iso,
)
from .providers import provider_metadata

NormalizeFn = Callable[[dict[str, Any]], tuple[str, dict[str, Any]]]
RecordIdFn = Callable[[dict[str, Any]], str]

MAX_SAMPLED_FAILURES = 20

_worker_normalize: NormalizeFn | None = None
_worker_timeout: int = 0


class RecordTimeoutError(RuntimeError):
    pass


def _raise_timeout(_signum: int, _frame: Any) -> None:
    raise RecordTimeoutError("record exceeded the per-record time limit")


def _init_worker(normalize: NormalizeFn, timeout_seconds: int) -> None:
    global _worker_normalize, _worker_timeout
    # pymatgen warns on almost every COD CIF (occupancy rounding, missing
    # symmetry tags); the warnings would drown the progress log.
    warnings.simplefilter("ignore")
    _worker_normalize = normalize
    _worker_timeout = int(timeout_seconds)
    if _worker_timeout > 0 and hasattr(signal, "SIGALRM"):
        signal.signal(signal.SIGALRM, _raise_timeout)


def _normalize_one(record: dict[str, Any]) -> tuple[bool, str, Any]:
    """Run the configured normalizer on one record; never raises."""
    use_alarm = _worker_timeout > 0 and hasattr(signal, "SIGALRM")
    try:
        if use_alarm:
            signal.alarm(_worker_timeout)
        assert _worker_normalize is not None
        analysis_type, entry = _worker_normalize(record)
        return True, str(analysis_type).upper(), entry
    except Exception as exc:  # noqa: BLE001 - every failure is recorded, never fatal
        return False, type(exc).__name__, str(exc)[:500]
    finally:
        if use_alarm:
            signal.alarm(0)


def _results(
    records: Iterable[dict[str, Any]],
    *,
    normalize: NormalizeFn,
    workers: int,
    timeout_seconds: int,
) -> Iterator[tuple[dict[str, Any], tuple[bool, str, Any]]]:
    if workers <= 1:
        _init_worker(normalize, timeout_seconds)
        for record in records:
            yield record, _normalize_one(record)
        return
    # Pool.imap reads its input eagerly, so records are fed in bounded batches
    # to keep large streamed sources (the COD archive) out of memory. imap
    # keeps input order, so chunk ids stay deterministic across runs.
    iterator = iter(records)
    batch_size = max(workers * 64, 256)
    # Forked workers share the parent's heap copy-on-write; the cyclic GC writing to
    # object headers would otherwise copy the whole heap into every worker.
    gc.collect()
    gc.freeze()
    try:
        with multiprocessing.get_context("fork" if hasattr(signal, "SIGALRM") else "spawn").Pool(
            processes=workers,
            initializer=_init_worker,
            initargs=(normalize, timeout_seconds),
            maxtasksperchild=2000,
        ) as pool:
            while batch := list(itertools.islice(iterator, batch_size)):
                yield from zip(batch, pool.imap(_normalize_one, batch, chunksize=4), strict=True)
    finally:
        gc.unfreeze()


def run_ingest_job(
    *,
    provider_id: str,
    records: Iterable[dict[str, Any]],
    normalize: NormalizeFn,
    record_id: RecordIdFn,
    output_root: str | Path,
    generated_at: str,
    provider_dataset_version: str,
    chunk_size: int,
    resume: bool = False,
    job_state_root: str | Path | None = None,
    checkpoint_every: int = 1,
    workers: int = 1,
    timeout_seconds: int = 0,
    progress_every: int = 0,
) -> dict[str, Any]:
    """Normalize records into chunked packages, checkpointing as it goes.

    ``records`` must arrive in a stable order so ``--resume`` can skip the
    first ``cursor`` records. ``normalize`` returns ``(analysis_type, entry)``;
    any exception it raises, or a record running past ``timeout_seconds``
    (POSIX only), is counted as a failure. Every failure is appended to
    ``failures.jsonl`` next to the job state so counts can be audited.
    With ``workers > 1`` normalization runs in a process pool and
    ``normalize`` must be picklable (a module-level function or a
    ``functools.partial`` of one).
    """
    provider = provider_metadata(provider_id)
    provider_root = provider_output_root(output_root, provider_id)
    state_path, state = load_ingest_job_state(
        provider_id,
        provider_dataset_version,
        job_state_root=job_state_root,
    )
    failures_path = state_path.with_suffix(".failures.jsonl")
    if not resume:
        shutil.rmtree(provider_root, ignore_errors=True)
        provider_root = provider_output_root(output_root, provider_id)
        state = default_ingest_job_state(provider_id, provider_dataset_version)
        failures_path.unlink(missing_ok=True)
    emitters: dict[str, ChunkedPackageEmitter] = {}

    def emitter_for(analysis_type: str) -> ChunkedPackageEmitter:
        token = str(analysis_type or "").upper()
        emitter = emitters.get(token)
        if emitter is None:
            emitter = ChunkedPackageEmitter(
                output_root=provider_root,
                package_prefix=f"{provider_id}_{token.lower()}",
                analysis_type=token,
                provider_name=str(provider.get("provider_name") or provider_id),
                source_url=str(provider.get("source_url") or ""),
                license_name=str(provider.get("license_name") or ""),
                license_text=str(provider.get("license_text") or ""),
                attribution=str(provider.get("attribution") or ""),
                priority=int(provider.get("priority") or 0),
                generated_at=generated_at,
                provider_dataset_version=provider_dataset_version,
                chunk_size=int(chunk_size),
                next_chunk_index=int((state.get("next_chunk_index_by_analysis_type") or {}).get(token) or 1),
                initial_buffer=list((state.get("pending_entries_by_analysis_type") or {}).get(token) or []),
            )
            emitters[token] = emitter
        return emitter

    def remember_emitter(analysis_type: str, emitter: ChunkedPackageEmitter) -> None:
        state.setdefault("pending_entries_by_analysis_type", {})[analysis_type] = [dict(item) for item in emitter.buffer]
        state.setdefault("next_chunk_index_by_analysis_type", {})[analysis_type] = emitter.next_chunk_index

    start = int(state.get("cursor") or 0)
    remaining = itertools.islice(iter(records), start, None)
    failures_path.parent.mkdir(parents=True, exist_ok=True)
    with failures_path.open("a", encoding="utf-8") as failures_log:
        for index, (record, (ok, analysis_type, payload)) in enumerate(
            _results(remaining, normalize=normalize, workers=int(workers), timeout_seconds=int(timeout_seconds)),
            start=start,
        ):
            if ok:
                emitter = emitter_for(analysis_type)
                emitted_ids = [package_id for package_id in emitter.append(payload) if package_id]
                if emitted_ids:
                    state["emitted_package_ids"] = [*state.get("emitted_package_ids", []), *emitted_ids]
                state["processed_count"] = int(state.get("processed_count") or 0) + 1
                state["last_successful_ingest_at"] = utcnow_iso()
                remember_emitter(analysis_type, emitter)
            else:
                failure = {"cursor": index, "source_id": record_id(record), "error": analysis_type, "message": payload}
                failures_log.write(json.dumps(failure, ensure_ascii=False) + "\n")
                state["failed_count"] = int(state.get("failed_count") or 0) + 1
                sampled = list(state.get("sampled_failures") or [])
                if len(sampled) < MAX_SAMPLED_FAILURES:
                    sampled.append({"cursor": index, "source_id": failure["source_id"], "message": f"{analysis_type}: {payload}"})
                state["sampled_failures"] = sampled
            state["cursor"] = index + 1
            if (index + 1) % max(int(checkpoint_every), 1) == 0:
                failures_log.flush()
                save_ingest_job_state(state_path, state)
            if progress_every and (index + 1) % progress_every == 0:
                print(
                    f"[{provider_id}] {utcnow_iso()} cursor={index + 1} ok={state['processed_count']} failed={state['failed_count']}",
                    flush=True,
                )

    for analysis_type, emitter in emitters.items():
        emitted_ids = [package_id for package_id in emitter.close() if package_id]
        if emitted_ids:
            state["emitted_package_ids"] = [*state.get("emitted_package_ids", []), *emitted_ids]
        remember_emitter(analysis_type, emitter)

    state["completed"] = True
    state["completed_at"] = utcnow_iso()
    save_ingest_job_state(state_path, state)
    return {
        "provider": provider_id,
        "package_ids": state.get("emitted_package_ids", []),
        "processed_count": int(state.get("processed_count") or 0),
        "failed_count": int(state.get("failed_count") or 0),
        "sampled_failures": list(state.get("sampled_failures") or []),
        "state_path": str(state_path),
        "failures_path": str(failures_path),
    }
