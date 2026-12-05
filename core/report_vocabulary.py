"""Reader-facing words for internal result fields and codes.

Result records carry machine names (``match_status``, ``cloud_search``,
``spectral_no_match``).  The body of an exported report, and any text written
for a reader from those records, uses the plain-English labels and phrases
defined here.  Raw identifiers stay in the report's audit appendix.
"""

from __future__ import annotations

import re
from typing import Any, Mapping

# Readable names for result fields; anything else is de-snake-cased.
FIELD_LABELS = {
    # Spectral / diffraction matching
    "match_status": "library match",
    "accepted_match_status": "accepted match",
    "best_candidate": "best candidate",
    "top_match_name": "best match",
    "top_match_score": "best match score",
    "top_candidate_name": "best candidate",
    "top_candidate_score": "best match score",
    "top_phase_score": "best phase score",
    "top_candidate_reason_below_threshold": "best match below the acceptance threshold because",
    "confidence_band": "confidence",
    "candidate_count": "candidates ranked",
    "reference_candidate_count": "reference entries screened",
    "normalized_score": "match score",
    "shared_peak_count": "shared peaks",
    "peak_overlap_ratio": "peak overlap",
    "coverage_ratio": "reference coverage",
    "weighted_overlap_score": "weighted overlap",
    "mean_delta_position": "mean peak shift",
    "unmatched_major_peak_count": "unmatched major reference peaks",
    "library_provider": "reference library",
    "library_version": "library version",
    "caution_message": "caution",
    "spectral_axis_unit_effective": "axis unit",
    "spectral_axis_role_effective": "axis",
    "converted_to_absorbance": "converted to absorbance",
    "metric": "similarity metric",
    "minimum_score": "minimum score",
    "top_n": "candidates kept",
    "xrd_match_metric": "match metric",
    # Thermal analysis
    "fwhm": "peak width (FWHM)",
    "area": "integrated peak area",
    "area_units": "area unit",
    "height": "peak height",
    "onset_temperature": "onset temperature",
    "endset_temperature": "endset temperature",
    "tg_onset": "glass transition onset",
    "tg_midpoint": "glass transition midpoint",
    "tg_endset": "glass transition endset",
    "enthalpy_j_g": "enthalpy",
    "delta_cp_j_g_k": "heat capacity step (ΔCp)",
    "heat_flow_step": "heat flow step",
    "enthalpy_withheld_reason": "enthalpy not reported because",
    "delta_cp_withheld_reason": "ΔCp not reported because",
    "dtg_per_min_withheld_reason": "DTG rate not reported because",
    "withheld_reason": "value not reported because",
    "skip_reason": "skipped because",
    "normalization_skip_reason": "normalization skipped because",
    "enabled": "requested",
    "polyorder": "polynomial order",
    "window_length": "window length (points)",
    "min_distance": "minimum distance",
    "min_mass_loss": "minimum mass loss",
    "source_signal_unit": "signal unit",
    "glass_transition_count": "glass transitions detected",
    "peak_count": "peaks detected",
    "event_count": "events",
}

# FTIR/Raman bands are thresholds on the similarity score, not a calibrated
# confidence, so the reader label says what they are.
SPECTRAL_FIELD_LABELS = {
    "confidence_band": "similarity band",
}
SPECTRAL_TYPES = frozenset({"FTIR", "RAMAN"})

