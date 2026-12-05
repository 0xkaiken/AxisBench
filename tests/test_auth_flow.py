"""PR-26: Google OAuth + MaterialScope session contract.

Exercises the entire real flow — login redirect, signed state + nonce cookie,
code exchange, session minting, guard behavior, logout revocation — through
the deterministic ``mock`` provider seam. No Google network access.
"""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from backend.principal import (
    mint_principal_token,
    principal_for_identity,
    verify_principal_token,
)
from dash_app.auth.config import AuthConfig, load_auth_config
from dash_app.auth.routes import (
    make_state_token,
    sanitize_return_to,
    verify_state_token,
)
from dash_app.auth.session import sign_session_id, unsign_session_id
from dash_app.server import create_combined_app

SECRET = "test-session-secret"


def _config(**overrides) -> AuthConfig:
    base = {
        "provider": "mock",
        "session_secret": SECRET,
        "session_ttl_seconds": 3600,
        "cookie_secure": False,
    }
    base.update(overrides)
    return AuthConfig(**base)


def _client(**overrides) -> TestClient:
    return TestClient(create_combined_app(auth_config=_config(**overrides)))


def _login(client: TestClient, return_to: str = "/app/", as_user: str = "alice") -> None:
    """Drive the full mock OAuth round-trip the way a browser would."""
    import urllib.parse

    r = client.get(
        "/auth/login",
        params={"return_to": return_to, "login_hint": as_user},
        follow_redirects=False,
    )
    assert r.status_code == 303
    location = urllib.parse.urlsplit(r.headers["location"])
    assert location.path == "/auth/callback"
    callback = f"{location.path}?{location.query}"
    r2 = client.get(callback, follow_redirects=False)
    assert r2.status_code == 303


# --- session cookie + store -------------------------------------------------


def test_session_cookie_sign_and_unsign():
    sid = "abc123"
    value = sign_session_id(sid, SECRET)
    assert unsign_session_id(value, SECRET) == sid
    assert unsign_session_id(value, "other-secret") is None
    assert unsign_session_id("tampered.sig", SECRET) is None
    assert unsign_session_id(None, SECRET) is None


    # A still-validly-signed cookie whose server record is gone stays dead —
    # this is what makes logout real revocation.


def test_state_token_signature_and_expiry():
    token = make_state_token("n1", "/app/xrd", SECRET)
    payload = verify_state_token(token, SECRET)
    assert payload["nonce"] == "n1" and payload["return_to"] == "/app/xrd"
    assert verify_state_token(token, "wrong") is None
    assert verify_state_token(token + "x", SECRET) is None
    assert verify_state_token("garbage", SECRET) is None


@pytest.mark.parametrize(
    "value,expected",
    [
        ("/app/xrd", "/app/xrd"),
        ("/app/", "/app/"),
        ("/app", "/app"),
        ("/", "/"),
        ("https://evil.example/x", "/app/"),
        ("//evil.example/x", "/app/"),
        ("javascript:alert(1)", "/app/"),
        ("/dsc", "/app/"),  # legacy app paths are not valid return targets
        ("/auth/logout", "/app/"),
        ("", "/app/"),
        (None, "/app/"),
        # Dot-segment and encoded-traversal escapes (browsers normalize both).
        ("/app/../auth/logout", "/app/"),
        ("/app/%2e%2e/auth/logout", "/app/"),
        # ``/app/..`` honestly normalizes to ``/`` — an allowlisted target.
        ("/app/%2E%2E/", "/"),
        ("/app/..", "/"),
        ("/app/../../x", "/app/"),
        ("/app/x/../dsc", "/app/dsc"),
        ("/app\t/x", "/app/"),
        ("/app/\tx", "/app/"),
        ("/app\\..\\evil", "/app/"),
    ],
)
def test_return_to_sanitization(value, expected):
    assert sanitize_return_to(value) == expected


# --- full flow ---------------------------------------------------------------


def test_dash_callback_post_unauthenticated_gets_401_not_redirect():
    client = _client()
    r = client.post(
        "/app/_dash-update-component",
        json={"output": "x.y", "outputs": {"id": "x", "property": "y"}},
        follow_redirects=False,
    )
    assert r.status_code == 401
    assert r.json()["detail"] == "unauthenticated"


