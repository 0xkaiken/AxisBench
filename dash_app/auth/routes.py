"""``/auth/*`` endpoints (PR-26).

- ``GET  /auth/login``     — begin OAuth; sanitize ``return_to``, mint a signed
  state token (nonce + return_to + iat) and pin the nonce in a short-lived
  HttpOnly cookie (double-submit CSRF defense).
- ``GET  /auth/callback``  — verify state signature, expiry, and the nonce
  cookie; exchange the code via the provider seam; mint the MaterialScope
  session; redirect to ``return_to``.
- ``POST /auth/logout``    — revoke the server-side session and clear cookies.
- ``GET  /auth/me``        — current-user contract.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import posixpath
import time
import urllib.parse

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse

from backend.principal import Principal, principal_for_identity
from dash_app.auth.config import STATE_TTL_SECONDS, AuthConfig
from dash_app.auth.session import (
    SESSION_COOKIE,
    STATE_COOKIE,
    SessionStore,
    sign_session_id,
    unsign_session_id,
)

APP_HOME = "/app/"


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(data: str) -> bytes:
    pad = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + pad)


def _sign(value: str, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), value.encode("ascii"), hashlib.sha256).hexdigest()


def sanitize_return_to(value: str | None) -> str:
    """Allow only same-site relative paths under ``/app`` (plus ``/``).

    The raw value is percent-decoded and dot-segments normalized before the
    prefix check — browsers normalize ``..`` (including ``%2e`` variants) when
    following ``Location``, so checking the raw string would let
    ``/app/../auth/logout`` escape the ``/app`` confinement.
    """
    raw = str(value or "").strip()
    if not raw.startswith("/") or raw.startswith("//") or "\\" in raw:
        return APP_HOME
    decoded = urllib.parse.unquote(raw, errors="replace")
    if not decoded.isascii() or any(ord(c) < 0x20 or ord(c) == 0x7F for c in decoded):
        return APP_HOME
    path, _, query = decoded.partition("?")
    normalized = posixpath.normpath(path)
    if path.endswith("/") and normalized != "/":
        normalized += "/"
    if normalized == "/" or normalized == "/app" or normalized.startswith("/app/"):
        return f"{normalized}?{query}" if query else normalized
    return APP_HOME


def make_state_token(nonce: str, return_to: str, secret: str) -> str:
    body = _b64(
        json.dumps(
            {"nonce": nonce, "return_to": return_to, "iat": int(time.time())},
            separators=(",", ":"),
        ).encode("utf-8")
    )
    # Domain-separated: never interchangeable with session/principal tokens.
    return f"{body}.{_sign('state:' + body, secret)}"


def verify_state_token(
    token: str | None, secret: str, *, max_age: int = STATE_TTL_SECONDS
) -> dict | None:
    if not token or "." not in token or not token.isascii():
        return None
    body, _, signature = token.rpartition(".")
    try:
        expected = _sign(f"state:{body}", secret)
    except (UnicodeError, TypeError):
        return None
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        payload = json.loads(_unb64(body))
    except (ValueError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    iat = payload.get("iat")
    if not isinstance(iat, (int, float)) or abs(time.time() - float(iat)) > max_age:
        return None
    return payload


def _session_cookie_kwargs(config: AuthConfig) -> dict:
    return {
        "key": SESSION_COOKIE,
        "httponly": True,
        "secure": config.cookie_secure,
        "samesite": "lax",
        "path": "/",
        "max_age": config.session_ttl_seconds,
    }


def build_auth_router(
    config: AuthConfig, sessions: SessionStore, provider, user_store=None
) -> APIRouter:
    router = APIRouter()

    def _redirect_uri(request: Request) -> str:
        base = (config.base_url or str(request.base_url)).rstrip("/")
        return f"{base}/auth/callback"

    def _session_principal(request: Request) -> tuple[Principal | None, str | None]:
        sid = unsign_session_id(
            request.cookies.get(SESSION_COOKIE), config.session_secret
        )
        principal, _renewed = sessions.get(sid)
        return principal, sid

    @router.get("/auth/login", include_in_schema=False)
    async def login(
        request: Request, return_to: str = APP_HOME, login_hint: str | None = None
    ) -> RedirectResponse:
        from backend.principal import new_nonce

        rt = sanitize_return_to(return_to)
        nonce = new_nonce()
        state = make_state_token(nonce, rt, config.session_secret)
        url = provider.authorization_url(
            state=state, redirect_uri=_redirect_uri(request), login_hint=login_hint
        )
        response = RedirectResponse(url, status_code=303)
        response.set_cookie(
            STATE_COOKIE,
            nonce,
            httponly=True,
            secure=config.cookie_secure,
            samesite="lax",
            path="/auth",
            max_age=STATE_TTL_SECONDS,
        )
        return response

    @router.get("/auth/callback", include_in_schema=False)
    async def callback(
        request: Request,
        code: str | None = None,
        state: str | None = None,
        error: str | None = None,
    ):
        if error:
            return JSONResponse(
                {"detail": f"provider_error:{error}"}, status_code=400
            )
        payload = verify_state_token(state, config.session_secret)
        if payload is None or not code:
            return JSONResponse({"detail": "invalid_state"}, status_code=400)
        nonce_cookie = request.cookies.get(STATE_COOKIE)
        nonce = str(payload.get("nonce") or "")
        try:
            nonce_matches = bool(nonce_cookie) and hmac.compare_digest(
                nonce_cookie, nonce
            )
        except (TypeError, UnicodeError):
            nonce_matches = False
        if not nonce_matches or not nonce:
            return JSONResponse({"detail": "state_mismatch"}, status_code=400)

        identity = await provider.exchange_code(
            code=code, redirect_uri=_redirect_uri(request)
        )
        if identity is None:
            return JSONResponse({"detail": "code_exchange_failed"}, status_code=401)

        principal = principal_for_identity(
            identity.provider,
            identity.subject,
            email=identity.email,
            name=identity.name,
            picture=identity.picture,
            email_verified=identity.email_verified,
        )
        if user_store is not None:
            # Durable user record (PR-27): the derived user_id owns every
            # user-scoped resource. Best-effort — a storage hiccup must not
            # lock the user out; the id is deterministic either way.
            try:
                user_store.upsert_from_principal(principal)
            except Exception:  # noqa: BLE001
                import logging

                logging.getLogger(__name__).exception(
                    "Failed to persist user record for %s", principal.user_id
                )
        sid = sessions.create(principal)
        response = RedirectResponse(
            sanitize_return_to(payload.get("return_to")), status_code=303
        )
        response.set_cookie(
            value=sign_session_id(sid, config.session_secret),
            **_session_cookie_kwargs(config),
        )
        response.delete_cookie(STATE_COOKIE, path="/auth")
        return response

    # POST-only: with SameSite=Lax the session cookie rides along on top-level
    # cross-site GET navigations, so a GET logout would be a trivial CSRF.
    @router.post("/auth/logout", include_in_schema=False)
    async def logout(request: Request) -> RedirectResponse:
        sid = unsign_session_id(
            request.cookies.get(SESSION_COOKIE), config.session_secret
        )
        sessions.delete(sid)
        response = RedirectResponse("/", status_code=303)
        response.delete_cookie(SESSION_COOKIE, path="/")
        return response

    @router.get("/auth/me", include_in_schema=False)
    async def me(request: Request):
        principal, _sid = _session_principal(request)
        if principal is None:
            return JSONResponse({"detail": "unauthenticated"}, status_code=401)
        return JSONResponse(
            {"authenticated": True, "user": principal.public_dict()},
            headers={"Cache-Control": "no-store"},
        )

    return router
