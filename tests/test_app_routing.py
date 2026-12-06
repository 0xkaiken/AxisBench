"""Routing contract: ``/`` redirects to the app surface under ``/app/``.

Pins the local workbench boundary:
- ``/`` redirects to the dashboard; there is no landing page.
- ``/app/`` serves the MaterialScope Dash application; every scientific page,
  callback endpoint, dependency/layout endpoint, and asset resolves under the
  prefix.
- ``/auth/*`` is reserved for authentication — nothing else may claim it.
- Legacy root-level Dash paths (``/dsc``, ``/_dash-layout``) must not answer.
"""

from __future__ import annotations


import pytest
from fastapi.testclient import TestClient

from dash_app.server import create_combined_app


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_combined_app())


def test_root_redirects_to_dashboard(client: TestClient):
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 307
    assert r.headers["location"] == "/app/"
    assert client.head("/", follow_redirects=False).status_code == 307


@pytest.mark.parametrize(
    "path", ["/landing/styles.css", "/robots.txt", "/sitemap.xml", "/dsc-analysis"]
)
def test_removed_landing_routes_are_gone(client: TestClient, path: str):
    assert client.get(path, follow_redirects=False).status_code == 404


def test_app_without_trailing_slash_redirects(client: TestClient):
    r = client.get("/app", follow_redirects=False)
    assert r.status_code in (301, 307, 308)
    assert r.headers["location"] == "/app/"


@pytest.mark.parametrize("path", ["/auth", "/auth/", "/auth/login", "/auth/callback"])
def test_auth_namespace_is_reserved_not_captured(client: TestClient, path: str):
    """`/auth/*` must not fall through to the Dash page catch-all."""
    r = client.get(path, follow_redirects=False)
    assert r.status_code == 404


@pytest.mark.parametrize(
    "path",
    [
        "/dsc",
        "/kinetics",
        "/deconvolution",
        "/_dash-layout",
        "/_dash-dependencies",
        "/assets/style.css",
    ],
)
def test_legacy_root_level_dash_paths_are_gone(client: TestClient, path: str):
    r = client.get(path, follow_redirects=False)
    assert r.status_code == 404


class TestSecurityHeaders:
    """PR-29: baseline security headers on every response."""

    BASELINE = {
        "x-content-type-options": "nosniff",
        "x-frame-options": "DENY",
        "referrer-policy": "no-referrer",
        "cross-origin-opener-policy": "same-origin",
        "x-permitted-cross-domain-policies": "none",
    }

    def test_public_root_headers(self, client: TestClient):
        r = client.get("/")
        for name, value in self.BASELINE.items():
            assert r.headers.get(name) == value, name
        assert "strict-transport-security" not in r.headers

    def test_app_and_api_headers(self, client: TestClient):
        for path in ("/app/", "/health", "/api/me"):
            r = client.get(path)
            assert r.headers.get("x-frame-options") == "DENY", path
            assert r.headers.get("x-content-type-options") == "nosniff", path

    def test_hsts_only_in_secure_mode(self, client: TestClient, monkeypatch):
        """HSTS is emitted only when the deployment is HTTPS-first."""
        from dash_app.auth.config import AuthConfig

        secure = TestClient(
            create_combined_app(
                auth_config=AuthConfig(
                    provider="mock",
                    session_secret="x" * 40,
                    cookie_secure=True,
                )
            )
        )
        r = secure.get("/")
        assert r.headers.get("strict-transport-security") == (
            "max-age=31536000; includeSubDomains"
        )
