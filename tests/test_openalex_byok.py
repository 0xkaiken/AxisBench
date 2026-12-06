"""OpenAlex budget/invalid-key statuses and how they are worded."""

from __future__ import annotations


import httpx

from core.literature_provider import OpenAlexHTTPClient, fetch_openalex_rate_limit
from dash_app.components.literature_compare_ui import _provider_limit_reason

USER_KEY = "userKey1234567890abcd"


def _rate_limit_payload(daily_remaining: float = 1.0, prepaid_remaining: float = 0.0) -> dict:
    return {
        "api_key": "Abc...xyz",
        "rate_limit": {
            "daily_budget_usd": 1,
            "daily_remaining_usd": daily_remaining,
            "prepaid_remaining_usd": prepaid_remaining,
        },
    }


def _openalex_mock(*, works_status: int = 200, daily_remaining: float = 1.0):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.endswith("/rate-limit"):
            return httpx.Response(200, json=_rate_limit_payload(daily_remaining))
        if works_status != 200:
            return httpx.Response(works_status, json={"error": "nope"})
        return httpx.Response(200, json={"results": [{"id": "https://openalex.org/W1", "display_name": "x"}]})

    return httpx.Client(transport=httpx.MockTransport(handler)), seen


# --- storage -------------------------------------------------------------------


# --- provider statuses ---------------------------------------------------------


def test_rejected_key_maps_to_invalid_api_key():
    http, _ = _openalex_mock(works_status=401)
    result = OpenAlexHTTPClient(api_key=USER_KEY, http_client=http).search_metadata("PET", {})
    assert result["query_status"] == "invalid_api_key"


def test_429_with_spent_budget_is_quota_exhausted():
    http, seen = _openalex_mock(works_status=429, daily_remaining=0.0)
    result = OpenAlexHTTPClient(api_key=USER_KEY, http_client=http).search_metadata("PET", {})
    assert result["query_status"] == "quota_exhausted"
    assert any(r.url.path.endswith("/rate-limit") for r in seen)


def test_429_with_budget_left_is_a_burst_limit():
    http, _ = _openalex_mock(works_status=429, daily_remaining=0.5)
    result = OpenAlexHTTPClient(api_key=USER_KEY, http_client=http).search_metadata("PET", {})
    assert result["query_status"] == "provider_unavailable"


def test_rate_limit_lookup_never_echoes_the_key():
    http, _ = _openalex_mock()
    usage = fetch_openalex_rate_limit(USER_KEY, http_client=http)
    assert usage["status"] == "valid"
    assert "api_key" not in usage

    rejected = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(401, json={})))
    assert fetch_openalex_rate_limit(USER_KEY, http_client=rejected) == {"status": "invalid"}
    down = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    assert fetch_openalex_rate_limit(USER_KEY, http_client=down) == {"status": "unreachable"}


# --- literature compare --------------------------------------------------------


def test_limit_reason_is_worded_for_the_key_owner():
    server = _provider_limit_reason("en", {"no_results_reason": "quota_exhausted", "api_key_source": "server"})
    user = _provider_limit_reason("en", {"no_results_reason": "quota_exhausted", "api_key_source": "user"})
    assert "MATERIALSCOPE_OPENALEX_API_KEY" in server and "your own" in server
    assert "Your OpenAlex key" in user
    assert _provider_limit_reason("tr", {"provider_query_status": "invalid_api_key", "api_key_source": "user"})
    assert _provider_limit_reason("en", {"no_results_reason": "provider_unavailable"}) == ""
