"""Fill gaps in hosted entries from RRUFF and from well-defined polymer chemistry.

A missing formula is filled from the first of these that applies, and the entry
records which one in ``formula_source``; an entry's own formula is never replaced:

``rruff_same_sample``
    RRUFF publishes one sample (``R050100``) as Raman, infrared and powder-XRD
    records. Its Raman and infrared files carry the formula; its DIF files do
    not, and OpenSpecy re-publishes RRUFF spectra without one. Copied only
    between records of the same RRUFF sample number, and only when all of
    that sample's RRUFF records agree.
``rruff_species_ideal``
    RRUFF gives each mineral species its IMA ideal chemistry, the same for every
    sample of the species. An entry named exactly as a RRUFF species (letters
    and digits compared, case ignored) gets that formula, only when every RRUFF
    record of the species agrees on it. It is the species' ideal formula, not
    an analysis of the measured specimen.
``polymer_repeat_unit``
    Homopolymers named unambiguously (``polypropylene``, ``(03) pp``, ``hdpe``)
    get their repeat unit, written ``(C3H6)n``. Copolymers and families
    (ABS, polyester, rubber, ``pes``) get nothing.

OpenSpecy names are also cleaned: raw file-name tails and ``(03)`` sample
prefixes are dropped, a RRUFF species name is restored when only punctuation
differs (``Clinoptiloliteca`` -> ``Clinoptilolite-Ca``) and polymer
abbreviations are spelled out (``Pp`` -> ``Polypropylene (PP)``). The original
name is kept in ``source_candidate_name``.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

FORMULA_SOURCE_RRUFF_SAMPLE = "rruff_same_sample"
FORMULA_SOURCE_RRUFF_SPECIES = "rruff_species_ideal"
FORMULA_SOURCE_POLYMER = "polymer_repeat_unit"

_RRUFF_SAMPLE_RE = re.compile(r"(?<![A-Za-z0-9])R(\d{6})(?!\d)", re.IGNORECASE)
_SAMPLE_PREFIX_RE = re.compile(r"^\(\d+\)\s*")
_ABBREVIATION_SUFFIX_RE = re.compile(r"\s*\([A-Za-z0-9/]+\)$")


@dataclass(frozen=True)
class _Polymer:
    name: str
    formula: str


# Homopolymers only. ``pes`` is left out: polyester in some sources, polyethersulfone in others.
_POLYMERS = {
    "pp": _Polymer("Polypropylene (PP)", "(C3H6)n"),
    "polypropylene": _Polymer("Polypropylene (PP)", "(C3H6)n"),
    "pe": _Polymer("Polyethylene (PE)", "(C2H4)n"),
    "polyethylene": _Polymer("Polyethylene (PE)", "(C2H4)n"),
    "hdpe": _Polymer("High-density polyethylene (HDPE)", "(C2H4)n"),
    "ldpe": _Polymer("Low-density polyethylene (LDPE)", "(C2H4)n"),
    "pet": _Polymer("Polyethylene terephthalate (PET)", "(C10H8O4)n"),
    "polyethylene terephthalate": _Polymer("Polyethylene terephthalate (PET)", "(C10H8O4)n"),
    "polyethylenterephthalat": _Polymer("Polyethylene terephthalate (PET)", "(C10H8O4)n"),
    "ps": _Polymer("Polystyrene (PS)", "(C8H8)n"),
    "polystyrene": _Polymer("Polystyrene (PS)", "(C8H8)n"),
    "eps": _Polymer("Expanded polystyrene (EPS)", "(C8H8)n"),
    "expanded polystyrene": _Polymer("Expanded polystyrene (EPS)", "(C8H8)n"),
    "pvc": _Polymer("Polyvinyl chloride (PVC)", "(C2H3Cl)n"),
    "polyvinyl chloride": _Polymer("Polyvinyl chloride (PVC)", "(C2H3Cl)n"),
    "pla": _Polymer("Polylactic acid (PLA)", "(C3H4O2)n"),
    "polylactic acid": _Polymer("Polylactic acid (PLA)", "(C3H4O2)n"),
    "pa6": _Polymer("Polyamide 6 (PA6)", "(C6H11NO)n"),
    "pmma": _Polymer("Poly(methyl methacrylate) (PMMA)", "(C5H8O2)n"),
    "ptfe": _Polymer("Polytetrafluoroethylene (PTFE)", "(C2F4)n"),
    "pu": _Polymer("Polyurethane (PU)", ""),
    "pc": _Polymer("Polycarbonate (PC)", ""),
    "polycarbonate": _Polymer("Polycarbonate (PC)", ""),
    "abs": _Polymer("Acrylonitrile butadiene styrene (ABS)", ""),
    "pa": _Polymer("Polyamide (PA)", ""),
}


@dataclass(frozen=True)
class RruffSample:
    """What every RRUFF record of one sample agrees on; ``None`` where they differ or are silent."""

    formula: str | None
    name: str | None


@dataclass
class RruffIndex:
    """RRUFF sample number -> agreed formula/name, and species key -> agreed ideal formula."""

    samples: dict[str, RruffSample] = field(default_factory=dict)
    species: dict[str, str] = field(default_factory=dict)
    species_names: dict[str, str] = field(default_factory=dict)


def rruff_sample_number(*values: Any) -> str | None:
    """``R050100`` from the first value that names a RRUFF sample (id or record URL)."""
    for value in values:
        match = _RRUFF_SAMPLE_RE.search(str(value or ""))
        if match:
            return f"R{match.group(1)}"
    return None


def _is_rruff(entry: Mapping[str, Any]) -> bool:
    return "rruff" in str(entry.get("provider") or "").lower()


def entry_rruff_sample(entry: Mapping[str, Any]) -> str | None:
    """The RRUFF sample an entry was measured on: a RRUFF record's id, or a RRUFF record URL.

    Ids of other providers are never read, so a stray ``R123456`` elsewhere cannot match.
    """
    url = str(entry.get("source_url") or "")
    from_url = rruff_sample_number(url) if "rruff" in url.lower() else None
    if _is_rruff(entry):
        return rruff_sample_number(entry.get("source_id")) or from_url
    return from_url


def _letters(value: str) -> str:
    return "".join(ch for ch in value.lower() if ch.isalnum())


def _agreed(values: set[str] | None) -> str | None:
    return next(iter(values)) if values and len(values) == 1 else None


def rruff_index(entries: Iterable[Mapping[str, Any]]) -> RruffIndex:
    """One pass over the catalog: what RRUFF records agree on per sample and per species."""
    sample_formulas: dict[str, set[str]] = {}
    sample_names: dict[str, set[str]] = {}
    species_formulas: dict[str, set[str]] = {}
    species_names: dict[str, set[str]] = {}
    for entry in entries:
        if not _is_rruff(entry):
            continue
        # Only a record's own formula is evidence; one filled in by an earlier run is not,
        # or a re-run would spread it further under a source it did not come from.
        formula = "" if entry.get("formula_source") else str(entry.get("formula") or "").strip()
        name = str(entry.get("candidate_name") or "").strip()
        if name:
            species_names.setdefault(_letters(name), set()).add(name)
        if formula and name:
            species_formulas.setdefault(_letters(name), set()).add(formula)
        sample = entry_rruff_sample(entry)
        if not sample:
            continue
        if formula:
            sample_formulas.setdefault(sample, set()).add(formula)
        if name:
            sample_names.setdefault(sample, set()).add(name)
    samples = {
        sample: RruffSample(formula=_agreed(sample_formulas.get(sample)), name=_agreed(sample_names.get(sample)))
        for sample in sample_formulas.keys() | sample_names.keys()
    }
    species = {key: formula for key, values in species_formulas.items() if (formula := _agreed(values))}
    names = {key: name for key, values in species_names.items() if (name := _agreed(values))}
    return RruffIndex(samples=samples, species=species, species_names=names)


def _base_name(name: Any) -> str:
    token = str(name or "").strip()
    if "__" in token:
        token = token.split("__", 1)[0].replace("_", " ").strip() or token
    return _SAMPLE_PREFIX_RE.sub("", token).strip() or token


def _polymer(name: str) -> _Polymer | None:
    key = name.lower()
    return _POLYMERS.get(key) or _POLYMERS.get(_ABBREVIATION_SUFFIX_RE.sub("", key))


def clean_candidate_name(name: Any, *, rruff_name: str | None = None) -> str:
    """A readable candidate name.

    Drops a raw file-name tail and a ``(03)`` sample prefix, restores the RRUFF
    species name when it is the same name with punctuation
    (``Clinoptiloliteca`` -> ``Clinoptilolite-Ca``), and spells out polymers.
    """
    token = _base_name(name)
    if rruff_name and _letters(rruff_name) == _letters(token):
        return rruff_name
    polymer = _polymer(token)
    return polymer.name if polymer is not None else token


def _fill_formula(entry: Mapping[str, Any], index: RruffIndex, sample: RruffSample | None) -> tuple[str, str] | None:
    if sample is not None and sample.formula:
        return sample.formula, FORMULA_SOURCE_RRUFF_SAMPLE
    name = _base_name(entry.get("candidate_name"))
    species = index.species.get(_letters(name))
    if species:
        return species, FORMULA_SOURCE_RRUFF_SPECIES
    polymer = _polymer(name)
    if polymer is not None and polymer.formula:
        return polymer.formula, FORMULA_SOURCE_POLYMER
    return None


def enrich_entry(entry: dict[str, Any], *, index: RruffIndex) -> list[str]:
    """Fill the entry's gaps in place; returns which fields changed."""
    changed: list[str] = []
    sample = index.samples.get(entry_rruff_sample(entry) or "")
    if not str(entry.get("formula") or "").strip():
        filled = _fill_formula(entry, index, sample)
        if filled is not None:
            entry["formula"], entry["formula_source"] = filled
            changed.append("formula")
    if "openspecy" in str(entry.get("provider") or "").lower():
        name = str(entry.get("candidate_name") or "")
        rruff_name = (sample.name if sample is not None else None) or index.species_names.get(_letters(_base_name(name)))
        cleaned = clean_candidate_name(name, rruff_name=rruff_name)
        if cleaned != name:
            entry.setdefault("source_candidate_name", name)
            entry["candidate_name"] = cleaned
            changed.append("candidate_name")
    return changed
