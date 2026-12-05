"""Paste-ready "Materials and Methods" text, built only from what a saved result recorded.

No model writes these sentences. Each clause is a fixed template filled with a value the
result record carries (``processing`` / ``scientific_context.methodology``, the matched
rows' library fields, ``provenance.app_version``). A clause whose value is missing,
disabled, skipped or overridden at run time is left out rather than guessed:

- a point-count window is not stated when a physical window (°C for TGA, ° 2θ for XRD)
  set the width at run time, nor when it is even (the filter widens it by one);
- a step the run skipped (DSC mass normalization of an already specific signal, a
  suppressed spectral baseline, a disabled XRD baseline) is not described as applied;
- a library is named only when a reported candidate came from it, and only libraries
  with a citation recorded here get an in-text citation and a reference-list entry.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from core.hosted_library import normalize_provider_id
from core.open_reference_pack import OPENSPECY_CITATION
from core.report_layout import PRODUCT_NAME

PRODUCT_URL = "https://github.com/0xkaiken/AxisBench"
SUPPORTED_ANALYSIS_TYPES = ("DSC", "TGA", "DTA", "FTIR", "RAMAN", "XRD")

_DATA_NOUN = {
    "DSC": "DSC curves",
    "TGA": "TGA curves",
    "DTA": "DTA curves",
    "FTIR": "FTIR spectra",
    "RAMAN": "Raman spectra",
    "XRD": "XRD patterns",
}


@dataclass(frozen=True)
class _Library:
    name: str
    in_text: str = ""
    reference: str = ""


# Citation texts as kept in tools/library_ingest/provider_sources.json (RRUFF, JARVIS)
# and core.open_reference_pack (Open Specy); the other providers' are their canonical papers.
_LIBRARIES: dict[str, _Library] = {
    "openspecy": _Library("Open Specy", "Cowger et al., 2021", OPENSPECY_CITATION),
    "rruff": _Library(
        "RRUFF",
        "Lafuente et al., 2015",
        "Lafuente B, Downs RT, Yang H, Stone N (2015). The power of databases: the RRUFF project. "
        "In: Highlights in Mineralogical Crystallography, T Armbruster and RM Danisi, eds. "
        "Berlin, Germany, W. De Gruyter, pp 1-30.",
    ),
    "jarvis": _Library(
        "JARVIS-DFT",
        "Choudhary et al., 2020",
        "Choudhary K et al. (2020). The joint automated repository for various integrated simulations "
        "(JARVIS) for data-driven materials design. npj Computational Materials 6, 173.",
    ),
    "cod": _Library(
        "Crystallography Open Database",
        "Gražulis et al., 2009",
        "Gražulis S et al. (2009). Crystallography Open Database - an open-access collection of crystal "
        "structures. Journal of Applied Crystallography 42, 726-729.",
    ),
    "materials_project": _Library(
        "Materials Project",
        "Jain et al., 2013",
        "Jain A et al. (2013). Commentary: The Materials Project: A materials genome approach to "
        "accelerating materials innovation. APL Materials 1, 011002.",
    ),
    "rod": _Library(
        "Raman Open Database",
        "El Mendili et al., 2019",
        "El Mendili Y et al. (2019). Raman Open Database: first interconnected Raman-X-ray diffraction "
        "open-access resource for material identification. Journal of Applied Crystallography 52, 618-625.",
    ),
}
_EMBEDDED_PROVIDERS = {"dataset", ""}

_THERMAL_BASELINES = {
    "std_distribution": "a standard-deviation-distribution baseline",
    "asls": "an asymmetric least squares (AsLS) baseline",
    "airpls": "an adaptive iteratively reweighted penalized least squares (airPLS) baseline",
    "modpoly": "a modified polynomial baseline",
    "imodpoly": "an improved modified polynomial baseline",
    "snip": "a statistics-sensitive non-linear iterative peak-clipping (SNIP) baseline",
    "rubberband": "a rubber-band (convex hull) baseline",
    "linear": "a linear baseline between the end points",
    "spline": "a spline baseline through anchor points",
}
_SPECTRAL_BASELINES = {
    "linear": "a linear baseline between the end points",
    "asls": "an asymmetric least squares (AsLS) baseline",
    "rubberband": "a rubber-band (convex hull) baseline",
}
_XRD_BASELINES = {
    "linear": "a linear baseline between the first and last points",
    "asls": "an asymmetric least squares (AsLS) baseline",
    "rolling_minimum": "a rolling-minimum baseline",
}
_SPECTRAL_NORMALIZATION = {
    "vector": "vector-normalized (unit L2 norm)",
    "snv": "normalized by standard normal variate (SNV)",
    "max": "normalized to the maximum absolute intensity",
}
_SPECTRAL_METRICS = {
    "cosine": "cosine similarity",
    "pearson": "Pearson correlation",
    "cosine_prerank_then_pearson_peak_overlap": "Pearson correlation combined with peak overlap after a cosine pre-ranking",
}
_XRD_METRICS = {"peak_overlap_weighted": "intensity-weighted peak-position overlap"}
_AXIS_TARGETS = {"raman_shift": "Raman shift (cm⁻¹)", "wavenumber": "wavenumber (cm⁻¹)"}
_MISSING_TEXT = {"", "none", "null", "nan", "<na>", "n/a", "not_recorded"}
_SUPERSCRIPT = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")


@dataclass(frozen=True)
class MethodsText:
    """Methods paragraphs (one per distinct processing) and the references they cite."""

    paragraphs: tuple[str, ...]
    references: tuple[str, ...]

    @property
    def empty(self) -> bool:
        return not self.paragraphs

    def as_text(self) -> str:
        if not self.paragraphs:
            return ""
        text = "\n\n".join(self.paragraphs)
        if self.references:
            text += "\n\nReferences\n" + "\n".join(self.references)
        return text


# --------------------------------------------------------------------------- values


def _mapping(value: Any) -> dict[str, Any]:
    return dict(value) if isinstance(value, Mapping) else {}


def _text(value: Any) -> str:
    text = str(value if value is not None else "").strip()
    return "" if text.lower() in _MISSING_TEXT else text


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _fmt(value: float) -> str:
    return f"{int(value)}" if float(value).is_integer() else f"{value:g}"


def _sci(value: float) -> str:
    """``1e6`` -> ``10⁶``; ``2.5e5`` -> ``2.5 × 10⁵``; plain numbers stay plain."""
    if value == 0 or 1e-3 <= abs(value) < 1e4:
        return _fmt(value)
    exponent = int(math.floor(math.log10(abs(value))))
    mantissa = round(value / 10**exponent, 3)
    power = f"10{str(exponent).translate(_SUPERSCRIPT)}"
    return power if mantissa == 1 else f"{_fmt(mantissa)} × {power}"


def _odd_points(value: Any) -> int | None:
    number = _number(value)
    if number is None or not number.is_integer() or number < 3 or int(number) % 2 == 0:
        return None
    return int(number)


def _positive_int(value: Any) -> int | None:
    number = _number(value)
    return int(number) if number is not None and number.is_integer() and number > 0 else None


def _join(items: list[str]) -> str:
    items = [item for item in items if item]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def _sections(record: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """(signal_pipeline, analysis_steps, method_context), from processing or the methodology copy."""
    processing = _mapping(record.get("processing"))
    methodology = _mapping(_mapping(record.get("scientific_context")).get("methodology"))
    pipeline = _mapping(processing.get("signal_pipeline")) or _mapping(methodology.get("signal_pipeline"))
    steps = _mapping(processing.get("analysis_steps")) or _mapping(methodology.get("analysis_steps"))
    return pipeline, steps, _mapping(processing.get("method_context"))


def _warned(record: Mapping[str, Any], phrase: str) -> bool:
    warnings = _mapping(record.get("validation")).get("warnings") or []
    return any(phrase in str(item) for item in warnings)


# --------------------------------------------------------------------------- clauses


def _smoothing_clause(config: Mapping[str, Any], *, physical: str | None = None) -> str:
    """``physical`` names the key that set the window at run time (``window_celsius``, ``window_deg``)."""
    method = _text(config.get("method")).lower()
    details: list[str] = []
    window = ""
    physical_value = _number(config.get(physical)) if physical else None
    if physical_value is not None and physical_value > 0:
        unit = " °C" if physical == "window_celsius" else "° 2θ"
        window = f"{_fmt(physical_value)}{unit} window"
        points = _odd_points(config.get("window_length_points_resolved"))
        if points:
            window += f", {points} points"
    else:
        points = _odd_points(config.get("window_length"))
        if points:
            window = f"{points}-point window"
    if method in {"savgol", "savitzky_golay"}:
        details.append(window)
        order = _positive_int(config.get("polyorder"))
        if order:
            details.append(f"polynomial order {order}")
        label = "a Savitzky–Golay filter"
    elif method in {"moving_average", "mean"}:
        details.append(window)
        label = "a moving average"
    elif method == "gaussian":
        sigma_c = _number(config.get("sigma_celsius")) if physical == "window_celsius" else None
        sigma = _number(config.get("sigma"))
        if sigma_c is not None and sigma_c > 0:
            details.append(f"σ = {_fmt(sigma_c)} °C")
        elif sigma is not None and sigma > 0:
            details.append(f"σ = {_fmt(sigma)} points")
        label = "a Gaussian filter"
    else:
        return ""
    details = [item for item in details if item]
    return f"smoothed with {label}" + (f" ({', '.join(details)})" if details else "")


def _penalty_details(config: Mapping[str, Any], method: str) -> list[str]:
    details: list[str] = []
    if method in {"asls", "airpls"}:
        lam = _number(config.get("lam"))
        if lam is not None and lam > 0:
            details.append(f"λ = {_sci(lam)}")
    if method == "asls":
        p = _number(config.get("p"))
        if p is not None and 0 < p < 1:
            details.append(f"p = {_fmt(p)}")
    if method in {"modpoly", "imodpoly"}:
        order = _positive_int(config.get("poly_order"))
        if order:
            details.append(f"order {order}")
    if method == "snip":
        half = _positive_int(config.get("max_half_window"))
        if half:
            details.append(f"maximum half-window {half} points")
    return details


def _baseline_clause(config: Mapping[str, Any], labels: Mapping[str, str], *, xrd: bool = False) -> str:
    method = _text(config.get("method")).lower()
    label = labels.get(method)
    if not label:
        return ""
    if xrd and (config.get("applied") is False or _text(config.get("status")).lower() in {"disabled", "failed"}):
        return ""
    details = _penalty_details(config, method)
    if xrd and method == "rolling_minimum":
        window = _number(config.get("window_deg"))
        if window is not None and window > 0:
            details.append(f"{_fmt(window)}° 2θ window")
        else:
            points = _odd_points(config.get("resolved_window_length"))
            if points:
                details.append(f"{points}-point window")
    return f"baseline-corrected with {label}" + (f" ({', '.join(details)})" if details else "")


def _dsc_normalization_clause(config: Mapping[str, Any], summary: Mapping[str, Any]) -> str:
    if config.get("applied") is not True:
        return ""
    mass = _number(summary.get("sample_mass"))
    return "normalized to sample mass" + (f" ({_fmt(mass)} mg)" if mass is not None and mass > 0 else "")


def _spectral_conversion_clauses(pipeline: Mapping[str, Any], context: Mapping[str, Any], analysis_type: str) -> list[str]:
    clauses: list[str] = []
    axis = _mapping(pipeline.get("axis_conversion"))
    target = _AXIS_TARGETS.get(_text(axis.get("target")).lower())
    if target and _text(context.get("spectral_axis_conversion_basis")) == "converted":
        laser = _number(context.get("laser_wavelength_nm"))
        clause = f"converted to {target}"
        if laser is not None and laser > 0 and analysis_type == "RAMAN":
            clause += f" using the {_fmt(laser)} nm excitation wavelength"
        clauses.append(clause)
    if context.get("converted_to_absorbance") is True:
        clauses.append("converted from transmittance to absorbance (A = −log₁₀ T)")
    elif context.get("ftir_inverted_for_transmittance") is True or context.get("raman_inverted_for_transmittance") is True:
        clauses.append("inverted so that transmittance bands appear as peaks")
    return clauses


# --------------------------------------------------------------------------- libraries


def _library_sentence_parts(record: Mapping[str, Any]) -> tuple[str, list[_Library]]:
    """The phrase naming what the result was matched against, and the cited libraries."""
    summary = _mapping(record.get("summary"))
    rows = [row for row in (record.get("rows") or []) if isinstance(row, Mapping)]
    versions: dict[str, list[str]] = {}
    names: dict[str, str] = {}
    for row in rows:
        metadata = _mapping(row.get("reference_metadata"))
        provider = _text(row.get("library_provider") or metadata.get("provider"))
        key = normalize_provider_id(provider)
        if key in _EMBEDDED_PROVIDERS:
            continue
        names.setdefault(key, provider)
        version = _text(row.get("library_version") or metadata.get("package_version"))
        if version and version.lower() != "embedded" and version not in versions.setdefault(key, []):
            versions[key].append(version)
        versions.setdefault(key, [])
    if not names:
        provider = _text(summary.get("library_provider"))
        key = normalize_provider_id(provider)
        if key not in _EMBEDDED_PROVIDERS:
            names[key] = provider
            version = _text(summary.get("library_version"))
            versions[key] = [version] if version and version.lower() != "embedded" else []

    if not names:
        source = _text(summary.get("library_result_source") or _sections(record)[2].get("library_result_source"))
        if source != "dataset_embedded" or not rows:
            return "", []
        count = _positive_int(_sections(record)[2].get("reference_candidate_count") or summary.get("reference_candidate_count"))
        return (f"{count} reference {'entry' if count == 1 else 'entries'} supplied with the dataset" if count else "reference data supplied with the dataset"), []

    cited: list[_Library] = []
    phrases: list[str] = []
    for key in sorted(names, key=lambda item: (_LIBRARIES.get(item, _Library(names[item])).name.lower())):
        library = _LIBRARIES.get(key) or _Library(names[key])
        notes = [library.in_text] if library.in_text else []
        found = versions.get(key) or []
        if found:
            notes.append(("version " if len(found) == 1 else "versions ") + _join(found))
        phrases.append(library.name + (f" ({'; '.join(notes)})" if notes else ""))
        if library.reference:
            cited.append(library)
    noun = "reference library" if len(phrases) == 1 else "reference libraries"
    return f"the {_join(phrases)} {noun}", cited


def _match_status_allows_library(record: Mapping[str, Any]) -> bool:
    summary = _mapping(record.get("summary"))
    status = _text(summary.get("match_status")).lower()
    if status in {"library_unavailable", "blocked"} or _text(summary.get("matching_blocked_reason")):
        return False
    return bool(record.get("rows"))


# --------------------------------------------------------------------------- per technique


def _software_phrase(record: Mapping[str, Any]) -> str:
    version = _text(_mapping(record.get("provenance")).get("app_version"))
    return f"{PRODUCT_NAME} (version {version}; {PRODUCT_URL})" if version else f"{PRODUCT_NAME} ({PRODUCT_URL})"


def _processing_sentence(record: Mapping[str, Any], analysis_type: str, clauses: list[str]) -> str:
    noun = _DATA_NOUN[analysis_type]
    body = _join(clauses) if clauses else "processed"
    return f"{noun} were {body} in {_software_phrase(record)}."


def _thermal_sentences(record: Mapping[str, Any], analysis_type: str) -> list[str]:
    pipeline, steps, _context = _sections(record)
    summary = _mapping(record.get("summary"))
    physical = "window_celsius" if analysis_type == "TGA" else None
    clauses = [_smoothing_clause(_mapping(pipeline.get("smoothing")), physical=physical)]
    if analysis_type in {"DSC", "DTA"}:
        clauses.append(_baseline_clause(_mapping(pipeline.get("baseline")), _THERMAL_BASELINES))
    if analysis_type == "DSC":
        clauses.append(_dsc_normalization_clause(_mapping(pipeline.get("normalization")), summary))
    sentences = [_processing_sentence(record, analysis_type, [item for item in clauses if item])]

    if analysis_type == "DSC":
        tg = _mapping(steps.get("glass_transition"))
        if (_positive_int(tg.get("event_count")) or 0) > 0:
            method = _text(tg.get("method")).lower()
            if method == "iso":
                sentences.append("Glass transition temperatures were determined by the two-tangent construction (after ISO 11357-2).")
            elif method == "step":
                sentences.append("Glass transition temperatures were determined from the step change in heat flow.")
        integration = _mapping(steps.get("integration"))
        if integration.get("enabled") is True and (_positive_int(integration.get("integrated_count")) or 0) > 0:
            sentences.append("Peak enthalpies were obtained by integrating the heat-flow signal over each peak.")
        declared = _text(_mapping(_mapping(record.get("provenance")).get("sign_convention")).get("declared")).lower()
        if declared in {"exo_up", "endo_up"}:
            sentences.append("Heat flow is presented exotherm-up.")
    if analysis_type == "TGA":
        step = _mapping(steps.get("step_detection"))
        if _text(step.get("method")).lower() == "dtg_peaks":
            sentence = "Mass-loss steps were located from peaks of the derivative (DTG) curve"
            minimum = _number(step.get("min_mass_loss"))
            if minimum is not None and minimum > 0:
                sentence += f"; steps below {_fmt(minimum)}% mass loss were not reported"
            sentences.append(sentence + ".")
    return sentences


def _spectral_sentences(record: Mapping[str, Any], analysis_type: str) -> tuple[list[str], list[_Library]]:
    pipeline, steps, context = _sections(record)
    modality = "FTIR" if analysis_type == "FTIR" else "RAMAN"
    clauses = _spectral_conversion_clauses(pipeline, context, analysis_type)
    clauses.append(_smoothing_clause(_mapping(pipeline.get("smoothing"))))
    if not _warned(record, f"{modality} baseline estimation was suppressed"):
        clauses.append(_baseline_clause(_mapping(pipeline.get("baseline")), _SPECTRAL_BASELINES))
    if not _warned(record, f"{modality} normalization was skipped"):
        method = _text(_mapping(pipeline.get("normalization")).get("method")).lower()
        clauses.append(_SPECTRAL_NORMALIZATION.get(method, ""))
    sentences = [_processing_sentence(record, analysis_type, [item for item in clauses if item])]

    if not _match_status_allows_library(record):
        return sentences, []
    target, cited = _library_sentence_parts(record)
    if not target:
        return sentences, []
    matching = _mapping(steps.get("similarity_matching"))
    metric = _SPECTRAL_METRICS.get(_text(matching.get("metric") or context.get("matching_metric")).lower())
    sentence = f"Each spectrum was matched against {target}"
    if metric:
        sentence += f" by {metric}"
    minimum = _number(matching.get("minimum_score", context.get("matching_minimum_score")))
    if minimum is not None and 0 < minimum < 1:
        sentence += f" (minimum match score {_fmt(minimum)})"
    sentences.append(sentence + ".")
    return sentences, cited


def _xrd_sentences(record: Mapping[str, Any]) -> tuple[list[str], list[_Library]]:
    pipeline, steps, context = _sections(record)
    clauses: list[str] = []
    axis = _mapping(pipeline.get("axis_normalization"))
    low, high = _number(axis.get("axis_min")), _number(axis.get("axis_max"))
    if low is not None and high is not None and high > low:
        clauses.append(f"restricted to 2θ = {_fmt(low)}–{_fmt(high)}°")
    clauses.append(_smoothing_clause(_mapping(pipeline.get("smoothing")), physical="window_deg"))
    clauses.append(_baseline_clause(_mapping(pipeline.get("baseline")), _XRD_BASELINES, xrd=True))
    wavelength = _number(context.get("xrd_wavelength_angstrom"))
    noun = _DATA_NOUN["XRD"] + (f" (λ = {_fmt(wavelength)} Å)" if wavelength is not None and wavelength > 0 else "")
    body = _join([item for item in clauses if item]) or "processed"
    sentences = [f"{noun} were {body} in {_software_phrase(record)}."]

    peaks = _mapping(steps.get("peak_detection"))
    if _text(peaks.get("method") or context.get("xrd_peak_detection_method")).lower() == "scipy_find_peaks":
        sentences.append("Diffraction peaks were located with the SciPy find_peaks routine.")

    cited: list[_Library] = []
    if _match_status_allows_library(record):
        target, cited = _library_sentence_parts(record)
        if target:
            sentence = f"Peak lists were matched against {target}"
            metric = _XRD_METRICS.get(_text(context.get("xrd_match_metric")).lower())
            if metric:
                sentence += f" by {metric}"
            details: list[str] = []
            tolerance = _number(context.get("xrd_match_tolerance_deg"))
            if tolerance is not None and tolerance > 0:
                details.append(f"position tolerance {_fmt(tolerance)}° 2θ")
            shift = _number(context.get("xrd_match_max_shift_deg"))
            if shift is not None and shift > 0:
                details.append(f"fitted zero offset up to {_fmt(shift)}°")
            minimum = _number(context.get("xrd_match_minimum_score"))
            if minimum is not None and 0 < minimum < 1:
                details.append(f"minimum match score {_fmt(minimum)}")
            if details:
                sentence += f" ({'; '.join(details)})"
            sentences.append(sentence + ".")

    scherrer = _mapping(steps.get("scherrer"))
    if scherrer.get("enabled") is True and (_positive_int(scherrer.get("computed_count")) or 0) > 0:
        sentence = "Crystallite sizes were estimated with the Scherrer equation"
        details = []
        k = _number(scherrer.get("shape_factor"))
        if k is not None and k > 0:
            details.append(f"K = {_fmt(k)}")
        instrumental = _number(scherrer.get("instrumental_fwhm_deg"))
        if instrumental is not None and instrumental > 0:
            details.append(f"instrumental FWHM {_fmt(instrumental)}° 2θ")
        sentences.append(sentence + (f" ({', '.join(details)})" if details else "") + ".")
    return sentences, cited


# --------------------------------------------------------------------------- public API


def record_methods(record: Mapping[str, Any]) -> tuple[str, list[str]]:
    """One record's Methods paragraph and its reference entries; ``("", [])`` when unsupported."""
    if not isinstance(record, Mapping):
        return "", []
    analysis_type = _text(record.get("analysis_type")).upper()
    if analysis_type not in SUPPORTED_ANALYSIS_TYPES:
        return "", []
    cited: list[_Library] = []
    if analysis_type in {"DSC", "TGA", "DTA"}:
        sentences = _thermal_sentences(record, analysis_type)
    elif analysis_type == "XRD":
        sentences, cited = _xrd_sentences(record)
    else:
        sentences, cited = _spectral_sentences(record, analysis_type)
    references = [library.reference for library in cited]
    references.append(_software_reference(record))
    return " ".join(sentences), references


def _software_reference(record: Mapping[str, Any]) -> str:
    version = _text(_mapping(record.get("provenance")).get("app_version"))
    return f"{PRODUCT_NAME}, version {version}. {PRODUCT_URL}" if version else f"{PRODUCT_NAME}. {PRODUCT_URL}"


def _reference_sort_key(entry: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", entry.lower())


def build_methods_text(records: Iterable[Mapping[str, Any]]) -> MethodsText:
    """Methods text for several results: identical paragraphs merged, references deduplicated."""
    paragraphs: list[str] = []
    references: list[str] = []
    for record in records or []:
        paragraph, entries = record_methods(record)
        if not paragraph:
            continue
        if paragraph not in paragraphs:
            paragraphs.append(paragraph)
        for entry in entries:
            if entry not in references:
                references.append(entry)
    return MethodsText(tuple(paragraphs), tuple(sorted(references, key=_reference_sort_key)))
