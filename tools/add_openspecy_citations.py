"""Add each Open Specy record's own citation to an already published hosted library, in place.

Many libraries inside Open Specy ask to be cited in a particular way, and the Open Specy
metadata carries that citation per record. Libraries published before the ingest kept it
lack the field. This reads the citations from the Open Specy library ``.rds`` (metadata
only) and writes them into the Open Specy datasets' ``entries.jsonl``. Line order,
``array_index`` and the spectrum arrays stay as they are, so nothing is re-ingested; each
file is replaced atomically and the app picks up the new mtime on its next search.

    python -m tools.add_openspecy_citations --hosted-root <root> --input-rds raw.rds          # report only
    python -m tools.add_openspecy_citations --hosted-root <root> --input-rds raw.rds --write  # apply

The production app mounts the library read-only; run it from a one-off container of the
app image with the library mounted writable (see deploy/oracle/README.md).
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from core.hosted_library import normalize_provider_id
from tools.library_ingest.providers import load_openspecy_citations


def add_openspecy_citations(hosted_root: str | Path, citations: dict[str, str], *, write: bool = False) -> dict[str, Any]:
    root = Path(hosted_root)
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    report: dict[str, Any] = {"hosted_root": str(root), "citations_in_source": len(citations), "written": write, "datasets": []}
    for dataset in manifest.get("datasets") or []:
        if not dataset.get("active", True):
            continue
        if normalize_provider_id(dataset.get("provider_id") or dataset.get("provider")) != "openspecy":
            continue
        path = root / str(dataset.get("path") or "") / "entries.jsonl"
        if not path.is_file():
            continue
        total = added = 0
        part = path.with_name(path.name + ".citations.part")
        handle = part.open("w", encoding="utf-8", newline="\n") if write else None
        try:
            with path.open(encoding="utf-8") as source:
                for line in source:
                    if not line.strip():
                        continue
                    entry = json.loads(line)
                    total += 1
                    citation = citations.get(str(entry.get("source_id") or ""))
                    if citation and entry.get("citation") != citation:
                        entry["citation"] = citation
                        added += 1
                    if handle is not None:
                        handle.write(json.dumps(entry, ensure_ascii=False))
                        handle.write("\n")
        finally:
            if handle is not None:
                handle.close()
        if write and added:
            os.replace(part, path)
        elif write:
            part.unlink(missing_ok=True)
        # Report-only runs create nothing, so they also work on a read-only mount.
        report["datasets"].append({"dataset": str(dataset.get("dataset_id") or path.parent.name), "entries": total, "citations_added": added})
    return report


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--hosted-root", required=True, help="Hosted library root (the folder holding manifest.json).")
    parser.add_argument("--input-rds", required=True, help="Open Specy library .rds (e.g. https://osf.io/download/kzv3n/).")
    parser.add_argument("--write", action="store_true", help="Rewrite entries.jsonl files; without it only report.")
    args = parser.parse_args(argv)
    citations = load_openspecy_citations(args.input_rds)
    print(json.dumps(add_openspecy_citations(args.hosted_root, citations, write=args.write), indent=2))


if __name__ == "__main__":
    main()
