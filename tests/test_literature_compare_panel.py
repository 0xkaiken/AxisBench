from __future__ import annotations

from contextlib import nullcontext
from types import SimpleNamespace

from core.chemical_formula_formatting import format_chemical_formula_text
from ui.components import literature_compare_panel


class _FakeResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload

    @property
    def is_success(self) -> bool:
        return 200 <= self.status_code < 300

    def json(self):
        return self._payload


def test_merge_literature_detail_into_record_updates_saved_result_fields():
    record = {
        "id": "xrd_demo",
        "dataset_key": "xrd_demo",
        "summary": {"match_status": "matched"},
        "processing": {"workflow": "before"},
        "citations": [],
    }
    detail = {
        "summary": {"match_status": "matched", "top_candidate_name": "Phase Alpha"},
        "processing": {"workflow": "after"},
        "provenance": {"saved_at_utc": "2026-03-19T00:00:00Z"},
        "validation": {"status": "pass"},
        "review": {"status": "screening"},
        "literature_context": {"comparison_run_id": "litcmp_demo_001"},
        "literature_claims": [{"claim_id": "C1"}],
        "literature_comparisons": [{"claim_id": "C1", "support_label": "supports"}],
        "citations": [{"citation_id": "ref1", "title": "Supporting paper"}],
    }

    updated = literature_compare_panel.merge_literature_detail_into_record(
        record,
        detail_payload=detail,
    )

    assert updated["summary"]["top_candidate_name"] == "Phase Alpha"
    assert updated["processing"]["workflow"] == "after"
    assert updated["literature_context"]["comparison_run_id"] == "litcmp_demo_001"
    assert updated["literature_claims"][0]["claim_id"] == "C1"
    assert updated["citations"][0]["citation_id"] == "ref1"
    assert updated["report_payload"]["literature_fixture_detected"] is False


def test_merge_literature_detail_into_record_prefers_empty_final_detail_over_stale_local_payload():
    record = {
        "id": "tga_demo",
        "literature_context": {"comparison_run_id": "old_run"},
        "literature_claims": [{"claim_id": "C1"}],
        "literature_comparisons": [{"claim_id": "C1", "support_label": "related_but_inconclusive"}],
        "citations": [{"citation_id": "ref_old", "title": "Old paper"}],
    }
    detail = {
        "result": {"id": "tga_demo"},
        "literature_context": {},
        "literature_claims": [],
        "literature_comparisons": [],
        "citations": [],
    }
    compare = {
        "literature_context": {"comparison_run_id": "stale_compare"},
        "literature_claims": [{"claim_id": "C_stale"}],
        "literature_comparisons": [{"claim_id": "C_stale", "support_label": "supports"}],
        "citations": [{"citation_id": "ref_stale", "title": "Stale paper"}],
    }

    updated = literature_compare_panel.merge_literature_detail_into_record(
        record,
        compare_response=compare,
        detail_payload=detail,
    )

    assert updated["literature_context"] == {}
    assert updated["literature_claims"] == []
    assert updated["literature_comparisons"] == []
    assert updated["citations"] == []


def test_build_literature_sections_handles_absent_payload():
    sections = literature_compare_panel.build_literature_sections({})

    assert sections["has_payload"] is False
    assert sections["comparisons"] == []
    assert sections["supporting_references"] == []
    assert sections["alternative_references"] == []


def test_render_literature_sections_no_crash_when_payload_absent(monkeypatch):
    captions: list[str] = []
    markdowns: list[str] = []

    fake_st = SimpleNamespace(
        caption=lambda text: captions.append(str(text)),
        markdown=lambda text: markdowns.append(str(text)),
        warning=lambda text: captions.append(str(text)),
        container=lambda: nullcontext(),
    )
    monkeypatch.setattr(literature_compare_panel, "st", fake_st)

    literature_compare_panel.render_literature_sections({}, lang="en")

    assert markdowns == []
    assert any("No literature comparison has been run yet" in item for item in captions)