def test_data_plane_requires_principal_or_service_token_when_auth_enabled():
    """An open API behind a login wall would be security theater (PR-26)."""
    client = _client()
    # Anonymous direct API access is denied.
    assert client.post("/workspace/new").status_code == 401
    assert client.post("/dataset/import", json={}).status_code == 401
    # A verified principal (the internal signed header) grants access.
    p = principal_for_identity("mock", "alice")
    authed = client.post(
        "/workspace/new",
        headers={"X-MaterialScope-Principal": mint_principal_token(p, SECRET)},
    )
    assert authed.status_code == 200


@pytest.mark.parametrize("host", ["testserver/app/#", "testserver/health#"])
def test_host_header_cannot_bypass_data_plane_auth(host):
    """A public-looking reconstructed URL must not authorize a private route.

    Failure modes: anonymous writes and reads become accessible via Host,
    while real public health checks and signed internal requests must work.
    """
    client = _client()
    assert client.post("/workspace/new", headers={"Host": host}).status_code == 401
    assert client.get("/settings", headers={"Host": host}).status_code == 401
    assert client.get("/health").status_code == 200
    p = principal_for_identity("mock", "alice")
    assert client.post(
        "/workspace/new",
        headers={"X-MaterialScope-Principal": mint_principal_token(p, SECRET)},
    ).status_code == 200


def test_service_token_grants_api_access_without_identity():
    app = create_combined_app(api_token="svc-token", auth_config=_config())
    client = TestClient(app)
    anon = client.post("/workspace/new")
    assert anon.status_code == 401
    svc = client.post("/workspace/new", headers={"X-TA-Token": "svc-token"})
    assert svc.status_code == 200
    me = client.get("/api/me", headers={"X-TA-Token": "svc-token"})
    assert me.json()["authenticated"] is False  # service token != user


def test_callback_rejects_bad_state_and_nonce_mismatch():
    client = _client()
    # Forged signature
    r = client.get(
        "/auth/callback",
        params={"code": "mock:a:a@x.test:A", "state": "bad.sig"},
        follow_redirects=False,
    )
    assert r.status_code == 400
    # Valid signature but no matching nonce cookie (CSRF double-submit check)
    good_state = make_state_token("nonce-x", "/app/", SECRET)
    r2 = client.get(
        "/auth/callback",
        params={"code": "mock:a:a@x.test:A", "state": good_state},
        follow_redirects=False,
    )
    assert r2.status_code == 400
    assert r2.json()["detail"] == "state_mismatch"


def test_callback_rejects_unknown_code():
    client = _client()
    r = client.get("/auth/login", follow_redirects=False)
    assert r.status_code == 303
    # Replay the state's nonce cookie but with a garbage code.
    import urllib.parse

    state = urllib.parse.parse_qs(
        urllib.parse.urlsplit(r.headers["location"]).query
    )["state"][0]
    r2 = client.get(
        "/auth/callback",
        params={"code": "not-a-real-code", "state": state},
        follow_redirects=False,
    )
    assert r2.status_code == 401


def test_tampered_session_cookie_rejected():
    client = _client()
    _login(client)
    # Replace the valid host-scoped cookie rather than sending two cookies
    # with the same name and relying on their parser-dependent ordering.
    client.cookies.clear()
    client.cookies.set("ms_session", "forged-session-id.badsig")
    assert client.get("/auth/me").status_code == 401


def test_signed_but_revoked_session_is_dead():
    client = _client()
    _login(client)
    cookie = client.cookies.get("ms_session")
    app = client.app
    sid = unsign_session_id(cookie, SECRET)
    app.state.session_store.delete(sid)
    # Cookie signature still verifies — but the server record is gone.
    assert client.get("/auth/me").status_code == 401


# --- principal propagation --------------------------------------------------


def test_principal_token_round_trip_and_tamper():
    p = principal_for_identity("google", "sub-1", email="g@x.test", name="G")
    token = mint_principal_token(p, SECRET)
    assert verify_principal_token(token, SECRET) == p
    assert verify_principal_token(token, "wrong") is None
    assert verify_principal_token(token[:-2] + "zz", SECRET) is None
    assert verify_principal_token(None, SECRET) is None
    # Expired
    stale = mint_principal_token(p, SECRET, now=time.time() - 1000)
    assert verify_principal_token(stale, SECRET) is None


