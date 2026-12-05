"""Presentation-layer significant-figure policy for human-facing reports (PR-23).

This module is the single source of truth for how many significant figures a
reported quantity carries in DOCX/PDF output. Resolution order for a numeric
value is:

1. ``FIELD_SIG_FIGS`` — keyed by the normalized quantity/field name (record
   summary keys, row keys, or humanized table labels such as
   ``"Tg Midpoint (°C)"``). This is a quantity/field lookup, NOT a unit-only
   lookup: ``enthalpy_j_g`` and a generic signal-column ``area`` may share
   units but are governed by their own entries.
2. ``UNIT_SIG_FIGS`` — per-unit fallback used only when the field is not in
   ``FIELD_SIG_FIGS`` but a unit is known (e.g. a label like
   ``"Custom Metric (nm)"``).
3. ``DEFAULT_SIG_FIGS`` — the documented global default for quantities whose
   field and unit are both unknown. Unknown quantities must never be rendered
   with a guessed tighter precision.

CSV and XLSX exports are non-lossy by contract and MUST NOT consume this
module; it exists solely for human-facing DOCX/PDF rendering. Integral counts
are exact and are rendered by the report layer as integers, outside this
rounding policy.
"""

from __future__ import annotations

import math
import re
from typing import Any

# Global default for quantities with no field- or unit-level entry.
DEFAULT_SIG_FIGS = 4

# Field/quantity table. Keys are normalized field names: lowercase, with any
# run of non-alphanumeric characters collapsed to a single underscore and a
# trailing parenthesized unit stripped (see ``split_field_unit``). Both raw
# record keys (``"tg_midpoint"``) and humanized labels
# (``"Tg Midpoint (°C)"`` -> ``"tg_midpoint"``) resolve here.
FIELD_SIG_FIGS: dict[str, int] = {
    # Temperatures (°C): onsets, endsets, midpoints, peaks, targets.
    "peak_temperature": 4,
    "onset_temperature": 4,
    "endset_temperature": 4,
    "midpoint_temperature": 4,
    "target_temperature": 4,
    "temperature": 4,
    "tg_midpoint": 4,
    "tg_onset": 4,
    "tg_endset": 4,
    # Mass-loss / residue quantities (%).
    "total_mass_loss_percent": 4,
    "mass_loss_percent": 4,
    "residue_percent": 4,
    "residual_percent": 4,
    "residual_mass_percent": 4,
    "dtg_per_min": 4,
    # Enthalpy, heat capacity, and peak-geometry quantities.
    "enthalpy_j_g": 4,
    "delta_cp": 4,
    "heat_flow_step": 4,
    "area": 4,
    "peak_area": 4,
    "fwhm": 4,
    "height": 4,
    "peak_signal": 4,
    # Kinetics (Ea kJ/mol, fit quality).
    "activation_energy_kj_mol": 4,
    "activation_energy": 4,
    "pre_exponential": 4,
    "r_squared": 4,
    "mean_r_squared": 4,
    # Sample / instrument conditions.
    "sample_mass": 4,
    "heating_rate": 4,
    # Diffraction geometry and crystallography.
    "position": 4,  # 2θ peak position
    "d_spacing": 5,  # Å — preserves 4-decimal rendering for Å-scale values
    "relative_intensity": 3,
    "match_tolerance_deg": 4,
    "tolerance_deg": 4,
    "wavelength_angstrom": 5,
    "xrd_wavelength_angstrom": 5,
    "scherrer_wavelength_angstrom": 5,
    # Crystallite size (nm).
    "scherrer_median_nm": 4,
    "scherrer_min_nm": 4,
    "scherrer_max_nm": 4,
    # Library match scores and overlap ratios (dimensionless, ~0-1).
    "normalized_score": 3,
    "top_match_score": 3,
    "top_candidate_score": 3,
    "top_phase_score": 3,
    "best_candidate_score": 3,
    "candidate_score": 3,
    "coverage_ratio": 3,
    "top_candidate_coverage_ratio": 3,
    "peak_overlap_ratio": 3,
    "weighted_overlap_score": 3,
    "top_candidate_weighted_overlap_score": 3,
    "mean_delta_position": 3,
    "top_candidate_mean_delta_position": 3,
}