def test_format_chemical_formula_text_formats_formulas_but_not_doi_or_urls():
    text = "CaCO3 decomposition and CO<sub>2</sub> capture. DOI: 10.1000/caco3-study https://doi.org/10.1000/caco3-study"

    formatted = format_chemical_formula_text(text)

    assert "CaCO₃ decomposition" in formatted
    assert "CO₂ capture" in formatted
    assert "10.1000/caco3-study" in formatted
    assert "https://doi.org/10.1000/caco3-study" in formatted


def test_build_literature_sections_marks_xrd_candidate_mode_and_paper_cards():
    sections = literature_compare_panel.build_literature_sections(
        {
            "analysis_type": "XRD",
            "summary": {
                "match_status": "matched",
                "top_candidate_name": "Phase Alpha",
                "top_candidate_score": 0.78,
            },
            "literature_context": {
                "query_text": "\"Phase Alpha\" XRD powder diffraction",
                "candidate_name": "Phase Alpha",
                "real_literature_available": True,
            },
            "literature_claims": [{"claim_id": "C1", "claim_text": "Phase Alpha remains qualitative."}],
            "literature_comparisons": [
                {
                    "claim_id": "C1",
                    "claim_text": "Phase Alpha remains qualitative.",
                    "paper_title": "Phase Alpha XRD characterization",
                    "paper_year": 2024,
                    "paper_journal": "Journal of XRD",
                    "paper_url": "https://example.test/real-alpha",
                    "provider_id": "openalex_like_provider",
                    "access_class": "abstract_only",
                    "comparison_note": "This paper discusses XRD characterization of Phase Alpha.",
                    "validation_posture": "non_validating",
                    "support_label": "related_but_inconclusive",
                    "confidence": "low",
                    "citation_ids": ["ref1"],
                }
            ],
            "citations": [{"citation_id": "ref1", "title": "Phase Alpha XRD characterization", "access_class": "abstract_only"}],
        }
    )

    assert sections["xrd_candidate_mode"] is True
    assert sections["candidate_summary"]["best_ranked_candidate"] == "Phase Alpha"
    assert sections["paper_cards"][0]["paper_title"] == "Phase Alpha XRD characterization"


def test_default_compare_request_uses_real_xrd_provider():
    payload = literature_compare_panel._default_compare_request(current_record={"analysis_type": "XRD"})

    assert payload["provider_ids"] == ["openalex_like_provider"]
    assert payload["filters"]["analysis_type"] == "XRD"
    assert payload["filters"]["allow_fixture_fallback"] is False


def test_default_compare_request_uses_real_provider_for_thermal_modalities():
    for analysis_type in ("DSC", "DTA", "TGA"):
        payload = literature_compare_panel._default_compare_request(current_record={"analysis_type": analysis_type})

        assert payload["provider_ids"] == ["openalex_like_provider"]
        assert payload["max_claims"] == 2
        assert payload["filters"]["analysis_type"] == analysis_type
        assert payload["filters"]["allow_fixture_fallback"] is False


def test_default_compare_request_uses_real_provider_for_ftir():
    payload = literature_compare_panel._default_compare_request(current_record={"analysis_type": "FTIR"})

    assert payload["provider_ids"] == ["openalex_like_provider"]
    assert payload["max_claims"] == 2
    assert payload["filters"]["analysis_type"] == "FTIR"
    assert payload["filters"]["allow_fixture_fallback"] is False


