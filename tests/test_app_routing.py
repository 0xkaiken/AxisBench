"""PR-25 routing contract: public `/`, app surface under `/app/`, `/auth/*` reserved.

Pins the launch-foundation boundary:
- ``/`` serves the neutral public placeholder (or the landing drop-in).
- ``/app/`` serves the MaterialScope Dash application; every scientific page,
  callback endpoint, dependency/layout endpoint, and asset resolves under the
  prefix.
- ``/auth/*`` is reserved for authentication — nothing else may claim it.
- Legacy root-level Dash paths (``/dsc``, ``/_dash-layout``) must not answer.
"""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from dash_app.public_surface import TECHNIQUE_PAGES
from dash_app.server import create_combined_app


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_combined_app())


def test_public_root_serves_placeholder(tmp_path, monkeypatch):
    # An empty landing dir falls back to the built-in neutral placeholder.
    monkeypatch.setenv("MATERIALSCOPE_LANDING_DIR", str(tmp_path / "missing"))
    r = TestClient(create_combined_app()).get("/")
    assert r.status_code == 200
    assert "AxisBench" in r.text
    # The placeholder links into the app surface; it is not the Dash shell.
    assert 'href="/app/"' in r.text
    assert "_dash-update-component" not in r.text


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


def test_landing_drop_in_replaces_placeholder(client: TestClient, tmp_path, monkeypatch):
    """The future landing page integrates by dropping files in — no routing changes."""
    landing = tmp_path / "landing"
    landing.mkdir()
    (landing / "index.html").write_text(
        "<!doctype html><title>MaterialScope Landing Fixture</title><h1>fixture</h1>",
        encoding="utf-8",
    )
    (landing / "landing.css").write_text("body { color: black; }", encoding="utf-8")
    monkeypatch.setenv("MATERIALSCOPE_LANDING_DIR", str(landing))

    landing_client = TestClient(create_combined_app())
    r = landing_client.get("/")
    assert r.status_code == 200
    assert "MaterialScope Landing Fixture" in r.text
    asset = landing_client.get("/landing/landing.css")
    assert asset.status_code == 200

    # The application surface is untouched by the landing integration.
    assert landing_client.get("/app/").status_code == 200


def _auth_client() -> TestClient:
    from dash_app.auth.config import AuthConfig

    return TestClient(
        create_combined_app(auth_config=AuthConfig(provider="mock", session_secret="x" * 40))
    )


def test_crawler_files_are_public_with_auth_enabled():
    """Search engines read robots.txt without a session."""
    client = _auth_client()
    robots = client.get("/robots.txt")
    assert robots.status_code == 200
    assert robots.headers["content-type"].startswith("text/plain")
    assert "Disallow: /app/" in robots.text
    assert "axisbench.com" not in robots.text

    # No hosted sitemap is bundled in the open-source distribution.
    assert client.get("/sitemap.xml").status_code == 404

    # Everything else outside the allowlist still needs a principal.
    assert client.get("/env.txt").status_code == 401


@pytest.mark.parametrize("path", ["/", "/robots.txt"])
def test_public_pages_answer_head(path: str):
    r = _auth_client().head(path)
    assert r.status_code == 200
    assert r.content == b""


def test_landing_head_carries_open_source_metadata():
    """Social card and open-source structured data stay on the landing."""
    import json

    html = TestClient(create_combined_app()).get("/").text
    assert 'property="og:url" content="https://github.com/0xkaiken/AxisBench"' in html
    assert 'property="og:image" content="/landing/brand/og-image.png"' in html
    assert 'name="twitter:card" content="summary_large_image"' in html
    assert "axisbench.com" not in html
    block = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    graph = json.loads(block.group(1))["@graph"]
    assert {node["@type"] for node in graph} == {"SoftwareApplication"}
    assert graph[0]["license"] == "https://opensource.org/licenses/MIT"
    assert TestClient(create_combined_app()).get("/landing/brand/og-image.png").status_code == 200


@pytest.mark.parametrize("slug", TECHNIQUE_PAGES)
def test_technique_pages_are_public_and_indexable(slug: str):
    """Each technique page answers without a session and carries its own metadata head."""
    client = _auth_client()
    r = client.get(f"/{slug}")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    html = r.text
    assert 'property="og:url" content="https://github.com/0xkaiken/AxisBench"' in html
    assert 'property="og:image" content="/landing/brand/og-image.png"' in html
    assert "axisbench.com" not in html
    assert re.search(r"<title>[^<]+</title>", html)
    assert re.search(r'<meta name="description" content="[^"]{50,}">', html)
    assert html.count("<h1") == 1
    assert 'href="/app/"' in html
    assert re.search(r'href="/landing/styles\.css\?v=[0-9a-f]{12}"', html)

    assert f'href="/{slug}"' in client.get("/").text

    head = client.head(f"/{slug}")
    assert head.status_code == 200
    assert head.content == b""


def test_technique_pages_have_distinct_titles():
    client = TestClient(create_combined_app())
    titles = {re.search(r"<title>([^<]+)</title>", client.get(f"/{s}").text).group(1) for s in TECHNIQUE_PAGES}
    assert len(titles) == len(TECHNIQUE_PAGES)


def test_technique_page_missing_from_landing_dir_is_404(tmp_path, monkeypatch):
    monkeypatch.setenv("MATERIALSCOPE_LANDING_DIR", str(tmp_path))
    assert _auth_client().get(f"/{TECHNIQUE_PAGES[0]}").status_code == 404


def test_crawler_files_missing_from_landing_dir_are_404(tmp_path, monkeypatch):
    monkeypatch.setenv("MATERIALSCOPE_LANDING_DIR", str(tmp_path))
    client = _auth_client()
    assert client.get("/robots.txt").status_code == 404
    assert client.get("/sitemap.xml").status_code == 404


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


def test_landing_assets_carry_content_hash(tmp_path, monkeypatch):
    """CSS/JS URLs change with their content so a CDN never pairs new HTML with stale assets."""
    landing = tmp_path / "landing"
    landing.mkdir()
    (landing / "index.html").write_text(
        '<link rel="stylesheet" href="/landing/styles.css"><script src="/landing/app.js"></script>'
        '<a href="/landing/privacy.html">p</a><script src="/landing/missing.js"></script>',
        encoding="utf-8",
    )
    (landing / "styles.css").write_text("body{}", encoding="utf-8")
    (landing / "app.js").write_text("1", encoding="utf-8")
    monkeypatch.setenv("MATERIALSCOPE_LANDING_DIR", str(landing))
    client = TestClient(create_combined_app())

    first = client.get("/").text
    assert re.search(r'href="/landing/styles\.css\?v=[0-9a-f]{12}"', first)
    assert re.search(r'src="/landing/app\.js\?v=[0-9a-f]{12}"', first)
    assert 'href="/landing/privacy.html"' in first
    assert 'src="/landing/missing.js"' in first
    assert client.get(re.search(r'/landing/styles\.css\?v=\w+', first).group(0)).status_code == 200

    (landing / "styles.css").write_text("body{color:red}", encoding="utf-8")
    assert client.get("/").text != first
