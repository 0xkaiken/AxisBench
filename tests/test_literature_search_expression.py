"""Literature queries reach OpenAlex as a title/abstract boolean expression.

Regression for 2026-10-14: builder text sent as a full-text ``search=`` made
every word required anywhere in a paper, so a PET glass-transition DSC query
returned PET enzymatic-degradation papers and an FTIR query with wavenumbers
returned biodegradation studies.

Failure modes pinned here:
- a temperature or wavenumber becomes a required search term;
- "DSC" and "calorimetry" (one technique) are both required;
- a quoted material name loses its phrase, or its formula is ANDed with it;
- "endothermic exothermic" requires both directions;
- a comma or colon in a material name splits the ``filter`` parameter;
- a query with nothing topical left sends an empty search;
- the effective query OpenAlex ran is lost before it reaches provenance.
"""

from __future__ import annotations

from core.literature_provider import OpenAlexHTTPClient, OpenAlexLikeLiteratureProvider
from core.literature_search_expression import openalex_search_expression


def test_numbers_and_units_are_not_required_terms():
    expr = openalex_search_expression('"polyethylene terephthalate" DSC glass transition thermal analysis 78 C')
    assert "78" not in expr and " C" not in expr.replace("OR", "")
    assert openalex_search_expression("FTIR polyethylene 2915 2848 1472 absorption bands").count("AND") == 1


def test_one_technique_is_one_or_group():
    expr = openalex_search_expression("DSC glass transition calorimetry")
    assert expr == '(DSC OR "differential scanning calorimetry") AND "glass transition"'


def test_quoted_subject_stays_a_phrase_and_formula_is_an_alternative():
    expr = openalex_search_expression('"quartz" XRD powder diffraction phase identification crystal structure SiO2')
    assert expr.startswith('("quartz" OR SiO2) AND ')


def test_both_directions_are_alternatives():
    expr = openalex_search_expression("DTA endothermic exothermic event differential thermal analysis")
    assert "(endothermic OR exothermic)" in expr
    assert "endothermic AND exothermic" not in expr


def test_punctuation_in_a_material_name_cannot_split_the_filter():
    params = OpenAlexHTTPClient(rerank=False)._request_params(
        '"poly(ethylene-co-vinyl acetate), 28%: film" DSC melting', {"top_k": 5, "year_from": 2015}
    )
    search_part, *others = params["filter"].split(",")
    assert search_part.startswith("title_and_abstract.search:")
    assert ":" not in search_part.split(":", 1)[1]
    assert others == ["publication_year:2015-"]


def test_nothing_topical_left_falls_back_to_plain_search():
    params = OpenAlexHTTPClient()._request_params("qualitative screening 12 C", {"top_k": 5})
    assert params["search"] == "qualitative screening 12 C"
    assert "filter" not in params and "rerank" not in params


def test_rerank_is_on_by_default_and_can_be_turned_off(monkeypatch):
    assert OpenAlexHTTPClient()._request_params("Raman anatase", {"top_k": 5})["rerank"] == "true"
    monkeypatch.setenv("MATERIALSCOPE_OPENALEX_RERANK", "0")
    assert "rerank" not in OpenAlexHTTPClient()._request_params("Raman anatase", {"top_k": 5})


def test_effective_query_reaches_provenance():
    oql = 'get works where title-abstract has ("anatase" AND Raman)'

    class FakeClient:
        def search_metadata(self, query, filters):
            return {
                "query_status": "success",
                "effective_query": oql,
                "results": [{"id": "https://openalex.org/W1", "display_name": "Raman spectrum of anatase", "publication_year": 1978}],
            }

    rows = OpenAlexLikeLiteratureProvider(client=FakeClient()).search('RAMAN "anatase" reference spectrum', {"top_k": 5})
    assert rows and rows[0]["provenance"]["effective_query"] == oql
    assert rows[0]["provenance"]["query"] == 'RAMAN "anatase" reference spectrum'