def test_api_me_reflects_signed_principal_not_forged_identity():
    client = _client()
    # Forged header without knowing the secret -> anonymous.
    forged = client.get("/api/me", headers={"X-MaterialScope-Principal": "fake"})
    assert forged.status_code == 200
    assert forged.json()["authenticated"] is False
    # Correctly minted internal token -> authenticated.
    p = principal_for_identity("google", "sub-9", email="real@x.test")
    good = client.get(
        "/api/me",
        headers={"X-MaterialScope-Principal": mint_principal_token(p, SECRET)},
    )
    assert good.json()["authenticated"] is True
    assert good.json()["user"]["email"] == "real@x.test"


def test_service_token_never_creates_principal():
    """X-TA-Token / MATERIALSCOPE_API_TOKEN is a service credential only."""
    client = _client()
    r = client.get("/api/me", headers={"X-TA-Token": "whatever"})
    assert r.json()["authenticated"] is False
    r2 = client.get("/api/me", headers={"X-MaterialScope-Token": "whatever"})
    assert r2.json()["authenticated"] is False


def test_browser_supplied_user_id_is_ignored():
    client = _client()
    r = client.get("/api/me", headers={"X-User-Id": "victim", "X-User": "victim"})
    assert r.json()["authenticated"] is False


def test_concurrent_principal_contexts_do_not_leak():
    """Two interleaved request contexts must mint their own identities."""
    import asyncio

    from backend.principal import (
        principal_headers,
        reset_request_auth,
        set_request_auth,
    )

    pa = principal_for_identity("google", "user-A")
    pb = principal_for_identity("google", "user-B")
    results: dict[str, str] = {}

    async def run(tag: str, p) -> None:
        token = set_request_auth(p, SECRET)
        try:
            await asyncio.sleep(0)  # interleave
            headers = principal_headers()
            verified = verify_principal_token(headers["X-MaterialScope-Principal"], SECRET)
            results[tag] = verified.user_id
        finally:
            reset_request_auth(token)

    async def main():
        await asyncio.gather(run("a", pa), run("b", pb))

    asyncio.run(main())
    assert results["a"] == pa.user_id
    assert results["b"] == pb.user_id


# --- disabled mode (local dev) ----------------------------------------------


def test_disabled_provider_is_local_principal_open_by_default():
    client = _client(provider="disabled", session_secret="")
    assert client.get("/app/").status_code == 200
    # No session endpoints are registered in disabled mode; the reserved
    # /auth/* namespace stays unclaimed.
    assert client.get("/auth/me").status_code == 404


def test_auto_detects_provider():
    cfg = load_auth_config(
        {
            "MATERIALSCOPE_AUTH_PROVIDER": "",
            "GOOGLE_CLIENT_ID": "",
            "GOOGLE_CLIENT_SECRET": "",
        }
    )
    assert cfg.provider == "disabled"
    cfg2 = load_auth_config(
        {
            "MATERIALSCOPE_AUTH_PROVIDER": "",
            "GOOGLE_CLIENT_ID": "id",
            "GOOGLE_CLIENT_SECRET": "sec",
            "MATERIALSCOPE_SESSION_SECRET": "s",
        }
    )
    assert cfg2.provider == "google"


def test_production_requires_secret_and_google_creds():
    with pytest.raises(RuntimeError):
        load_auth_config(
            {
                "MATERIALSCOPE_ENV": "production",
                "MATERIALSCOPE_AUTH_PROVIDER": "google",
                "GOOGLE_CLIENT_ID": "id",
                "GOOGLE_CLIENT_SECRET": "sec",
                "MATERIALSCOPE_SESSION_SECRET": "",
            }
        )
    with pytest.raises(RuntimeError):
        load_auth_config(
            {
                "MATERIALSCOPE_ENV": "production",
                "MATERIALSCOPE_AUTH_PROVIDER": "google",
                "GOOGLE_CLIENT_ID": "",
                "GOOGLE_CLIENT_SECRET": "",
                "MATERIALSCOPE_SESSION_SECRET": "s" * 32,
            }
        )


def test_mock_and_disabled_providers_forbidden_in_production():
    """The mock provider mints arbitrary identities — it must never deploy."""
    for provider in ("mock", "disabled"):
        with pytest.raises(RuntimeError):
            load_auth_config(
                {
                    "MATERIALSCOPE_ENV": "production",
                    "MATERIALSCOPE_AUTH_PROVIDER": provider,
                    "MATERIALSCOPE_SESSION_SECRET": "s" * 32,
                }
            )


