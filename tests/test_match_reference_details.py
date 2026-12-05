"""Library-match details: source links come from catalog data, formulas from provider notation.

Ways these can fail:
- a catalog ``source_url`` with a non-web scheme becomes a clickable ``javascript:``/``data:`` link;
- a bare host path (OpenSpecy's ``rruff.info/r050451``) is dropped or becomes a relative link;
- a provider placeholder (``<NA>``) is rendered as a value;
- an opaque hash is shown as the record label;
- an oxidation state (``Fe3+``) is rendered as a subscript count, or a count right after a
  charge (``Fe3+2``) loses its subscript;
- a match without a detail renders an empty label.
"""

from __future__ import annotations

import pytest
from dash import html

from core.xrd_display import format_scientific_formula_text
from core.xrd_reference_dossier import build_xrd_reference_bundle
from dash_app.components.match_reference_details import reference_detail_fields, safe_source_url


@pytest.mark.parametrize(
    "value",
    ["javascript:alert(1)", "JavaScript:alert(1)", "data:text/html,<b>x</b>", "mailto:a@b.c", "ftp://host/file", "<NA>", "", None],
)
def test_source_url_refuses_anything_but_web_links(value):
    assert safe_source_url(value) == ""


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("rruff.info/r050451", "https://rruff.info/r050451"),
        ("https://www.rruff.net/odr/rruff_sample/R050100", "https://www.rruff.net/odr/rruff_sample/R050100"),
        ("http://solsa.crystallography.net/rod/1000049.rod", "http://solsa.crystallography.net/rod/1000049.rod"),
        ("localhost:8080/x", "https://localhost:8080/x"),
    ],
)
def test_source_url_keeps_web_links_absolute(value, expected):
    assert safe_source_url(value) == expected


@pytest.mark.parametrize(
    ("formula", "unicode", "html_text"),
    [
        ("NaFe3+Si2O6", "NaFe³⁺Si₂O₆", "NaFe<sup>3+</sup>Si<sub>2</sub>O<sub>6</sub>"),
        ("Fe2+Fe3+2O4", "Fe²⁺Fe³⁺₂O₄", "Fe<sup>2+</sup>Fe<sup>3+</sup><sub>2</sub>O<sub>4</sub>"),
        ("CaCO3", "CaCO₃", "CaCO<sub>3</sub>"),
        ("Ca(UO2)2(PO4)2·10H2O", "Ca(UO₂)₂(PO₄)₂·10H₂O", None),
    ],
)
def test_formula_renders_oxidation_states_as_charges(formula, unicode, html_text):
    assert format_scientific_formula_text(formula, target="unicode") == unicode
    if html_text:
        assert format_scientific_formula_text(formula, target="html") == html_text


def _texts(fields):
    def flatten(value):
        if isinstance(value, str):
            return value
        children = getattr(value, "children", "")
        children = children if isinstance(children, list) else [children]
        return "".join(flatten(child) for child in children if child is not None)

    return {label: flatten(value) for label, value in fields}


def test_hosted_reference_fields_reach_the_match_details():
    reference = {
        "candidate_id": "jarvis_jvasp_100057",
        "candidate_name": "ZnMoF6 (R-3)",
        "provider": "JARVIS-DFT",
        "source_id": "JVASP-100057",
        "source_url": "https://www.ctcms.nist.gov/~knc6/static/JARVIS-DFT/JVASP-100057.xml",
        "formula": "ZnMoF6",
        "space_group": "R-3",
        "energy_above_hull_ev_per_atom": 0.2021,
        "record_license": "<NA>",
        "peaks": [{"position": 20.0, "intensity": 1.0}],
    }
    row = {"candidate_id": "jarvis_jvasp_100057", "library_provider": "JARVIS-DFT"}
    row["reference_metadata"] = build_xrd_reference_bundle(row, reference)["reference_metadata"]

    assert row["reference_metadata"]["record_license"] is None
    raw_fields = reference_detail_fields(row, "en")
    fields = _texts(raw_fields)
    # Real <sub> elements, not Unicode subscript glyphs.
    assert [type(child).__name__ for child in dict(raw_fields)["Formula"].children] == ["str", "Sub"]
    assert fields == {
        "Formula": "ZnMoF6",
        "Space group": "R-3",
        "Pattern origin": "Simulated from a DFT-computed structure",
        "Stability (E above hull)": "0.202 eV/atom",
        "Source record": "JVASP-100057",
    }


def test_openspecy_spectrum_details_use_readable_labels():
    row = {
        "candidate_name": "Coesite",
        "reference_metadata": {
            "material_class": "mineral",
            "source_organization": "rruff",
            "source_id": "ef4f1f78997adb03b797ebfc59fc75c1",
            "source_url": "rruff.info/r050451",
        },
    }
    fields = reference_detail_fields(row, "en")
    texts = _texts(fields)
    assert texts == {"Material class": "Mineral", "Spectrum source": "RRUFF", "Source record": "R050451"}
    link = dict(fields)["Source record"]
    assert isinstance(link, html.A)
    assert link.href == "https://rruff.info/r050451"
    assert link.rel == "noopener noreferrer"


def test_match_without_details_has_no_fields():
    assert reference_detail_fields({"candidate_name": "Pp", "reference_metadata": {"record_license": "<NA>"}}, "en") == []


def test_formula_copied_from_the_same_rruff_sample_says_so():
    row = {"reference_metadata": {"formula": "Ca(CO3)", "formula_source": "rruff_same_sample"}}
    texts = _texts(reference_detail_fields(row, "en"))
    assert texts["Formula"] == "Ca(CO3)from the Raman/IR record of the same RRUFF sample"



