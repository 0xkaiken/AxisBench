"""Normalize Materials Project structures into tooling-only reference-library packages."""

from __future__ import annotations

import argparse
import functools
import itertools
import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tools.library_ingest.common import (
    BUILD_ROOT,
    read_json_records,
    today_version_token,
    utcnow_iso,
)
from tools.library_ingest.providers import (
    XRDPatternOptions,
    fetch_all_materials_project_records,
    fetch_materials_project_records,
    iter_materials_project_cache,
    normalize_materials_project_xrd_record,
)
from tools.library_ingest.runner import run_ingest_job


def _read_ids(path: str | Path | None) -> list[str]:
    if not path:
        return []
    return [line.strip() for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Normalize Materials Project structures into intermediate package_spec.json + entries.jsonl outputs.")
    parser.add_argument("--input-json", help="Recorded Materials Project JSON fixture with material_id plus structure or structure_cif fields.")
    parser.add_argument("--material-id", action="append", default=[], help="Materials Project material id to fetch live via the mp-api client.")
    parser.add_argument("--material-ids-file", help="Text file containing one Materials Project material id per line.")
    parser.add_argument("--api-key", help="Materials Project API key. Falls back to MP_API_KEY if omitted.")
    parser.add_argument(
        "--all",
        action="store_true",
        help="Fetch every non-deprecated Materials Project material (needs an API key). Cached in --cache-jsonl.",
    )
    parser.add_argument(
        "--cache-jsonl",
        help="JSONL cache for --all. Reused when it already exists, so a rerun does not hit the API again.",
    )
    parser.add_argument("--workers", type=int, default=1, help="Worker processes computing powder patterns.")
    parser.add_argument("--timeout-seconds", type=int, default=0, help="Per-structure time limit (POSIX only). 0 disables it.")
    parser.add_argument("--progress-every", type=int, default=0, help="Print a progress line every N records.")
    parser.add_argument("--checkpoint-every", type=int, default=100, help="Records between job-state checkpoints.")
    parser.add_argument("--output-root", default=str(BUILD_ROOT), help="Normalized output root. Provider packages are written beneath this directory.")
    parser.add_argument("--generated-at", default=utcnow_iso(), help="ISO-8601 generation timestamp for emitted packages.")
    parser.add_argument("--provider-dataset-version", default=today_version_token(), help="Version token recorded in package_spec.json.")
    parser.add_argument("--chunk-size", type=int, default=500, help="Maximum entries per emitted normalized package.")
    parser.add_argument("--resume", action="store_true", help="Resume from the persisted ingest job checkpoint for this provider/version.")
    parser.add_argument("--job-state-root", help="Override build/reference_library_jobs storage location.")
    parser.add_argument("--wavelength-angstrom", type=float, default=1.5406, help="X-ray wavelength used to calculate powder patterns.")
    parser.add_argument("--two-theta-min", type=float, default=5.0, help="Lower two-theta bound for emitted peaks.")
    parser.add_argument("--two-theta-max", type=float, default=90.0, help="Upper two-theta bound for emitted peaks.")
    parser.add_argument("--min-relative-intensity", type=float, default=0.01, help="Discard peaks below this normalized intensity threshold.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    records: list[dict] = []
    if args.input_json:
        records.extend(read_json_records(args.input_json))

    requested_ids = [*args.material_id, *_read_ids(args.material_ids_file)]
    api_key = (args.api_key or os.getenv("MP_API_KEY") or "").strip()
    if (requested_ids or args.all) and not api_key and not (args.cache_jsonl and Path(args.cache_jsonl).exists()):
        raise SystemExit("Materials Project live ingest requires --api-key or MP_API_KEY.")
    if requested_ids:
        records.extend(fetch_materials_project_records(api_key=api_key, material_ids=requested_ids))
    stream = None
    if args.all:
        if args.cache_jsonl and not Path(args.cache_jsonl).exists():
            fetch_all_materials_project_records(api_key=api_key, cache_path=args.cache_jsonl)
        if args.cache_jsonl:
            # ~150k structures do not fit comfortably in memory next to forked workers: stream the cache.
            stream = iter_materials_project_cache(args.cache_jsonl)
        else:
            records.extend(fetch_all_materials_project_records(api_key=api_key, cache_path=None))

    if not records and stream is None:
        raise SystemExit("Provide --input-json, --all or at least one --material-id.")
    ordered = sorted(records, key=lambda item: str(item.get("material_id") or item.get("source_id") or item.get("id") or ""))

    options = XRDPatternOptions(
        wavelength_angstrom=float(args.wavelength_angstrom),
        two_theta_min=float(args.two_theta_min),
        two_theta_max=float(args.two_theta_max),
        min_relative_intensity=float(args.min_relative_intensity),
    )
    summary = run_ingest_job(
        provider_id="materials_project",
        records=itertools.chain(ordered, stream) if stream is not None else ordered,
        normalize=functools.partial(
            normalize_materials_project_xrd_record,
            generated_at=args.generated_at,
            provider_dataset_version=args.provider_dataset_version,
            options=options,
        ),
        record_id=lambda record: str(record.get("material_id") or record.get("source_id") or record.get("id") or ""),
        output_root=args.output_root,
        generated_at=args.generated_at,
        provider_dataset_version=args.provider_dataset_version,
        chunk_size=int(args.chunk_size),
        resume=bool(args.resume),
        job_state_root=args.job_state_root,
        checkpoint_every=int(args.checkpoint_every),
        workers=int(args.workers),
        timeout_seconds=int(args.timeout_seconds),
        progress_every=int(args.progress_every),
    )
    summary.pop("sampled_failures", None)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
