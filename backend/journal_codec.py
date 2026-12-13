"""JSON codec for the project journal.

The journal is crash-recovery state, not the user's archive: it lives in
``MATERIALSCOPE_JOURNAL_DIR`` and is rewritten on every save. It used to be a
pickle, and unpickling executes code, so any file written into that directory
was a code-execution primitive.

This module encodes the same state as JSON. Three things are not JSON-native and
are handled explicitly:

* ``ThermalDataset`` — the frame travels as CSV, the rest as its own fields,
  and the original source bytes as base64. This is the same split
  ``core.project_io`` uses for ``.axisbench`` archives.
* raw ``bytes`` — figures and the branding logo, base64.
* live analysis state — the same curve and event fields as project archives,
  plus any derived CSVs previously attached by the archive reader.
"""

from __future__ import annotations

import base64
import copy
import io
from typing import Any, Mapping

import numpy as np
import pandas as pd

from core.data_io import ThermalDataset, canonical_frame_csv
from core.modalities.state_keys import analysis_type_for_state_key
from core.project_io import deserialize_analysis_state, restore_method_declarations, serialize_analysis_state

JOURNAL_FORMAT = "materialscope-journal"
JOURNAL_VERSION = 3


class JournalCodecError(ValueError):
    """The state holds something this codec does not know how to store."""


def _encode_bytes(value: Any) -> str:
    if not isinstance(value, (bytes, bytearray)):
        raise JournalCodecError(f"expected bytes, got {type(value).__name__}")
    return base64.b64encode(bytes(value)).decode("ascii")


def _decode_bytes(value: Any) -> bytes | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise JournalCodecError(f"expected base64 text, got {type(value).__name__}")
    return base64.b64decode(value.encode("ascii"), validate=True)


def _encode_dataset(dataset: Any) -> dict[str, Any]:
    if not isinstance(dataset, ThermalDataset):
        raise JournalCodecError(f"expected ThermalDataset, got {type(dataset).__name__}")
    raw_bytes = getattr(dataset, "raw_bytes", None)
    return {
        "data_csv": canonical_frame_csv(dataset.data),
        "metadata": copy.deepcopy(dataset.metadata or {}),
        "data_type": dataset.data_type,
        "units": copy.deepcopy(dataset.units or {}),
        "original_columns": copy.deepcopy(dataset.original_columns or {}),
        "file_path": dataset.file_path,
        "signal_convention": dataset.signal_convention,
        "raw_bytes_base64": _encode_bytes(raw_bytes) if raw_bytes is not None else None,
    }


def _decode_dataset(payload: Mapping[str, Any]) -> ThermalDataset:
    data_csv = payload.get("data_csv")
    if not isinstance(data_csv, str):
        raise JournalCodecError("dataset entry is missing data_csv")
    return ThermalDataset(
        data=pd.read_csv(io.StringIO(data_csv), float_precision="round_trip"),
        metadata=dict(payload.get("metadata") or {}),
        data_type=str(payload.get("data_type") or "unknown"),
        units=dict(payload.get("units") or {}),
        original_columns=dict(payload.get("original_columns") or {}),
        file_path=str(payload.get("file_path") or ""),
        signal_convention=str(payload.get("signal_convention") or "unknown"),
        raw_bytes=_decode_bytes(payload.get("raw_bytes_base64")),
    )


def _encode_branding(branding: Any) -> Any:
    if not isinstance(branding, Mapping):
        return copy.deepcopy(branding)
    encoded = {key: copy.deepcopy(value) for key, value in branding.items() if key != "logo_bytes"}
    logo = branding.get("logo_bytes")
    encoded["logo_bytes"] = _encode_bytes(logo) if logo is not None else None
    return encoded


def _decode_branding(branding: Any) -> Any:
    if not isinstance(branding, Mapping):
        return copy.deepcopy(branding)
    decoded = {key: copy.deepcopy(value) for key, value in branding.items() if key != "logo_bytes"}
    decoded["logo_bytes"] = _decode_bytes(branding.get("logo_bytes"))
    return decoded


def encode_state(state: Mapping[str, Any]) -> dict[str, Any]:
    """Convert a workspace state into JSON-serialisable data.

    Raises :class:`JournalCodecError` for a value the codec cannot represent,
    so a silent type change never reaches disk.
    """
    encoded: dict[str, Any] = {}
    for key, value in (state or {}).items():
        if key == "datasets":
            encoded[key] = {
                str(dataset_key): _encode_dataset(dataset)
                for dataset_key, dataset in (value or {}).items()
            }
        elif key == "figures":
            encoded[key] = {
                str(figure_key): _encode_bytes(png)
                for figure_key, png in (value or {}).items()
            }
        elif key == "branding":
            encoded[key] = _encode_branding(value)
        elif kind := analysis_type_for_state_key(key):
            if not isinstance(value, Mapping):
                raise JournalCodecError(f"Invalid {kind} analysis state")
            entry = serialize_analysis_state(kind, value)
            if "derived_curves" in value:
                entry["curve_file"] = value.get("curve_file")
                entry["derived_curves"] = {
                    name: np.asarray(curve, dtype=float).tolist()
                    for name, curve in value["derived_curves"].items()
                }
            encoded[key] = entry
        else:
            encoded[key] = copy.deepcopy(value)
    return encoded


def decode_state(payload: Mapping[str, Any], *, journal_version: int = JOURNAL_VERSION) -> dict[str, Any]:
    """Rebuild a workspace state from :func:`encode_state` output."""
    if not isinstance(payload, Mapping):
        raise JournalCodecError("Expected a journal state object")
    decoded: dict[str, Any] = {}
    for key, value in (payload or {}).items():
        if key == "datasets":
            decoded[key] = {
                str(dataset_key): _decode_dataset(dataset)
                for dataset_key, dataset in (value or {}).items()
            }
        elif key == "figures":
            decoded[key] = {
                str(figure_key): _decode_bytes(png) for figure_key, png in (value or {}).items()
            }
        elif key == "branding":
            decoded[key] = _decode_branding(value)
        elif journal_version >= 3 and (kind := analysis_type_for_state_key(key)):
            try:
                restored = deserialize_analysis_state(kind, value)
                if "derived_curves" in value:
                    restored["curve_file"] = value.get("curve_file")
                    restored["derived_curves"] = {
                        name: np.asarray(curve, dtype=float)
                        for name, curve in value["derived_curves"].items()
                    }
                decoded[key] = restored
            except (KeyError, AttributeError, TypeError, ValueError) as exc:
                raise JournalCodecError("Invalid analysis state") from exc
        else:
            decoded[key] = copy.deepcopy(value)
    restore_method_declarations(decoded)
    return decoded
