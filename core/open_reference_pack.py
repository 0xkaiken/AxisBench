"""Free, openly downloadable copy of the Open Specy reference spectra AxisBench searches.

Open Specy's reference library has mixed per-record licenses. The arrangement agreed
with Open Specy (docs/product-strategy.md) is that the Open Specy-derived pack is free
and downloadable by anyone, without an account, and that free and paid users search
the same pack. The pack is built from the hosted library itself, so the download is
always the data the app matches against.

Layout of the zip:

- ``README.md``: source, licensing, citation and how to read the arrays.
- ``manifest.json``: counts, per-record license tally, source datasets.
- ``<modality>/records.csv``: one row per spectrum, with its per-record attribution.
- ``<modality>/offsets.npy``, ``wavenumber.npy``, ``intensity.npy``: every spectrum
  concatenated; spectrum ``i`` is ``[offsets[i]:offsets[i + 1]]``.
- ``export_csv.py``: writes one two-column CSV per spectrum, for tools that want files.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
import os
import threading
import time
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

from core.hosted_library import HostedLibraryCatalog, normalize_provider_id, resolve_index_cache_root

logger = logging.getLogger(__name__)

OPENSPECY_PROVIDER_ID = "openspecy"
OPENSPECY_PACK_NAME = "axisbench-openspecy-reference-pack"
OPENSPECY_CITATION = (
    "Cowger W, Steinmetz Z, Gray A, Munno K, Lynch J, Hapich H, Primpke S, De Frond H, "
    "Rochman C, Herodotou O (2021). Microplastic Spectral Classification Needs an Open Source "
    "Community: Open Specy to the Rescue! Analytical Chemistry 93(21), 7543-7548. "
    "https://doi.org/10.1021/acs.analchem.1c00123"
)
_CHUNK_POINTS = 1 << 22  # points copied per write, so the build never holds a whole modality
RECORD_COLUMNS = (
    "index",
    "candidate_id",
    "name",
    "source_id",
    "source_url",
    "organization",
    "material_class",
    "record_license",
    "citation",
    "points",
)

_EXPORT_CSV_SCRIPT = '''"""Write every spectrum in this pack as a two-column CSV (wavenumber, intensity).

Usage: python export_csv.py [output_dir]   (needs numpy)
"""

import csv
import sys
from pathlib import Path

import numpy as np

root = Path(__file__).resolve().parent
out = Path(sys.argv[1] if len(sys.argv) > 1 else root / "csv")
for modality in ("ftir", "raman"):
    if not (root / modality / "records.csv").exists():
        continue
    offsets = np.load(root / modality / "offsets.npy")
    x = np.load(root / modality / "wavenumber.npy")
    y = np.load(root / modality / "intensity.npy")
    target = out / modality
    target.mkdir(parents=True, exist_ok=True)
    with open(root / modality / "records.csv", newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            i = int(row["index"])
            start, end = offsets[i], offsets[i + 1]
            with open(target / f"{row['candidate_id']}.csv", "w", newline="", encoding="utf-8") as spectrum:
                writer = csv.writer(spectrum)
                writer.writerow(["wavenumber_cm-1", "intensity_normalized"])
                writer.writerows(zip(x[start:end].tolist(), y[start:end].tolist()))
print(f"Wrote spectra to {out}")
'''


def openspecy_datasets(catalog: HostedLibraryCatalog) -> list[dict[str, Any]]:
    """Active hosted datasets that came from Open Specy, FTIR before Raman."""
    datasets = [
        dataset
        for dataset in catalog.active_datasets()
        if normalize_provider_id(dataset.get("provider_id") or dataset.get("provider")) == OPENSPECY_PROVIDER_ID
    ]
    return sorted(datasets, key=lambda item: (str(item.get("modality") or ""), str(item.get("dataset_id") or "")))


def _entries_stamp(catalog: HostedLibraryCatalog, dataset: dict[str, Any]) -> list[int]:
    path = catalog.root / str(dataset.get("path") or "") / "entries.jsonl"
    try:
        stat = path.stat()
    except OSError:
        return [0, 0]
    return [stat.st_mtime_ns, stat.st_size]


def pack_signature(catalog: HostedLibraryCatalog) -> str:
    """Changes whenever the published library changes, so a stale pack is rebuilt."""
    datasets = openspecy_datasets(catalog)
    body = json.dumps(
        {
            "etag": str(catalog.manifest().get("etag") or ""),
            "datasets": [str(item.get("path") or item.get("dataset_id") or "") for item in datasets],
            # Entries enriched in place (tools/enrich_hosted_library) keep the manifest as is.
            "entries": [_entries_stamp(catalog, item) for item in datasets],
        },
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(body).hexdigest()[:16]


def _readme(summary: dict[str, Any]) -> str:
    counts = summary["counts"]
    licenses = summary["record_licenses"]
    license_lines = "\n".join(f"- `{name}`: {count:,} records" for name, count in licenses.items()) or "- none recorded"
    return f"""# Open Specy reference spectra, as used by AxisBench

