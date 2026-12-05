"""Provider-specific normalization helpers for reference-library ingest."""

from __future__ import annotations

import json
import re
import tarfile
import zipfile
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .common import (
    BUILDER_VERSION,
    NORMALIZED_SCHEMA_VERSION,
    ChunkedPackageEmitter,
    bragg_two_theta_from_d_spacing,
    canonicalize_axis_signal,
    d_spacing_from_two_theta,
    download_text,
    ensure_dir,
    iter_jsonl,
    load_provider_sources,
    normalize_xrd_peaks,
    parse_jcamp_xy,
    provider_output_root,
    read_json_records,
    safe_slug,
    sorted_entries,
)
from .schema import normalized_spectral_entry, normalized_xrd_entry


@dataclass(frozen=True)
class XRDPatternOptions:
    wavelength_angstrom: float = 1.5406
    two_theta_min: float = 5.0
    two_theta_max: float = 90.0
    min_relative_intensity: float = 0.01


def _provider_meta(provider_id: str) -> dict[str, Any]:
    payload = load_provider_sources().get(provider_id) or {}
    if not isinstance(payload, dict):
        payload = {}
    return payload


def provider_metadata(provider_id: str) -> dict[str, Any]:
    return dict(_provider_meta(provider_id))


def _first_non_empty(mapping: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = mapping.get(key)
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return ""


def _coerce_float_list(value: Any) -> list[float]:
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        if text.startswith("["):
            try:
                return [float(item) for item in json.loads(text)]
            except (TypeError, ValueError, json.JSONDecodeError):
                return []
        parts = [item for item in text.replace(";", ",").replace(" ", ",").split(",") if item]
        try:
            return [float(item) for item in parts]
        except ValueError:
            return []
    if isinstance(value, Iterable):
        floats: list[float] = []
        for item in value:
            try:
                floats.append(float(item))
            except (TypeError, ValueError):
                continue
        return floats
    return []


def _load_text_record(record: dict[str, Any], *, text_keys: tuple[str, ...], path_keys: tuple[str, ...], url_keys: tuple[str, ...]) -> str:
    for key in text_keys:
        text = _first_non_empty(record, key)
        if text:
            return text
    for key in path_keys:
        path_text = _first_non_empty(record, key)
        if path_text:
            return Path(path_text).read_text(encoding="utf-8")
    for key in url_keys:
        url = _first_non_empty(record, key)
        if url:
            return download_text(url)
    raise ValueError(f"Record is missing a usable source payload: keys={text_keys + path_keys + url_keys}")


def _require_pymatgen() -> tuple[Any, Any]:
    try:
        from pymatgen.analysis.diffraction.xrd import XRDCalculator
        from pymatgen.core import Structure
    except ImportError as exc:  # pragma: no cover - exercised only when optional deps missing
        raise RuntimeError(
            "pymatgen is required for COD and Materials Project ingest. Install requirements.txt."
        ) from exc
    return Structure, XRDCalculator


def _structure_from_record(record: dict[str, Any]) -> Any:
    Structure, _ = _require_pymatgen()

    structure_payload = record.get("structure")
    if isinstance(structure_payload, dict):
        return Structure.from_dict(structure_payload)
    if isinstance(structure_payload, str) and structure_payload.strip().startswith("{"):
        return Structure.from_dict(json.loads(structure_payload))

    cif_text = _load_text_record(
        record,
        text_keys=("structure_cif", "cif"),
        path_keys=("structure_cif_path", "cif_path"),
        url_keys=("structure_cif_url", "cif_url"),
    )
    try:
        return Structure.from_str(cif_text, fmt="cif")
    except ValueError:
        # Mineral CIFs (beryls, zeolites, ...) often list several partially occupied
        # species on one site whose occupancies sum past 1; pymatgen's default
        # tolerance rejects the whole file. Parsing leniently rescales them to 1.
        from pymatgen.io.cif import CifParser

        structures = CifParser.from_str(cif_text, occupancy_tolerance=100.0).parse_structures(primitive=False)
        if not structures:
            raise
        return structures[0]


def _xrd_peaks_from_structure(structure: Any, *, options: XRDPatternOptions) -> list[dict[str, float]]:
    _, XRDCalculator = _require_pymatgen()
    calculator = XRDCalculator(wavelength=options.wavelength_angstrom)
    pattern = calculator.get_pattern(
        structure,
        two_theta_range=(float(options.two_theta_min), float(options.two_theta_max)),
    )
    positions = [float(value) for value in getattr(pattern, "x", [])]
    intensities = [float(value) for value in getattr(pattern, "y", [])]
    if not positions or not intensities:
        return []
    max_intensity = max(intensities) or 0.0
    if max_intensity <= 0.0:
        return []

    peaks: list[dict[str, float]] = []
    for position, intensity in zip(positions, intensities):
        relative = intensity / max_intensity
        if relative < float(options.min_relative_intensity):
            continue
        d_spacing = d_spacing_from_two_theta(position, float(options.wavelength_angstrom))
        if d_spacing is None:
            continue
        peaks.append(
            {
                "position": position,
                "intensity": relative,
                "d_spacing": d_spacing,
            }
        )
    return normalize_xrd_peaks(peaks)


def normalize_cod_record(
    record: dict[str, Any],
    *,
    generated_at: str,
    provider_dataset_version: str,
    options: XRDPatternOptions,
) -> dict[str, Any]:
    provider = _provider_meta("cod")
    source_id = _first_non_empty(record, "source_id", "cod_id", "id")
    if not source_id:
        raise ValueError("COD record is missing source_id.")
    cif_path = _first_non_empty(record, "structure_cif_path", "cif_path")
    if not _first_non_empty(record, "structure_cif", "cif") and cif_path:
        # Read the file here, in the worker: recent COD CIFs embed raw reflection data and a
        # few thousand of them run to gigabytes, far too much to hold in one manifest.
        record = {**record, "structure_cif": Path(cif_path).read_bytes().decode("utf-8", errors="replace")}
    structure = _structure_from_record(record)
    # Bulk-archive records carry the CIF text; its mineral/common name beats a bare formula.
    cif_names = parse_rod_metadata(str(record.get("structure_cif") or ""))
    candidate_name = (
        _first_non_empty(record, "candidate_name")
        or cif_names.get("_chemical_name_mineral")
        or cif_names.get("_chemical_name_common")
        or _first_non_empty(record, "formula", "name")
        or str(structure.composition.reduced_formula)
    )
    entry = normalized_xrd_entry(
        candidate_id=_first_non_empty(record, "candidate_id") or f"cod_{safe_slug(source_id)}",
        candidate_name=candidate_name,
        provider=str(provider.get("provider_name") or "COD"),
        source_id=source_id,
        source_url=_first_non_empty(record, "source_url") or str(provider.get("cif_base_url") or "").format(source_id=source_id),
        peaks=_xrd_peaks_from_structure(structure, options=options),
        generated_at=generated_at,
        provider_dataset_version=provider_dataset_version,
        builder_version=BUILDER_VERSION,
        normalized_schema_version=NORMALIZED_SCHEMA_VERSION,
    )
    formula = _first_non_empty(record, "formula") or str(structure.composition.reduced_formula)
    if formula:
        entry["formula"] = formula
    return entry


def normalize_cod_xrd_record(
    record: dict[str, Any],
    *,
    generated_at: str,
    provider_dataset_version: str,
    options: XRDPatternOptions,
) -> tuple[str, dict[str, Any]]:
    """``normalize_cod_record`` in the ``(analysis_type, entry)`` shape the ingest runner expects."""
    return "XRD", normalize_cod_record(
        record,
        generated_at=generated_at,
        provider_dataset_version=provider_dataset_version,
        options=options,
    )


def iter_cod_archive_records(path: str | Path) -> Iterator[dict[str, Any]]:
    """Stream ``{source_id, structure_cif}`` records from the COD bulk archive without extracting it.

    ``cod-cifs-mysql.txz`` unpacks to well over 100 GB, so members are read one
    at a time in archive order (stable across runs of the same release).
    """
    with tarfile.open(str(path), mode="r|*") as archive:
        for member in archive:
            if not member.isfile() or not member.name.endswith(".cif"):
                continue
            handle = archive.extractfile(member)
            if handle is None:
                continue
            yield {
                "source_id": Path(member.name).stem,
                "structure_cif": decode_provider_text(handle.read()),
            }


# MP_SEARCH_NOTE: mp-api includes GNoME structures by default (include_gnome=True) for
# accounts that accepted the GNoME terms. GNoME is licensed for non-commercial use only,
# while core Materials Project data is CC BY 4.0, so the library never asks for it.


def fetch_materials_project_records(*, api_key: str, material_ids: Iterable[str]) -> list[dict[str, Any]]:
    try:
        from mp_api.client import MPRester
    except ImportError as exc:  # pragma: no cover - exercised only when optional deps missing
        raise RuntimeError(
            "mp-api is required for live Materials Project ingest. Install requirements.txt."
        ) from exc

    ordered_ids = [str(item).strip() for item in material_ids if str(item).strip()]
    if not ordered_ids:
        return []

    with MPRester(api_key) as client:
        docs = client.materials.summary.search(
            material_ids=ordered_ids,
            fields=["material_id", "formula_pretty", "structure", "last_updated"],
            include_gnome=False,  # GNoME is non-commercial only; see MP_SEARCH_NOTE
        )

    records: list[dict[str, Any]] = []
    for doc in docs:
        if hasattr(doc, "model_dump"):
            records.append(dict(doc.model_dump()))
        elif hasattr(doc, "dict"):
            records.append(dict(doc.dict()))
        else:
            records.append(dict(doc))
    return records


def _mp_doc_to_record(doc: Any) -> dict[str, Any]:
    payload = doc.model_dump() if hasattr(doc, "model_dump") else dict(doc)
    structure = getattr(doc, "structure", None) or payload.get("structure")
    return {
        "material_id": str(payload.get("material_id") or ""),
        "formula_pretty": str(payload.get("formula_pretty") or ""),
        "last_updated": str(payload.get("last_updated") or ""),
        "structure": structure.as_dict() if hasattr(structure, "as_dict") else structure,
    }


def iter_materials_project_cache(cache_path: str | Path) -> Iterator[dict[str, Any]]:
    """Stream a ``fetch_all_materials_project_records`` JSONL cache one record at a time (file order)."""
    yield from iter_jsonl(cache_path)


def fetch_all_materials_project_records(*, api_key: str, cache_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Every non-deprecated Materials Project material with its structure.

    The API returns ~150k documents; they are written to ``cache_path`` as JSONL
    so a rerun (or a resumed ingest) reads the file instead of the API.
    """
    cache = Path(cache_path) if cache_path else None
    if cache is not None and cache.exists():
        return list(iter_jsonl(cache))
    try:
        from mp_api.client import MPRester
    except ImportError as exc:  # pragma: no cover - exercised only when optional deps missing
        raise RuntimeError("mp-api is required for live Materials Project ingest. Install requirements.txt.") from exc

    with MPRester(api_key) as client:
        docs = client.materials.summary.search(
            deprecated=False,
            fields=["material_id", "formula_pretty", "structure", "last_updated"],
            include_gnome=False,  # GNoME is non-commercial only; see MP_SEARCH_NOTE
        )
    records = [_mp_doc_to_record(doc) for doc in docs]
    records = [record for record in records if record["material_id"] and record["structure"]]
    if cache is not None:
        cache.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache.with_suffix(cache.suffix + ".part")
        with tmp.open("w", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps(record, default=str))
                handle.write("\n")
        tmp.replace(cache)
    return records


def normalize_materials_project_xrd_record(
    record: dict[str, Any],
    *,
    generated_at: str,
    provider_dataset_version: str,
    options: XRDPatternOptions,
) -> tuple[str, dict[str, Any]]:
    """``normalize_materials_project_record`` in the runner's ``(analysis_type, entry)`` shape."""
    return "XRD", normalize_materials_project_record(
        record,
        generated_at=generated_at,
        provider_dataset_version=provider_dataset_version,
        options=options,
    )


def normalize_materials_project_record(
    record: dict[str, Any],
    *,
    generated_at: str,
    provider_dataset_version: str,
    options: XRDPatternOptions,
) -> dict[str, Any]:
    provider = _provider_meta("materials_project")
    source_id = _first_non_empty(record, "material_id", "source_id", "id")
    if not source_id:
        raise ValueError("Materials Project record is missing material_id.")
    structure = _structure_from_record(record)
    candidate_name = _first_non_empty(record, "candidate_name", "formula_pretty", "formula", "name") or str(structure.composition.reduced_formula)
    entry = normalized_xrd_entry(
        candidate_id=_first_non_empty(record, "candidate_id") or f"materials_project_{safe_slug(source_id)}",
        candidate_name=candidate_name,
        provider=str(provider.get("provider_name") or "Materials Project"),
        source_id=source_id,
        source_url=_first_non_empty(record, "source_url") or str(provider.get("material_base_url") or "").format(source_id=source_id),
        peaks=_xrd_peaks_from_structure(structure, options=options),
        generated_at=generated_at,
        provider_dataset_version=provider_dataset_version,
        builder_version=BUILDER_VERSION,
        normalized_schema_version=NORMALIZED_SCHEMA_VERSION,
    )
    formula = _first_non_empty(record, "formula_pretty", "formula") or str(structure.composition.reduced_formula)
    if formula:
        entry["formula"] = formula
    last_updated = _first_non_empty(record, "last_updated")
    if last_updated:
        entry["last_updated"] = last_updated
    return entry


def load_openspecy_records(*, input_json: str | Path | None = None, input_rds: str | Path | None = None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if input_json:
        rows.extend(read_json_records(input_json))
    if input_rds:
        rows.extend(_load_openspecy_rds(input_rds))
    return rows


def _load_openspecy_rds(path: str | Path) -> list[dict[str, Any]]:
    try:
        import pyreadr
    except ImportError as exc:  # pragma: no cover - exercised only when optional deps missing
        raise RuntimeError(
            "pyreadr is required for raw OpenSpecy RDS ingest. Install requirements.txt."
        ) from exc

    try:
        result = pyreadr.read_r(str(path))
    except Exception:  # noqa: BLE001 - pyreadr cannot read the OpenSpecy S3 list; fall back to rdata
        return _load_openspecy_library_object(path)
    records: list[dict[str, Any]] = []
    for frame in result.values():
        if frame is None:
            continue
        records.extend(_dataframe_to_spectral_records(frame))
    return records


_OPENSPECY_METADATA_FIELDS = (
    "spectrum_type",
    "spectrum_identity",
    "material_class",
    "organization",
    "license",
    "intensity_units",
    "url",
    "citation",
)


def _metadata_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value != value:
        return ""
    text = str(value).strip()
    # pandas renders R's NA as "<NA>"; it is as empty as the others.
    return "" if text.lower() in {"nan", "na", "none", "<na>"} else text


def _load_openspecy_library_object(path: str | Path) -> list[dict[str, Any]]:
    """Read an OpenSpecy library ``.rds`` (an S3 ``OpenSpecy`` list) with the ``rdata`` package.

    The object holds one shared ``wavenumber`` axis, a ``spectra`` table with one
    column per spectrum (NaN outside each spectrum's measured range) and a
    ``metadata`` table with one row per spectrum, in the same order.
    """
    try:
        import rdata
    except ImportError as exc:  # pragma: no cover - exercised only when optional deps missing
        raise RuntimeError("The rdata package is required to read OpenSpecy library .rds files.") from exc
    import warnings

    import numpy as np

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # rdata warns about the unknown data.table / OpenSpecy R classes
        library = rdata.conversion.convert(rdata.parser.parse_file(str(path)), default_encoding="utf-8")
    axis = np.asarray(library["wavenumber"], dtype=float)
    spectra = library["spectra"]
    metadata = library["metadata"]
    if spectra.shape[1] != len(metadata):
        raise ValueError(f"OpenSpecy spectra ({spectra.shape[1]}) and metadata ({len(metadata)}) disagree.")
    values = spectra.to_numpy(dtype=float)
    columns = list(metadata.columns)
    records: list[dict[str, Any]] = []
    for index, row in enumerate(metadata.itertuples(index=False, name=None)):
        meta = {key: _metadata_text(value) for key, value in zip(columns, row, strict=True) if key in _OPENSPECY_METADATA_FIELDS or key == "sample_name"}
        signal = values[:, index]
        mask = np.isfinite(signal)
        # Spectra OpenSpecy imported from RRUFF keep the RRUFF file name as their identity
        # ("calcite__r040070__raman__785__..."); the material is the first segment.
        identity = meta.get("spectrum_identity", "").split("__", 1)[0].strip()
        records.append(
            {
                "source_id": meta.get("sample_name") or str(spectra.columns[index]),
                "candidate_name": identity[:1].upper() + identity[1:] if identity else "",
                "analysis_type": meta.get("spectrum_type", ""),
                "axis": axis[mask].tolist(),
                "signal": signal[mask].tolist(),
                "invert_signal": meta.get("intensity_units", "").lower() == "transmittance",
                "source_url": meta.get("url", ""),
                **{f"openspecy_{key}": meta.get(key, "") for key in ("material_class", "organization", "license", "citation", "intensity_units")},
            }
        )
    return records


def load_openspecy_citations(path: str | Path) -> dict[str, str]:
    """``source_id -> citation`` for every OpenSpecy library record that names one.

    Keyed exactly like ``_load_openspecy_library_object`` keys its records, so an
    already published library can be given its citations without a re-ingest.
    """
    import rdata
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        library = rdata.conversion.convert(rdata.parser.parse_file(str(path)), default_encoding="utf-8")
    spectra = library["spectra"]
    metadata = library["metadata"]
    columns = list(metadata.columns)
    citations: dict[str, str] = {}
    for index, row in enumerate(metadata.itertuples(index=False, name=None)):
        meta = {key: _metadata_text(value) for key, value in zip(columns, row, strict=True) if key in {"sample_name", "citation"}}
        if meta.get("citation"):
            citations[meta.get("sample_name") or str(spectra.columns[index])] = meta["citation"]
    return citations


def _dataframe_to_spectral_records(frame: Any) -> list[dict[str, Any]]:
    columns = [str(column) for column in getattr(frame, "columns", [])]
    numeric_columns = [column for column in columns if _looks_like_float(column)]
    records: list[dict[str, Any]] = []
    if len(numeric_columns) >= 3:
        axis = [float(column) for column in numeric_columns]
        for row in frame.to_dict(orient="records"):
            signal = [row.get(column) for column in numeric_columns]
            metadata = {str(key): value for key, value in row.items() if str(key) not in numeric_columns}
            metadata["axis"] = axis
            metadata["signal"] = signal
            records.append(metadata)
        return records

    x_key = _find_column(columns, "axis", "wavenumber", "raman_shift", "wn", "x")
    y_key = _find_column(columns, "signal", "intensity", "value", "absorbance", "transmittance", "y")
    id_key = _find_column(columns, "source_id", "spectrum_id", "id", "spec_id", "name")
    if not x_key or not y_key:
        return records

    grouped: dict[str, dict[str, Any]] = {}
    for row in frame.to_dict(orient="records"):
        group_id = str(row.get(id_key) if id_key else len(grouped)).strip() or str(len(grouped) + 1)
        bucket = grouped.setdefault(group_id, {"axis": [], "signal": []})
        bucket["axis"].append(row.get(x_key))
        bucket["signal"].append(row.get(y_key))
        for key, value in row.items():
            token = str(key)
            if token in {x_key, y_key}:
                continue
            bucket.setdefault(token, value)
    return list(grouped.values())


def _looks_like_float(value: str) -> bool:
    try:
        float(str(value).strip())
    except ValueError:
        return False
    return True


def _find_column(columns: list[str], *candidates: str) -> str:
    lowered = {column.lower(): column for column in columns}
    for candidate in candidates:
        if candidate.lower() in lowered:
            return lowered[candidate.lower()]
    for column in columns:
        token = column.lower()
        if any(candidate.lower() in token for candidate in candidates):
            return column
    return ""


def _analysis_type_from_record(record: dict[str, Any], *, default: str = "") -> str:
    for key in ("analysis_type", "modality", "mode", "spectrum_type", "instrument_type", "technique"):
        token = _first_non_empty(record, key).upper()
        if not token:
            continue
        if "RAMAN" in token:
            return "RAMAN"
        if token in {"FTIR", "IR", "ATR-FTIR", "ATR_FTIR"} or "FTIR" in token or token == "IR":
            return "FTIR"
    return default.strip().upper()


def normalize_openspecy_record(
    record: dict[str, Any],
    *,
    generated_at: str,
    provider_dataset_version: str,
    default_analysis_type: str = "",
    invert_signal: bool = False,
) -> tuple[str, dict[str, Any]]:
    provider = _provider_meta("openspecy")
    analysis_type = _analysis_type_from_record(record, default=default_analysis_type)
    if analysis_type not in {"FTIR", "RAMAN"}:
        raise ValueError("OpenSpecy record is missing a supported analysis_type (FTIR or RAMAN).")
    axis = _coerce_float_list(record.get("axis") or record.get("wavenumber") or record.get("raman_shift") or record.get("x"))
    signal = _coerce_float_list(record.get("signal") or record.get("intensity") or record.get("y") or record.get("value"))
    # Transmittance spectra point their bands down; a record can ask for inversion on its own.
    invert = bool(invert_signal) or bool(record.get("invert_signal"))
    axis_values, signal_values = canonicalize_axis_signal(axis, signal, invert=invert)
    if len(axis_values) < 3:
        raise ValueError("OpenSpecy record has no usable spectrum rows.")
    source_id = _first_non_empty(record, "source_id", "spectrum_id", "id")
    candidate_name = _first_non_empty(record, "candidate_name", "name", "material_name", "sample_name", "title")
    if not candidate_name:
        candidate_name = source_id or "OpenSpecy Spectrum"
    if not source_id:
        source_id = safe_slug(candidate_name)
    entry = normalized_spectral_entry(
        candidate_id=_first_non_empty(record, "candidate_id") or f"openspecy_{analysis_type.lower()}_{safe_slug(source_id)}",
        candidate_name=candidate_name,
        provider=str(provider.get("provider_name") or "OpenSpecy"),
        source_id=source_id,
        source_url=_first_non_empty(record, "source_url", "source_link", "url") or str(provider.get("source_url") or provider.get("raw_rds_url") or ""),
        axis=axis_values,
        signal=signal_values,
        generated_at=generated_at,
        provider_dataset_version=provider_dataset_version,
        builder_version=BUILDER_VERSION,
        normalized_schema_version=NORMALIZED_SCHEMA_VERSION,
    )
    # Per-record provenance from the OpenSpecy library: contributing organization, its
    # license, and the citation the contributing library asks for.
    for key in ("material_class", "organization", "license", "citation"):
        value = _first_non_empty(record, f"openspecy_{key}")
        if value:
            entry[f"record_{key}" if key == "license" else key] = value
    return analysis_type, entry


def normalize_rod_record(
    record: dict[str, Any],
    *,
    generated_at: str,
    provider_dataset_version: str,
    default_analysis_type: str = "RAMAN",
    invert_signal: bool = False,
) -> tuple[str, dict[str, Any]]:
    provider = _provider_meta("rod")
    source_id = _first_non_empty(record, "source_id", "rod_id", "id")
    if not source_id:
        raise ValueError("ROD record is missing source_id.")
    normalized_record = dict(record)
    if not _first_non_empty(normalized_record, "jcamp", "jdx", "jcamp_text", "jcamp_path", "jdx_path", "jcamp_url", "jdx_url"):
        normalized_record["jcamp_url"] = str(provider.get("jcamp_base_url") or "").format(source_id=source_id)
    jcamp_text = _load_text_record(
        normalized_record,
        text_keys=("jcamp", "jdx", "jcamp_text"),
        path_keys=("jcamp_path", "jdx_path"),
        url_keys=("jcamp_url", "jdx_url"),
    )
    metadata, axis, signal = parse_jcamp_xy(jcamp_text)
    analysis_type = _analysis_type_from_record(record, default=default_analysis_type) or default_analysis_type.strip().upper() or "RAMAN"
    axis_values, signal_values = canonicalize_axis_signal(axis, signal, invert=invert_signal)
    if len(axis_values) < 3:
        raise ValueError(f"ROD record {source_id} has no usable spectrum rows.")
    # ROD JCAMP titles are just the numeric id; the chemical names live in the .rod (CIF-style) record.
    rod_metadata: dict[str, str] = {}
    if _first_non_empty(record, "rod_text", "rod_path"):
        rod_metadata = parse_rod_metadata(
            _load_text_record(record, text_keys=("rod_text",), path_keys=("rod_path",), url_keys=())
        )
    candidate_name = (
        _first_non_empty(record, "candidate_name", "name")
        or rod_metadata.get("_chemical_name_mineral")
        or rod_metadata.get("_chemical_name_systematic")
        or rod_metadata.get("_chemical_name_common")
        or rod_metadata.get("_chemical_formula_sum")
        or _first_non_empty(record, "title")
        or metadata.get("TITLE")
        or source_id
    )
    entry = normalized_spectral_entry(
        candidate_id=_first_non_empty(record, "candidate_id") or f"rod_{safe_slug(source_id)}",
        candidate_name=candidate_name,
        provider=str(provider.get("provider_name") or "ROD"),
        source_id=source_id,
        source_url=_first_non_empty(normalized_record, "source_url", "record_url") or str(provider.get("record_base_url") or "").format(source_id=source_id),
        axis=axis_values,
        signal=signal_values,
        generated_at=generated_at,
        provider_dataset_version=provider_dataset_version,
        builder_version=BUILDER_VERSION,
        normalized_schema_version=NORMALIZED_SCHEMA_VERSION,
    )
    if metadata.get("XUNITS"):
        entry["axis_unit"] = metadata["XUNITS"]
    if metadata.get("YUNITS"):
        entry["signal_unit"] = metadata["YUNITS"]
    formula = rod_metadata.get("_chemical_formula_sum", "")
    if formula:
        entry["formula"] = formula
    laser = rod_metadata.get("_raman_measurement_device.excitation_laser_wavelength", "")
    if laser:
        entry["laser_wavelength_nm"] = laser
    return analysis_type, entry


_ROD_TAG_RE = re.compile(r"^(_[A-Za-z0-9_.\-]+)[ \t]+(.+?)\s*$")


def parse_rod_metadata(text: str) -> dict[str, str]:
    """Single-line ``_tag value`` pairs from a ROD record (CIF syntax); quotes are stripped."""
    values: dict[str, str] = {}
    for raw_line in text.splitlines():
        match = _ROD_TAG_RE.match(raw_line.strip())
        if not match:
            continue
        value = match.group(2).strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1].strip()
        if value and value not in {"?", "."}:
            values.setdefault(match.group(1), value)
    return values


def rod_directory_records(jcamp_dir: str | Path, rod_dir: str | Path | None = None) -> list[dict[str, Any]]:
    """Records for a mirrored ROD download: ``<id>.jdx`` spectra plus optional ``<id>.rod`` metadata."""
    records: list[dict[str, Any]] = []
    for jcamp_path in sorted(Path(jcamp_dir).glob("*.jdx")):
        record: dict[str, Any] = {"source_id": jcamp_path.stem, "jcamp_path": str(jcamp_path)}
        if rod_dir is not None:
            rod_path = Path(rod_dir) / f"{jcamp_path.stem}.rod"
            if rod_path.exists():
                record["rod_path"] = str(rod_path)
        records.append(record)
    return records


_RRUFF_HASH_RE = re.compile(r"^[0-9a-f]{16,}$")
_RRUFF_ID_RE = re.compile(r"^R\d{6}")
_RRUFF_WAVELENGTH_RE = re.compile(r"X-RAY WAVELENGTHS?:\s*([0-9.]+)", re.IGNORECASE)
_RRUFF_DOUBLET_RE = re.compile(r"\s*/\s*[-+0-9.eE]+")
_FLOAT_RE = re.compile(r"^[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?$")


def decode_provider_text(raw: bytes) -> str:
    """RRUFF files are mostly ASCII but some locality fields are Latin-1."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def parse_rruff_file_name(file_name: str) -> dict[str, str]:
    """Split ``Name__R050336-1__Infrared__Infrared_Data_RAW__<hash>.txt`` into its parts.

    Raman names carry the laser line as the fourth segment
    (``Abelsonite__R070007__Raman__532______Raman_Data_Processed__<hash>.txt``).
    """
    base_name = Path(str(file_name or "")).name
    stem = base_name[:-4] if base_name.lower().endswith(".txt") else base_name
    parts = stem.split("__")
    has_hash = bool(parts) and bool(_RRUFF_HASH_RE.match(parts[-1]))
    info = {"file_name": base_name, "mineral": "", "sample_id": "", "technique": "", "variant": "", "file_hash": ""}
    if len(parts) >= 3:
        info["mineral"] = parts[0].replace("_", " ").strip()
        info["sample_id"] = parts[1].strip()
        info["technique"] = parts[2].strip()
        info["variant"] = "__".join(parts[3:-1] if has_hash else parts[3:]).strip("_")
    if has_hash:
        info["file_hash"] = parts[-1]
    return info


def classify_rruff_file(file_name: str) -> str:
    """Map a RRUFF zip member to FTIR, RAMAN or XRD; ``""`` for files we skip.

    Raman archives ship both RAW and Processed spectra per laser line; only the
    processed ones (baseline-corrected by RRUFF) become references.
    """
    info = parse_rruff_file_name(file_name)
    technique = info["technique"].upper()
    variant = info["variant"].upper()
    if technique == "RAMAN":
        return "RAMAN" if "PROCESSED" in variant else ""
    if technique == "INFRARED":
        return "FTIR"
    if technique == "POWDER" and "DIF" in variant:
        return "XRD"
    return ""


def iter_rruff_archive_records(path: str | Path) -> list[dict[str, Any]]:
    """Read every usable member of a RRUFF zip, or of a directory of its .txt files."""
    source = Path(path)
    records: list[dict[str, Any]] = []
    if source.is_dir():
        for member in sorted(source.rglob("*.txt")):
            analysis_type = classify_rruff_file(member.name)
            if analysis_type:
                records.append({"file_name": member.name, "analysis_type": analysis_type, "text": decode_provider_text(member.read_bytes())})
        return records
    with zipfile.ZipFile(source) as archive:
        for member in sorted(archive.namelist()):
            if member.endswith("/"):
                continue
            analysis_type = classify_rruff_file(member)
            if analysis_type:
                records.append({"file_name": Path(member).name, "analysis_type": analysis_type, "text": decode_provider_text(archive.read(member))})
    return records


def parse_rruff_spectrum(text: str) -> tuple[dict[str, str], list[float], list[float]]:
    """Parse the ``##KEY=value`` header plus ``x, y`` rows used by RRUFF Raman and IR files."""
    metadata: dict[str, str] = {}
    axis: list[float] = []
    signal: list[float] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("##"):
            if "=" in line:
                key, value = line[2:].split("=", 1)
                metadata[key.strip().upper()] = value.strip()
            continue
        parts = line.replace(",", " ").replace(";", " ").split()
        if len(parts) < 2 or not (_FLOAT_RE.match(parts[0]) and _FLOAT_RE.match(parts[1])):
            continue
        axis.append(float(parts[0]))
        signal.append(float(parts[1]))
    return metadata, axis, signal


def parse_rruff_dif(text: str) -> dict[str, Any]:
    """Parse a RRUFF XPOW ``DIF`` file: title, wavelength and the 2θ / I / d table."""
    lines = text.splitlines()
    name = next((line.strip() for line in lines if line.strip()), "")
    wavelength_match = _RRUFF_WAVELENGTH_RE.search(text)
    peaks: list[dict[str, float]] = []
    in_table = False
    for raw_line in lines:
        line = raw_line.strip()
        upper = line.upper()
        if "2-THETA" in upper and "D-SPACING" in upper:
            in_table = True
            continue
        if not in_table:
            continue
        if not line:
            continue
        # Doublet files list "Kα1 / Kα2" for 2θ and intensity; keep the Kα1 value.
        parts = _RRUFF_DOUBLET_RE.sub("", line).split()
        if len(parts) < 3 or not all(_FLOAT_RE.match(part) for part in parts[:3]):
            break
        peaks.append({"two_theta": float(parts[0]), "intensity": float(parts[1]), "d_spacing": float(parts[2])})
    return {
        "name": name,
        "wavelength_angstrom": float(wavelength_match.group(1)) if wavelength_match else None,
        "peaks": peaks,
    }


def _rruff_record_text(record: dict[str, Any]) -> str:
    return _load_text_record(record, text_keys=("text",), path_keys=("path", "file_path"), url_keys=("url",))


def _rruff_base_id(sample_id: str) -> str:
    token = str(sample_id or "").strip()
    match = _RRUFF_ID_RE.match(token)
    return match.group(0) if match else token


def _rruff_candidate_id(analysis_type: str, *tokens: str) -> str:
    parts = [safe_slug(token) for token in tokens if str(token or "").strip()]
    return "_".join(["rruff", analysis_type.lower(), *parts])


def _clean_rruff_chemistry(value: str) -> str:
    """Drop RRUFF's ``_``/``^`` sub/superscript markers: ``Ca_2_Mg_5_`` -> ``Ca2Mg5``."""
    return str(value or "").replace("_", "").replace("^", "").strip()


def normalize_rruff_spectrum_record(
    record: dict[str, Any],
    *,
    generated_at: str,
    provider_dataset_version: str,
    invert_signal: bool = False,
) -> tuple[str, dict[str, Any]]:
    provider = _provider_meta("rruff")
    file_info = parse_rruff_file_name(_first_non_empty(record, "file_name", "path", "file_path"))
    analysis_type = _analysis_type_from_record(record) or classify_rruff_file(file_info["file_name"])
    if analysis_type not in {"FTIR", "RAMAN"}:
        raise ValueError(f"RRUFF record {file_info['file_name'] or '?'} is not a Raman or infrared spectrum.")
    metadata, axis, signal = parse_rruff_spectrum(_rruff_record_text(record))
    axis_values, signal_values = canonicalize_axis_signal(axis, signal, invert=invert_signal)
    if len(axis_values) < 3:
        raise ValueError(f"RRUFF record {file_info['file_name'] or '?'} has no usable spectrum rows.")
    base_id = metadata.get("RRUFFID") or _rruff_base_id(file_info["sample_id"])
    if not base_id:
        raise ValueError("RRUFF record is missing an RRUFF id.")
    sample_id = file_info["sample_id"] or base_id
    laser = metadata.get("RAMAN WAVELENGTH", "") if analysis_type == "RAMAN" else ""
    candidate_name = _first_non_empty(record, "candidate_name") or metadata.get("NAMES") or file_info["mineral"] or base_id
    entry = normalized_spectral_entry(
        candidate_id=_first_non_empty(record, "candidate_id")
        or _rruff_candidate_id(analysis_type, sample_id, laser, file_info["file_hash"][:8]),
        candidate_name=candidate_name,
        provider=str(provider.get("provider_name") or "RRUFF"),
        source_id=sample_id,
        source_url=metadata.get("URL") or str(provider.get("record_base_url") or "").format(source_id=base_id),
        axis=axis_values,
        signal=signal_values,
        generated_at=generated_at,
        provider_dataset_version=provider_dataset_version,
        builder_version=BUILDER_VERSION,
        normalized_schema_version=NORMALIZED_SCHEMA_VERSION,
    )
    formula = _clean_rruff_chemistry(metadata.get("IDEAL CHEMISTRY", ""))
    if formula:
        entry["formula"] = formula
    if laser:
        entry["laser_wavelength_nm"] = laser
    return analysis_type, entry


def normalize_rruff_dif_record(
    record: dict[str, Any],
    *,
    generated_at: str,
    provider_dataset_version: str,
    options: XRDPatternOptions,
) -> tuple[str, dict[str, Any]]:
    """Turn a RRUFF DIF peak list into an XRD entry at ``options.wavelength_angstrom``.

    RRUFF computes DIF tables for Cu Kα (1.541838 Å, a few for Mo Kα); positions
    are recomputed from d-spacing so every provider shares one wavelength.
    """
    provider = _provider_meta("rruff")
    file_info = parse_rruff_file_name(_first_non_empty(record, "file_name", "path", "file_path"))
    parsed = parse_rruff_dif(_rruff_record_text(record))
    sample_id = _first_non_empty(record, "source_id") or file_info["sample_id"]
    if not sample_id:
        raise ValueError("RRUFF DIF record is missing an RRUFF id.")
    raw_peaks: list[tuple[float, float, float]] = []
    for peak in parsed["peaks"]:
        two_theta = bragg_two_theta_from_d_spacing(peak["d_spacing"], float(options.wavelength_angstrom))
        if two_theta is None or not (options.two_theta_min <= two_theta <= options.two_theta_max):
            continue
        raw_peaks.append((two_theta, peak["intensity"], peak["d_spacing"]))
    max_intensity = max((intensity for _, intensity, _ in raw_peaks), default=0.0)
    if max_intensity <= 0.0:
        raise ValueError(f"RRUFF DIF record {sample_id} has no peaks inside the 2θ window.")
    peaks = normalize_xrd_peaks(
        {"position": two_theta, "intensity": intensity / max_intensity, "d_spacing": d_spacing}
        for two_theta, intensity, d_spacing in raw_peaks
        if intensity / max_intensity >= float(options.min_relative_intensity)
    )
    base_id = _rruff_base_id(sample_id)
    candidate_name = _first_non_empty(record, "candidate_name") or parsed["name"] or file_info["mineral"] or base_id
    entry = normalized_xrd_entry(
        candidate_id=_first_non_empty(record, "candidate_id") or _rruff_candidate_id("XRD", sample_id),
        candidate_name=candidate_name,
        provider=str(provider.get("provider_name") or "RRUFF"),
        source_id=sample_id,
        source_url=_first_non_empty(record, "source_url") or str(provider.get("record_base_url") or "").format(source_id=base_id),
        peaks=peaks,
        generated_at=generated_at,
        provider_dataset_version=provider_dataset_version,
        builder_version=BUILDER_VERSION,
        normalized_schema_version=NORMALIZED_SCHEMA_VERSION,
    )
    return "XRD", entry


def normalize_rruff_record(
    record: dict[str, Any],
    *,
    generated_at: str,
    provider_dataset_version: str,
    options: XRDPatternOptions,
    invert_ftir: bool = False,
) -> tuple[str, dict[str, Any]]:
    analysis_type = _first_non_empty(record, "analysis_type").upper() or classify_rruff_file(
        _first_non_empty(record, "file_name", "path", "file_path")
    )
    if analysis_type == "XRD":
        return normalize_rruff_dif_record(
            record,
            generated_at=generated_at,
            provider_dataset_version=provider_dataset_version,
            options=options,
        )
    return normalize_rruff_spectrum_record(
        record,
        generated_at=generated_at,
        provider_dataset_version=provider_dataset_version,
        invert_signal=invert_ftir and analysis_type == "FTIR",
    )


JARVIS_RECORD_KEYS = ("jid", "formula", "atoms", "spg_symbol", "ehull", "candidate_id", "candidate_name", "source_url")


def load_jarvis_records(path: str | Path) -> list[dict[str, Any]]:
    """Load a JARVIS ``dft_3d`` dump (``.json`` or the figshare ``.json.zip``), keeping only ingest fields."""
    source = Path(path)
    if source.suffix.lower() == ".zip":
        with zipfile.ZipFile(source) as archive:
            members = [name for name in archive.namelist() if name.lower().endswith(".json")]
            if not members:
                raise ValueError(f"No JSON member inside {source}")
            payload = json.loads(archive.read(members[0]))
    else:
        payload = json.loads(source.read_text(encoding="utf-8"))
    if isinstance(payload, dict):
        payload = payload.get("records") or payload.get("data") or []
    return [{key: row[key] for key in JARVIS_RECORD_KEYS if key in row} for row in payload if isinstance(row, dict)]


def jarvis_float(value: Any) -> float | None:
    """JARVIS writes missing numbers as the string ``"na"``."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number else None


def _structure_from_jarvis_atoms(atoms: dict[str, Any]) -> Any:
    Structure, _ = _require_pymatgen()
    return Structure(
        atoms["lattice_mat"],
        list(atoms["elements"]),
        atoms["coords"],
        coords_are_cartesian=bool(atoms.get("cartesian", False)),
    )


def normalize_jarvis_record(
    record: dict[str, Any],
    *,
    generated_at: str,
    provider_dataset_version: str,
    options: XRDPatternOptions,
) -> tuple[str, dict[str, Any]]:
    provider = _provider_meta("jarvis")
    source_id = _first_non_empty(record, "jid", "source_id", "id")
    if not source_id:
        raise ValueError("JARVIS record is missing jid.")
    atoms = record.get("atoms")
    structure = _structure_from_jarvis_atoms(atoms) if isinstance(atoms, dict) else _structure_from_record(record)
    formula = _first_non_empty(record, "formula") or str(structure.composition.reduced_formula)
    spacegroup = _first_non_empty(record, "spg_symbol")
    candidate_name = _first_non_empty(record, "candidate_name") or (f"{formula} ({spacegroup})" if spacegroup else formula)
    entry = normalized_xrd_entry(
        candidate_id=_first_non_empty(record, "candidate_id") or f"jarvis_{safe_slug(source_id)}",
        candidate_name=candidate_name,
        provider=str(provider.get("provider_name") or "JARVIS-DFT"),
        source_id=source_id,
        source_url=_first_non_empty(record, "source_url") or str(provider.get("material_base_url") or "").format(source_id=source_id),
        peaks=_xrd_peaks_from_structure(structure, options=options),
        generated_at=generated_at,
        provider_dataset_version=provider_dataset_version,
        builder_version=BUILDER_VERSION,
        normalized_schema_version=NORMALIZED_SCHEMA_VERSION,
    )
    entry["formula"] = formula
    if spacegroup:
        entry["space_group"] = spacegroup
    ehull = jarvis_float(record.get("ehull"))
    if ehull is not None:
        entry["energy_above_hull_ev_per_atom"] = ehull
    return "XRD", entry


def emit_grouped_packages(
    *,
    provider_id: str,
    output_root: str | Path,
    generated_at: str,
    provider_dataset_version: str,
    chunk_size: int,
    entries_by_analysis_type: dict[str, list[dict[str, Any]]],
) -> list[str]:
    provider = _provider_meta(provider_id)
    provider_root = provider_output_root(output_root, provider_id)
    emitted_package_ids: list[str] = []
    for analysis_type in sorted(entries_by_analysis_type):
        package_prefix = f"{safe_slug(provider_id)}_{analysis_type.lower()}"
        emitter = ChunkedPackageEmitter(
            output_root=provider_root,
            package_prefix=package_prefix,
            analysis_type=analysis_type,
            provider_name=str(provider.get("provider_name") or provider_id),
            source_url=str(provider.get("source_url") or provider.get("raw_rds_url") or ""),
            license_name=str(provider.get("license_name") or ""),
            license_text=str(provider.get("license_text") or ""),
            attribution=str(provider.get("attribution") or ""),
            priority=int(provider.get("priority") or 0),
            generated_at=generated_at,
            provider_dataset_version=provider_dataset_version,
            chunk_size=max(int(chunk_size), 1),
        )
        for entry in sorted_entries(entries_by_analysis_type[analysis_type]):
            emitted_package_ids.extend([package_id for package_id in emitter.append(entry) if package_id])
        emitted_package_ids.extend([package_id for package_id in emitter.close() if package_id])
    ensure_dir(provider_root)
    return emitted_package_ids


def group_entries_by_analysis_type(entries: Iterable[tuple[str, dict[str, Any]]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for analysis_type, entry in entries:
        grouped[str(analysis_type).upper()].append(dict(entry))
    return {key: value for key, value in grouped.items() if value}
