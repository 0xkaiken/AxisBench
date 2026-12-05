"""Apply tools.library_ingest.enrich to an already published hosted library, in place.

Only ``entries.jsonl`` (names, formulas) is rewritten: line order, ``array_index``
and the spectrum/peak arrays stay as they are, so no re-ingest or re-publish is
needed. Each file is replaced atomically; the app notices the new mtime and
rebuilds that modality's index on its next search.

Run it from the repository root (or the app image, whose working directory is the
repository) as a module:

    python -m tools.enrich_hosted_library --hosted-root build/reference_library_hosted          # report only
    python -m tools.enrich_hosted_library --hosted-root build/reference_library_hosted --write  # apply

The production app mounts the library read-only, so apply it there from a one-off
container of the app image with the library mounted writable (see deploy/oracle/README.md).
"""

from __future__ import annotations

import argparse
import json
import os
from collections import Counter
from pathlib import Path
from typing import Any

from tools.library_ingest.enrich import enrich_entry, rruff_index


def _dataset_entry_files(hosted_root: Path) -> list[tuple[dict[str, Any], Path]]:
    manifest = json.loads((hosted_root / "manifest.json").read_text(encoding="utf-8"))
    files = []
    for dataset in manifest.get("datasets") or []:
        if not dataset.get("active", True):
            continue
        path = hosted_root / str(dataset.get("path") or "") / "entries.jsonl"
        if path.is_file():
            files.append((dataset, path))
    return files


def _read_entries(path: Path):
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def enrich_hosted_library(hosted_root: str | Path, *, write: bool = False) -> dict[str, Any]:
    root = Path(hosted_root)
    files = _dataset_entry_files(root)
    index = rruff_index(entry for _dataset, path in files for entry in _read_entries(path))
    report: dict[str, Any] = {"hosted_root": str(root), "rruff_samples": len(index.samples), "rruff_species": len(index.species), "written": write, "datasets": []}
    for dataset, path in files:
        changed: Counter[str] = Counter()
        sources: Counter[str] = Counter()
        total = 0
        part = path.with_name(path.name + ".enrich.part")
        handle = part.open("w", encoding="utf-8", newline="\n") if write else None
        try:
            for entry in _read_entries(path):
                total += 1
                fields = enrich_entry(entry, index=index)
                changed.update(fields)
                if "formula" in fields:
                    sources[str(entry.get("formula_source"))] += 1
                if handle is not None:
                    handle.write(json.dumps(entry, ensure_ascii=False))
                    handle.write("\n")
        finally:
            if handle is not None:
                handle.close()
        if write:
            if changed:
                os.replace(part, path)
            else:
                part.unlink(missing_ok=True)
        report["datasets"].append(
            {
                "dataset": str(dataset.get("dataset_id") or path.parent.name),
                "entries": total,
                "formulas_added": changed["formula"],
                "names_cleaned": changed["candidate_name"],
                "formula_sources": dict(sources),
            }
        )
    return report


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--hosted-root", required=True, help="Hosted library root (the folder holding manifest.json).")
    parser.add_argument("--write", action="store_true", help="Rewrite entries.jsonl files; without it only report.")
    args = parser.parse_args(argv)
    print(json.dumps(enrich_hosted_library(args.hosted_root, write=args.write), indent=2))


if __name__ == "__main__":
    main()