This pack holds every Open Specy reference spectrum that AxisBench (https://github.com/0xkaiken/AxisBench)
searches when it matches FTIR and Raman data: {counts.get("FTIR", 0):,} FTIR and
{counts.get("RAMAN", 0):,} Raman spectra. It is free and open to everyone, with no account
needed.

Built {summary["generated_at"]} from the published AxisBench library.

## Source and credit

The spectra come from the Open Specy reference library, maintained by the Moore Institute
for Plastic Pollution Research (https://openspecy.org,
https://github.com/wincowgerDEV/OpenSpecy-package). Please cite Open Specy when you use them:

{OPENSPECY_CITATION}

## Licensing

Open Specy's software is CC BY 4.0, but its reference library was contributed by many
organizations and has mixed provenance. Open Specy asks that the library data be treated as
non-commercial unless a record's contributor says otherwise. This pack does not relicense
anything: it is a free copy, and every spectrum keeps its contributing organization in
`records.csv` (`organization`). Many of the contributing libraries also ask to be cited
in a particular way; that citation is in the `citation` column. Keep that attribution,
and cite the original source too, whenever you reuse a spectrum.

Licenses stated by the source records (`record_license`; empty when the source states none):

{license_lines}

## What AxisBench changed

Only the formatting, so the spectra are easy to load: points are sorted by wavenumber,
duplicate wavenumbers and non-finite points dropped, and intensities scaled to 0-1.
Names were tidied (file-name tails removed). No spectrum was added or edited otherwise.

## Files

- `ftir/` and `raman/`, each with:
  - `records.csv`: one row per spectrum with its id, name, source link, contributing
    organization and, where the source asks for one, its citation.
  - `offsets.npy`, `wavenumber.npy`, `intensity.npy`: all spectra concatenated.
    Spectrum `i` (the `index` column) is `wavenumber[offsets[i]:offsets[i+1]]`.
- `manifest.json`: counts and the AxisBench datasets this pack was built from.
- `export_csv.py`: writes one `wavenumber,intensity` CSV per spectrum.

```python
import numpy as np, csv
offsets = np.load("ftir/offsets.npy")
x, y = np.load("ftir/wavenumber.npy"), np.load("ftir/intensity.npy")
rows = list(csv.DictReader(open("ftir/records.csv", encoding="utf-8")))
i = 0
print(rows[i]["name"], x[offsets[i]:offsets[i + 1]][:5])
```

Project repository: https://github.com/0xkaiken/AxisBench
"""


_MISSING = {"", "<na>", "na", "nan", "none", "null"}


def _text(value: Any) -> str:
    """Metadata text, with R's and pandas' missing-value spellings (``<NA>``, ``NaN``) blanked."""
    text = str(value if value is not None else "").strip()
    return "" if text.lower() in _MISSING else text


def _write_npy(archive: zipfile.ZipFile, name: str, array: np.ndarray) -> None:
    with archive.open(name, "w", force_zip64=True) as handle:
        np.lib.format.write_array(handle, np.ascontiguousarray(array), allow_pickle=False)


def _write_npy_chunks(archive: zipfile.ZipFile, name: str, total: int, chunks) -> None:
    """Stream float32 chunks into one ``.npy`` member without holding the whole array."""
    with archive.open(name, "w", force_zip64=True) as handle:
        np.lib.format.write_array_header_2_0(handle, {"descr": "<f4", "fortran_order": False, "shape": (total,)})
        for chunk in chunks:
            handle.write(np.ascontiguousarray(chunk, dtype="<f4").tobytes())


def build_openspecy_pack(catalog: HostedLibraryCatalog, destination: str | Path) -> dict[str, Any]:
    """Write the pack zip to ``destination`` (atomically) and return its summary."""
    destination = Path(destination)
    datasets = openspecy_datasets(catalog)
    if not datasets:
        raise LookupError("The hosted library has no Open Specy datasets.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(destination.name + ".part")
    counts: Counter[str] = Counter()
    licenses: Counter[str] = Counter()
    sources: list[dict[str, Any]] = []
    by_modality: dict[str, list[dict[str, Any]]] = {}
    for dataset in datasets:
        by_modality.setdefault(str(dataset.get("modality") or "").upper(), []).append(dataset)

    with zipfile.ZipFile(partial, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for modality, group in sorted(by_modality.items()):
            folder = modality.lower()
            records = io.StringIO()
            writer = csv.writer(records)
            writer.writerow(RECORD_COLUMNS)
            offsets: list[int] = [0]
            loaded = [catalog.dataset_arrays(dataset) for dataset in group]
            for payload, rows, dataset_offsets, _arrays in loaded:
                sources.append(
                    {
                        "dataset_id": str(payload.get("dataset_id") or ""),
                        "modality": modality,
                        "dataset_version": str(payload.get("dataset_version") or ""),
                        "provider_dataset_version": str(payload.get("provider_dataset_version") or ""),
                        "published_at": str(payload.get("published_at") or ""),
                        "records": len(rows),
                    }
                )
                for position, row in enumerate(rows):
                    start, end = int(dataset_offsets[position]), int(dataset_offsets[position + 1])
                    record_license = _text(row.get("record_license"))
                    licenses[record_license or "not stated"] += 1
                    writer.writerow(
                        (
                            len(offsets) - 1,
                            _text(row.get("candidate_id")),
                            _text(row.get("candidate_name")),
                            _text(row.get("source_id")),
                            _text(row.get("source_url")),
                            _text(row.get("organization")),
                            _text(row.get("material_class")),
                            record_license,
                            _text(row.get("citation")),
                            end - start,
                        )
                    )
                    offsets.append(offsets[-1] + end - start)
            counts[modality] = len(offsets) - 1
            archive.writestr(f"{folder}/records.csv", records.getvalue())
            _write_npy(archive, f"{folder}/offsets.npy", np.asarray(offsets, dtype=np.int64))
            # Rows are in array order (dataset_arrays checks it), so each dataset's flat
            # arrays are copied whole, in the same order as records.csv.
            for array_name, member in (("axis", "wavenumber"), ("signal", "intensity")):
                _write_npy_chunks(
                    archive,
                    f"{folder}/{member}.npy",
                    offsets[-1],
                    (
                        arrays[array_name][start : min(start + _CHUNK_POINTS, int(dataset_offsets[len(rows)]))]
                        for _p, rows, dataset_offsets, arrays in loaded
                        for start in range(0, int(dataset_offsets[len(rows)]), _CHUNK_POINTS)
                    ),
                )

        summary = {
            "name": OPENSPECY_PACK_NAME,
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "signature": pack_signature(catalog),
            "counts": dict(counts),
            "record_licenses": dict(licenses.most_common()),
            "source": "https://openspecy.org",
            "citation": OPENSPECY_CITATION,
            "datasets": sources,
        }
        archive.writestr("manifest.json", json.dumps(summary, indent=2))
        archive.writestr("README.md", _readme(summary))
        archive.writestr("export_csv.py", _EXPORT_CSV_SCRIPT)
    os.replace(partial, destination)
    return summary


class OpenReferencePack:
    """The pack on disk, rebuilt in the background when the hosted library changes."""

    def __init__(self, catalog: HostedLibraryCatalog, cache_dir: str | Path | None = None) -> None:
        self.catalog = catalog
        root = Path(cache_dir) if cache_dir else (resolve_index_cache_root() or Path("build")) / "open-data"
        self.cache_dir = root
        self._lock = threading.Lock()
        self._building: threading.Thread | None = None

    def path(self) -> Path:
        return self.cache_dir / f"{OPENSPECY_PACK_NAME}-{pack_signature(self.catalog)}.zip"

    def available(self) -> bool:
        return bool(openspecy_datasets(self.catalog))

    def ready_path(self) -> Path | None:
        """The current pack if it is built; otherwise start a build and return ``None``."""
        path = self.path()
        if path.is_file():
            return path
        self.build_in_background()
        return None

    def build_in_background(self) -> threading.Thread | None:
        with self._lock:
            if self._building is not None and self._building.is_alive():
                return self._building
            if not self.available():
                return None
            target = self.path()
            if target.is_file():
                return None

            def _build() -> None:
                started = time.monotonic()
                try:
                    summary = build_openspecy_pack(self.catalog, target)
                except Exception:  # noqa: BLE001 - a failed build must not take the app down; the next request retries
                    logger.exception("Open Specy reference pack build failed")
                    return
                for stale in self.cache_dir.glob(f"{OPENSPECY_PACK_NAME}-*.zip"):
                    if stale != target:
                        stale.unlink(missing_ok=True)
                logger.info("Open Specy reference pack built in %.1fs: %s", time.monotonic() - started, summary["counts"])

            self._building = threading.Thread(target=_build, name="openspecy-pack-build", daemon=True)
            self._building.start()
            return self._building