def test_production_rejects_weak_session_secret():
    with pytest.raises(RuntimeError):
        load_auth_config(
            {
                "MATERIALSCOPE_ENV": "production",
                "MATERIALSCOPE_AUTH_PROVIDER": "google",
                "GOOGLE_CLIENT_ID": "id",
                "GOOGLE_CLIENT_SECRET": "sec",
                "MATERIALSCOPE_SESSION_SECRET": "short",
            }
        )


def _prod_env(**overrides) -> dict:
    """A complete, valid production auth environment."""
    env = {
        "MATERIALSCOPE_ENV": "production",
        "MATERIALSCOPE_AUTH_PROVIDER": "google",
        "GOOGLE_CLIENT_ID": "id",
        "GOOGLE_CLIENT_SECRET": "sec",
        "MATERIALSCOPE_SESSION_SECRET": "s" * 32,
        "MATERIALSCOPE_BASE_URL": "https://scope.example.com",
        "MATERIALSCOPE_DEPLOYMENT_TOPOLOGY": "single-replica",
    }
    env.update(overrides)
    return env


def test_secure_cookie_flag_in_production():
    cfg = load_auth_config(_prod_env())
    assert cfg.cookie_secure is True


def test_production_requires_base_url():
    """Production must not derive the OAuth callback from request Host."""
    env = _prod_env(MATERIALSCOPE_BASE_URL="")
    with pytest.raises(RuntimeError, match="MATERIALSCOPE_BASE_URL"):
        load_auth_config(env)


@pytest.mark.parametrize(
    "bad_url",
    [
        "not-a-url",
        "https://",
        "https://scope.example.com/app",
        "https://scope.example.com/?x=1",
        "https://user:pw@scope.example.com",
    ],
)
def test_production_rejects_malformed_base_url(bad_url):
    with pytest.raises(RuntimeError, match="MATERIALSCOPE_BASE_URL"):
        load_auth_config(_prod_env(MATERIALSCOPE_BASE_URL=bad_url))


def test_production_rejects_non_https_base_url():
    with pytest.raises(RuntimeError, match="https"):
        load_auth_config(_prod_env(MATERIALSCOPE_BASE_URL="http://scope.example.com"))


def test_base_url_normalized_and_optional_outside_production():
    cfg = load_auth_config(
        {
            "MATERIALSCOPE_AUTH_PROVIDER": "mock",
            "MATERIALSCOPE_SESSION_SECRET": "s" * 32,
            "MATERIALSCOPE_BASE_URL": "http://127.0.0.1:8050/",
        }
    )
    assert cfg.base_url == "http://127.0.0.1:8050"
    cfg2 = load_auth_config(
        {
            "MATERIALSCOPE_AUTH_PROVIDER": "mock",
            "MATERIALSCOPE_SESSION_SECRET": "s" * 32,
        }
    )
    assert cfg2.base_url is None


def test_production_requires_explicit_single_replica_topology():
    """Production must acknowledge the supported topology; nothing else runs."""
    env = _prod_env(MATERIALSCOPE_DEPLOYMENT_TOPOLOGY="")
    with pytest.raises(RuntimeError, match="MATERIALSCOPE_DEPLOYMENT_TOPOLOGY"):
        load_auth_config(env)


@pytest.mark.parametrize("topology", ["multi", "cluster", "2", "stateless"])
def test_unsupported_topology_rejected(topology):
    with pytest.raises(RuntimeError, match="single-replica"):
        load_auth_config(_prod_env(MATERIALSCOPE_DEPLOYMENT_TOPOLOGY=topology))
    # Even outside production an unsupported topology fails — it is not
    # implemented anywhere, not merely disallowed.
    with pytest.raises(RuntimeError, match="single-replica"):
        load_auth_config(
            {
                "MATERIALSCOPE_AUTH_PROVIDER": "mock",
                "MATERIALSCOPE_SESSION_SECRET": "s" * 32,
                "MATERIALSCOPE_DEPLOYMENT_TOPOLOGY": topology,
            }
        )


def test_login_uses_canonical_base_url_for_callback():
    """The OAuth redirect_uri comes from the configured canonical origin."""
    import urllib.parse

    client = _client(
        provider="google",
        base_url="https://scope.example.com/",
        google_client_id="gid",
        google_client_secret="gsec",
    )
    r = client.get("/auth/login", follow_redirects=False)
    assert r.status_code == 303
    location = urllib.parse.urlsplit(r.headers["location"])
    assert location.hostname == "accounts.google.com"
    params = urllib.parse.parse_qs(location.query)
    assert params["redirect_uri"] == ["https://scope.example.com/auth/callback"]


