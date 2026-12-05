"""Normalize RRUFF Raman, infrared and powder-DIF files into tooling-only reference-library packages."""

from __future__ import annotations

import argparse
import functools
import json
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tools.library_ingest.common import (
    BUILD_ROOT,
    http_client,
    read_json_records,
    today_version_token,
    utcnow_iso,
)
from tools.library_ingest.providers import (
    XRDPatternOptions,
    iter_rruff_archive_records,
    normalize_rruff_record,
    provider_metadata,
)
from tools.library_ingest.runner import run_ingest_job


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Normalize RRUFF files into intermediate package_spec.json + entries.jsonl outputs.")
    parser.add_argument("--archive", action="append", default=[], help="RRUFF zip (or extracted folder). Repeatable; modality is read from each file name.")
    parser.add_argument("--manifest", help="JSON/JSONL records with file_name plus text/path/url, and optional analysis_type.")
    parser.add_argument(
        "--download-defaults",
        action="store_true",
        help="Download the archives listed under default_archives in provider_sources.json (~500 MB).",
    )
    parser.add_argument("--download-dir", help="Where --download-defaults keeps the zips. Defaults to a temp directory.")
    parser.add_argument("--invert-ftir", action="store_true", help="Invert infrared intensity before normalization (for transmittance files).")
    parser.add_argument("--output-root", default=str(BUILD_ROOT), help="Normalized output root. Provider packages are written beneath this directory.")
    parser.add_argument("--generated-at", default=utcnow_iso(), help="ISO-8601 generation timestamp for emitted packages.")
    parser.add_argument("--provider-dataset-version", default=today_version_token(), help="Version token recorded in package_spec.json.")
    parser.add_argument("--chunk-size", type=int, default=500, help="Maximum entries per emitted normalized package.")
    parser.add_argument("--workers", type=int, default=1, help="Worker processes.")
    parser.add_argument("--timeout-seconds", type=int, default=0, help="Per-record time limit (POSIX only). 0 disables it.")
    parser.add_argument("--progress-every", type=int, default=0, help="Print a progress line every N records.")
    parser.add_argument("--checkpoint-every", type=int, default=100, help="Records between job-state checkpoints.")
    parser.add_argument("--resume", action="store_true", help="Resume from the persisted ingest job checkpoint for this provider/version.")
    parser.add_argument("--job-state-root", help="Override build/reference_library_jobs storage location.")
    parser.add_argument("--wavelength-angstrom", type=float, default=1.5406, help="X-ray wavelength DIF peaks are re-indexed to.")
    parser.add_argument("--two-theta-min", type=float, default=5.0, help="Lower two-theta bound for emitted peaks.")
    parser.add_argument("--two-theta-max", type=float, default=90.0, help="Upper two-theta bound for emitted peaks.")
    parser.add_argument("--min-relative-intensity", type=float, default=0.01, help="Discard peaks below this normalized intensity threshold.")
    return parser.parse_args(argv)


def _download_default_archives(target_dir: Path) -> list[Path]:
    provider = provider_metadata("rruff")
    base_url = str(provider.get("download_base_url") or "").rstrip("/") + "/"
    relative_paths = [path for paths in (provider.get("default_archives") or {}).values() for path in paths]
    target_dir.mkdir(parents=True, exist_ok=True)
    archives: list[Path] = []
    with http_client() as client:
        for relative in relative_paths:
            target = target_dir / relative.replace("/", "_")
            if not target.exists():
                partial = target.with_suffix(".part")
                with client.stream("GET", base_url + relative) as response:
                    response.raise_for_status()
                    with partial.open("wb") as handle:
                        for chunk in response.iter_bytes():
                            handle.write(chunk)
                partial.replace(target)
            archives.append(target)
    return archives


def _record_sort_key(record: dict) -> tuple[str, str]:
    return (str(record.get("analysis_type") or "").upper(), str(record.get("file_name") or record.get("path") or ""))


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    archives = [Path(item) for item in args.archive]
    if args.download_defaults:
        download_dir = Path(args.download_dir) if args.download_dir else Path(tempfile.mkdtemp(prefix="rruff_download_"))
        archives.extend(_download_default_archives(download_dir))

    records: list[dict] = []
    if args.manifest:
        records.extend(read_json_records(args.manifest))
    for archive in archives:
        records.extend(iter_rruff_archive_records(archive))
    if not records:
        raise SystemExit("Provide --archive, --manifest or --download-defaults.")

    options = XRDPatternOptions(
        wavelength_angstrom=float(args.wavelength_angstrom),
        two_theta_min=float(args.two_theta_min),
        two_theta_max=float(args.two_theta_max),
        min_relative_intensity=float(args.min_relative_intensity),
    )
    summary = run_ingest_job(
        provider_id="rruff",
        records=sorted(records, key=_record_sort_key),
        normalize=functools.partial(
            normalize_rruff_record,
            generated_at=args.generated_at,
            provider_dataset_version=args.provider_dataset_version,
            options=options,
            invert_ftir=bool(args.invert_ftir),
        ),
        record_id=lambda record: str(record.get("file_name") or record.get("path") or ""),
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
