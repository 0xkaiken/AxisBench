"""OpenAlex BYOK: per-user keys, encrypted storage, budget/invalid-key statuses."""

from __future__ import annotations

import sqlite3

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.principal import mint_principal_token, principal_for_identity
from backend.settings import _db_path
from backend.user_secrets import (
    OPENALEX_API_KEY,
    UserSecretsUnavailable,
    get_user_secret,
    set_user_secret,
    user_secret_status,
)
from core.literature_provider import OpenAlexHTTPClient, fetch_openalex_rate_limit
from dash_app.auth.config import AuthConfig
from dash_app.components.literature_compare_ui import _provider_limit_reason
from dash_app.server import create_combined_app
from tests.test_backend_details import _headers, _seed_xrd_result_store

SECRET = "byok-test-secret-that-is-long-enough-123"
USER_KEY = "userKey1234567890abcd"
ALICE = principal_for_identity("mock", "alice", email="alice@example.test", name="Alice")
BOB = principal_for_identity("mock", "bob", email="bob@example.test", name="Bob")


@pytest.fixture(autouse=True)
def _session_secret(monkeypatch):
    monkeypatch.delenv("MATERIALSCOPE_SECRETS_KEY", raising=False)
    monkeypatch.setenv("MATERIALSCOPE_SESSION_SECRET", SECRET)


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


def test_secret_round_trip_is_encrypted_at_rest_and_per_user():
    set_user_secret(OPENALEX_API_KEY, USER_KEY, owner_id=ALICE.user_id)

    assert get_user_secret(OPENALEX_API_KEY, owner_id=ALICE.user_id) == USER_KEY
    assert get_user_secret(OPENALEX_API_KEY, owner_id=BOB.user_id) is None
    raw = sqlite3.connect(_db_path()).execute("SELECT ciphertext, hint FROM user_secrets").fetchall()
    assert raw and USER_KEY not in raw[0][0]
    assert raw[0][1] == USER_KEY[-4:]
    status = user_secret_status(OPENALEX_API_KEY, owner_id=ALICE.user_id)
    assert status == {"available": True, "configured": True, "hint": "abcd", "updated_at": status["updated_at"]}


def test_rotated_secret_reads_as_absent(monkeypatch):
    set_user_secret(OPENALEX_API_KEY, USER_KEY, owner_id=ALICE.user_id)
    monkeypatch.setenv("MATERIALSCOPE_SESSION_SECRET", "a-different-secret-after-rotation-000")

    assert get_user_secret(OPENALEX_API_KEY, owner_id=ALICE.user_id) is None
    assert user_secret_status(OPENALEX_API_KEY, owner_id=ALICE.user_id)["configured"] is False


def test_storage_unavailable_without_server_secret(monkeypatch):
    monkeypatch.delenv("MATERIALSCOPE_SESSION_SECRET")
    with pytest.raises(UserSecretsUnavailable):
        set_user_secret(OPENALEX_API_KEY, USER_KEY, owner_id=ALICE.user_id)
    assert user_secret_status(OPENALEX_API_KEY, owner_id=ALICE.user_id)["available"] is False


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


# --- settings API --------------------------------------------------------------


def _as(principal) -> dict[str, str]:
    return {"X-MaterialScope-Principal": mint_principal_token(principal, SECRET)}


@pytest.fixture()
def client() -> TestClient:
    config = AuthConfig(provider="mock", session_secret=SECRET, session_ttl_seconds=3600, cookie_secure=False)
    return TestClient(create_combined_app(auth_config=config))


def test_key_is_verified_stored_and_never_returned(client, monkeypatch):
    monkeypatch.setattr("backend.app.fetch_openalex_rate_limit", lambda key: {"status": "valid", **_rate_limit_payload()})

    saved = client.put("/settings/openalex-key", headers=_as(ALICE), json={"api_key": f"  {USER_KEY} "})
    assert saved.status_code == 200
    assert saved.json()["configured"] is True
    assert saved.json()["daily_budget_usd"] == 1.0
    status = client.get("/settings/openalex-key", headers=_as(ALICE))
    assert USER_KEY not in status.text
    assert status.json()["hint"] == "abcd"
    assert client.get("/settings/openalex-key", headers=_as(BOB)).json()["configured"] is False

    removed = client.delete("/settings/openalex-key", headers=_as(ALICE))
    assert removed.json()["configured"] is False


