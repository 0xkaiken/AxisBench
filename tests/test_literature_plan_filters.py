"""Literature search filters: result count ceiling and year / open-access filters.

Ways this could fail, each covered below:

- a user requests an oversized result count (>25) and the backend does not clamp it;
- year or open-access filters are dropped before the search, or never reach the OpenAlex request;
- a reversed or malformed year range crashes the search or is silently treated as "no results";
- the open-access switch still returns paywalled sources.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.principal import mint_principal_token, principal_for_identity
from core.literature_provider import (
    FixtureLiteratureProvider,
    OpenAlexHTTPClient,
    openalex_filter_param,
    search_year_range,
)
from dash_app.auth.config import AuthConfig
from dash_app.server import create_combined_app
from synthetic_samples import sample_for

SECRET = "literature-plan-secret"


def _headers(principal) -> dict[str, str]:
    return {"X-MaterialScope-Principal": mint_principal_token(principal, SECRET)}


@pytest.fixture()
def client(monkeypatch) -> TestClient:
    for name in ("MATERIALSCOPE_OPENALEX_EMAIL", "MATERIALSCOPE_OPENALEX_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("MATERIALSCOPE_LITERATURE_FIXTURE_FALLBACK", "true")
    config = AuthConfig(provider="mock", session_secret=SECRET, session_ttl_seconds=3600, cookie_secure=False)
    return TestClient(create_combined_app(auth_config=config))


def _raman_result(client: TestClient, subject: str):
    import base64

    principal = principal_for_identity("google", subject, email=f"{subject}@example.test", email_verified=True)
    h = _headers(principal)
    pid = client.post("/workspace/new", headers=h).json()["project_id"]
    path, _ = sample_for("RAMAN")
    key = client.post(
        "/dataset/import",
        headers=h,
        json={"project_id": pid, "file_name": path.name, "data_type": "RAMAN",
              "file_base64": base64.b64encode(path.read_bytes()).decode("ascii")},
    ).json()["dataset"]["key"]
    run = client.post(
        "/analysis/run",
        headers=h,
        json={"project_id": pid, "dataset_key": key, "analysis_type": "RAMAN", "workflow_template_id": "raman.general"},
    )
    assert run.status_code == 200, run.text
    return h, pid, run.json()["result_id"]


def _sent_filters(client: TestClient, monkeypatch, h, pid, rid, filters) -> dict:
    """Filters the route hands to the literature search (no network involved)."""
    import backend.app as backend_app

    seen: dict = {}

    def fake_compare(record, **kwargs):
        seen.update(kwargs["filters"])
        return {"literature_context": {}, "literature_claims": [], "literature_comparisons": [], "citations": []}

    monkeypatch.setattr(backend_app, "compare_result_to_literature", fake_compare)
    resp = client.post(f"/workspace/{pid}/results/{rid}/literature/compare", headers=h,
                       json={"max_claims": 3, "filters": filters})
    assert resp.status_code == 200, resp.text
    seen.pop("allow_fixture_fallback", None)
    return seen


WIDE = {"top_k": 25, "year_from": 2015, "year_to": 2020, "open_access_only": True}


def test_custom_filters_pass_through_and_top_k_caps_at_25(client: TestClient, monkeypatch):
    h, pid, rid = _raman_result(client, "research-user")
    assert _sent_filters(client, monkeypatch, h, pid, rid, WIDE) == WIDE
    assert _sent_filters(client, monkeypatch, h, pid, rid, {"top_k": 99}) == {"top_k": 25}


def test_filters_reach_the_openalex_request():
    client = OpenAlexHTTPClient()
    params = client._request_params("raman", {"top_k": 12, "year_from": 2015, "year_to": 2020, "open_access_only": True})
    assert params["per-page"] == 12
    assert params["filter"] == "title_and_abstract.search:Raman,publication_year:2015-2020,open_access.is_oa:true"
    assert client._request_params("raman", {"top_k": 3})["filter"] == "title_and_abstract.search:Raman"


def test_fixture_provider_applies_year_and_open_access():
    provider = FixtureLiteratureProvider()
    everything = provider.search("XRD Phase Alpha", {"top_k": 25})
    assert everything
    oa = provider.search("XRD Phase Alpha", {"top_k": 25, "open_access_only": True})
    assert oa and len(oa) < len(everything)
    assert all(c["access_class"] == "open_access_full_text" for c in oa)
    newest = max(c["year"] for c in everything if isinstance(c.get("year"), int))
    assert provider.search("XRD Phase Alpha", {"top_k": 25, "year_from": newest + 1}) == []


def test_bad_year_input_is_repaired_not_fatal():
    assert search_year_range({"year_from": 2020, "year_to": 2010}) == (2010, 2020)
    assert search_year_range({"year_from": "abc", "year_to": 99999}) == (None, None)
    assert openalex_filter_param({"year_to": "2019"}) == "publication_year:-2019"
    assert openalex_filter_param({"open_access_only": "yes"}) == ""
    results = FixtureLiteratureProvider().search("raman", {"year_from": "x", "top_k": 5})
    assert results == FixtureLiteratureProvider().search("raman", {"top_k": 5})