def test_render_literature_sections_renders_thermal_search_summary_without_xrd_copy(monkeypatch):
    captions: list[str] = []
    markdowns: list[str] = []

    fake_st = SimpleNamespace(
        caption=lambda text: captions.append(str(text)),
        markdown=lambda text: markdowns.append(str(text)),
        warning=lambda text: captions.append(str(text)),
        container=lambda: nullcontext(),
    )
    monkeypatch.setattr(literature_compare_panel, "st", fake_st)

    literature_compare_panel.render_literature_sections(
        {
            "analysis_type": "TGA",
            "summary": {
                "sample_name": "Composite C",
            },
            "literature_context": {
                "query_text": "\"Composite C\" TGA decomposition mass loss residue 411 C",
                "query_display_title": "Composite C TGA decomposition profile",
                "query_display_mode": "TGA / decomposition profile",
                "query_display_terms": ["decomposition", "mass loss", "residue"],
                "query_rationale": "The TGA literature search is centered on the decomposition profile with a leading step near 411 C.",
                "real_literature_available": False,
                "provider_query_status": "not_configured",
                "no_results_reason": "not_configured",
                "source_count": 0,
                "citation_count": 0,
            },
            "literature_claims": [],
            "literature_comparisons": [],
            "citations": [],
        },
        lang="en",
    )

    assert any("**Thermal Literature Search Summary**" == item for item in markdowns)
    assert any("Search mode: TGA / decomposition profile" in item for item in captions)
    assert not any("XRD Candidate Evidence Summary" in item for item in markdowns)
    assert not any("top-ranked candidate" in item.lower() for item in captions)


def test_build_literature_sections_places_abstract_backed_supportive_thermal_citation_in_relevant_references():
    sections = literature_compare_panel.build_literature_sections(
        {
            "analysis_type": "TGA",
            "summary": {"sample_name": ""},
            "literature_context": {
                "analysis_type": "TGA",
                "query_text": "calcium carbonate thermogravimetric analysis decarbonation",
                "query_display_title": "CaCO3 decomposition",
                "real_literature_available": True,
                "metadata_only_evidence": False,
                "evidence_specificity_summary": "mixed_metadata_and_abstract",
            },
            "literature_claims": [{"claim_id": "C1", "claim_text": "The TGA result indicates a decomposition profile."}],
            "literature_comparisons": [
                {
                    "claim_id": "C1",
                    "paper_title": "Calcite thermal decomposition by thermogravimetric analysis",
                    "access_class": "abstract_only",
                    "validation_posture": "contextual_only",
                    "support_label": "related_but_inconclusive",
                    "confidence": "moderate",
                    "rationale": "Abstract-backed direct decomposition reference.",
                    "citation_ids": ["ref7"],
                }
            ],
            "citations": [{"citation_id": "ref7", "title": "Calcite thermal decomposition by thermogravimetric analysis", "access_class": "abstract_only"}],
        }
    )

    assert [item["citation_id"] for item in sections["supporting_references"]] == ["ref7"]
    assert sections["alternative_references"] == []


def test_build_literature_sections_keeps_weak_metadata_only_neighbor_in_alternative_references():
    sections = literature_compare_panel.build_literature_sections(
        {
            "analysis_type": "TGA",
            "summary": {"sample_name": ""},
            "literature_context": {
                "analysis_type": "TGA",
                "query_text": "calcium carbonate thermogravimetric analysis decarbonation",
                "query_display_title": "CaCO3 decomposition",
                "real_literature_available": True,
                "metadata_only_evidence": True,
                "evidence_specificity_summary": "metadata_only",
            },
            "literature_claims": [{"claim_id": "C1", "claim_text": "The TGA result indicates a decomposition profile."}],
            "literature_comparisons": [
                {
                    "claim_id": "C1",
                    "paper_title": "Carbonation in low-clinker cement systems",
                    "access_class": "metadata_only",
                    "validation_posture": "non_validating",
                    "support_label": "related_but_inconclusive",
                    "confidence": "low",
                    "rationale": "Weak neighboring materials paper.",
                    "citation_ids": ["ref6"],
                }
            ],
            "citations": [{"citation_id": "ref6", "title": "Carbonation in low-clinker cement systems", "access_class": "metadata_only"}],
        }
    )

    assert sections["supporting_references"] == []
    assert [item["citation_id"] for item in sections["alternative_references"]] == ["ref6"]


