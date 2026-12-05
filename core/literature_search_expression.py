"""Turn a builder's free-text literature query into a precise OpenAlex search.

The query builders write readable phrases such as
``"polyethylene terephthalate" DSC glass transition thermal analysis 78 C``.
Sent as OpenAlex ``search=``, every word becomes a required full-text term:
the temperature and wavenumbers, the filler words, and both "DSC" and
"calorimetry". That matched papers that merely mention those tokens anywhere
in their full text (a 2026-10 probe returned PET enzymatic-degradation papers
for a PET glass-transition DSC query).

``openalex_search_expression`` keeps what identifies the topic and drops the
rest:

- a quoted subject stays a phrase; a chemical formula after it becomes an
  alternative of that subject (``("quartz" OR SiO2)``);
- each technique collapses to one OR group of its common names, so "DSC" and
  "differential scanning calorimetry" no longer have to appear together;
- known multi-word concepts ("glass transition", "mass loss") become phrases;
- methodology phrases (used when no library match exists) form one OR group;
- endo/exothermic wording collapses to the direction(s) named, ORed when both;
- numbers, units and filler words are removed.

The expression is meant for the ``title_and_abstract.search`` filter, so the
topic must be what the paper is about, not a word in its body.
"""

from __future__ import annotations

import re

# Technique -> (trigger phrases, longest first; OR group sent to OpenAlex).
_TECHNIQUES: dict[str, tuple[tuple[str, ...], str]] = {
    "DSC": (
        ("differential scanning calorimetry", "calorimetric", "calorimetry", "dsc"),
        '(DSC OR "differential scanning calorimetry")',
    ),
    "DTA": (("differential thermal analysis", "dta"), '(DTA OR "differential thermal analysis")'),
    "TGA": (
        ("thermogravimetric analysis", "thermogravimetry", "thermogravimetric", "tga"),
        "(TGA OR thermogravimetric OR thermogravimetry)",
    ),
    "FTIR": (
        (
            "fourier transform infrared spectroscopy",
            "infrared spectroscopy",
            "infrared spectrum",
            "ir spectroscopy",
            "infrared",
            "ftir",
        ),
        '(FTIR OR "infrared spectroscopy" OR "infrared spectrum")',
    ),
    "RAMAN": (("raman spectroscopy", "raman scattering", "raman"), "Raman"),
    "XRD": (
        ("x-ray diffraction", "powder diffraction", "xrd"),
        '(XRD OR "X-ray diffraction" OR "powder diffraction")',
    ),
}

# Multi-word concepts that name the topic; kept as (stemmed) phrases.
_CONCEPT_PHRASES = (
    "cold crystallization",
    "glass transition",
    "melting point",
    "mass loss",
    "weight loss",
    "thermal decomposition",
    "thermal stability",
    "phase transition",
    "short chain branching",
    "co2 release",
)

# Methodology phrases (library-unavailable queries); any one of them will do.
_METHOD_PHRASES = (
    "spectral library",
    "reference matching",
    "baseline correction",
    "spectral preprocessing",
    "similarity metric",
)

# Readable glue the builders add that does not identify a topic.
_FILLER_PHRASES = (
    "thermal analysis",
    "thermal event",
    "phase identification",
    "crystal structure",
    "diffraction pattern",
    "reference spectrum",
    "spectral similarity",
    "library screening",
    "qualitative interpretation",
    "qualitative screening",
    "peak-resolved screening",
    "absorption bands",
    "infrared absorption",
    "vibrational spectroscopy",
    "functional groups",
    "best practices",
)
_FILLER_WORDS = frozenset(
    {
        "analysis", "event", "events", "peak", "peaks", "band", "bands", "qualitative",
        "interpretation", "screening", "identification", "structure", "pattern",
        "spectrum", "spectra", "reference", "library", "matching", "similarity",
        "metric", "residue", "profile", "signal", "absorption", "scattering",
        "and", "or", "not", "the", "of",
        "near", "at", "in", "c", "k", "°c", "cm", "cm-1", "cm⁻¹", "deg", "degc",
    }
)

