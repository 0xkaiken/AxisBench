"""Hosted cloud-library catalog helpers for server-side search and coverage."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from core.path_env import library_filesystem_env_looks_like_windows_leak

LIBRARY_ENV_HOSTED_ROOT = "MATERIALSCOPE_LIBRARY_HOSTED_ROOT"
LIBRARY_ENV_HOSTED_ROOT_LEGACY = "THERMOANALYZER_LIBRARY_HOSTED_ROOT"
PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_HOSTED_ROOT = PROJECT_ROOT / "build" / "reference_library_hosted"
HOSTED_MANIFEST_FILE = "manifest.json"
HOSTED_SCHEMA_VERSION = 1
_FRESH_THRESHOLD = timedelta(days=14)
_AGING_THRESHOLD = timedelta(days=45)
_LOCAL_NORMALIZED_ROOT_NAMES = ("reference_library_ingest_live", "reference_library_ingest")
_XRD_SEED_COVERAGE_THRESHOLD = 12
HOSTED_ARTIFACT_FORMAT = 2
_ARRAY_DIR = "arrays"
_SPECTRAL_ARRAYS = ("axis", "signal")
_XRD_ARRAYS = ("position", "intensity", "d_spacing")
LIBRARY_ENV_INDEX_CACHE = "MATERIALSCOPE_LIBRARY_INDEX_CACHE"
# Bump when the on-disk index layout changes so old cache directories are rebuilt.
_INDEX_CACHE_LAYOUT = 1
_INDEX_CACHE_COMPLETE = "complete.json"
_SPILL_CHUNK = 4_000_000

logger = logging.getLogger(__name__)


def utcnow_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def demo_references_allowed() -> bool:
    """Whether bundled demo references may stand in for an empty hosted catalog.

    Never in production (``MATERIALSCOPE_ENV=production``): a user must not get
    "matched" results from placeholder spectra. ``MATERIALSCOPE_LIBRARY_ALLOW_DEMO``
    overrides either way.
    """
    override = os.getenv("MATERIALSCOPE_LIBRARY_ALLOW_DEMO", "").strip().lower()
    if override:
        return override in {"1", "true", "yes", "on"}
    return os.getenv("MATERIALSCOPE_ENV", "").strip().lower() not in {"prod", "production"}


def resolve_hosted_root(root: str | Path | None = None) -> Path:
    configured = str(
        root
        or os.getenv(LIBRARY_ENV_HOSTED_ROOT, "")
        or os.getenv(LIBRARY_ENV_HOSTED_ROOT_LEGACY, "")
    ).strip()
    if configured and library_filesystem_env_looks_like_windows_leak(configured):
        logger.warning(
            "Ignoring %s / %s hosted root %r on this platform; using default %s.",
            LIBRARY_ENV_HOSTED_ROOT,
            LIBRARY_ENV_HOSTED_ROOT_LEGACY,
            configured,
            DEFAULT_HOSTED_ROOT,
        )
        configured = ""
    return Path(configured or DEFAULT_HOSTED_ROOT).resolve()


def resolve_index_cache_root() -> Path | None:
    """Writable directory for the disk-backed search indexes, or ``None`` to keep them in memory.

    The merged per-modality arrays and the XRD search layouts derived from them
    are written here once and memory-mapped, so the page cache holds them rather
    than the process heap: the kernel can drop those pages under memory pressure
    instead of killing the app. ``MATERIALSCOPE_LIBRARY_INDEX_CACHE`` overrides
    the location; ``off`` keeps everything in memory.
    """
    configured = os.getenv(LIBRARY_ENV_INDEX_CACHE, "").strip()
    if configured.lower() in {"0", "off", "false", "memory", "none"}:
        return None
    if configured:
        return Path(configured)
    from utils.license_manager import get_storage_dir

    return get_storage_dir() / "libraries" / "index-cache"


def _normalize_dataset_modality(payload: Mapping[str, Any]) -> str:
    return _normalize_modality(payload.get("modality") or payload.get("analysis_type"))


def _coerce_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


def _parse_datetime(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _normalize_modality(value: Any) -> str:
    return str(value or "").strip().upper()


def _slug(value: Any, *, default: str = "item") -> str:
    text = "".join(ch.lower() if ch.isalnum() else "_" for ch in str(value or "").strip())
    token = "_".join(part for part in text.split("_") if part)
    return token or default


def normalize_provider_id(value: Any) -> str:
    token = _slug(value, default="")
    if token in {"materialsproject", "materials_project", "mp"}:
        return "materials_project"
    if token in {"jarvis_dft", "jarvis"}:
        return "jarvis"
    return token


def _freshness_state(*, published_at: str, reference_now: datetime | None = None) -> str:
    parsed = _parse_datetime(published_at)
    if parsed is None:
        return "unknown"
    now = reference_now or datetime.now(UTC)
    age = now - parsed
    if age <= _FRESH_THRESHOLD:
        return "fresh"
    if age <= _AGING_THRESHOLD:
        return "aging"
    return "stale"


def canonical_material_key(entry: Mapping[str, Any], *, modality: str = "") -> str:
    explicit = str(entry.get("canonical_material_key") or "").strip().lower()
    if explicit:
        return explicit
    candidates = [
        entry.get("material_key"),
        entry.get("formula"),
        entry.get("formula_pretty"),
        entry.get("phase_name"),
        entry.get("candidate_name"),
        entry.get("candidate_id"),
        entry.get("source_id"),
    ]
    if modality == "XRD":
        peaks = entry.get("peaks") or []
        if isinstance(peaks, list) and peaks:
            peak_token = "|".join(
                f"{float(item.get('d_spacing') or item.get('position') or 0.0):.4f}"
                for item in peaks[:8]
                if isinstance(item, Mapping)
            )
            if peak_token:
                candidates.insert(0, peak_token)
    token = " ".join(str(item or "").strip().lower() for item in candidates if str(item or "").strip())
    return _slug(token, default="unknown_material")


def spectral_signal_hash(axis: list[float], signal: list[float]) -> str:
    pairs = zip(axis, signal)
    payload = ";".join(f"{float(x):.4f}:{float(y):.6f}" for x, y in pairs)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def xrd_peak_hash(peaks: list[Mapping[str, Any]]) -> str:
    payload = ";".join(
        f"{float(item.get('d_spacing') or item.get('position') or 0.0):.5f}:{float(item.get('intensity') or 0.0):.5f}"
        for item in peaks
        if isinstance(item, Mapping)
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _spectral_peak_summary(axis: np.ndarray, signal: np.ndarray, *, max_peaks: int = 12) -> tuple[np.ndarray, np.ndarray]:
    if axis.size == 0 or signal.size == 0 or axis.size != signal.size:
        return np.asarray([], dtype=float), np.asarray([], dtype=float)
    interior = signal[1:-1]
    if interior.size <= 0:
        ranking = np.argsort(signal)[-max_peaks:]
    else:
        peak_mask = (interior >= signal[:-2]) & (interior >= signal[2:])
        peak_indices = np.where(peak_mask)[0] + 1
        if peak_indices.size == 0:
            peak_indices = np.argsort(signal)[-max_peaks:]
        ranking = peak_indices[np.argsort(signal[peak_indices])[-max_peaks:]]
    ranking = np.asarray(sorted(set(int(index) for index in ranking.tolist())), dtype=int)
    if ranking.size > max_peaks:
        ranking = ranking[-max_peaks:]
    return axis[ranking].astype(float), signal[ranking].astype(float)


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False))
            handle.write("\n")


def _dataset_file_name(modality: str) -> str:
    return "signals.npz" if _normalize_modality(modality) in {"FTIR", "RAMAN"} else "peaks.npz"


def _count_jsonl_rows(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())


def xrd_coverage_profile(
    *,
    total_candidate_count: Any,
    provider_rows: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    total_count = max(0, _coerce_int(total_candidate_count, 0))
    provider_payload = {
        str(provider_id): max(0, _coerce_int((row or {}).get("candidate_count"), 0))
        for provider_id, row in (provider_rows or {}).items()
        if str(provider_id).strip()
    }
    provider_count = len(provider_payload)
    if total_count <= 0:
        return {
            "coverage_tier": "empty",
            "coverage_warning_code": "xrd_hosted_coverage_empty",
            "coverage_warning_message": "No hosted XRD candidates are currently published.",
            "provider_candidate_counts": provider_payload,
            "seed_coverage_only": False,
        }
    if total_count <= _XRD_SEED_COVERAGE_THRESHOLD:
        return {
            "coverage_tier": "seed_dev",
            "coverage_warning_code": "xrd_seed_coverage_only",
            "coverage_warning_message": (
                f"XRD hosted coverage is still seed/dev sized ({total_count} candidates across "
                f"{provider_count} provider{'s' if provider_count != 1 else ''}). Cloud matching is online, "
                "but no-match outcomes can still reflect insufficient corpus depth."
            ),
            "provider_candidate_counts": provider_payload,
            "seed_coverage_only": True,
        }
    return {
        "coverage_tier": "expanded",
        "coverage_warning_code": "",
        "coverage_warning_message": "",
        "provider_candidate_counts": provider_payload,
        "seed_coverage_only": False,
    }


class HostedDatasetWriter:
    """Stream entries into a hosted dataset (artifact format 2).

    Format 2 keeps every entry's peaks or spectrum in a few flat ``.npy``
    arrays plus an ``offsets`` array, instead of one npz member per entry.
    A 500k-structure XRD dataset stays a handful of files that load with
    ``mmap`` rather than an npz directory of millions of members.
    """

    def __init__(self, output_dir: str | Path, *, modality: Any) -> None:
        self.target_dir = Path(output_dir)
        self.target_dir.mkdir(parents=True, exist_ok=True)
        self.modality = _normalize_modality(modality)
        self.spectral = self.modality in {"FTIR", "RAMAN"}
        self.array_names = _SPECTRAL_ARRAYS if self.spectral else _XRD_ARRAYS
        self._parts: dict[str, list[np.ndarray]] = {name: [] for name in self.array_names}
        self._offsets: list[int] = [0]
        self._entries_tmp = self.target_dir / "entries.jsonl.part"
        self._entries_handle = self._entries_tmp.open("w", encoding="utf-8")
        self.count = 0
        self.dedupe_keys: set[str] = set()

    def add(self, raw_entry: Mapping[str, Any]) -> None:
        entry = dict(raw_entry)
        entry["canonical_material_key"] = canonical_material_key(entry, modality=self.modality)
        self.dedupe_keys.add(entry["canonical_material_key"])
        if self.spectral:
            axis = np.asarray(entry.pop("axis", None) or [], dtype=float)
            signal = np.asarray(entry.pop("signal", None) or [], dtype=float)
            entry["signal_hash"] = str(entry.get("signal_hash") or spectral_signal_hash(axis.tolist(), signal.tolist()))
            parts = {"axis": axis, "signal": signal}
        else:
            peaks = [dict(item) for item in (entry.pop("peaks", None) or []) if isinstance(item, Mapping)]
            entry["peak_hash"] = str(entry.get("peak_hash") or xrd_peak_hash(peaks))
            parts = {
                "position": np.asarray([float(item.get("position") or 0.0) for item in peaks], dtype=float),
                "intensity": np.asarray([float(item.get("intensity") or 0.0) for item in peaks], dtype=float),
                "d_spacing": np.asarray(
                    [float(item["d_spacing"]) if item.get("d_spacing") not in (None, "") else np.nan for item in peaks],
                    dtype=float,
                ),
            }
        for name in self.array_names:
            self._parts[name].append(parts[name])
        self._offsets.append(self._offsets[-1] + int(parts[self.array_names[0]].size))
        entry["array_index"] = self.count
        self.count += 1
        self._entries_handle.write(json.dumps(entry, ensure_ascii=False))
        self._entries_handle.write("\n")

    def close(self, dataset_metadata: Mapping[str, Any]) -> dict[str, Any]:
        self._entries_handle.close()
        array_dir = self.target_dir / _ARRAY_DIR
        array_dir.mkdir(parents=True, exist_ok=True)
        np.save(array_dir / "offsets.npy", np.asarray(self._offsets, dtype=np.int64))
        for name in self.array_names:
            chunks = self._parts[name]
            np.save(array_dir / f"{name}.npy", np.concatenate(chunks) if chunks else np.asarray([], dtype=float))
        self._parts = {name: [] for name in self.array_names}
        self._entries_tmp.replace(self.target_dir / "entries.jsonl")
        dataset_payload = {
            "dataset_id": str(dataset_metadata.get("dataset_id") or self.target_dir.name),
            "provider_id": normalize_provider_id(dataset_metadata.get("provider_id") or dataset_metadata.get("provider")),
            "provider": str(dataset_metadata.get("provider") or dataset_metadata.get("provider_id") or ""),
            "modality": self.modality,
            "dataset_version": str(dataset_metadata.get("dataset_version") or ""),
            "published_at": str(dataset_metadata.get("published_at") or utcnow_iso()),
            "generated_at": str(dataset_metadata.get("generated_at") or dataset_metadata.get("published_at") or utcnow_iso()),
            "last_successful_ingest_at": str(dataset_metadata.get("last_successful_ingest_at") or ""),
            "failed_ingest_count": _coerce_int(dataset_metadata.get("failed_ingest_count"), 0),
            "candidate_count": _coerce_int(dataset_metadata.get("candidate_count"), self.count),
            "deduped_candidate_count": _coerce_int(dataset_metadata.get("deduped_candidate_count"), len(self.dedupe_keys)),
            "freshness_state": str(
                dataset_metadata.get("freshness_state")
                or _freshness_state(published_at=str(dataset_metadata.get("published_at") or ""))
            ),
            "provider_dataset_version": str(dataset_metadata.get("provider_dataset_version") or ""),
            "builder_version": str(dataset_metadata.get("builder_version") or ""),
            "normalized_schema_version": _coerce_int(dataset_metadata.get("normalized_schema_version"), 1),
            "source_url": str(dataset_metadata.get("source_url") or ""),
            "license_name": str(dataset_metadata.get("license_name") or ""),
            "license_text": str(dataset_metadata.get("license_text") or ""),
            "attribution": str(dataset_metadata.get("attribution") or ""),
            "priority": _coerce_int(dataset_metadata.get("priority"), 0),
            "entries_file": "entries.jsonl",
            "artifact_format": HOSTED_ARTIFACT_FORMAT,
            "artifact_dir": _ARRAY_DIR,
            "artifact_file": "",
        }
        _write_json(self.target_dir / "dataset.json", dataset_payload)
        return dataset_payload


def write_hosted_dataset(
    *,
    output_dir: str | Path,
    dataset_metadata: Mapping[str, Any],
    entries: list[dict[str, Any]],
) -> dict[str, Any]:
    writer = HostedDatasetWriter(output_dir, modality=dataset_metadata.get("modality") or dataset_metadata.get("analysis_type"))
    for entry in entries:
        writer.add(entry)
    return writer.close(dataset_metadata)


def _manifest_etag(payload: Mapping[str, Any]) -> str:
    body = json.dumps(dict(payload), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(body).hexdigest()


def build_hosted_manifest(*, generated_at: str, datasets: list[dict[str, Any]]) -> dict[str, Any]:
    provider_rows: dict[str, dict[str, Any]] = {}
    for dataset in datasets:
        if not dataset.get("active", True):
            continue
        provider_id = normalize_provider_id(dataset.get("provider_id") or dataset.get("provider"))
        payload = provider_rows.setdefault(
            provider_id,
            {
                "provider_id": provider_id,
                "name": str(dataset.get("provider") or provider_id),
                "modalities": [],
                "candidate_count": 0,
                "deduped_candidate_count": 0,
                "dataset_count": 0,
                "published_at": "",
            },
        )
        modality = _normalize_modality(dataset.get("modality"))
        if modality and modality not in payload["modalities"]:
            payload["modalities"].append(modality)
        payload["candidate_count"] += _coerce_int(dataset.get("candidate_count"), 0)
        payload["deduped_candidate_count"] += _coerce_int(dataset.get("deduped_candidate_count"), 0)
        payload["dataset_count"] += 1
        published_at = str(dataset.get("published_at") or "")
        if published_at and published_at > str(payload.get("published_at") or ""):
            payload["published_at"] = published_at

    manifest = {
        "schema_version": HOSTED_SCHEMA_VERSION,
        "generated_at": generated_at,
        "providers": sorted(provider_rows.values(), key=lambda item: str(item["provider_id"])),
        "datasets": sorted(
            datasets,
            key=lambda item: (
                _normalize_modality(item.get("modality")),
                normalize_provider_id(item.get("provider_id") or item.get("provider")),
                str(item.get("dataset_version") or ""),
            ),
        ),
    }
    manifest["etag"] = _manifest_etag(manifest)
    return manifest


def _hosted_row_base(
    row: Mapping[str, Any],
    *,
    dataset_payload: Mapping[str, Any],
    dataset: Mapping[str, Any],
    modality: str,
) -> dict[str, Any]:
    """An entry row with the dataset-level provenance every search result carries."""
    return {
        **row,
        "analysis_type": modality,
        "provider": str(dataset_payload.get("provider") or ""),
        "provider_id": normalize_provider_id(dataset_payload.get("provider_id") or dataset_payload.get("provider")),
        "package_id": str(dataset_payload.get("dataset_id") or dataset.get("dataset_id") or ""),
        "package_version": str(dataset_payload.get("dataset_version") or ""),
        "hosted_dataset_version": str(dataset_payload.get("dataset_version") or ""),
        "hosted_published_at": str(dataset_payload.get("published_at") or ""),
        "provider_dataset_version": str(dataset_payload.get("provider_dataset_version") or ""),
        "builder_version": str(dataset_payload.get("builder_version") or ""),
        "normalized_schema_version": _coerce_int(dataset_payload.get("normalized_schema_version"), 1),
        "priority": _coerce_int(row.get("priority"), _coerce_int(dataset_payload.get("priority"), 0)),
        "source_url": str(row.get("source_url") or dataset_payload.get("source_url") or ""),
        "published_at": str(row.get("published_at") or dataset_payload.get("published_at") or ""),
        "generated_at": str(row.get("generated_at") or dataset_payload.get("generated_at") or ""),
        "canonical_material_key": str(
            row.get("canonical_material_key") or canonical_material_key(row, modality=modality)
        ),
    }


def _hosted_row_sort_key(item: Mapping[str, Any]) -> tuple[int, str, str]:
    return (
        -_coerce_int(item.get("priority"), 0),
        str(item.get("provider") or ""),
        str(item.get("candidate_id") or ""),
    )


class HostedCandidateIndex:
    """Every active hosted candidate of one modality, with peaks/spectra in flat arrays.

    ``rows[i]`` is candidate ``i``'s metadata; its peaks (XRD: ``position``,
    ``intensity``, ``d_spacing``) or spectrum (``axis``, ``signal``) are
    ``arrays[name][offsets[i]:offsets[i + 1]]``. Missing d-spacings are NaN.
    Searches read the arrays directly and only materialize the candidates they
    score in full.

    With a ``spill_dir`` the arrays are memory-mapped files, and per-element
    arrays derived during a search (``owner``, XRD comparison layouts) are
    written there too instead of living on the heap.
    """

    def __init__(
        self,
        modality: str,
        rows: list[dict[str, Any]],
        offsets: np.ndarray,
        arrays: dict[str, np.ndarray],
        *,
        spill_dir: Path | None = None,
    ) -> None:
        self.modality = _normalize_modality(modality)
        self.rows = rows
        self.offsets = np.asarray(offsets, dtype=np.int64)
        self.arrays = arrays
        self.spill_dir = spill_dir
        self._owner: np.ndarray | None = None
        self._references: list[dict[str, Any]] | None = None
        self._unreleased: list[Path] = []
        self.memo: dict[Any, Any] = {}

    def __len__(self) -> int:
        return len(self.rows)

    @property
    def element_count(self) -> int:
        return int(self.offsets[-1]) if self.offsets.size else 0

    def candidate_chunks(self, max_elements: int = _SPILL_CHUNK):
        """``(first, stop)`` candidate ranges whose elements total about ``max_elements``.

        Every candidate's elements fall inside one range, so per-candidate
        reductions over a range equal the same reductions over the whole index.
        """
        count = len(self.rows)
        first = 0
        while first < count:
            limit = int(self.offsets[first]) + max(int(max_elements), 1)
            stop = int(np.searchsorted(self.offsets, limit, side="right")) - 1
            stop = min(max(stop, first + 1), count)
            yield first, stop
            first = stop

    def derived(self, name: str, shape: tuple[int, ...], dtype: Any) -> np.ndarray:
        """A writable array for per-element data derived from the index; on disk when spilled.

        Call :meth:`seal` once it is filled.
        """
        if self.spill_dir is None:
            return np.empty(shape, dtype=dtype)
        self._unlink_released()
        derived_dir = self.spill_dir / "derived"
        derived_dir.mkdir(parents=True, exist_ok=True)
        return np.lib.format.open_memmap(derived_dir / f"{name}.npy", mode="w+", dtype=dtype, shape=shape)

    @staticmethod
    def seal(array: np.ndarray) -> np.ndarray:
        """Reopen a filled :meth:`derived` array read-only.

        No flush: a read-only map of the same file sees the written pages through
        the page cache, and the kernel writes them back in the background.  The
        derived files only live as long as this process (the next index build
        deletes them), so a synchronous flush bought nothing and cost about four
        seconds per gigabyte on the production disk.
        """
        if isinstance(array, np.memmap) and array.filename:
            path = array.filename
            del array
            return np.load(path, mmap_mode="r")
        return array

    def release(self, *filenames: Any) -> None:
        """Delete the files behind derived arrays that are no longer cached.

        Takes the arrays' ``filename`` values rather than the arrays, so the caller
        can drop its references first: a mapped file cannot be deleted on Windows.
        Files that are still mapped are retried on the next :meth:`derived` call.
        """
        if self.spill_dir is None:
            return
        derived_dir = (self.spill_dir / "derived").resolve()
        for filename in filenames:
            if filename and Path(filename).resolve().parent == derived_dir:
                self._unreleased.append(Path(filename))
        self._unlink_released()

    def _unlink_released(self) -> None:
        pending, self._unreleased = self._unreleased, []
        for path in pending:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                self._unreleased.append(path)

    @staticmethod
    def filenames(values: Any) -> list[str]:
        """``filename`` of every memory-mapped array in ``values``."""
        return [str(value.filename) for value in values if isinstance(value, np.memmap) and value.filename]

    @property
    def owner(self) -> np.ndarray:
        """Candidate index of every flat array element (int32: well under 2**31 candidates)."""
        if self._owner is None:
            owner = self.derived("owner", (self.element_count,), np.int32)
            for first, stop in self.candidate_chunks():
                lo, hi = int(self.offsets[first]), int(self.offsets[stop])
                owner[lo:hi] = np.repeat(np.arange(first, stop, dtype=np.int32), np.diff(self.offsets[first : stop + 1]))
            self._owner = self.seal(owner)
        return self._owner

    def reference(self, index: int) -> dict[str, Any]:
        row = dict(self.rows[index])
        lo, hi = int(self.offsets[index]), int(self.offsets[index + 1])
        if self.modality in {"FTIR", "RAMAN"}:
            row["axis"] = np.asarray(self.arrays["axis"][lo:hi], dtype=float)
            row["signal"] = np.asarray(self.arrays["signal"][lo:hi], dtype=float)
            return row
        positions = self.arrays["position"][lo:hi].tolist()
        intensities = self.arrays["intensity"][lo:hi].tolist()
        d_values = self.arrays["d_spacing"][lo:hi].tolist()
        peaks: list[dict[str, float]] = []
        for position, intensity, d_value in zip(positions, intensities, d_values, strict=True):
            peak = {"position": float(position), "intensity": float(intensity)}
            if d_value == d_value:  # skip NaN
                peak["d_spacing"] = float(d_value)
            peaks.append(peak)
        row["peaks"] = peaks
        finite_d = [float(value) for value in d_values if value == value]
        if finite_d:
            row["d_spacing"] = finite_d
        return row

    def references(self) -> list[dict[str, Any]]:
        """Every candidate materialized (cached; callers must not mutate the dicts)."""
        if self._references is None:
            self._references = [self.reference(index) for index in range(len(self.rows))]
        return list(self._references)


class HostedLibraryCatalog:
    """Read hosted datasets and aggregate provider/coverage metadata."""

    def __init__(self, root: str | Path | None = None) -> None:
        self.root = resolve_hosted_root(root)
        self._manifest_mtime: float | None = None
        self._manifest_cache: dict[str, Any] | None = None
        self._rows_cache: dict[str, tuple[float, dict[str, Any], list[dict[str, Any]]]] = {}
        self._index_cache: dict[str, tuple[tuple[tuple[str, float], ...], HostedCandidateIndex]] = {}
        self._index_lock = threading.Lock()

    def invalidate(self) -> None:
        """Clear all cached manifest and dataset state so the next read picks up fresh data."""
        self._manifest_cache = None
        self._manifest_mtime = None
        self._rows_cache = {}
        self._index_cache = {}

    def refresh(self) -> dict[str, Any]:
        """Force a fresh manifest read and clear dataset caches."""
        self.invalidate()
        return self.manifest()

    @property
    def manifest_path(self) -> Path:
        return self.root / HOSTED_MANIFEST_FILE

    @property
    def configured(self) -> bool:
        return self.manifest_path.exists()

    def manifest(self) -> dict[str, Any]:
        if not self.manifest_path.exists():
            return {
                "schema_version": HOSTED_SCHEMA_VERSION,
                "generated_at": "",
                "providers": [],
                "datasets": [],
                "etag": "",
            }
        mtime = self.manifest_path.stat().st_mtime
        if self._manifest_cache is not None and self._manifest_mtime == mtime:
            return dict(self._manifest_cache)
        payload = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            payload = {}
        payload.setdefault("providers", [])
        payload.setdefault("datasets", [])
        self._manifest_cache = payload
        self._manifest_mtime = mtime
        return dict(payload)

    def active_datasets(self, *, modality: str | None = None) -> list[dict[str, Any]]:
        token = _normalize_modality(modality) if modality else ""
        datasets: list[dict[str, Any]] = []
        for item in self.manifest().get("datasets") or []:
            if not isinstance(item, Mapping):
                continue
            dataset = dict(item)
            if not dataset.get("active", True):
                continue
            if token and _normalize_dataset_modality(dataset) != token:
                continue
            datasets.append(dataset)
        return datasets

    def _dataset_dir(self, dataset: Mapping[str, Any]) -> Path:
        return self.root / Path(str(dataset.get("path") or ""))

    def _dataset_signature(self, dataset: Mapping[str, Any]) -> tuple[str, float]:
        dataset_dir = self._dataset_dir(dataset)
        mtimes = [
            path.stat().st_mtime
            for path in (dataset_dir / "dataset.json", dataset_dir / "entries.jsonl")
            if path.exists()
        ]
        return str(dataset_dir).lower(), max(mtimes, default=0.0)

    def _dataset_rows(self, dataset: Mapping[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """Dataset payload and its entry rows (metadata only, no arrays), cached by mtime.

        Raises ``FileNotFoundError`` when the dataset's entries are missing.
        """
        cache_key, mtime = self._dataset_signature(dataset)
        cached = self._rows_cache.get(cache_key)
        if cached is not None and cached[0] == mtime:
            return cached[1], cached[2]
        dataset_dir = self._dataset_dir(dataset)
        dataset_json = dataset_dir / "dataset.json"
        entries_jsonl = dataset_dir / "entries.jsonl"
        if not entries_jsonl.exists():
            raise FileNotFoundError(entries_jsonl)
        dataset_payload = json.loads(dataset_json.read_text(encoding="utf-8")) if dataset_json.exists() else dict(dataset)
        if not isinstance(dataset_payload, dict):
            dataset_payload = dict(dataset)
        modality = _normalize_modality(dataset_payload.get("modality"))
        rows: list[dict[str, Any]] = []
        with entries_jsonl.open(encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                row = json.loads(line)
                if isinstance(row, dict):
                    rows.append(_hosted_row_base(row, dataset_payload=dataset_payload, dataset=dataset, modality=modality))
        self._rows_cache[cache_key] = (mtime, dataset_payload, rows)
        return dataset_payload, rows

    def _dataset_arrays(
        self, dataset: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]], np.ndarray, dict[str, np.ndarray]]:
        """Rows plus flat arrays for one dataset, for either artifact format."""
        dataset_payload, rows = self._dataset_rows(dataset)
        modality = _normalize_modality(dataset_payload.get("modality"))
        names = _SPECTRAL_ARRAYS if modality in {"FTIR", "RAMAN"} else _XRD_ARRAYS
        dataset_dir = self._dataset_dir(dataset)
        if _coerce_int(dataset_payload.get("artifact_format"), 1) >= HOSTED_ARTIFACT_FORMAT:
            array_dir = dataset_dir / str(dataset_payload.get("artifact_dir") or _ARRAY_DIR)
            offsets = np.load(array_dir / "offsets.npy", mmap_mode="r")
            arrays = {name: np.load(array_dir / f"{name}.npy", mmap_mode="r") for name in names}
            if any(int(row.get("array_index", index)) != index for index, row in enumerate(rows)):
                raise ValueError(f"Hosted dataset {dataset_dir} has entries out of array order.")
            return dataset_payload, rows, np.asarray(offsets, dtype=np.int64), arrays
        # Artifact format 1: one npz member per entry.
        artifact_file = dataset_dir / str(
            dataset.get("artifact_file") or dataset_payload.get("artifact_file") or _dataset_file_name(modality)
        )
        kept_rows: list[dict[str, Any]] = []
        parts: dict[str, list[np.ndarray]] = {name: [] for name in names}
        offsets_list = [0]
        with np.load(artifact_file, allow_pickle=False) as npz:
            for row in rows:
                if modality in {"FTIR", "RAMAN"}:
                    key = str(row.get("signal_key") or "").strip()
                    if not key:
                        continue
                    values = {"axis": npz[f"axis_{key}"].astype(float), "signal": npz[f"signal_{key}"].astype(float)}
                else:
                    key = str(row.get("peak_key") or "").strip()
                    if not key:
                        continue
                    positions = npz[f"positions_{key}"].astype(float)
                    d_values = np.full(positions.shape, np.nan)
                    if f"d_spacings_{key}" in npz:
                        stored = npz[f"d_spacings_{key}"].astype(float)
                        d_values[: min(stored.size, d_values.size)] = stored[: d_values.size]
                    values = {
                        "position": positions,
                        "intensity": npz[f"intensities_{key}"].astype(float),
                        "d_spacing": d_values,
                    }
                for name in names:
                    parts[name].append(values[name])
                offsets_list.append(offsets_list[-1] + int(values[names[0]].size))
                kept_rows.append(row)
        arrays = {name: (np.concatenate(parts[name]) if parts[name] else np.asarray([], dtype=float)) for name in names}
        return dataset_payload, kept_rows, np.asarray(offsets_list, dtype=np.int64), arrays

    def dataset_arrays(
        self, dataset: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]], np.ndarray, dict[str, np.ndarray]]:
        """One dataset's payload, entry rows, offsets and flat arrays (see ``_dataset_arrays``)."""
        return self._dataset_arrays(dataset)

    def searchable_counts(self) -> dict[str, int]:
        """Deduplicated candidate counts per modality from the manifest alone (no dataset reads)."""
        counts = {"FTIR": 0, "RAMAN": 0, "XRD": 0}
        providers: set[str] = set()
        for dataset in self.active_datasets():
            modality = _normalize_dataset_modality(dataset)
            counts[modality] = counts.get(modality, 0) + _coerce_int(
                dataset.get("deduped_candidate_count"), _coerce_int(dataset.get("candidate_count"), 0)
            )
            providers.add(normalize_provider_id(dataset.get("provider_id") or dataset.get("provider")))
        counts["providers"] = len(providers - {""})
        return counts

    def candidate_index(self, modality: str) -> HostedCandidateIndex:
        """Every active candidate of ``modality`` in one flat index, rebuilt only when a dataset changes."""
        token = _normalize_modality(modality)
        datasets = self.active_datasets(modality=token)
        signature = tuple(self._dataset_signature(dataset) for dataset in datasets)
        cached = self._index_cache.get(token)
        if cached is not None and cached[0] == signature:
            return cached[1]
        # One build at a time: a startup warm-up and a first search must not both
        # load the full corpus into memory.
        with self._index_lock:
            cached = self._index_cache.get(token)
            if cached is not None and cached[0] == signature:
                return cached[1]
            return self._build_candidate_index(token, datasets, signature)

    def _build_candidate_index(
        self,
        token: str,
        datasets: list[dict[str, Any]],
        signature: tuple[tuple[str, float], ...],
    ) -> HostedCandidateIndex:
        names = _SPECTRAL_ARRAYS if token in {"FTIR", "RAMAN"} else _XRD_ARRAYS
        rows: list[dict[str, Any]] = []
        offset_parts: list[np.ndarray] = []
        array_parts: dict[str, list[np.ndarray]] = {name: [] for name in names}
        base = 0
        for dataset in datasets:
            try:
                _payload, dataset_rows, offsets, arrays = self._dataset_arrays(dataset)
            except FileNotFoundError:
                continue
            rows.extend(dataset_rows)
            offset_parts.append(np.asarray(offsets[:-1], dtype=np.int64) + base)
            base += int(offsets[-1])
            for name in names:
                array_parts[name].append(np.asarray(arrays[name], dtype=float))
        offsets = np.concatenate([*offset_parts, np.asarray([base], dtype=np.int64)])
        spill_dir = self._spill_arrays(token, signature, names, array_parts, total=base)
        if spill_dir is not None:
            merged = {name: np.load(spill_dir / f"{name}.npy", mmap_mode="r") for name in names}
        else:
            merged = {
                name: (np.concatenate(array_parts[name]) if array_parts[name] else np.asarray([], dtype=float))
                for name in names
            }
        index = HostedCandidateIndex(token, rows, offsets, merged, spill_dir=spill_dir)
        self._index_cache[token] = (signature, index)
        return index

    def _spill_arrays(
        self,
        token: str,
        signature: tuple[tuple[str, float], ...],
        names: tuple[str, ...],
        array_parts: dict[str, list[np.ndarray]],
        *,
        total: int,
    ) -> Path | None:
        """Write a modality's merged arrays to the index cache once; reuse them while the datasets are unchanged.

        Returns the cache directory, or ``None`` when no writable cache is
        available and the arrays have to be merged in memory.
        """
        cache_root = resolve_index_cache_root()
        if cache_root is None:
            return None
        key = hashlib.sha256(
            json.dumps([_INDEX_CACHE_LAYOUT, str(self.root).lower(), list(signature)], sort_keys=True).encode("utf-8")
        ).hexdigest()[:16]
        prefix = f"{token.lower()}-"
        target = cache_root / f"{prefix}{key}"
        try:
            cache_root.mkdir(parents=True, exist_ok=True)
            if not self._spill_is_complete(target, names, total):
                staging = cache_root / f".{prefix}{key}.{os.getpid()}.{threading.get_ident()}"
                shutil.rmtree(staging, ignore_errors=True)
                staging.mkdir(parents=True)
                for name in names:
                    out = np.lib.format.open_memmap(staging / f"{name}.npy", mode="w+", dtype=np.float64, shape=(total,))
                    position = 0
                    for part in array_parts[name]:
                        for start in range(0, part.shape[0], _SPILL_CHUNK):
                            piece = part[start : start + _SPILL_CHUNK]
                            out[position : position + piece.shape[0]] = piece
                            position += piece.shape[0]
                    out.flush()
                    del out
                (staging / _INDEX_CACHE_COMPLETE).write_text(
                    json.dumps({"elements": total, "arrays": list(names)}), encoding="utf-8"
                )
                shutil.rmtree(target, ignore_errors=True)
                try:
                    staging.rename(target)
                except OSError:
                    # Another process published the same arrays first.
                    shutil.rmtree(staging, ignore_errors=True)
                    if not self._spill_is_complete(target, names, total):
                        raise
            # Arrays derived by an earlier process are keyed to its memo; start clean.
            shutil.rmtree(target / "derived", ignore_errors=True)
        except OSError as exc:
            logger.warning("Hosted %s index cache at %s is not writable (%s); keeping the index in memory.", token, cache_root, exc)
            return None
        for stale in cache_root.glob(f"{prefix}*"):
            if stale != target:
                shutil.rmtree(stale, ignore_errors=True)
        return target

    @staticmethod
    def _spill_is_complete(target: Path, names: tuple[str, ...], total: int) -> bool:
        marker = target / _INDEX_CACHE_COMPLETE
        if not marker.exists():
            return False
        try:
            payload = json.loads(marker.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        return payload.get("elements") == total and all((target / f"{name}.npy").exists() for name in names)

    def _read_dataset_bundle(self, dataset: Mapping[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        dataset_payload, rows, offsets, arrays = self._dataset_arrays(dataset)
        modality = _normalize_modality(dataset_payload.get("modality"))
        index = HostedCandidateIndex(
            modality, rows, offsets, {name: np.asarray(value, dtype=float) for name, value in arrays.items()}
        )
        materialized = index.references()
        materialized.sort(key=_hosted_row_sort_key)
        return dict(dataset_payload), materialized

    def load_entries(self, modality: str) -> list[dict[str, Any]]:
        rows = self.candidate_index(modality).references()
        rows.sort(key=_hosted_row_sort_key)
        return rows

    def providers(self) -> list[dict[str, Any]]:
        rows: dict[str, dict[str, Any]] = {}
        for dataset in self.active_datasets():
            provider_id = normalize_provider_id(dataset.get("provider_id") or dataset.get("provider"))
            item = rows.setdefault(
                provider_id,
                {
                    "provider_id": provider_id,
                    "name": str(dataset.get("provider") or provider_id),
                    "analysis_types": [],
                    "dataset_versions": {},
                    "dataset_count": 0,
                    "candidate_count": 0,
                    "deduped_candidate_count": 0,
                    "published_at": "",
                    "last_successful_ingest_at": "",
                    "failed_ingest_count": 0,
                },
            )
            modality = _normalize_modality(dataset.get("modality"))
            if modality and modality not in item["analysis_types"]:
                item["analysis_types"].append(modality)
            item["dataset_versions"][modality] = str(dataset.get("dataset_version") or "")
            item["dataset_count"] += 1
            item["candidate_count"] += _coerce_int(dataset.get("candidate_count"), 0)
            item["deduped_candidate_count"] += _coerce_int(dataset.get("deduped_candidate_count"), 0)
            item["failed_ingest_count"] += _coerce_int(dataset.get("failed_ingest_count"), 0)
            published_at = str(dataset.get("published_at") or "")
            if published_at > str(item.get("published_at") or ""):
                item["published_at"] = published_at
            last_ingest = str(dataset.get("last_successful_ingest_at") or "")
            if last_ingest > str(item.get("last_successful_ingest_at") or ""):
                item["last_successful_ingest_at"] = last_ingest

        result = []
        for provider_id, item in sorted(rows.items()):
            result.append(
                {
                    **item,
                    "analysis_types": sorted(item["analysis_types"]),
                    "freshness_state": _freshness_state(published_at=str(item.get("published_at") or "")),
                }
            )
        return result

    def coverage(self) -> dict[str, Any]:
        coverage: dict[str, dict[str, Any]] = {}
        for modality in ("FTIR", "RAMAN", "XRD"):
            datasets = self.active_datasets(modality=modality)
            provider_rows: dict[str, dict[str, Any]] = {}
            dedupe_keys: set[str] = set()
            for dataset in datasets:
                provider_id = normalize_provider_id(dataset.get("provider_id") or dataset.get("provider"))
                provider_rows[provider_id] = {
                    "provider_id": provider_id,
                    "provider": str(dataset.get("provider") or provider_id),
                    "candidate_count": _coerce_int(dataset.get("candidate_count"), 0),
                    "deduped_candidate_count": _coerce_int(dataset.get("deduped_candidate_count"), 0),
                    "dataset_version": str(dataset.get("dataset_version") or ""),
                    "published_at": str(dataset.get("published_at") or ""),
                    "last_successful_ingest_at": str(dataset.get("last_successful_ingest_at") or ""),
                    "failed_ingest_count": _coerce_int(dataset.get("failed_ingest_count"), 0),
                    "freshness_state": str(dataset.get("freshness_state") or _freshness_state(published_at=str(dataset.get("published_at") or ""))),
                }
                try:
                    _dataset_payload, dataset_rows = self._dataset_rows(dataset)
                except FileNotFoundError:
                    # Manifest-only or truncated dataset entries still contribute their
                    # declared candidate_count above; they simply cannot contribute
                    # dedupe keys without their artifact bundles. Unrelated I/O
                    # failures (permissions, disk) must propagate.
                    continue
                dedupe_keys.update(
                    str(item.get("canonical_material_key") or canonical_material_key(item, modality=modality))
                    for item in dataset_rows
                )
            published_values = [str(item.get("published_at") or "") for item in datasets if str(item.get("published_at") or "")]
            ingest_values = [
                str(item.get("last_successful_ingest_at") or "")
                for item in datasets
                if str(item.get("last_successful_ingest_at") or "")
            ]
            coverage[modality] = {
                "total_candidate_count": sum(_coerce_int(item.get("candidate_count"), 0) for item in datasets),
                "deduped_candidate_count": len(dedupe_keys),
                "published_at": max(published_values, default=""),
                "freshness_state": _freshness_state(published_at=max(published_values, default="")),
                "last_successful_ingest_at": max(ingest_values, default=""),
                "failed_ingest_count": sum(_coerce_int(item.get("failed_ingest_count"), 0) for item in datasets),
                "providers": provider_rows,
            }
            if modality == "XRD":
                coverage[modality].update(
                    xrd_coverage_profile(
                        total_candidate_count=coverage[modality]["total_candidate_count"],
                        provider_rows=provider_rows,
                    )
                )
        return coverage

    def live_provider_ids(self, *, modality: str | None = None) -> set[str]:
        return {
            normalize_provider_id(item.get("provider_id") or item.get("provider"))
            for item in self.active_datasets(modality=modality)
            if normalize_provider_id(item.get("provider_id") or item.get("provider"))
        }

    def live_provider_count(self, *, modality: str | None = None) -> int:
        return len(self.live_provider_ids(modality=modality))

    def missing_modalities(self, required_modalities: tuple[str, ...] = ("FTIR", "RAMAN", "XRD")) -> list[str]:
        missing: list[str] = []
        for modality in required_modalities:
            if self.live_provider_count(modality=modality) <= 0:
                missing.append(modality)
        return missing

    def availability_error(self, *, modality: str | None = None) -> str:
        token = _normalize_modality(modality) if modality else ""
        if not self.manifest_path.exists():
            return f"Cloud backend is reachable, but no hosted library manifest is published at {self.root}."
        if token and not self.active_datasets(modality=token):
            return f"Cloud backend is reachable, but no hosted {token} provider dataset is published at {self.root}."
        if not self.active_datasets():
            return f"Cloud backend is reachable, but the hosted library catalog at {self.root} has no active provider datasets."
        return ""


def _hosted_manifest_profile(hosted_root: Path) -> dict[str, Any]:
    """Read published manifest and summarize hosted health without loading dataset bundles."""
    manifest_path = hosted_root / HOSTED_MANIFEST_FILE
    if not manifest_path.exists():
        return {
            "coverage_tier": "empty",
            "xrd_entry_count": 0,
            "total_entry_count": 0,
            "package_count": 0,
            "provider_candidate_counts": {},
            "mtime": 0.0,
        }
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception:
        return {
            "coverage_tier": "empty",
            "xrd_entry_count": 0,
            "total_entry_count": 0,
            "package_count": 0,
            "provider_candidate_counts": {},
            "mtime": manifest_path.stat().st_mtime,
        }
    if not isinstance(payload, dict):
        return {
            "coverage_tier": "empty",
            "xrd_entry_count": 0,
            "total_entry_count": 0,
            "package_count": 0,
            "provider_candidate_counts": {},
            "mtime": manifest_path.stat().st_mtime,
        }
    total_xrd = 0
    total_entries = 0
    package_count = 0
    provider_rows: dict[str, dict[str, Any]] = {}
    for dataset in (payload.get("datasets") or []):
        if not isinstance(dataset, dict):
            continue
        if not dataset.get("active", True):
            continue
        package_count += 1
        total_entries += _coerce_int(dataset.get("candidate_count"), 0)
        if _normalize_dataset_modality(dataset) != "XRD":
            continue
        count = _coerce_int(dataset.get("candidate_count"), 0)
        total_xrd += count
        pid = normalize_provider_id(dataset.get("provider_id") or dataset.get("provider"))
        bucket = provider_rows.setdefault(pid, {"candidate_count": 0})
        bucket["candidate_count"] = _coerce_int(bucket.get("candidate_count"), 0) + count
    profile = xrd_coverage_profile(total_candidate_count=total_xrd, provider_rows=provider_rows)
    return {
        "coverage_tier": str(profile.get("coverage_tier") or "empty"),
        "xrd_entry_count": total_xrd,
        "total_entry_count": total_entries,
        "package_count": package_count,
        "provider_candidate_counts": dict(profile.get("provider_candidate_counts") or {}),
        "coverage_warning_code": str(profile.get("coverage_warning_code") or ""),
        "coverage_warning_message": str(profile.get("coverage_warning_message") or ""),
        "mtime": manifest_path.stat().st_mtime,
    }


def _normalized_root_candidates(*, hosted_root: Path, explicit_root: str | Path | None = None) -> list[Path]:
    candidates: list[Path] = []
    if explicit_root:
        candidates.append(Path(explicit_root).resolve())
    search_roots = [hosted_root.parent, PROJECT_ROOT / "build"]
    for base_root in search_roots:
        for name in _LOCAL_NORMALIZED_ROOT_NAMES:
            candidates.append((base_root / name).resolve())
    deduped: list[Path] = []
    seen: set[str] = set()
    for candidate in candidates:
        key = str(candidate).lower()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(candidate)
    return deduped


def _candidate_origin_priority(*, candidate: Path, hosted_root: Path, explicit_root: str | Path | None = None) -> int:
    if explicit_root:
        explicit_path = Path(explicit_root).resolve()
        if candidate == explicit_path:
            return 4
    build_root = (PROJECT_ROOT / "build").resolve()
    hosted_parent = hosted_root.parent.resolve()
    try:
        if hosted_parent != build_root and candidate.is_relative_to(hosted_parent):
            return 3
    except ValueError:
        pass
    return 1


def _normalized_root_score(root: Path) -> tuple[int, int, int, float]:
    if not root.exists():
        return (0, 0, 0, 0.0)
    spec_paths = [path for path in root.rglob("package_spec.json") if (path.parent / "entries.jsonl").exists()]
    if not spec_paths:
        return (0, 0, 0, 0.0)
    latest_mtime = 0.0
    total_entry_count = 0
    xrd_entry_count = 0
    for spec_path in spec_paths:
        latest_mtime = max(latest_mtime, spec_path.stat().st_mtime, (spec_path.parent / "entries.jsonl").stat().st_mtime)
        entry_count = _count_jsonl_rows(spec_path.parent / "entries.jsonl")
        total_entry_count += entry_count
        try:
            payload = json.loads(spec_path.read_text(encoding="utf-8"))
        except Exception:
            payload = {}
        if _normalize_modality((payload or {}).get("analysis_type")) == "XRD":
            xrd_entry_count += entry_count
    return (xrd_entry_count, total_entry_count, len(spec_paths), latest_mtime)


def _normalized_root_profile(root: Path) -> dict[str, Any]:
    xrd_entry_count, total_entry_count, package_count, latest_mtime = _normalized_root_score(root)
    return {
        "xrd_entry_count": xrd_entry_count,
        "total_entry_count": total_entry_count,
        "package_count": package_count,
        "mtime": latest_mtime,
    }


def _score_tuple(payload: Mapping[str, Any]) -> tuple[int, int, int, float]:
    return (
        _coerce_int(payload.get("xrd_entry_count"), 0),
        _coerce_int(payload.get("total_entry_count"), 0),
        _coerce_int(payload.get("package_count"), 0),
        float(payload.get("mtime") or 0.0),
    )


def _is_richer_profile(candidate_profile: Mapping[str, Any], existing_profile: Mapping[str, Any]) -> bool:
    return _score_tuple(candidate_profile) > _score_tuple(existing_profile)


def discover_local_normalized_root(
    *,
    hosted_root: str | Path | None = None,
    explicit_root: str | Path | None = None,
) -> Path | None:
    target_root = resolve_hosted_root(hosted_root)
    if explicit_root:
        explicit_path = Path(explicit_root).resolve()
        if _normalized_root_score(explicit_path)[1] > 0:
            return explicit_path
    ranked = sorted(
        (
            (
                candidate,
                _candidate_origin_priority(candidate=candidate, hosted_root=target_root, explicit_root=explicit_root),
                _normalized_root_score(candidate),
            )
            for candidate in _normalized_root_candidates(hosted_root=target_root, explicit_root=explicit_root)
        ),
        key=lambda item: (item[1], item[2]),
        reverse=True,
    )
    for candidate, _origin_priority, score in ranked:
        if score[1] > 0:
            return candidate
    return None


def ensure_local_dev_hosted_catalog(
    *,
    hosted_root: str | Path | None = None,
    normalized_root: str | Path | None = None,
    job_state_root: str | Path | None = None,
    dev_mode: bool = False,
) -> dict[str, Any]:
    target_root = resolve_hosted_root(hosted_root)
    manifest_path = target_root / HOSTED_MANIFEST_FILE
    candidate_root = discover_local_normalized_root(hosted_root=target_root, explicit_root=normalized_root)
    candidate_profile = _normalized_root_profile(candidate_root) if candidate_root is not None else {
        "xrd_entry_count": 0,
        "total_entry_count": 0,
        "package_count": 0,
        "mtime": 0.0,
    }
    selected_source_root = str(candidate_root) if candidate_root is not None else ""

    if manifest_path.exists():
        existing_profile = _hosted_manifest_profile(target_root)
        existing_tier = str(existing_profile.get("coverage_tier") or "empty")
        existing_xrd_count = _coerce_int(existing_profile.get("xrd_entry_count"), 0)
        richer_source_available = candidate_root is not None and _is_richer_profile(candidate_profile, existing_profile)
        if existing_tier == "expanded" and not richer_source_available:
            return {
                "state": "already_present",
                "hosted_root": str(target_root),
                "source_root": selected_source_root,
                "previous_xrd_count": existing_xrd_count,
                "previous_total_count": _coerce_int(existing_profile.get("total_entry_count"), 0),
                "previous_package_count": _coerce_int(existing_profile.get("package_count"), 0),
                "previous_coverage_tier": existing_tier,
                "upgrade_reason": "existing_coverage_is_expanded",
                "selected_source_xrd_count": _coerce_int(candidate_profile.get("xrd_entry_count"), 0),
                "selected_source_total_count": _coerce_int(candidate_profile.get("total_entry_count"), 0),
                "selected_source_package_count": _coerce_int(candidate_profile.get("package_count"), 0),
            }
        if not dev_mode:
            return {
                "state": "already_present",
                "hosted_root": str(target_root),
                "source_root": selected_source_root,
                "previous_xrd_count": existing_xrd_count,
                "previous_total_count": _coerce_int(existing_profile.get("total_entry_count"), 0),
                "previous_package_count": _coerce_int(existing_profile.get("package_count"), 0),
                "previous_coverage_tier": existing_tier,
                "upgrade_reason": "dev_mode_disabled",
                "selected_source_xrd_count": _coerce_int(candidate_profile.get("xrd_entry_count"), 0),
                "selected_source_total_count": _coerce_int(candidate_profile.get("total_entry_count"), 0),
                "selected_source_package_count": _coerce_int(candidate_profile.get("package_count"), 0),
            }
        if candidate_root is None:
            return {
                "state": "already_present",
                "hosted_root": str(target_root),
                "source_root": "",
                "previous_xrd_count": existing_xrd_count,
                "previous_total_count": _coerce_int(existing_profile.get("total_entry_count"), 0),
                "previous_package_count": _coerce_int(existing_profile.get("package_count"), 0),
                "previous_coverage_tier": existing_tier,
                "upgrade_reason": "no_richer_normalized_root_found",
            }
        if not richer_source_available:
            return {
                "state": "already_present",
                "hosted_root": str(target_root),
                "source_root": selected_source_root,
                "previous_xrd_count": existing_xrd_count,
                "previous_total_count": _coerce_int(existing_profile.get("total_entry_count"), 0),
                "previous_package_count": _coerce_int(existing_profile.get("package_count"), 0),
                "previous_coverage_tier": existing_tier,
                "upgrade_reason": "candidate_not_richer",
                "selected_source_xrd_count": _coerce_int(candidate_profile.get("xrd_entry_count"), 0),
                "selected_source_total_count": _coerce_int(candidate_profile.get("total_entry_count"), 0),
                "selected_source_package_count": _coerce_int(candidate_profile.get("package_count"), 0),
            }
        try:
            from tools.publish_hosted_library import publish_hosted_library

            result = publish_hosted_library(
                normalized_root=candidate_root,
                output_root=target_root,
                job_state_root=job_state_root,
                clean=True,
            )
        except Exception as exc:
            return {
                "state": "upgrade_failed",
                "hosted_root": str(target_root),
                "source_root": selected_source_root,
                "previous_xrd_count": existing_xrd_count,
                "previous_total_count": _coerce_int(existing_profile.get("total_entry_count"), 0),
                "previous_package_count": _coerce_int(existing_profile.get("package_count"), 0),
                "previous_coverage_tier": existing_tier,
                "message": f"Hosted library upgrade failed: {exc}",
            }
        new_profile = _hosted_manifest_profile(target_root)
        new_tier = str(new_profile.get("coverage_tier") or "empty")
        new_xrd_count = _coerce_int(new_profile.get("xrd_entry_count"), 0)
        return {
            "state": "upgraded",
            "hosted_root": str(target_root),
            "source_root": selected_source_root,
            "previous_xrd_count": existing_xrd_count,
            "previous_total_count": _coerce_int(existing_profile.get("total_entry_count"), 0),
            "previous_package_count": _coerce_int(existing_profile.get("package_count"), 0),
            "previous_coverage_tier": existing_tier,
            "new_xrd_count": new_xrd_count,
            "new_total_count": _coerce_int(new_profile.get("total_entry_count"), 0),
            "new_package_count": _coerce_int(new_profile.get("package_count"), 0),
            "new_coverage_tier": new_tier,
            "upgrade_reason": (
                f"stale_{existing_tier}_upgraded_to_{new_tier}"
                if existing_tier in {"empty", "seed_dev"}
                else f"stale_manifest_republished_to_{new_tier}"
            ),
            "selected_source_xrd_count": _coerce_int(candidate_profile.get("xrd_entry_count"), 0),
            "selected_source_total_count": _coerce_int(candidate_profile.get("total_entry_count"), 0),
            "selected_source_package_count": _coerce_int(candidate_profile.get("package_count"), 0),
            **result,
        }

    if not dev_mode:
        return {
            "state": "disabled",
            "hosted_root": str(target_root),
        }
    source_root = discover_local_normalized_root(hosted_root=target_root, explicit_root=normalized_root)
    if source_root is None:
        return {
            "state": "missing_normalized_root",
            "hosted_root": str(target_root),
            "message": f"No normalized provider packages were found near {target_root}.",
        }
    source_profile = _normalized_root_profile(source_root)
    try:
        from tools.publish_hosted_library import publish_hosted_library

        result = publish_hosted_library(
            normalized_root=source_root,
            output_root=target_root,
            job_state_root=job_state_root,
            clean=False,
        )
    except Exception as exc:
        return {
            "state": "publish_failed",
            "hosted_root": str(target_root),
            "source_root": str(source_root),
            "message": f"Hosted library bootstrap failed: {exc}",
        }
    new_profile = _hosted_manifest_profile(target_root)
    new_tier = str(new_profile.get("coverage_tier") or "empty")
    new_xrd_count = _coerce_int(new_profile.get("xrd_entry_count"), 0)
    return {
        "state": "published",
        "hosted_root": str(target_root),
        "source_root": str(source_root),
        "new_xrd_count": new_xrd_count,
        "new_total_count": _coerce_int(new_profile.get("total_entry_count"), 0),
        "new_package_count": _coerce_int(new_profile.get("package_count"), 0),
        "new_coverage_tier": new_tier,
        "selected_source_xrd_count": _coerce_int(source_profile.get("xrd_entry_count"), 0),
        "selected_source_total_count": _coerce_int(source_profile.get("total_entry_count"), 0),
        "selected_source_package_count": _coerce_int(source_profile.get("package_count"), 0),
        **result,
    }