# Internal codes that a reader cannot interpret on their own.
VALUE_PHRASES = {
    # Match outcomes and confidence
    "matched": "matched",
    "no_match": "no match",
    "not_run": "not run",
    "library_unavailable": "reference library unavailable",
    "not_recorded": "not recorded",
    "spectral_no_match": "no confident library match",
    "xrd_no_match": "no accepted phase match",
    "inconclusive": "identity unconfirmed",
    "xrd_inconclusive": "phase identity unconfirmed",
    "accepted_screening": "accepted screening",
    "partial_overlap": "partial overlap",
    "low_confidence": "low confidence",
    # Library plumbing values (appendix keeps the raw code)
    "cloud_search": "hosted library search",
    "cloud_full_access": "full hosted library access",
    "not_cached": "not cached",
    "not_requested": "not requested",
    "not_computed": "not computed",
    # Reference providers
    "cod": "COD",
    "materials_project": "Materials Project",
    "openspecy": "Open Specy",
    "rruff": "RRUFF",
    # Axes and signals
    "wavenumber": "wavenumber",
    "raman_shift": "Raman shift",
    "two_theta": "2θ",
    "degree_2theta": "° 2θ",
    # Methods
    "peak_overlap_weighted": "weighted peak overlap",
    "scipy_find_peaks": "SciPy peak finding",
    "dtg_peaks": "DTG peak detection",
    "legacy_unknown": "the signal unit is unconfirmed, so no physical value can be derived",
    "signal_unit_unusable": "the signal unit does not allow it",
    "signal_unit_not_transmittance": "the signal is not in transmittance",
    "temperature_domain_area": "area integrated over temperature",
    "unknown units·K": "unconfirmed signal unit × K",
    "a.u.": "arbitrary units (a.u.)",
    "savgol": "Savitzky–Golay",
    "std_distribution": "two-sided baseline (standard-deviation classification)",
    "asls": "asymmetric least squares baseline",
    "airpls": "adaptive iteratively reweighted penalized least squares baseline",
    "modpoly": "modified polynomial baseline",
    "imodpoly": "improved modified polynomial baseline",
    "snip": "SNIP baseline",
    "rubberband": "rubber-band (convex hull) baseline",
}

# Plumbing that carries no scientific content: how a search was served, not
# what it found.  These fields belong in the audit appendix only.
NOISE_FIELDS = frozenset(
    {
        "integration_bounds",
        "integration_baseline",
        "integration_mode",
        "integration_sensitivity",
        "residual_mass_points",
        "force",
        "renormalization_forced",
        "candidate_id",
        "source_id",
        "code",
        "display_name",
        "formula_unicode",
        "formula_pretty",
        "display_name_unicode",
        "xrd_reference_dossier_limit",
        "xrd_reference_peak_display_limit",
        "heating_rate_source",
        "library_sync_mode",
        "library_cache_status",
        "library_access_mode",
        "library_request_id",
        "library_result_source",
        "library_offline_limited_mode",
        "library_provider_scope",
        "library_package",
        "library_reference_package_count",
        "library_reference_candidate_count",
        "top_match_id",
        "top_candidate_id",
        "top_phase_id",
        "caution_code",
        "library_context",
    }
)

_SNAKE_CODE = re.compile(r"^[a-z][a-z0-9]*(_[a-z0-9]+)+$")
# A snake_case word inside prose; file names (``a_b.csv``), paths and URLs are left alone.
_SNAKE_IN_TEXT = re.compile(r"(?<![\w./:-])[a-z][a-z0-9]*(?:_[A-Za-z0-9]+)+(?![\w/-])(?!\.\w)")
_KEY_VALUE_IN_TEXT = re.compile(r"(?<![\w./:-])([a-z][a-z0-9]*(?:_[a-z0-9]+)*)=([^\s,;=]+(?: [A-Z][\w-]*)*)")
_URL_IN_TEXT = re.compile(r"(https?://[^\s)\]]+|doi:\S+|10\.\d{4,9}/\S+)")
_LEGACY_SENTENCES = (
    (
        re.compile(
            r"The (FTIR|RAMAN|Raman) workflow executed spectral preprocessing, peak detection, and reference "
            r"similarity matching, ending in match_status=(\w+)\.?"
        ),
        lambda match: spectral_workflow_sentence(match.group(1), match.group(2)),
    ),
    (re.compile(r"(;\s*)?\s*Library result source: [\w.-]+?(\.?)(?=\s|$)"), lambda match: match.group(2) if match.group(1) else ""),
    (re.compile(r"Library match status: "), lambda match: "Library match: "),
    (re.compile(r"\bno_match outcomes\b"), lambda match: "no-match outcomes"),
)


def field_label(key: Any, analysis_type: Any = "") -> str:
    """Reader label for a record field, e.g. ``"match_status"`` -> ``"library match"``."""
    text = str(key or "").strip()
    if str(analysis_type or "").upper() in SPECTRAL_TYPES and text in SPECTRAL_FIELD_LABELS:
        return SPECTRAL_FIELD_LABELS[text]
    return FIELD_LABELS.get(text) or VALUE_PHRASES.get(text) or text.replace("_", " ")


def readable_value(value: Any) -> str:
    """A field value in plain words: codes become phrases, other snake_case loses its underscores."""
    if isinstance(value, bool):
        return "yes" if value else "no"
    text = str(value if value is not None else "").strip()
    if text in VALUE_PHRASES:
        return VALUE_PHRASES[text]
    if _SNAKE_CODE.match(text):
        return text.replace("_", " ")
    return text