@pytest.mark.parametrize(
    ("source", "note"),
    [
        ("rruff_species_ideal", "RRUFF ideal formula of the mineral species, not an analysis of this specimen"),
        ("polymer_repeat_unit", "polymer repeat unit"),
    ],
)
def test_filled_formula_source_is_shown_even_where_the_page_draws_the_formula(source, note):
    row = {"reference_metadata": {"formula": "C", "formula_source": source}}
    assert _texts(reference_detail_fields(row, "en"))["Formula"] == "C" + note
    assert _texts(reference_detail_fields(row, "en", exclude=frozenset({"formula"}))) == {"Formula source": note}


def test_italic_markup_in_rruff_formulas_is_not_shown():
    assert format_scientific_formula_text("SiO2·<i>n</i>H2O", target="unicode") == "SiO₂·nH₂O"
    row = {"reference_metadata": {"formula": "SiO2·<i>n</i>H2O"}}
    assert _texts(reference_detail_fields(row, "en"))["Formula"] == "SiO2·nH2O"


def test_xrd_candidate_keeps_its_name_when_a_formula_is_known():
    from core.xrd_display import xrd_candidate_display_payload

    named = {"candidate_name": "Calcite", "candidate_id": "rruff_xrd_r040070_1", "formula": "Ca(CO3)", "library_provider": "RRUFF"}
    assert xrd_candidate_display_payload(named)["display_name"] == "Calcite"
    raw = {"candidate_name": "cod_1000041", "candidate_id": "cod_1000041", "formula": "Si", "library_provider": "COD"}
    assert xrd_candidate_display_payload(raw)["display_name"] == "Si"
    # JARVIS names are the formula plus the space group; the formula reads cleaner and the
    # space group has its own field (formatting it as a formula would subscript its digits).
    jarvis = {"candidate_name": "SiO2 (P3_221)", "candidate_id": "jarvis_jvasp_1", "formula": "SiO2", "library_provider": "JARVIS-DFT"}
    assert xrd_candidate_display_payload(jarvis)["display_name"] == "SiO2"


def test_saved_spectral_result_keeps_match_details():
    from types import SimpleNamespace

    from core.result_serialization import serialize_spectral_result

    dataset = SimpleNamespace(metadata={}, data_type="RAMAN", units={}, original_columns={}, file_path="", data=None)
    row = {
        "rank": 1,
        "candidate_id": "openspecy_raman_1",
        "candidate_name": "Graphite",
        "normalized_score": 0.9,
        "confidence_band": "high",
        "formula": "C",
        "formula_unicode": "C",
        "source_id": "R050503",
        "reference_metadata": {"material_class": "mineral", "formula_source": "rruff_species_ideal"},
        "evidence": {},
    }
    record = serialize_spectral_result("ds", dataset, analysis_type="RAMAN", rows=[row])
    (saved,) = record["rows"]
    assert saved["formula"] == "C"
    assert saved["reference_metadata"] == row["reference_metadata"]


def test_table_formula_markup_escapes_catalog_text():
    from dash_app.components.formula import formula_html

    assert formula_html("(C8H8)n") == "(C<sub>8</sub>H<sub>8</sub>)n"
    assert formula_html("SiO2·<i>n</i>H2O") == "SiO<sub>2</sub>·<i>n</i>H<sub>2</sub>O"
    hostile = formula_html('<img src=x onerror="alert(1)">Ca2')
    assert "<img" not in hostile and "&lt;img" in hostile
    assert formula_html(None) == ""


def test_formula_component_draws_real_scripts():
    from dash_app.components.formula import formula_component

    span = formula_component("Fe2+Fe3+2O4")
    assert [type(child).__name__ for child in span.children] == ["str", "Sup", "str", "Sup", "Sub", "str", "Sub"]
    assert "chem-formula" in span.className


def test_figure_titles_use_real_scripts():
    import plotly.graph_objects as go

    from core.figure_layout import harmonize_result_figure, plotly_rich_scripts

    assert plotly_rich_scripts("Heat Flow (W g⁻¹)") == "Heat Flow (W g<sup>−1</sup>)"
    assert plotly_rich_scripts("Ca(CO₃)") == "Ca(CO<sub>3</sub>)"
    assert plotly_rich_scripts("Temperature (°C)") == "Temperature (°C)"
    fig = go.Figure(go.Scatter(x=[1, 2], y=[1, 2]))
    fig.update_layout(xaxis_title="Wavenumber (cm⁻¹)", yaxis_title="Heat Flow (W g⁻¹)")
    harmonize_result_figure(fig)
    assert fig.layout.xaxis.title.text == "Wavenumber (cm<sup>−1</sup>)"
    assert fig.layout.yaxis.title.text == "Heat Flow (W g<sup>−1</sup>)"


def test_openspecy_source_citation_reaches_the_match_details():
    reference = {
        "candidate_id": "openspecy_ftir_abc",
        "candidate_name": "Polyethylene",
        "provider": "OpenSpecy",
        "source_id": "abc",
        "organization": "microplastix",
        "citation": "lenz, r., fischer, f. et al. (2023). robna/mpx_spec",
    }
    row = {"candidate_id": "openspecy_ftir_abc", "library_provider": "OpenSpecy"}
    row["reference_metadata"] = build_xrd_reference_bundle(row, reference)["reference_metadata"]

    assert row["reference_metadata"]["source_citation"] == reference["citation"]
    texts = _texts(reference_detail_fields(row, "en"))
    assert texts["Cite the source as"] == "Lenz, r., fischer, f. et al. (2023). robna/mpx_spec"


def test_missing_citation_adds_no_field():
    row = {"reference_metadata": {"source_organization": "rruff", "source_citation": "<NA>"}}
    assert "Cite the source as" not in _texts(reference_detail_fields(row, "en"))