# Heat-flow direction words; either direction satisfies a query that names both.
_DIRECTIONS = {
    "endo": "endothermic",
    "endotherm": "endothermic",
    "endothermic": "endothermic",
    "exo": "exothermic",
    "exotherm": "exothermic",
    "exothermic": "exothermic",
}

_NUMBER = re.compile(r"^[-+]?\d+(?:[.,]\d+)?(?:°?c|k|%|cm-1|cm⁻¹)?$", re.IGNORECASE)
# A chemical formula: two or more element symbols, or one symbol with a count (SiO2, CaCO3, CO2).
_FORMULA = re.compile(r"^(?:[A-Z][a-z]?\d*){2,}$|^[A-Z][a-z]?\d+$")
# Characters that would break the filter value (comma separates filters) or the boolean parser.
_UNSAFE = re.compile(r"[,:;()\[\]{}|\\]")


def _phrase(text: str) -> str:
    return '"' + " ".join(_UNSAFE.sub(" ", text).split()) + '"'


def _take_phrases(text: str, phrases: tuple[str, ...]) -> tuple[str, list[str]]:
    """Remove each whole-word occurrence of ``phrases`` from ``text``; return what was found."""
    found: list[str] = []
    for phrase in sorted(phrases, key=len, reverse=True):
        pattern = re.compile(r"(?<![\w-])" + re.escape(phrase) + r"(?![\w-])", re.IGNORECASE)
        if pattern.search(text):
            found.append(phrase)
            text = pattern.sub(" ", text)
    return text, found


def openalex_search_expression(query: str) -> str:
    """Boolean title/abstract expression for ``query``; empty when nothing identifies a topic."""
    text = " ".join(str(query or "").split())
    if not text:
        return ""

    # Quoted subjects first, so their words are never read as techniques or filler.
    subjects = [" ".join(m.split()) for m in re.findall(r'"([^"]+)"', text) if m.strip()]
    text = re.sub(r'"[^"]*"', " ", text)

    techniques: list[str] = []
    for name, (triggers, _group) in _TECHNIQUES.items():
        text, found = _take_phrases(text, triggers)
        if found:
            techniques.append(name)
    text, concepts = _take_phrases(text, _CONCEPT_PHRASES)
    text, methods = _take_phrases(text, _METHOD_PHRASES)
    text, _ = _take_phrases(text, _FILLER_PHRASES)

    formulas: list[str] = []
    directions: list[str] = []
    words: list[str] = []
    for raw in text.split():
        token = _UNSAFE.sub("", raw).strip(".")
        if not token or _NUMBER.match(token) or token.lower() in _FILLER_WORDS:
            continue
        direction = _DIRECTIONS.get(token.lower())
        if direction:
            if direction not in directions:
                directions.append(direction)
        elif subjects and _FORMULA.match(token):
            formulas.append(token)
        elif token.casefold() not in {w.casefold() for w in words}:
            words.append(token)

    groups: list[str] = []
    for index, subject in enumerate(subjects):
        alternatives = [_phrase(subject)] + (formulas if index == 0 else [])
        groups.append(alternatives[0] if len(alternatives) == 1 else "(" + " OR ".join(alternatives) + ")")
    groups.extend(_TECHNIQUES[name][1] for name in techniques)
    groups.extend(_phrase(concept) for concept in concepts)
    if methods:
        method_terms = [_phrase(method) for method in methods]
        groups.append(method_terms[0] if len(method_terms) == 1 else "(" + " OR ".join(method_terms) + ")")
    if directions:
        groups.append(directions[0] if len(directions) == 1 else "(" + " OR ".join(directions) + ")")
    groups.extend(words)
    return " AND ".join(groups)