def test_render_literature_sections_shows_fixture_banner_and_demo_citation_guardrail(monkeypatch):
    captions: list[str] = []
    markdowns: list[str] = []
    warnings: list[str] = []

    fake_st = SimpleNamespace(
        caption=lambda text: captions.append(str(text)),
        markdown=lambda text: markdowns.append(str(text)),
        warning=lambda text: warnings.append(str(text)),
        container=lambda: nullcontext(),
    )
    monkeypatch.setattr(literature_compare_panel, "st", fake_st)

    literature_compare_panel.render_literature_sections(
        {
            "summary": {"match_status": "matched", "confidence_band": "medium"},
            "literature_context": {"provider_scope": ["fixture_provider"], "restricted_content_used": False},
            "literature_claims": [{"claim_id": "C1", "claim_text": "Phase Alpha remains a qualitative follow-up candidate."}],
            "literature_comparisons": [
                {
                    "claim_id": "C1",
                    "support_label": "supports",
                    "confidence": "moderate",
                    "rationale": "Fixture literature appears directionally aligned but is not real evidence.",
                    "citation_ids": ["ref1"],
                }
            ],
            "citations": [
                {
                    "citation_id": "ref1",
                    "title": "Fixture paper",
                    "year": 2025,
                    "journal": "Fixture Journal",
                    "doi": "10.1000/fixture",
                    "access_class": "open_access_full_text",
                    "provenance": {
                        "provider_id": "fixture_provider",
                        "result_source": "fixture_search",
                        "provider_scope": ["fixture_provider"],
                    },
                }
            ],
        },
        lang="en",
    )

    assert warnings == ["Demo literature fixture output — not a real bibliographic source"]
    assert any("Demo DOI/URL display is not a production reference" in item for item in captions)
    assert any("Demo fixture only" in item for item in captions)


def test_no_match_weak_literature_does_not_render_misleading_support_label(monkeypatch):
    captions: list[str] = []
    markdowns: list[str] = []
    warnings: list[str] = []

    fake_st = SimpleNamespace(
        caption=lambda text: captions.append(str(text)),
        markdown=lambda text: markdowns.append(str(text)),
        warning=lambda text: warnings.append(str(text)),
        container=lambda: nullcontext(),
    )
    monkeypatch.setattr(literature_compare_panel, "st", fake_st)

    literature_compare_panel.render_literature_sections(
        {
            "summary": {"match_status": "no_match", "confidence_band": "no_match"},
            "literature_context": {"metadata_only_evidence": True, "restricted_content_used": False},
            "literature_claims": [{"claim_id": "C1", "claim_text": "The XRD output remained a cautionary no_match result."}],
            "literature_comparisons": [
                {
                    "claim_id": "C1",
                    "support_label": "supports",
                    "confidence": "low",
                    "rationale": "Metadata overlap exists, but it does not validate the analytical outcome.",
                    "citation_ids": ["ref1"],
                }
            ],
            "citations": [
                {
                    "citation_id": "ref1",
                    "title": "Metadata-only paper",
                    "access_class": "metadata_only",
                    "provenance": {"provider_id": "metadata_api_provider", "result_source": "open_metadata_api"},
                }
            ],
        },
        lang="en",
    )

    assert warnings == []
    assert any("Insufficient literature evidence" in item for item in captions)
    assert not any("Cautiously consistent" in item for item in captions)