@pytest.mark.parametrize(("lookup", "code"), [("invalid", 400), ("unreachable", 502)])
def test_unverified_key_is_not_stored(client, monkeypatch, lookup, code):
    monkeypatch.setattr("backend.app.fetch_openalex_rate_limit", lambda key: {"status": lookup})

    response = client.put("/settings/openalex-key", headers=_as(ALICE), json={"api_key": USER_KEY})
    assert response.status_code == code
    assert get_user_secret(OPENALEX_API_KEY, owner_id=ALICE.user_id) is None


# --- literature compare --------------------------------------------------------


def test_literature_compare_runs_on_the_users_key(monkeypatch):
    for name in ("MATERIALSCOPE_OPENALEX_EMAIL", "MATERIALSCOPE_OPENALEX_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    from backend.app import create_app
    from backend.ownership import LOCAL_OWNER_ID

    set_user_secret(OPENALEX_API_KEY, USER_KEY, owner_id=LOCAL_OWNER_ID)
    http, seen = _openalex_mock(works_status=429, daily_remaining=0.0)
    monkeypatch.setattr(
        "backend.app.build_openalex_like_client",
        lambda key: OpenAlexHTTPClient(api_key=key, http_client=http),
    )
    store, project_id, result_id = _seed_xrd_result_store()
    client = TestClient(create_app(api_token="details-token", store=store))

    response = client.post(
        f"/workspace/{project_id}/results/{result_id}/literature/compare",
        headers=_headers(),
        json={"persist": False, "provider_ids": ["openalex_like_provider"]},
    )

    assert response.status_code == 200
    context = response.json()["literature_context"]
    assert context["provider_query_status"] == "quota_exhausted"
    assert context["no_results_reason"] == "quota_exhausted"
    assert context["api_key_source"] == "user"
    assert all(r.url.params.get("api_key") == USER_KEY for r in seen)


def test_limit_reason_is_worded_for_the_key_owner():
    server = _provider_limit_reason("en", {"no_results_reason": "quota_exhausted", "api_key_source": "server"})
    user = _provider_limit_reason("en", {"no_results_reason": "quota_exhausted", "api_key_source": "user"})
    assert "Settings" in server and "your own" in server
    assert "Your OpenAlex key" in user
    assert _provider_limit_reason("tr", {"provider_query_status": "invalid_api_key", "api_key_source": "user"})
    assert _provider_limit_reason("en", {"no_results_reason": "provider_unavailable"}) == ""


# --- settings page -------------------------------------------------------------


def _status_response(code: int) -> httpx.HTTPStatusError:
    request = httpx.Request("PUT", "http://backend/settings/openalex-key")
    return httpx.HTTPStatusError("x", request=request, response=httpx.Response(code, request=request))


def test_settings_card_reflects_status():
    from dash_app.pages.settings import _openalex_card

    saved = str(_openalex_card("en", {"available": True, "configured": True, "hint": "abcd"}))
    assert "abcd" in saved and "openalex.org/settings/api" in saved
    assert "can't be stored" in str(_openalex_card("en", {"available": False, "configured": False}))


def test_settings_callback_messages(monkeypatch):
    import dash_app.api_client as api
    from dash_app.pages import settings

    monkeypatch.setattr(api, "save_openalex_key", lambda key: {"configured": True, "hint": "abcd", "daily_budget_usd": 1.0})
    message, cleared, style = settings._apply_openalex_action("save", USER_KEY, "en")
    assert "Daily budget: $1" in message and cleared == "" and style is None

    def rejected(key):
        raise _status_response(400)

    monkeypatch.setattr(api, "save_openalex_key", rejected)
    message, *_ = settings._apply_openalex_action("save", "bad", "tr")
    assert "kabul etmedi" in message
    assert "Paste a key" in settings._apply_openalex_action("save", "  ", "en")[0]
