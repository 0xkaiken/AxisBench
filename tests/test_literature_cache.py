from __future__ import annotations

import threading
import time

import httpx

from core.literature_cache import LiteratureSearchCache, default_literature_cache
from core.literature_compare import _thermal_search_queries, compare_result_to_literature
from core.literature_provider import OpenAlexHTTPClient, build_openalex_like_client_from_env
from core.thermal_literature_query_builder import build_dsc_literature_query
from tests.test_literature_compare import QueryAwareStubProvider, _multi_claim_record, _source, _thermal_record

WORKS = {"meta": {"request_id": "req-1"}, "results": [{"id": "https://openalex.org/W1", "display_name": "DSC study"}]}


def _counting_client(responses: list[httpx.Response] | None = None, *, delay: float = 0.0):
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if delay:
            time.sleep(delay)
        if responses:
            return responses[min(len(calls), len(responses)) - 1]
        return httpx.Response(200, json=WORKS)

    return httpx.Client(transport=httpx.MockTransport(handler)), calls


def test_cached_search_hits_provider_once(tmp_path):
    http, calls = _counting_client()
    client = OpenAlexHTTPClient(email="a@x.test", http_client=http, cache=LiteratureSearchCache(tmp_path / "c.db"))

    first = client.search_metadata("PET glass transition", {"top_k": 5})
    second = client.search_metadata("PET glass transition", {"top_k": 5})

    assert len(calls) == 1
    assert first["results"] == second["results"]
    assert second["cache_hit"] is True
    assert "cache_hit" not in first


def test_cache_is_shared_across_credentials(tmp_path):
    cache = LiteratureSearchCache(tmp_path / "c.db")
    http, calls = _counting_client()
    OpenAlexHTTPClient(email="a@x.test", api_key="k1", http_client=http, cache=cache).search_metadata("q", {})
    OpenAlexHTTPClient(email="b@x.test", api_key="k2", http_client=http, cache=cache).search_metadata("q", {})

    assert len(calls) == 1


def test_different_queries_are_not_conflated(tmp_path):
    http, calls = _counting_client()
    client = OpenAlexHTTPClient(http_client=http, cache=LiteratureSearchCache(tmp_path / "c.db"))
    client.search_metadata("PET", {"top_k": 5})
    client.search_metadata("PLA", {"top_k": 5})
    client.search_metadata("PET", {"top_k": 10})

    assert len(calls) == 3


def test_provider_errors_are_not_cached(tmp_path):
    http, calls = _counting_client([httpx.Response(429, text="slow down"), httpx.Response(200, json=WORKS)])
    client = OpenAlexHTTPClient(http_client=http, cache=LiteratureSearchCache(tmp_path / "c.db"))

    failed = client.search_metadata("q", {})
    recovered = client.search_metadata("q", {})

    # Keyless 429: no /rate-limit lookup is possible, so it reads as a spent budget.
    assert failed["query_status"] == "quota_exhausted"
    assert recovered["query_status"] == "success"
    assert len(calls) == 2


def test_expired_entries_are_refetched(tmp_path):
    cache = LiteratureSearchCache(tmp_path / "c.db", ttl_seconds=0)
    http, calls = _counting_client()
    client = OpenAlexHTTPClient(http_client=http, cache=cache)
    client.search_metadata("q", {})
    time.sleep(0.01)
    client.search_metadata("q", {})

    assert len(calls) == 2


def test_concurrent_identical_queries_share_one_provider_call(tmp_path):
    http, calls = _counting_client(delay=0.2)
    client = OpenAlexHTTPClient(http_client=http, cache=LiteratureSearchCache(tmp_path / "c.db"))
    results: list[dict] = []
    threads = [threading.Thread(target=lambda: results.append(client.search_metadata("q", {}))) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(calls) == 1
    assert len(results) == 5
    assert all(r["results"] == WORKS["results"] for r in results)


def test_cache_failure_falls_back_to_live_search(tmp_path):
    class BrokenCache:
        def get(self, key):
            raise RuntimeError("disk gone")

        def put(self, key, payload):
            raise RuntimeError("disk gone")

    http, calls = _counting_client()
    result = OpenAlexHTTPClient(http_client=http, cache=BrokenCache()).search_metadata("q", {})

    assert result["query_status"] == "success"
    assert len(calls) == 1


def test_default_cache_requires_persistence_root(monkeypatch, tmp_path):
    monkeypatch.delenv("MATERIALSCOPE_HOME", raising=False)
    monkeypatch.delenv("THERMOANALYZER_HOME", raising=False)
    assert default_literature_cache() is None

    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))
    cache = default_literature_cache()
    assert cache is not None and cache.path == tmp_path / "literature_cache.db"

    monkeypatch.setenv("MATERIALSCOPE_LITERATURE_CACHE_TTL_SECONDS", "0")
    assert default_literature_cache() is None


def test_env_client_uses_deployment_cache(monkeypatch, tmp_path):
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))
    monkeypatch.setenv("MATERIALSCOPE_OPENALEX_EMAIL", "hello@x.test")
    client = build_openalex_like_client_from_env()
    assert client is not None and client._cache is not None


def _hits(prefix: str, count: int) -> list[dict]:
    return [
        _source(source_id=f"{prefix}_{i}", access_class="abstract_only", text="Polymer glass transition DSC.", hint="related")
        for i in range(count)
    ]


def test_thermal_compare_skips_fallbacks_when_primary_query_fills_page():
    record = _thermal_record("DSC")
    queries = _thermal_search_queries(build_dsc_literature_query(record))
    assert len(queries) > 1
    provider = QueryAwareStubProvider({queries[0]: _hits("primary", 5)})

    package = compare_result_to_literature(record, provider=provider, provider_scope=["query_aware_stub"])

    assert provider.queries_seen == [queries[0]]
    assert package["literature_context"]["source_count"] >= 5


def test_thermal_compare_keeps_fallbacks_when_primary_query_is_thin():
    record = _thermal_record("DSC")
    queries = _thermal_search_queries(build_dsc_literature_query(record))
    provider = QueryAwareStubProvider({queries[0]: _hits("primary", 2), queries[1]: _hits("fallback", 3)})

    compare_result_to_literature(record, provider=provider, provider_scope=["query_aware_stub"])

    assert provider.queries_seen[:2] == queries[:2]
    assert len(provider.queries_seen) == 2


def test_claim_compare_stops_per_claim_once_page_is_full():
    record = _multi_claim_record()
    record["analysis_type"] = "GENERIC"  # claim-driven path serves non-specialised modalities

    class FullPageProvider(QueryAwareStubProvider):
        def search(self, query, filters=None):
            self.query_map[query] = _hits(f"q{len(self.queries_seen)}", 5)
            return super().search(query, filters)

    provider = FullPageProvider({})
    package = compare_result_to_literature(record, provider=provider, provider_scope=["query_aware_stub"], max_claims=3)

    claim_count = len(package["literature_claims"])
    assert claim_count >= 2
    assert len(provider.queries_seen) == claim_count