def test_call_literature_compare_maps_backend_response_into_updated_record(monkeypatch):
    request_log: list[tuple[str, str]] = []

    def _fake_request(method: str, url: str, *, headers=None, json=None, timeout=None):
        del headers, json, timeout
        request_log.append((method, url))
        if url.endswith("/project/load"):
            return _FakeResponse(200, {"project_id": "proj_123"})
        if url.endswith("/workspace/proj_123/results/xrd_demo/literature/compare"):
            return _FakeResponse(
                200,
                {
                    "project_id": "proj_123",
                    "result_id": "xrd_demo",
                    "literature_context": {"comparison_run_id": "litcmp_demo_001"},
                    "detail": {
                        "result": {"id": "xrd_demo", "dataset_key": "xrd_demo"},
                        "summary": {"match_status": "matched", "top_candidate_name": "Phase Alpha"},
                        "processing": {"workflow": "xrd.general"},
                        "provenance": {"saved_at_utc": "2026-03-19T00:00:00Z"},
                        "validation": {"status": "pass"},
                        "review": {"status": "screening"},
                        "literature_context": {"comparison_run_id": "litcmp_demo_001"},
                        "literature_claims": [{"claim_id": "C1"}],
                        "literature_comparisons": [{"claim_id": "C1", "support_label": "supports"}],
                        "citations": [{"citation_id": "ref1", "title": "Supporting paper"}],
                    },
                },
            )
        raise AssertionError(f"Unexpected backend request: {method} {url}")

    monkeypatch.setattr(literature_compare_panel, "save_project_archive", lambda state: b"archive-bytes")
    monkeypatch.setattr(literature_compare_panel.httpx, "request", _fake_request)

    outcome = literature_compare_panel.call_literature_compare(
        session_state={"results": {"xrd_demo": {"id": "xrd_demo"}}},
        result_id="xrd_demo",
        current_record={"id": "xrd_demo", "summary": {"match_status": "matched"}},
    )

    assert [entry[1] for entry in request_log] == [
        "http://127.0.0.1:8000/project/load",
        "http://127.0.0.1:8000/workspace/proj_123/results/xrd_demo/literature/compare",
    ]
    assert outcome["project_id"] == "proj_123"
    assert outcome["updated_record"]["summary"]["top_candidate_name"] == "Phase Alpha"
    assert outcome["updated_record"]["literature_context"]["comparison_run_id"] == "litcmp_demo_001"
    assert outcome["updated_record"]["citations"][0]["citation_id"] == "ref1"


def test_render_literature_compare_panel_updates_session_state_on_success(monkeypatch):
    session_state = {"results": {"xrd_demo": {"id": "xrd_demo", "summary": {"match_status": "matched"}}}}
    markdowns: list[str] = []
    captions: list[str] = []

    fake_st = SimpleNamespace(
        session_state=session_state,
        button=lambda *args, **kwargs: True,
        spinner=lambda *args, **kwargs: nullcontext(),
        success=lambda *args, **kwargs: None,
        warning=lambda *args, **kwargs: None,
        caption=lambda text: captions.append(str(text)),
        markdown=lambda text: markdowns.append(str(text)),
        container=lambda: nullcontext(),
    )
    monkeypatch.setattr(literature_compare_panel, "st", fake_st)
    monkeypatch.setattr(
        literature_compare_panel,
        "call_literature_compare",
        lambda **kwargs: {
            "project_id": "proj_123",
            "response": {"result_id": "xrd_demo"},
            "detail": {"result": {"id": "xrd_demo"}},
            "updated_record": {
                "id": "xrd_demo",
                "summary": {"match_status": "matched"},
                "literature_context": {"comparison_run_id": "litcmp_demo_001"},
                "literature_claims": [{"claim_id": "C1"}],
                "literature_comparisons": [{"claim_id": "C1", "support_label": "supports", "confidence": "moderate", "rationale": "Cautionary rationale", "citation_ids": ["ref1"]}],
                "citations": [{"citation_id": "ref1", "title": "Supporting paper", "access_class": "metadata_only"}],
            },
        },
    )

    record, action = literature_compare_panel.render_literature_compare_panel(
        record={"id": "xrd_demo", "summary": {"match_status": "matched"}},
        result_id="xrd_demo",
        lang="en",
        key_prefix="xrd_literature_compare_demo",
    )

    assert action["status"] == "success"
    assert record["literature_context"]["comparison_run_id"] == "litcmp_demo_001"
    assert session_state["results"]["xrd_demo"]["literature_context"]["comparison_run_id"] == "litcmp_demo_001"
