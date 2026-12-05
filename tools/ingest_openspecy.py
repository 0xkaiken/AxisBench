"""Normalize OpenSpecy spectra into tooling-only reference-library packages."""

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
    today_version_token,
    utcnow_iso,
)
from tools.library_ingest.providers import load_openspecy_records, normalize_openspecy_record
from tools.library_ingest.runner import run_ingest_job

SUPPORTED_TYPES = {"FTIR", "RAMAN"}


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Normalize OpenSpecy records into intermediate package_spec.json + entries.jsonl outputs.")
    parser.add_argument("--input-json", help="Recorded OpenSpecy JSON/JSONL fixture with axis/signal arrays.")
    parser.add_argument("--input-rds", help="OpenSpecy library .rds (pyreadr, falling back to rdata for the S3 OpenSpecy object).")
    parser.add_argument("--analysis-type", action="append", default=[], help="Optional modality filter (FTIR and/or RAMAN).")
    parser.add_argument(
        "--exclude-license",
        action="append",
        default=[],
        help="Skip records whose per-record license matches this value (case-insensitive), e.g. 'cc by-nc'.",
    )
    parser.add_argument("--invert-signal", action="store_true", help="Invert spectral intensity before normalization.")
    parser.add_argument("--output-root", default=str(BUILD_ROOT), help="Normalized output root. Provider packages are written beneath this directory.")
    parser.add_argument("--generated-at", default=utcnow_iso(), help="ISO-8601 generation timestamp for emitted packages.")
    parser.add_argument("--provider-dataset-version", default=today_version_token(), help="Version token recorded in package_spec.json.")
    parser.add_argument("--chunk-size", type=int, default=1000, help="Maximum entries per emitted normalized package.")
    parser.add_argument("--checkpoint-every", type=int, default=500, help="Records between job-state checkpoints.")
    parser.add_argument("--resume", action="store_true", help="Resume from the persisted ingest job checkpoint for this provider/version.")
    parser.add_argument("--job-state-root", help="Override build/reference_library_jobs storage location.")
    return parser.parse_args(argv)


def _record_type(record: dict) -> str:
    return str(record.get("analysis_type") or record.get("spectrum_type") or "").strip().upper()


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    records = load_openspecy_records(input_json=args.input_json, input_rds=args.input_rds)
    if not records:
        raise SystemExit("Provide --input-json or --input-rds.")

    allowed_types = {token.strip().upper() for token in args.analysis_type if token.strip()} or SUPPORTED_TYPES
    excluded_licenses = {token.strip().lower() for token in args.exclude_license if token.strip()}
    skipped: dict[str, int] = {}
    selected: list[dict] = []
    for record in records:
        record_type = _record_type(record)
        license_token = str(record.get("openspecy_license") or "").strip().lower()
        # Records without an explicit type (JSON fixtures) are typed by the normalizer.
        if record_type and record_type not in allowed_types:
            skipped[f"type:{record_type.lower()}"] = skipped.get(f"type:{record_type.lower()}", 0) + 1
        elif license_token and license_token in excluded_licenses:
            skipped[f"license:{license_token}"] = skipped.get(f"license:{license_token}", 0) + 1
        else:
            selected.append(record)
    if not selected:
        raise SystemExit("No OpenSpecy records matched the requested analysis types.")

    summary = run_ingest_job(
        provider_id="openspecy",
        records=selected,
        normalize=functools.partial(
            normalize_openspecy_record,
            generated_at=args.generated_at,
            provider_dataset_version=args.provider_dataset_version,
            invert_signal=bool(args.invert_signal),
        ),
        record_id=lambda record: str(record.get("source_id") or record.get("spectrum_id") or record.get("id") or ""),
        output_root=args.output_root,
        generated_at=args.generated_at,
        provider_dataset_version=args.provider_dataset_version,
        chunk_size=int(args.chunk_size),
        resume=bool(args.resume),
        job_state_root=args.job_state_root,
        checkpoint_every=int(args.checkpoint_every),
    )
    summary.pop("sampled_failures", None)
    summary["source_record_count"] = len(records)
    summary["skipped_before_ingest"] = skipped
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
