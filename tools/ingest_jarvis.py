"""Normalize JARVIS-DFT 3D structures into tooling-only XRD reference-library packages."""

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
    utcnow_iso,
)
from tools.library_ingest.providers import (
    XRDPatternOptions,
    jarvis_float,
    load_jarvis_records,
    normalize_jarvis_record,
    provider_metadata,
)
from tools.library_ingest.runner import run_ingest_job


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    provider = provider_metadata("jarvis")
    parser = argparse.ArgumentParser(description="Normalize JARVIS-DFT structures into intermediate package_spec.json + entries.jsonl outputs.")
    parser.add_argument("--input-json", help="JARVIS dft_3d dump (.json or figshare .json.zip) or a fixture list of {jid, atoms, ...}.")
    parser.add_argument("--download", action="store_true", help="Download the dft_3d dump pinned in provider_sources.json (~50 MB zipped).")
    parser.add_argument("--download-dir", help="Where --download keeps the zip. Defaults to a temp directory.")
    parser.add_argument(
        "--max-ehull",
        type=float,
        default=0.1,
        help="Skip structures more than this many eV/atom above the convex hull. Records without ehull are kept. Use a negative value to disable.",
    )
    parser.add_argument("--jid", action="append", default=[], help="Only ingest these JARVIS ids. Repeatable.")
    parser.add_argument("--limit", type=int, default=0, help="Stop after this many records (after filtering). 0 means no limit.")
    parser.add_argument("--output-root", default=str(BUILD_ROOT), help="Normalized output root. Provider packages are written beneath this directory.")
    parser.add_argument("--generated-at", default=utcnow_iso(), help="ISO-8601 generation timestamp for emitted packages.")
    parser.add_argument(
        "--provider-dataset-version",
        default=str(provider.get("dataset_version") or ""),
        help="Version token recorded in package_spec.json. Defaults to the pinned dump date.",
    )
    parser.add_argument("--chunk-size", type=int, default=500, help="Maximum entries per emitted normalized package.")
    parser.add_argument("--workers", type=int, default=1, help="Worker processes.")
    parser.add_argument("--timeout-seconds", type=int, default=0, help="Per-record time limit (POSIX only). 0 disables it.")
    parser.add_argument("--progress-every", type=int, default=0, help="Print a progress line every N records.")
    parser.add_argument("--checkpoint-every", type=int, default=100, help="Records between job-state checkpoints.")
    parser.add_argument("--resume", action="store_true", help="Resume from the persisted ingest job checkpoint for this provider/version.")
    parser.add_argument("--job-state-root", help="Override build/reference_library_jobs storage location.")
    parser.add_argument("--wavelength-angstrom", type=float, default=1.5406, help="X-ray wavelength used to calculate powder patterns.")
    parser.add_argument("--two-theta-min", type=float, default=5.0, help="Lower two-theta bound for emitted peaks.")
    parser.add_argument("--two-theta-max", type=float, default=90.0, help="Upper two-theta bound for emitted peaks.")
    parser.add_argument("--min-relative-intensity", type=float, default=0.01, help="Discard peaks below this normalized intensity threshold.")
    return parser.parse_args(argv)


def _download_dataset(target_dir: Path) -> Path:
    provider = provider_metadata("jarvis")
    url = str(provider.get("dataset_url") or "")
    target = target_dir / f"jdft_3d-{provider.get('dataset_version') or 'latest'}.json.zip"
    if target.exists():
        return target
    target_dir.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".part")
    with http_client() as client, client.stream("GET", url) as response:
        response.raise_for_status()
        with partial.open("wb") as handle:
            for chunk in response.iter_bytes():
                handle.write(chunk)
    partial.replace(target)
    return target


def select_jarvis_records(records: list[dict], *, max_ehull: float, jids: list[str], limit: int) -> list[dict]:
    wanted = {jid.strip() for jid in jids if jid.strip()}
    selected: list[dict] = []
    for record in sorted(records, key=lambda item: str(item.get("jid") or "")):
        if wanted and str(record.get("jid") or "") not in wanted:
            continue
        ehull = jarvis_float(record.get("ehull"))
        if max_ehull >= 0 and ehull is not None and ehull > max_ehull:
            continue
        selected.append(record)
        if limit > 0 and len(selected) >= limit:
            break
    return selected


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    source = args.input_json
    if args.download:
        download_dir = Path(args.download_dir) if args.download_dir else Path(tempfile.mkdtemp(prefix="jarvis_download_"))
        source = str(_download_dataset(download_dir))
    if not source:
        raise SystemExit("Provide --input-json or --download.")

    records = select_jarvis_records(
        load_jarvis_records(source),
        max_ehull=float(args.max_ehull),
        jids=list(args.jid),
        limit=int(args.limit),
    )
    if not records:
        raise SystemExit("No JARVIS records left after filtering.")

    options = XRDPatternOptions(
        wavelength_angstrom=float(args.wavelength_angstrom),
        two_theta_min=float(args.two_theta_min),
        two_theta_max=float(args.two_theta_max),
        min_relative_intensity=float(args.min_relative_intensity),
    )
    summary = run_ingest_job(
        provider_id="jarvis",
        records=records,
        normalize=functools.partial(
            normalize_jarvis_record,
            generated_at=args.generated_at,
            provider_dataset_version=args.provider_dataset_version,
            options=options,
        ),
        record_id=lambda record: str(record.get("jid") or ""),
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
