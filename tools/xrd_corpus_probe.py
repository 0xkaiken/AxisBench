"""Rank one XRD scan against the whole hosted corpus, read-only, beside the running app.

A scoring change has to be checked on real scans across every hosted candidate:
re-scoring a handful of earlier top hits misses the other ~780k references, one
of which can take the top spot under the new score. This runs a scan through the
same search the app uses and prints the top candidates with their evidence,
optionally for several ``XRD_MIN_COVERAGE_PEAKS`` values in one process.

Inside the app container (the journal holds the app's own classes, so run it there)::

    docker exec -e PYTHONPATH=/app axisbench-app nice -n 19 python -m tools.xrd_corpus_probe \\
        --journal /data/materialscope/journal/<owner>/<project>.msjournal --dataset <key>
    docker exec -e PYTHONPATH=/app axisbench-app nice -n 19 python -m tools.xrd_corpus_probe \\
        --peaks /tmp/peaks.json --wavelength 1.5406 --scan 3 90 --min-coverage-peaks 3 5 6

``--journal`` replays the dataset's saved XRD processing through
``execute_batch_template`` (full pipeline: smoothing, baseline, peak detection,
search, decision). ``--peaks`` takes a JSON list of ``{"position", "intensity"}``
in degrees 2theta and calls the hosted search directly.

Read-only by construction:

* the hosted index is read through symlinks in a private cache directory: an
  index built in the live cache directory deletes the running app's derived
  search arrays;
* the library service's token check and search audit are stubbed out;
* nothing is written to the project, and the private directory is removed on exit.
"""

from __future__ import annotations

import argparse
import json
import os
import pickle
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any

from core.hosted_library import LIBRARY_ENV_INDEX_CACHE, resolve_index_cache_root

_COMPLETE_MARKER = "complete.json"


def mirror_index_cache(live_root: Path | None, private_root: Path) -> list[Path]:
    """Link every complete XRD index under ``live_root`` into ``private_root``.

    Only the merged arrays and the completeness marker are linked; ``derived/``
    is left out, so the probe builds its own derived arrays in the private
    directory. Returns the mirrored directories.
    """
    mirrored: list[Path] = []
    if live_root is None or not live_root.is_dir():
        return mirrored
    for source in sorted(live_root.glob("xrd-*")):
        if not (source / _COMPLETE_MARKER).is_file():
            continue
        target = private_root / source.name
        target.mkdir(parents=True)
        for item in source.iterdir():
            if item.is_file():
                (target / item.name).symlink_to(item)
        mirrored.append(target)
    return mirrored


def _load_journal_dataset(journal: Path, dataset_key: str | None) -> tuple[str, Any, dict[str, Any] | None]:
    with journal.open("rb") as handle:
        state = pickle.load(handle)["state"]
    key = dataset_key or state.get("active_dataset")
    dataset = state["datasets"][key]
    saved = next(
        (
            result
            for result in (state.get("results") or {}).values()
            if isinstance(result, dict)
            and result.get("dataset_key") == key
            and str(result.get("analysis_type") or "").upper() == "XRD"
        ),
        None,
    )
    return key, dataset, saved


