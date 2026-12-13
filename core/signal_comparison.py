"""Reference-grid comparisons of measurements, independent of plotting and storage."""

from __future__ import annotations

import csv
import hashlib
import io
from dataclasses import dataclass

import numpy as np

from core.axis_labels import canonical_unit_token


@dataclass(frozen=True)
class Curve:
    key: str
    analysis_type: str
    x: list[float | None]
    y: list[float | None]
    x_unit: str
    y_unit: str
    axis_role: str
    signal_role: str
    basis: str = "raw"
    convention: str | None = None
    wavelength: float | None = None
    issue: str | None = None

    @property
    def difference_unit(self) -> str:
        return "pp" if canonical_unit_token(self.y_unit) == "%" else self.y_unit


class ComparisonError(ValueError):
    """A reason to withhold arithmetic, not a reason to hide native curves."""

    def __init__(self, code: str, key: str = ""):
        self.code = code
        self.key = key
        super().__init__(f"{code}: {key}" if key else code)


def strictly_monotone(x: np.ndarray) -> bool:
    return bool(len(x) >= 2 and ((x[1:] > x[:-1]).all() or (x[1:] < x[:-1]).all()))


def pick_best_series(curves: dict) -> tuple[list, list, str] | None:
    """Use only a series with one sample for every point on its recorded axis."""
    x = curves.get("temperature") or []
    for name in ("corrected", "smoothed", "raw_signal"):
        y = curves.get(name) or []
        if x and len(y) == len(x):
            return x, y, "raw" if name == "raw_signal" else name
    return None


def _check_basis(run: Curve, reference: Curve) -> None:
    if run.issue:
        raise ComparisonError(run.issue, run.key)
    if run.analysis_type != reference.analysis_type:
        raise ComparisonError("technique", run.key)
    if run.basis != reference.basis:
        raise ComparisonError("basis", run.key)
    for role, unit, ref_role, ref_unit in (
        (run.axis_role, run.x_unit, reference.axis_role, reference.x_unit),
        (run.signal_role, run.y_unit, reference.signal_role, reference.y_unit),
    ):
        if role in {"", "unknown", "ambiguous"} or role != ref_role:
            raise ComparisonError("role", run.key)
        token = canonical_unit_token(unit)
        if token in {"", "unknown"} or token != canonical_unit_token(ref_unit):
            raise ComparisonError("unit", run.key)
    if run.analysis_type in {"DSC", "DTA"}:
        if run.convention not in {"exo_up", "endo_up"} or run.convention != reference.convention:
            raise ComparisonError("polarity", run.key)
    if run.analysis_type == "XRD" and run.axis_role == "two_theta":
        if (run.wavelength is None or not np.isfinite(run.wavelength) or run.wavelength <= 0
                or not np.isclose(run.wavelength, reference.wavelength, rtol=0, atol=1e-6)):
            raise ComparisonError("wavelength", run.key)


@dataclass(frozen=True)
class Alignment:
    """The reference is always row zero. The grid is in its acquisition order."""

    runs: tuple[Curve, ...]
    x: np.ndarray
    signals: np.ndarray
    differences: np.ndarray
    mean: np.ndarray
    sd: np.ndarray

    def metrics(self) -> list[dict]:
        ref = self.signals[0]
        rows = []
        for run, signal, delta in zip(self.runs[1:], self.signals[1:], self.differences):
            worst = int(np.argmax(np.abs(delta)))
            peak = float(abs(delta[worst]))
            # Individual squares can be finite while their sum overflows.
            rmse = peak * np.sqrt(np.mean(np.square(delta / peak))) if peak else 0.0
            r = None
            if len(ref) >= 3 and np.ptp(signal) and np.ptp(ref):
                value = np.corrcoef(ref / np.max(np.abs(ref)), signal / np.max(np.abs(signal)))[0, 1]
                if np.isfinite(value):
                    r = float(value)
            rows.append({
                "run": run.key,
                "bias": float(np.mean(delta)),
                "mae": float(np.mean(np.abs(delta))),
                "rmse": float(rmse),
                "max_abs": peak,
                "at": float(self.x[worst]),
                "r": r,
            })
        return rows

    def _headers(self) -> list[str]:
        ref = self.runs[0]
        unit = ref.difference_unit
        return [
            f"{ref.analysis_type} {ref.axis_role} [{ref.x_unit}]",
            f"reference ({ref.basis}): {ref.key} [{ref.y_unit}]",
            *(f"signal ({run.basis}): {run.key} [{run.y_unit}]" for run in self.runs[1:]),
            *(f"delta: {run.key} - {ref.key} [{unit}]" for run in self.runs[1:]),
            f"mean [{ref.y_unit}]", f"sample_sd [{unit}]",
        ]

    def fingerprint(self) -> str:
        """Check that a later download still represents the displayed measurement."""
        digest = hashlib.sha256(repr(self._headers()).encode())
        digest.update(self.x.tobytes())
        digest.update(self.signals.tobytes())
        return digest.hexdigest()

    def csv_bytes(self) -> bytes:
        output = io.StringIO(newline="")
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(self._headers())
        writer.writerows(zip(self.x, *self.signals, *self.differences, self.mean, self.sd))
        return output.getvalue().encode("utf-8-sig")


def align_curves(
    curves: list[Curve], reference_key: str, lower: float | None = None, upper: float | None = None,
) -> Alignment:
    """Interpolate onto measured reference positions inside the shared interval only."""
    keys = [run.key for run in curves]
    if len(set(keys)) != len(keys) or len(keys) < 2 or reference_key not in keys:
        raise ComparisonError("selection")
    if (any(limit is not None and not np.isfinite(limit) for limit in (lower, upper))
            or (lower is not None and upper is not None and lower >= upper)):
        raise ComparisonError("range")
    reference = curves[keys.index(reference_key)]
    runs = (reference, *(run for run in curves if run.key != reference_key))
    pairs = []
    lo = -np.inf if lower is None else lower
    hi = np.inf if upper is None else upper
    for run in runs:
        _check_basis(run, reference)
        x, y = np.asarray(run.x, dtype=float), np.asarray(run.y, dtype=float)
        if x.ndim != 1 or x.shape != y.shape or not np.isfinite(x).all() or not np.isfinite(y).all():
            raise ComparisonError("samples", run.key)
        if not strictly_monotone(x):
            raise ComparisonError("axis", run.key)
        lo = max(lo, min(x[0], x[-1]))
        hi = min(hi, max(x[0], x[-1]))
        pairs.append((x, y))
    ref_x, ref_y = pairs[0]
    keep = (ref_x >= lo) & (ref_x <= hi)
    grid = ref_x[keep]
    if len(grid) < 2:
        raise ComparisonError("overlap")
    values = [ref_y[keep]]
    for x, y in pairs[1:]:
        if x[0] > x[-1]:
            x, y = x[::-1], y[::-1]
        values.append(np.interp(grid, x, y, left=np.nan, right=np.nan))
    signals = np.stack(values)
    with np.errstate(over="ignore", invalid="ignore"):
        differences = signals[1:] - signals[0]
        mean = signals.mean(axis=0)
        sd = signals.std(axis=0, ddof=1)
        if not all(np.isfinite(a).all() for a in (signals, differences, mean, sd, np.square(differences))):
            raise ComparisonError("samples")
    return Alignment(runs, grid, signals, differences, mean, sd)
