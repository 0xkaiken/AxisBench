"""OAuth provider seam (PR-26).

``GoogleOAuthProvider`` performs the standard OIDC authorization-code flow:
authorize redirect -> code exchange -> ``userinfo`` lookup. Provider tokens are
used only inside ``exchange_code`` and never persisted or sent to the browser.

``MockOAuthProvider`` is the deterministic test/dev seam: it short-circuits
straight back to ``/auth/callback`` with an identity encoded in the code, so
tests and browser E2E exercise the *entire* real flow (state, nonce cookie,
session minting, redirects) without any Google network access.
"""

from __future__ import annotations

import urllib.parse
from dataclasses import dataclass

import httpx


@dataclass(frozen=True)
class ProviderIdentity:
    provider: str
    subject: str
    email: str | None = None
    name: str | None = None
    picture: str | None = None
    email_verified: bool = False


class OAuthProvider:
    def authorization_url(
        self, *, state: str, redirect_uri: str, login_hint: str | None = None
    ) -> str:
        raise NotImplementedError

    async def exchange_code(
        self, *, code: str, redirect_uri: str
    ) -> ProviderIdentity | None:
        raise NotImplementedError


class GoogleOAuthProvider(OAuthProvider):
    AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
    TOKEN_URL = "https://oauth2.googleapis.com/token"
    USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
    SCOPES = "openid email profile"

    def __init__(
        self,
        client_id: str,
        client_secret: str,
        *,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._client = http_client

    def authorization_url(
        self, *, state: str, redirect_uri: str, login_hint: str | None = None
    ) -> str:
        params = {
            "client_id": self._client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": self.SCOPES,
            "state": state,
            "access_type": "online",
        }
        if login_hint:
            params["login_hint"] = login_hint
        return f"{self.AUTHORIZE_URL}?{urllib.parse.urlencode(params)}"

    async def exchange_code(
        self, *, code: str, redirect_uri: str
    ) -> ProviderIdentity | None:
        async def _exchange(client: httpx.AsyncClient) -> ProviderIdentity | None:
            token_resp = await client.post(
                self.TOKEN_URL,
                data={
                    "code": code,
                    "client_id": self._client_id,
                    "client_secret": self._client_secret,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            if token_resp.status_code != 200:
                return None
            try:
                access_token = token_resp.json().get("access_token")
            except ValueError:
                return None
            if not access_token:
                return None
            info_resp = await client.get(
                self.USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if info_resp.status_code != 200:
                return None
            try:
                info = info_resp.json()
            except ValueError:
                return None
            subject = str(info.get("sub") or "").strip()
            if not subject:
                return None
            return ProviderIdentity(
                provider="google",
                subject=subject,
                email=info.get("email"),
                name=info.get("name"),
                picture=info.get("picture"),
                email_verified=bool(info.get("email_verified")),
            )

        if self._client is not None:
            return await _exchange(self._client)
        async with httpx.AsyncClient(timeout=15.0) as client:
            return await _exchange(client)


class MockOAuthProvider(OAuthProvider):
    """Deterministic provider for tests/E2E — no external network calls.

    ``authorization_url`` redirects straight back to ``/auth/callback`` with a
    synthetic code. ``exchange_code`` maps ``mock:<subject>:<email>:<name>``
    codes to identities; anything else resolves to a fixed default identity.
    """

    def authorization_url(
        self, *, state: str, redirect_uri: str, login_hint: str | None = None
    ) -> str:
        hint = (login_hint or "user").strip() or "user"
        # A hint that is an address signs in as that address (local testing of
        # email-based rules such as MATERIALSCOPE_ADMIN_EMAILS).
        subject, _, domain = hint.partition("@")
        email = hint if domain else f"{subject}@example.test"
        code = f"mock:{subject}:{email}:{subject.title()}"
        query = urllib.parse.urlencode({"code": code, "state": state})
        return f"{redirect_uri}?{query}"

    async def exchange_code(
        self, *, code: str, redirect_uri: str
    ) -> ProviderIdentity | None:
        parts = code.split(":", 3)
        if len(parts) == 4 and parts[0] == "mock":
            _, subject, email, name = parts
            if not subject:
                return None
            return ProviderIdentity(
                provider="mock",
                subject=subject,
                email=email or None,
                name=name or subject,
                email_verified=True,
            )
        if code == "mock":
            return ProviderIdentity(
                provider="mock",
                subject="user",
                email="user@example.test",
                name="Test User",
                email_verified=True,
            )
        return None


def build_provider(config) -> OAuthProvider | None:
    """Select the provider from an ``AuthConfig``; ``None`` when disabled."""
    if config.provider == "google":
        return GoogleOAuthProvider(
            config.google_client_id or "", config.google_client_secret or ""
        )
    if config.provider == "mock":
        return MockOAuthProvider()
    return None