def _print_rows(rows: list[dict[str, Any]], top: int) -> None:
    for row in rows[:top]:
        evidence = row.get("evidence") or {}
        print(
            f"  #{row.get('rank', '?'):<2} {str(row.get('candidate_name'))[:32]:<33}"
            f" {float(row.get('normalized_score') or 0.0):.3f} {str(row.get('confidence_band')):<8}"
            f" shared={evidence.get('shared_peak_count')} det={evidence.get('detectable_reference_peak_count')}"
            f" cov={evidence.get('coverage_ratio')} obsCov={evidence.get('observed_coverage')}"
            f" shift={evidence.get('two_theta_shift_deg')} {row.get('library_provider') or ''}"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rank one XRD scan against the whole hosted corpus, read-only.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--journal", type=Path, help="Project autosave journal (.msjournal) holding the dataset.")
    source.add_argument("--peaks", type=Path, help="JSON list of observed peaks in degrees 2theta.")
    parser.add_argument("--dataset", help="Dataset key in the journal (default: the active dataset).")
    parser.add_argument("--wavelength", type=float, default=1.5406, help="With --peaks: radiation wavelength in angstrom.")
    parser.add_argument("--scan", type=float, nargs=2, metavar=("LOW", "HIGH"), help="With --peaks: scanned 2theta range.")
    parser.add_argument("--top", type=int, default=10, help="Candidates to print.")
    parser.add_argument(
        "--min-coverage-peaks", type=int, nargs="+", help="XRD_MIN_COVERAGE_PEAKS values to compare (default: the code's)."
    )
    args = parser.parse_args(argv)

    live_root = resolve_index_cache_root()
    private_root = Path(tempfile.mkdtemp(prefix="xrd-corpus-probe-"))
    try:
        mirrored = mirror_index_cache(live_root, private_root)
        os.environ[LIBRARY_ENV_INDEX_CACHE] = str(private_root)
        print(f"index cache: {live_root} -> {private_root} ({len(mirrored)} XRD index mirrored)")

        import backend.library_cloud_service as library_cloud_service
        import core.batch_runner as batch_runner
        from core.hosted_library import HostedLibraryCatalog

        service = library_cloud_service.ManagedLibraryCloudService(hosted_catalog=HostedLibraryCatalog())
        service._authorize = lambda **_kwargs: {"sub": "xrd-corpus-probe", "status": "probe"}
        service._append_audit = lambda _payload: None

        class _InProcessClient:
            configured = True

            def search(self, *, analysis_type: str, payload: dict[str, Any]) -> dict[str, Any]:
                return service.search_xrd(request_payload={**payload, "top_n": args.top}, authorization=None)

        batch_runner.get_library_cloud_client = lambda: _InProcessClient()

        if args.journal:
            key, dataset, saved = _load_journal_dataset(args.journal, args.dataset)
            if saved:
                print(f"saved: {saved['summary'].get('match_status')} {saved['summary'].get('confidence_band')}"
                      f" top={saved['summary'].get('top_candidate_name')} {saved['summary'].get('top_candidate_score')}")
        else:
            peaks = json.loads(args.peaks.read_text(encoding="utf-8"))

        for floor in args.min_coverage_peaks or [batch_runner.XRD_MIN_COVERAGE_PEAKS]:
            batch_runner.XRD_MIN_COVERAGE_PEAKS = floor
            started = time.perf_counter()
            if args.journal:
                outcome = batch_runner.execute_batch_template(
                    dataset_key=key,
                    dataset=dataset,
                    analysis_type="XRD",
                    workflow_template_id=str(((saved or {}).get("processing") or {}).get("workflow_template_id") or "xrd.general"),
                    existing_processing=(saved or {}).get("processing"),
                )
                record = outcome.get("record") or {}
                summary, rows = record.get("summary") or {}, record.get("rows") or []
            else:
                payload: dict[str, Any] = {
                    "observed_peaks": peaks,
                    "xrd_axis_role": "two_theta",
                    "xrd_wavelength_angstrom": args.wavelength,
                }
                if args.scan:
                    payload["axis"] = list(args.scan)
                response = _InProcessClient().search(analysis_type="XRD", payload=payload)
                summary, rows = response.get("summary") or {}, response.get("rows") or []
            print(
                f"\nXRD_MIN_COVERAGE_PEAKS={floor}  {time.perf_counter() - started:.1f}s  "
                f"status={summary.get('match_status')} band={summary.get('confidence_band')}"
                f" peaks={summary.get('peak_count', len(peaks) if args.peaks else None)}"
            )
            _print_rows(rows, args.top)
    finally:
        shutil.rmtree(private_root, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