def test_production_rejects_insecure_cookie_override():
    """MATERIALSCOPE_COOKIE_SECURE=0 must not silently downgrade sessions."""
    with pytest.raises(RuntimeError, match="COOKIE_SECURE"):
        load_auth_config(_prod_env(MATERIALSCOPE_COOKIE_SECURE="0"))
    with pytest.raises(RuntimeError, match="COOKIE_SECURE"):
        load_auth_config(_prod_env(MATERIALSCOPE_COOKIE_SECURE="false"))
    with pytest.raises(RuntimeError, match="COOKIE_SECURE"):
        load_auth_config(_prod_env(MATERIALSCOPE_COOKIE_SECURE="bogus"))


def test_base_url_hostname_hardening():
    """Whitespace, empty userinfo, port 0, and non-ASCII hosts are rejected
    or normalized to the ASCII form Google exact-match expects."""
    for bad in ("https:// ex.com", "https://exa mple.com", "https://@h.com",
                "https://h.com:0"):
        with pytest.raises(RuntimeError, match="MATERIALSCOPE_BASE_URL"):
            load_auth_config(
                {
                    "MATERIALSCOPE_AUTH_PROVIDER": "mock",
                    "MATERIALSCOPE_SESSION_SECRET": "s" * 32,
                    "MATERIALSCOPE_BASE_URL": bad,
                }
            )
    cfg = load_auth_config(
        {
            "MATERIALSCOPE_AUTH_PROVIDER": "mock",
            "MATERIALSCOPE_SESSION_SECRET": "s" * 32,
            "MATERIALSCOPE_BASE_URL": "https://BÜCHER.example",
        }
    )
    assert cfg.base_url == "https://xn--bcher-kva.example"


def test_runtime_validation_rejects_direct_prod_config_without_base_url():
    """A directly-constructed AuthConfig bypassing load_auth_config still fails."""
    with pytest.raises(RuntimeError, match="MATERIALSCOPE_BASE_URL"):
        create_combined_app(
            auth_config=AuthConfig(
                provider="google",
                production=True,
                session_secret="s" * 32,
                google_client_id="id",
                google_client_secret="sec",
            )
        )
    with pytest.raises(RuntimeError, match="topology"):
        create_combined_app(
            auth_config=AuthConfig(
                provider="google",
                production=True,
                session_secret="s" * 32,
                base_url="https://scope.example.com",
                deployment_topology="multi",
                google_client_id="id",
                google_client_secret="sec",
            )
        )
    with pytest.raises(RuntimeError, match="GOOGLE_CLIENT"):
        create_combined_app(
            auth_config=AuthConfig(
                provider="google",
                production=True,
                session_secret="s" * 32,
                base_url="https://scope.example.com",
            )
        )
    with pytest.raises(RuntimeError, match="COOKIE_SECURE"):
        create_combined_app(
            auth_config=AuthConfig(
                provider="google",
                production=True,
                session_secret="s" * 32,
                base_url="https://scope.example.com",
                cookie_secure=False,
                google_client_id="id",
                google_client_secret="sec",
            )
        )


def test_mock_login_hint_can_be_a_full_address():
    """Local testing of email rules (the admin list) needs a real-looking address."""
    import sqlite3

    from backend.users import _db_path

    client = _client()
    _login(client, as_user="owner@company.test")
    _login(client, as_user="bob")
    with sqlite3.connect(str(_db_path())) as conn:
        rows = dict(conn.execute("SELECT subject, email FROM users WHERE provider = 'mock'").fetchall())
    assert rows == {"owner": "owner@company.test", "bob": "bob@example.test"}


def test_deep_link_as_first_request_still_gets_the_stylesheet():
    """Regression: Dash collects assets in its first-request setup, which the
    scoped /app/{path} catch-all bypassed, so a server whose first page view
    was a deep link (login straight to /app/dsc) served it unstyled."""
    client = _client()
    _login(client, return_to="/app/dsc")
    html = client.get("/app/dsc").text
    assert "assets/style.css" in html
    assert "assets/mobile_nav.js" in html
