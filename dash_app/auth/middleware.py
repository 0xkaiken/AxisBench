"""Authentication middleware protecting the ``/app/*`` surface (PR-26).

Resolution per request:

1. Auth disabled (local dev) → ``LOCAL_PRINCIPAL``, request proceeds.
2. Signed ``ms_session`` cookie → session store → ``Principal``.
3. No/invalid session → deterministic contract:
   - browser page GETs → ``303 /auth/login?return_to=<path>``;
   - non-page requests (``_dash-*`` posts, assets, websockets, XHR) →
     ``401 {"detail": "unauthenticated"}`` — never a login HTML redirect
     that a fetch would silently follow.

The resolved principal is stored on the ASGI scope *and* the request
ContextVar so it survives the Dash callback → thread → ``api_client`` hop.
"""

from __future__ import annotations

import json
import urllib.parse
from http.cookies import SimpleCookie

from backend.principal import (
    LOCAL_PRINCIPAL,
    PRINCIPAL_SCOPE_KEY,
    reset_request_auth,
    set_request_auth,
)
from dash_app.auth.config import AuthConfig
from dash_app.auth.session import (
    SESSION_COOKIE,
    SessionStore,
    sign_session_id,
    unsign_session_id,
)

_LOGIN = "/auth/login"


def _cookies_from_scope(scope: dict) -> dict[str, str]:
    cookies: dict[str, str] = {}
    for name, value in scope.get("headers") or []:
        if name.lower() == b"cookie":
            jar = SimpleCookie()
            try:
                jar.load(value.decode("latin-1"))
            except Exception:
                continue
            for key, morsel in jar.items():
                cookies[key] = morsel.value
    return cookies


def _is_app_path(path: str, prefix: str) -> bool:
    base = prefix.rstrip("/")
    return path == base or path.startswith(prefix)


def _wants_login_redirect(scope: dict) -> bool:
    """Page navigations redirect to login; programmatic calls get a 401."""
    if scope["type"] != "http" or scope.get("method") != "GET":
        return False
    path = scope.get("path", "")
    if "/_dash" in path or "/assets/" in path:
        return False
    return True


class MaterialScopeAuthMiddleware:
    """Pure-ASGI middleware guarding the mounted Dash application surface."""

    def __init__(
        self,
        app,
        *,
        config: AuthConfig,
        sessions: SessionStore,
        app_prefix: str = "/app/",
    ) -> None:
        self.app = app
        self.config = config
        self.sessions = sessions
        self.prefix = app_prefix

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        if not _is_app_path(path, self.prefix):
            await self.app(scope, receive, send)
            return

        if self.config.provider == "disabled":
            principal = LOCAL_PRINCIPAL
            renewed_sid = None
        else:
            cookies = _cookies_from_scope(scope)
            sid = unsign_session_id(
                cookies.get(SESSION_COOKIE), self.config.session_secret
            )
            principal, renewed = self.sessions.get(sid)
            renewed_sid = sid if renewed else None

        if principal is None:
            await self._reject(scope, receive, send)
            return

        scope[PRINCIPAL_SCOPE_KEY] = principal
        token = set_request_auth(principal, self.config.session_secret)
        try:
            if renewed_sid is None or scope["type"] != "http":
                await self.app(scope, receive, send)
            else:
                await self.app(scope, receive, self._send_with_renewal(send, renewed_sid))
        finally:
            reset_request_auth(token)

    def _send_with_renewal(self, send, sid: str):
        cookie_value = sign_session_id(sid, self.config.session_secret)
        parts = [
            f"{SESSION_COOKIE}={cookie_value}",
            "Path=/",
            "HttpOnly",
            "SameSite=Lax",
            f"Max-Age={self.config.session_ttl_seconds}",
        ]
        if self.config.cookie_secure:
            parts.append("Secure")
        set_cookie = "; ".join(parts).encode("latin-1")

        async def send_wrapper(message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers") or [])
                headers.append((b"set-cookie", set_cookie))
                message = {**message, "headers": headers}
            await send(message)

        return send_wrapper

    async def _reject(self, scope, receive, send) -> None:
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 4401})
            return
        if _wants_login_redirect(scope):
            target = scope.get("path", "/app/")
            query = scope.get("query_string") or b""
            if query:
                target = f"{target}?{query.decode('latin-1')}"
            location = f"{_LOGIN}?return_to={urllib.parse.quote(target, safe='')}"
            await send(
                {
                    "type": "http.response.start",
                    "status": 303,
                    "headers": [(b"location", location.encode("latin-1"))],
                }
            )
            await send({"type": "http.response.body", "body": b""})
            return
        body = json.dumps({"detail": "unauthenticated"}).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": 401,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