# Per-unit fallback table, consulted only when the field is unknown. Keys are
# normalized unit tokens (lowercased, whitespace stripped).
UNIT_SIG_FIGS: dict[str, int] = {
    # Temperature.
    "°c": 4,
    "degc": 4,
    "k": 4,
    # Mass-loss / composition percent.
    "%": 4,
    "percent": 4,
    "%/min": 4,
    # Enthalpy / heat capacity / signal integrals.
    "j/g": 4,
    "j/(g·k)": 4,
    "mw": 4,
    "w/g": 4,
    # Kinetics.
    "kj/mol": 4,
    "1/min": 4,
    "min^-1": 4,
    # Diffraction angle (2θ).
    "°": 4,
    "deg": 4,
    "degree_2theta": 4,
    "2θ": 4,
    "2theta": 4,
    # d-spacing / wavelength (Å).
    "å": 5,
    "angstrom": 5,
    # Crystallite size.
    "nm": 4,
    # Sample mass / heating rate.
    "mg": 4,
    "k/min": 4,
    "°c/min": 4,
    # Dimensionless scores and ratios.
    "score": 3,
    "ratio": 3,
}

_TRAILING_UNIT_PATTERN = re.compile(r"\((.*)\)\s*$")
_KEY_TOKEN_PATTERN = re.compile(r"[^0-9a-z]+")


def split_field_unit(label: Any) -> tuple[str, str | None]:
    """Split a raw key or humanized label into (normalized_key, unit).

    ``"Tg Midpoint (°C)"`` -> ``("tg_midpoint", "°C")``;
    ``"total_mass_loss_percent"`` -> ``("total_mass_loss_percent", None)``.
    """
    text = str(label or "").strip()
    unit = None
    match = _TRAILING_UNIT_PATTERN.search(text)
    if match:
        unit = match.group(1).strip() or None
        text = text[: match.start()].strip()
    key = _KEY_TOKEN_PATTERN.sub("_", text.lower()).strip("_")
    return key, unit


def resolve_sig_figs(*, field: Any = None, unit: Any = None) -> int:
    """Resolve the significant-figure count for a quantity.

    Field/quantity entries win; then the per-unit fallback; then the
    documented global default. ``field`` may be a raw record key or a
    humanized label carrying a trailing ``(unit)``.
    """
    key, label_unit = split_field_unit(field)
    if key and key in FIELD_SIG_FIGS:
        return FIELD_SIG_FIGS[key]
    for token in (unit, label_unit):
        normalized_unit = str(token or "").strip().lower()
        if normalized_unit and normalized_unit in UNIT_SIG_FIGS:
            return UNIT_SIG_FIGS[normalized_unit]
    return DEFAULT_SIG_FIGS


def format_significant_figures(value: Any, sig_figs: int) -> str:
    """Format ``value`` to exactly ``sig_figs`` significant figures.

    Significant trailing zeros are kept (``0.44`` at 3 sig figs renders as
    ``"0.440"``), so the rendered string honestly communicates the intended
    precision. Very large magnitudes fall back to scientific notation so the
    significant-digit count stays unambiguous (``1.235e+05``), and non-finite
    values are rendered verbatim rather than silently rounded.
    """
    numeric = float(value)
    if not math.isfinite(numeric):
        return str(numeric)
    sig_figs = max(int(sig_figs), 1)
    if numeric == 0:
        return f"{numeric:.{sig_figs - 1}f}"
    exponent = math.floor(math.log10(abs(numeric)))
    decimals = sig_figs - 1 - exponent
    if decimals >= 0:
        return f"{numeric:.{decimals}f}"
    return f"{numeric:.{sig_figs - 1}e}"


def format_quantity(value: Any, *, field: Any = None, unit: Any = None) -> str:
    """Format a scalar quantity under the sig-fig policy.

    ``field`` accepts a raw record key or a humanized label; ``unit`` is an
    optional explicit unit token used only as a fallback when the field is not
    listed in ``FIELD_SIG_FIGS``. Non-numeric values render as ``"N/A"``.
    """
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return "N/A"
    return format_significant_figures(numeric, resolve_sig_figs(field=field, unit=unit))
