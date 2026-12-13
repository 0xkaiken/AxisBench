"""Helpers for Dash import preview and column mapping."""

from __future__ import annotations

import base64
import csv
import hashlib
import io
from typing import Any

import numpy as np
import pandas as pd

from core.data_io import (
    detect_file_format,
    guess_columns,
    load_tabular_frame,
    load_xrd_measured_preview,
)
from dash_app.i18n import t


def decode_base64_content(content_string: str) -> bytes:
    return base64.b64decode(content_string.encode("ascii"))


def pasted_file(text: str, modality: str, loc: str) -> dict[str, str]:
    """Queue the original clipboard text, not a reserialized data frame."""
    raw = (text or "").encode("utf-8")
    if len(raw) > 1024 * 1024:
        raise ValueError(t(loc, "dash.paste.size"))
    if not raw.strip() or b"\x00" in raw:
        raise ValueError(t(loc, "dash.paste.invalid"))
    first = text.splitlines()[0]
    separator = next((s for s in ("\t", ";", ",") if s in first), None)
    if not separator:
        raise ValueError(t(loc, "dash.paste.invalid"))
    rows = csv.reader(io.StringIO(text), delimiter=separator, strict=True)
    try:
        header = [cell.strip() for cell in next(rows)]
        count = 0
        for row in rows:
            if not row:
                continue
            if len(row) != len(header):
                raise ValueError(t(loc, "dash.paste.ragged", line=rows.line_num, n=len(header)))
            count += 1
    except csv.Error as exc:
        raise ValueError(t(loc, "dash.paste.invalid")) from exc
    fmt = detect_file_format(io.BytesIO(raw))
    has_header = fmt["header_row"] is not None
    if len(header) < 2 or count < 1 + int(has_header) or fmt["delimiter"] != separator or fmt["header_row"] not in (0, None):
        raise ValueError(t(loc, "dash.paste.invalid"))
    if has_header and (not all(header) or len(set(header)) != len(header)):
        raise ValueError(t(loc, "dash.paste.duplicate"))
    suffix = "tsv" if separator == "\t" else "csv"
    digest = hashlib.sha256(raw).hexdigest()[:10]
    return {
        "file_name": f"pasted_{modality.lower()}_{digest}.{suffix}",
        "file_base64": base64.b64encode(raw).decode("ascii"),
        "source": "paste",
    }


def _preview_frame(file_name, file_bytes, sheet_name, modality):
    xrd = load_xrd_measured_preview(file_name, file_bytes, data_type=modality)
    if xrd is not None:
        frame, wavelength = xrd
        return frame, {
            "fixed_pair": True,
            "xrd_wavelength_angstrom": wavelength,
            "xrd_wavelength_source": "parsed" if wavelength is not None else None,
        }
    source = io.BytesIO(file_bytes)
    source.name = file_name
    fmt = detect_file_format(source)
    source.seek(0)
    frame, _, stats = load_tabular_frame(source, fmt, sheet_name=sheet_name)
    return frame, {
        "sheet_names": stats.get("sheet_names", []),
        "sheet_name": stats.get("sheet_name"),
        "bad_lines": stats.get("bad_lines", 0),
    }


def load_raw_preview_dataframe(
    file_name: str,
    file_bytes: bytes,
    sheet_name: str | None = None,
    modality: str | None = None,
) -> pd.DataFrame:
    return _preview_frame(file_name, file_bytes, sheet_name, modality)[0]


def mapped_signal(frame: pd.DataFrame, axis: str, signal: str) -> dict[str, Any]:
    xy = frame[[axis, signal]].apply(pd.to_numeric, errors="coerce").to_numpy(dtype=float)
    return preview_pairs(xy)


def preview_pairs(xy: np.ndarray) -> dict[str, Any]:
    """Summarize all numeric pairs; thin only the drawing, in acquisition order."""
    valid = np.isfinite(xy).all(axis=1)
    pairs = xy[valid]
    if len(pairs) < 2:
        return {}
    x, y = pairs.T
    dx = np.diff(x)
    direction = "rising" if (dx > 0).all() else "falling" if (dx < 0).all() else "mixed"
    shown = xy.copy()
    shown[~valid] = np.nan
    if len(shown) > 2400:
        # A stride can completely miss a one-sample peak. Retain each
        # bucket's extrema and a gap marker when a bucket has bad values.
        keep = {0, len(shown) - 1}
        for indices in np.array_split(np.arange(len(shown)), 750):
            good = indices[valid[indices]]
            if len(good):
                sub = xy[good, 1]
                keep.update((good[sub.argmin()], good[sub.argmax()]))
            if len(good) != len(indices):
                keep.add(indices[~valid[indices]][0])
        shown = shown[sorted(keep)]
    return {
        "count": len(pairs),
        "skipped": len(xy) - len(pairs),
        "direction": direction,
        "bounds": [float(x.min()), float(x.max()), float(y.min()), float(y.max())],
        "x": shown[:, 0].tolist(),
        "y": shown[:, 1].tolist(),
    }


def build_import_preview(
    file_name: str,
    content_string: str,
    modality: str | None = None,
    sheet_name: str | None = None,
) -> dict[str, Any]:
    file_bytes = decode_base64_content(content_string)

    frame, info = _preview_frame(file_name, file_bytes, sheet_name, modality)
    guessed = guess_columns(frame, source_name=file_name, modality=modality)
    preview = frame.head(20).astype(object).where(pd.notna(frame.head(20)), None)
    payload: dict[str, Any] = {
        "file_name": file_name,
        "file_base64": content_string,
        "columns": [str(column) for column in frame.columns],
        "preview_rows": preview.to_dict(orient="records"),
        "guessed_mapping": guessed,
        "row_count": len(frame),
        "modality": modality,
        "sheet_names": [],
        "sheet_name": None,
        **info,
    }
    return payload