def readable_mapping(mapping: Mapping[str, Any] | None, *, skip: frozenset[str] | set[str] = frozenset()) -> str:
    """``label value`` pairs for a small settings dict, plumbing fields dropped."""
    parts: list[str] = []
    for key, value in (mapping or {}).items():
        if key in NOISE_FIELDS or key in skip or value in (None, "", [], {}):
            continue
        if isinstance(value, Mapping):
            inner = readable_mapping(value, skip=skip)
            if inner:
                parts.append(f"{field_label(key)} ({inner})")
            continue
        if isinstance(value, (list, tuple)):
            text = ", ".join(readable_value(item) for item in value)
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            text = _number_text(value)
        else:
            text = readable_value(value)
        parts.append(f"{field_label(key)}: {text}")
    return "; ".join(parts)


def spectral_workflow_sentence(technique: Any, match_status: Any) -> str:
    """The workflow summary claim for an FTIR or Raman record, without internal codes."""
    name = "Raman" if str(technique or "").strip().upper() == "RAMAN" else "FTIR"
    status = str(match_status or "").strip().lower()
    outcome = {
        "matched": "a reference spectrum passed the minimum similarity score",
        "no_match": "no reference spectrum passed the minimum similarity score",
        "library_unavailable": "the reference library was not available, so no match was attempted",
        "not_run": "library matching was not run",
    }.get(status, f"the library match outcome was {readable_value(status) or 'not recorded'}")
    return f"The {name} spectrum was preprocessed, its peaks were detected and it was compared with the reference library; {outcome}."


def plain_text(value: Any) -> str:
    """Rewrite internal codes in report prose as plain English.

    Covers text stored in older result records (``match_status=matched``,
    ``Library result source: cloud_search``) as well as any ``key=value``
    fragment or bare snake_case code.
    """
    text = str(value if value is not None else "")
    for pattern, replacement in _LEGACY_SENTENCES:
        text = pattern.sub(replacement, text)
    # Links keep their exact spelling; only the prose between them is rewritten.
    pieces = _URL_IN_TEXT.split(text)
    for index in range(0, len(pieces), 2):
        piece = _KEY_VALUE_IN_TEXT.sub(_key_value_phrase, pieces[index])
        pieces[index] = _SNAKE_IN_TEXT.sub(lambda match: VALUE_PHRASES.get(match.group(0), match.group(0).replace("_", " ")), piece)
    return "".join(pieces).strip()


def _key_value_phrase(match: re.Match) -> str:
    raw = match.group(2)
    trailing = ""
    while raw and raw[-1] in ".:)":
        trailing = raw[-1] + trailing
        raw = raw[:-1]
    label = field_label(match.group(1))
    before = match.string[: match.start()].rstrip()
    if not before or before[-1] in ".!?":
        label = label[:1].upper() + label[1:]
    return f"{label}: {readable_value(raw)}{trailing}"


def _number_text(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.4g}"
    return str(value)


# Units AxisBench stores these fields in (thermal temperatures are °C).
THERMAL_FIELD_UNITS = {
    "peak_temperature": "°C",
    "onset_temperature": "°C",
    "endset_temperature": "°C",
    "midpoint_temperature": "°C",
    "target_temperature": "°C",
    "tg_onset": "°C",
    "tg_midpoint": "°C",
    "tg_endset": "°C",
    "fwhm": "°C",
}
FIELD_UNITS = {
    "heating_rate": "°C/min",
    "sample_mass": "mg",
    "mass_loss_mg": "mg",
    "residual_mass_mg": "mg",
    "mass_loss_percent": "%",
    "residual_mass_percent": "%",
    "residual_percent": "%",
    "residue_percent": "%",
    "total_mass_loss_percent": "%",
    "enthalpy_j_g": "J/g",
    "delta_cp_j_g_k": "J/(g·K)",
}
THERMAL_TYPES = frozenset({"DSC", "TGA", "DTA"})


def field_unit(key: Any, analysis_type: Any = "") -> str:
    """Unit a field is stored in, or ``""`` when it has none or it is not known."""
    text = str(key or "").strip()
    if str(analysis_type or "").upper() in THERMAL_TYPES and text in THERMAL_FIELD_UNITS:
        return THERMAL_FIELD_UNITS[text]
    return FIELD_UNITS.get(text, "")
