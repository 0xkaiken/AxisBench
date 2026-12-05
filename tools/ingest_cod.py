"""Normalize COD crystal fixtures into tooling-only reference-library packages."""

from __future__ import annotations

import argparse
import functools
import json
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
    iter_cod_archive_records,
    normalize_cod_xrd_record,
)
from tools.library_ingest.runner import run_ingest_job


def _read_ids(path: str | Path | None) -> list[str]:
    if not path:
        return []
    return [line.strip() for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Normalize COD crystal records into intermediate package_spec.json + entries.jsonl outputs.")
    parser.add_argument("--manifest", help="JSON/JSONL file containing COD records with source_id and optional cif_path/cif_url/cif.")
    parser.add_argument("--source-id", action="append", default=[], help="COD source id to fetch via the default COD CIF URL template.")
    parser.add_argument("--source-ids-file", help="Text file containing one COD source id per line. With --archive, only these archive members are ingested.")
    parser.add_argument(
        "--archive",
        help="COD bulk archive (cod-cifs-mysql.txz/.tgz). Streamed member by member; every .cif becomes a record.",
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
    if args.manifest:
        records.extend(read_json_records(args.manifest))
    requested_ids = [*args.source_id, *_read_ids(args.source_ids_file)]
    if args.archive:
        # With an archive, ids select members of it (e.g. re-running records that timed out)
        # instead of being fetched one by one from the COD website.
        wanted = set(requested_ids)
        stream = iter_cod_archive_records(args.archive)
        if wanted:
            stream = (record for record in stream if record["source_id"] in wanted)
    else:
        records.extend({"source_id": source_id} for source_id in requested_ids)
        if not records:
            raise SystemExit("Provide --archive, --manifest or at least one --source-id.")
        stream = iter(sorted(records, key=lambda item: str(item.get("source_id") or item.get("id") or "")))

    options = XRDPatternOptions(
        wavelength_angstrom=float(args.wavelength_angstrom),
        two_theta_min=float(args.two_theta_min),
        two_theta_max=float(args.two_theta_max),
        min_relative_intensity=float(args.min_relative_intensity),
    )
    summary = run_ingest_job(
        provider_id="cod",
        records=stream,
        normalize=functools.partial(
            normalize_cod_xrd_record,
            generated_at=args.generated_at,
            provider_dataset_version=args.provider_dataset_version,
            options=options,
        ),
        record_id=lambda record: str(record.get("source_id") or record.get("id") or ""),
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
