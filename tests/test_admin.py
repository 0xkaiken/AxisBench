"""Admin overview authorization boundary.

Ways the boundary could fail, each covered below:

- an empty or unset admin list makes somebody an admin;
- a listed address whose ownership the provider did not verify is trusted;
- the local namespace or the service token is treated as an admin;
- a signed-in non-admin can read the overview;
- a 403/401 answer reveals the panel exists to signed-in users instead of 404;
- the list comparison is case or whitespace sensitive, locking the real admin out.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.admin import AdminStore, is_admin
from backend.principal import Principal, mint_principal_token, principal_for_identity
from backend.users import UserStore
from dash_app.auth.config import AuthConfig
from dash_app.server import create_combined_app

SECRET = "admin-test-secret"
BOSS = principal_for_identity("google", "boss", email="Boss@Example.test", name="Boss", email_verified=True)
UNVERIFIED = principal_for_identity("google", "impostor", email="boss@example.test", name="Impostor")
ALICE = principal_for_identity("google", "alice", email="alice@example.test", name="Alice", email_verified=True)


def _as(principal) -> dict[str, str]:
    return {"X-MaterialScope-Principal": mint_principal_token(principal, SECRET)}


@pytest.fixture()
def client(monkeypatch) -> TestClient:
    monkeypatch.setenv("MATERIALSCOPE_ADMIN_EMAILS", "  boss@example.TEST , someone@else.test")
    monkeypatch.setenv("MATERIALSCOPE_ADMIN_TITLE", "Admin")
    for p in (BOSS, ALICE):
        UserStore().upsert_from_principal(p)
    config = AuthConfig(provider="mock", session_secret=SECRET, session_ttl_seconds=3600, cookie_secure=False)
    return TestClient(create_combined_app(auth_config=config))


def test_empty_or_unset_list_makes_nobody_admin(monkeypatch):
    monkeypatch.delenv("MATERIALSCOPE_ADMIN_EMAILS", raising=False)
    assert not is_admin(BOSS)
    monkeypatch.setenv("MATERIALSCOPE_ADMIN_EMAILS", " ,  ")
    assert not is_admin(BOSS)
    assert not is_admin(principal_for_identity("google", "x", email="", email_verified=True))


def test_listed_email_needs_provider_verification(client: TestClient):
    assert not is_admin(UNVERIFIED)
    assert client.get("/admin/overview", headers=_as(UNVERIFIED)).status_code == 404


def test_local_namespace_is_never_admin(monkeypatch):
    monkeypatch.setenv("MATERIALSCOPE_ADMIN_EMAILS", "boss@example.test")
    local = Principal(user_id="local", provider="local", subject="local", email="boss@example.test",
                      email_verified=True)
    assert not is_admin(local)
    assert not is_admin(None)


def test_service_token_is_not_an_admin(monkeypatch):
    monkeypatch.setenv("MATERIALSCOPE_ADMIN_EMAILS", "boss@example.test")
    config = AuthConfig(provider="mock", session_secret=SECRET, session_ttl_seconds=3600, cookie_secure=False)
    svc = TestClient(create_combined_app(api_token="svc-token", auth_config=config))
    assert svc.get("/admin/overview", headers={"X-TA-Token": "svc-token"}).status_code == 404


def test_anonymous_request_is_rejected(client: TestClient):
    assert client.get("/admin/overview").status_code in (401, 404)


def test_non_admin_gets_404_on_overview(client: TestClient):
    assert client.get("/admin/overview", headers=_as(ALICE)).status_code == 404
    assert AdminStore().audit() == []


def test_admin_match_ignores_case_and_whitespace(client: TestClient):
    body = client.get("/api/me", headers=_as(BOSS)).json()
    assert body["is_admin"] is True
    assert body["admin_title"] == "Admin"
    other = client.get("/api/me", headers=_as(ALICE)).json()
    assert other["is_admin"] is False
    assert other["admin_title"] is None


def test_admin_sees_every_user_in_overview(client: TestClient):
    resp = client.get("/admin/overview", headers=_as(BOSS))
    assert resp.status_code == 200, resp.text
    overview = resp.json()
    assert {u["email"] for u in overview["users"]} == {"Boss@Example.test", "alice@example.test"}
    assert overview["metrics"]["total_users"] == 2
    assert isinstance(overview["audit"], list)
