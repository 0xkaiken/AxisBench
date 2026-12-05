"""PR-28: durable per-user settings — defaults, validation, isolation."""

from __future__ import annotations


import pytest
from fastapi.testclient import TestClient

from backend.principal import mint_principal_token, principal_for_identity
from dash_app.auth.config import AuthConfig
from dash_app.server import create_combined_app

SECRET = "settings-test-secret"


def _config(**overrides) -> AuthConfig:
    base = {
        "provider": "mock",
        "session_secret": SECRET,
        "session_ttl_seconds": 3600,
        "cookie_secure": False,
    }
    base.update(overrides)
    return AuthConfig(**base)


ALICE = principal_for_identity("mock", "alice", email="alice@example.test", name="Alice")
BOB = principal_for_identity("mock", "bob", email="bob@example.test", name="Bob")


def _as(principal) -> dict[str, str]:
    return {"X-MaterialScope-Principal": mint_principal_token(principal, SECRET)}


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_combined_app(auth_config=_config()))


# --- API contract -------------------------------------------------------------


def test_first_access_returns_deterministic_defaults(client: TestClient):
    r = client.get("/settings", headers=_as(ALICE))
    assert r.status_code == 200
    body = r.json()
    assert body["schema_version"] == 1
    assert body["theme"] == "light"
    assert body["locale"] == "en"
    assert body["updated_at"] is None  # nothing stored yet


def test_partial_update_merges(client: TestClient):
    client.put("/settings", headers=_as(ALICE), json={"theme": "dark"})
    r = client.put("/settings", headers=_as(ALICE), json={"locale": "tr"})
    assert r.json()["theme"] == "dark"  # untouched field retained
    assert r.json()["locale"] == "tr"


def test_invalid_values_rejected(client: TestClient):
    assert (
        client.put("/settings", headers=_as(ALICE), json={"theme": "neon"}).status_code
        == 400
    )
    assert (
        client.put("/settings", headers=_as(ALICE), json={"locale": "fr"}).status_code
        == 400
    )
    # Rejected writes leave the stored row untouched.
    body = client.get("/settings", headers=_as(ALICE)).json()
    assert body["theme"] == "light"
    assert body["locale"] == "en"


def test_locale_prefix_normalization_and_unknown_keys_ignored(client: TestClient):
    r = client.put(
        "/settings",
        headers=_as(ALICE),
        json={"locale": "tr-TR", "theme": "dark"},
    )
    assert r.json()["locale"] == "tr"
    # Unknown keys silently dropped, valid ones applied.
    r2 = client.put(
        "/settings",
        headers=_as(ALICE),
        json={"theme": "light", "favorite_color": "mauve"},
    )
    assert r2.status_code == 200
    assert "favorite_color" not in r2.json()


# --- isolation ----------------------------------------------------------------


def test_settings_are_owner_scoped(client: TestClient):
    client.put("/settings", headers=_as(ALICE), json={"theme": "dark", "locale": "tr"})

    bob = client.get("/settings", headers=_as(BOB)).json()
    assert bob["theme"] == "light" and bob["locale"] == "en"

    client.put("/settings", headers=_as(BOB), json={"theme": "dark"})
    alice = client.get("/settings", headers=_as(ALICE)).json()
    assert alice["locale"] == "tr"  # unchanged by Bob's write


def test_service_token_settings_live_in_local_namespace():
    app = create_combined_app(api_token="svc", auth_config=_config())
    client = TestClient(app)
    # An authenticated user writes her own row.
    alice_headers = {"X-TA-Token": "svc", **_as(ALICE)}
    client.put("/settings", headers=alice_headers, json={"theme": "dark"})
    # The service credential alone reads/writes the u_local row — unaffected.
    local = client.get("/settings", headers={"X-TA-Token": "svc"}).json()
    assert local["theme"] == "light"


# --- durability ---------------------------------------------------------------


def test_settings_survive_store_reopen(tmp_path, monkeypatch):
    """Rows persist on disk; a fresh process/connection sees them."""
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))
    from backend.settings import get_user_settings, update_user_settings

    update_user_settings({"theme": "dark", "locale": "tr"}, owner_id="u_x")
    # New call, new connection — same DB file.
    got = get_user_settings(owner_id="u_x")
    assert got["theme"] == "dark" and got["locale"] == "tr"
    assert get_user_settings(owner_id="u_y")["theme"] == "light"


# --- page registration + account surface ---------------------------------------


def test_api_me_still_verified_identity_only(client: TestClient):
    r = client.get("/api/me", headers=_as(ALICE))
    body = r.json()
    assert body["authenticated"] is True
    assert body["user"]["email"] == "alice@example.test"
    anon = client.get("/api/me")
    assert anon.json()["authenticated"] is False
