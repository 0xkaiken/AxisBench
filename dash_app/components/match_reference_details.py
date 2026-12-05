"""Chemical and provenance details of a library match: formula, class, origin, source record.

The hosted catalog carries more about each reference than its name: formulas,
space groups, DFT stability, Raman laser lines, OpenSpecy material classes and
a link to the provider's own record. Every analysis page renders them through
this module so the same match reads the same way on FTIR, Raman and XRD.
"""

from __future__ import annotations

import math
import re
from typing import Any, Mapping
from urllib.parse import urlsplit

import dash_bootstrap_components as dbc
from dash import html

from dash_app.components.formula import formula_component
from utils.i18n import translate_ui

_ORIGIN_KEYS = {
    "measured": "dash.analysis.match_ref.origin.measured",
    "simulated_experimental_structure": "dash.analysis.match_ref.origin.simulated_experimental",
    "simulated_dft_structure": "dash.analysis.match_ref.origin.simulated_dft",
}


_FORMULA_SOURCE_KEYS = {
    "rruff_same_sample": "dash.analysis.match_ref.formula_from_rruff_sample",
    "rruff_species_ideal": "dash.analysis.match_ref.formula_from_rruff_species",
    "polymer_repeat_unit": "dash.analysis.match_ref.formula_from_polymer",
}
_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*:(?!\d)")


def _text(value: Any) -> str:
    token = str(value or "").strip()
    return "" if token.upper() in {"<NA>", "NONE", "NAN"} else token


def safe_source_url(value: Any) -> str:
    """The provider record URL as an absolute http(s) link, or "" when it is anything else.

    Some providers store a bare host path (``rruff.info/r050451``); those get
    ``https://``. Any other scheme is refused so catalog data can never inject a
    ``javascript:`` link.
    """
    token = _text(value)
    if not token:
        return ""
    if _SCHEME_RE.match(token) and "://" not in token:
        return ""  # javascript:, data:, mailto: ...
    if "://" not in token:
        token = f"https://{token.lstrip('/')}"
    parts = urlsplit(token)
    if parts.scheme.lower() not in {"http", "https"} or not parts.netloc:
        return ""
    return token


def _sentence_case(value: str) -> str:
    return value[:1].upper() + value[1:] if value else value


# Organizations OpenSpecy exports in lower case that are acronyms or proper names.
_ORGANIZATION_NAMES = {
    "rruff": "RRUFF",
    "usda": "USDA",
    "raman open database": "Raman Open Database",
}
_HASH_ID_RE = re.compile(r"[0-9a-f]{24,}", re.IGNORECASE)
_RRUFF_ID_RE = re.compile(r"\b(r\d{6})\b", re.IGNORECASE)


def _organization_label(value: str) -> str:
    return _ORGANIZATION_NAMES.get(value.lower(), _sentence_case(value))


def _source_record_label(source_id: str, url: str, loc: str) -> str:
    """A readable label for the source link: the record id, unless it is an opaque hash."""
    if source_id and not _HASH_ID_RE.fullmatch(source_id):
        return source_id
    rruff = _RRUFF_ID_RE.search(url)
    if rruff:
        return rruff.group(1).upper()
    return translate_ui(loc, "dash.analysis.match_ref.open_record")


def reference_detail_fields(
    row: Mapping[str, Any], loc: str, *, exclude: frozenset[str] = frozenset()
) -> list[tuple[str, Any]]:
    """``(label, value)`` pairs for every detail this match actually has, in reading order."""
    meta = row.get("reference_metadata") if isinstance(row.get("reference_metadata"), Mapping) else {}
    fields: list[tuple[str, Any]] = []

    # The raw formula: the component draws real sub/superscripts, which read far better
    # than the Unicode ₂/³⁺ glyphs in formula_unicode.
    formula = _text(row.get("formula_pretty") or row.get("formula") or meta.get("formula_pretty") or meta.get("formula"))
    # A formula filled in at ingest (not the record's own) always says where it came from.
    source_key = _FORMULA_SOURCE_KEYS.get(_text(meta.get("formula_source")))
    source_note = translate_ui(loc, source_key) if source_key and formula else ""
    if formula and "formula" not in exclude:
        value: Any = formula_component(formula)
        if source_note:
            value = html.Span([value, html.Small(source_note, className="text-muted d-block")])
        fields.append((translate_ui(loc, "dash.analysis.label.formula"), value))
    elif source_note:
        fields.append((translate_ui(loc, "dash.analysis.match_ref.formula_source"), source_note))

    material_class = _text(meta.get("material_class"))
    if material_class:
        fields.append((translate_ui(loc, "dash.analysis.match_ref.material_class"), _sentence_case(material_class)))

    space_group = _text(meta.get("space_group"))
    if space_group:
        fields.append((translate_ui(loc, "dash.analysis.match_ref.space_group"), html.Span(space_group, className="font-monospace")))

    origin_key = _ORIGIN_KEYS.get(_text(meta.get("pattern_origin")))
    if origin_key:
        fields.append((translate_ui(loc, "dash.analysis.match_ref.origin"), translate_ui(loc, origin_key)))

    try:
        e_hull = float(meta.get("energy_above_hull_ev_per_atom"))
    except (TypeError, ValueError):
        e_hull = math.nan
    if math.isfinite(e_hull):
        fields.append(
            (
                translate_ui(loc, "dash.analysis.match_ref.ehull"),
                translate_ui(loc, "dash.analysis.match_ref.ehull_value", value=f"{e_hull:.3f}"),
            )
        )

    laser = _text(meta.get("laser_wavelength_nm"))
    if laser:
        fields.append((translate_ui(loc, "dash.analysis.match_ref.laser"), f"{laser} nm"))

    organization = _text(meta.get("source_organization"))
    if organization:
        fields.append((translate_ui(loc, "dash.analysis.match_ref.source_organization"), _organization_label(organization)))

    # The citation the contributing library asks for (Open Specy carries one per record).
    citation = _text(meta.get("source_citation"))
    if citation:
        fields.append((translate_ui(loc, "dash.analysis.match_ref.source_citation"), html.Span(_sentence_case(citation), className="text-break")))

    url = safe_source_url(meta.get("source_url") or row.get("source_url"))
    if url:
        label = _source_record_label(_text(meta.get("source_id") or row.get("source_id")), url, loc)
        fields.append(
            (
                translate_ui(loc, "dash.analysis.match_ref.source_record"),
                html.A(
                    [label, html.I(className="bi bi-box-arrow-up-right ms-1", style={"fontSize": "0.75em"})],
                    href=url,
                    target="_blank",
                    rel="noopener noreferrer",
                    className="text-break",
                ),
            )
        )
    return fields


def reference_details_row(
    row: Mapping[str, Any],
    loc: str,
    *,
    exclude: frozenset[str] = frozenset(),
    compact: bool = False,
) -> Any:
    """The match's details as a grid of labelled cells; nothing at all when it has none."""
    fields = reference_detail_fields(row, loc, exclude=exclude)
    if not fields:
        return html.Div(className="d-none")
    value_class = "small" if compact else ""
    return dbc.Row(
        [
            dbc.Col(
                [html.Small(label, className="text-muted d-block"), html.Span(value, className=value_class)],
                md=4 if compact else 3,
                xs=6,
            )
            for label, value in fields
        ],
        className="g-2 mt-1 match-reference-details",
    )
