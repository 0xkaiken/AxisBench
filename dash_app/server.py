"""Combined FastAPI + Dash server entrypoint.

Run with: python -m dash_app.server
"""

from __future__ import annotations

import argparse
import inspect
import os
from pathlib import Path
from urllib.parse import unquote, urlsplit

import uvicorn
from dotenv import load_dotenv
from fastapi import Request, Response
from starlette.middleware.gzip import GZipMiddleware

REPO_ROOT = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run MaterialScope (Dash + FastAPI).")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8050)
    parser.add_argument("--token", default="")
    return parser.parse_args()


class _AbsoluteFormTargetMiddleware:
    """Translate absolute-form request targets to origin-form (RFC 9110 7.2).

    The deployment contract pins uvicorn's ``http="h11"`` parser because
    proxy-fronted runtimes (Vercel's container service) send request shapes
    such as ``POST https://<host>/_dash-update-component`` that httptools
    rejects with a parser-level ``400 Invalid HTTP request received.``. h11
    accepts those targets, but uvicorn forwards the full absolute URL as the
    ASGI ``path``, where it can never match a concrete route — callback POSTs
    fell through to Dash's GET-only index catch-all. RFC 9110 requires a
    server to translate absolute-form targets to origin-form; this middleware
    performs that translation and leaves origin-form targets untouched.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and b"://" in (scope.get("raw_path") or b""):
            target = scope["raw_path"].decode("ascii", "replace")
            parts = urlsplit(target)
            origin_path = parts.path or "/"
            scope["raw_path"] = origin_path.encode("ascii")
            scope["path"] = unquote(origin_path)
            if parts.query:
                scope["query_string"] = parts.query.encode("ascii")
        await self.app(scope, receive, send)


class _WebAssetGZip(GZipMiddleware):
    """Compress the public landing and Dash bundles, not workspace data or downloads."""

    def __init__(self, app, *, app_prefix: str):
        super().__init__(app, minimum_size=1024, compresslevel=4)
        self.static_prefixes = ("/landing/", f"{app_prefix}assets/", f"{app_prefix}_dash-component-suites/")
        self.documents = {"/", f"{app_prefix}_dash-dependencies"}

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if (
            scope["type"] == "http" and scope["method"] == "GET"
            and (
                path in self.documents
                or (path.startswith(self.static_prefixes) and path.endswith((".js", ".css", ".svg")))
                or (path.startswith("/landing/examples/") and path.endswith(".csv"))
            )
            and not any(name == b"range" for name, _ in scope["headers"])
        ):
            return await super().__call__(scope, receive, send)
        return await self.app(scope, receive, send)


class _SecurityHeadersMiddleware:
    """Baseline security headers on every response (PR-29).

    Deliberately modest — no CSP (Dash's inline bootstrap/eval patterns make
    a strict policy a separate, riskier change). ``Strict-Transport-Security``
    is only emitted when the deployment is HTTPS-first (``cookie_secure``),
    matching the production cookie contract.
    """

    def __init__(self, app, *, hsts: bool = False):
        self.app = app
        self.hsts = hsts

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers") or [])
                present = {k.lower() for k, _ in headers}
                baseline = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"cross-origin-opener-policy", b"same-origin"),
                    (b"x-permitted-cross-domain-policies", b"none"),
                ]
                if self.hsts:
                    baseline.append(
                        (b"strict-transport-security", b"max-age=31536000; includeSubDomains")
                    )
                for name, value in baseline:
                    if name not in present:
                        headers.append((name, value))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)


def _register_dash_catchall(dash_app) -> None:
    """Register Dash's client-side-routing catch-all, scoped to the app prefix.

    Dash's FastAPI backend wires its ``{path:path}`` index catch-all only from
    ASGI lifespan (via ``DashMiddleware``), so deep links (``/app/dsc``,
    ``/app/tga``, ...) would 404 until a lifespan-aware server has started —
    and would never resolve under plain TestClient usage.

    Since PR-25 the catch-all must be scoped to ``routes_pathname_prefix``
    (``/app/{path:path}``): the stock global ``{path:path}`` would swallow
    the public ``/`` surface and the reserved ``/auth/*`` namespace. The
    scoped implementation mirrors Dash's own (it sets the per-request
    ContextVar around ``dash_app.index()``) and replaces the backend's
    ``_setup_catchall`` so the later lifespan call re-registers the same
    scoped route — a duplicate that never wins route matching, exactly as
    before.
    """
    backend = dash_app.backend
    if not callable(getattr(backend, "_setup_catchall", None)):
        raise RuntimeError(
            "The installed Dash FastAPI backend does not expose "
            "_setup_catchall; page deep links would not resolve. "
            "Check the dash[fastapi] version contract (>=4.2,<5)."
        )
    prefix = dash_app.config.routes_pathname_prefix

    def _setup_scoped_catchall() -> None:
        from dash.backends._fastapi import reset_current_request, set_current_request

        async def catchall(request: Request) -> Response:
            token = set_current_request(request)
            try:
                # Deep links bypass DashMiddleware. Its setup AND Pages router
                # hooks must run before index() emits the clientside functions.
                for hook in backend._before_request_funcs:  # noqa: SLF001
                    result = hook()
                    if inspect.isawaitable(result):
                        await result
                return Response(content=dash_app.index(), media_type="text/html")
            finally:
                reset_current_request(token)

        backend.add_url_rule(f"{prefix}{{path:path}}", catchall, methods=["GET"])

    backend._setup_catchall = _setup_scoped_catchall  # noqa: SLF001
    backend._setup_catchall()  # noqa: SLF001


def create_combined_app(
    *, api_token: str | None = None, auth_config=None
):
    """Create the MaterialScope FastAPI app with the native Dash FastAPI backend.

    One ASGI app serves both the REST API and the Dash UI: Dash (4.2+) registers
    its routes directly on the existing FastAPI instance, so no WSGI bridge is
    involved anywhere in the request path.
    """
    if api_token:
        # Explicit server token is authoritative: synchronize the co-located
        # Dash client's outbound token to the same value (explicit wins over
        # any stale MATERIALSCOPE_API_TOKEN). Server auth itself is still
        # controlled only by api_token; the env var is never read as auth.
        os.environ["MATERIALSCOPE_API_TOKEN"] = api_token
    from backend.app import create_app as create_backend
    from dash_app.app import create_dash_app
    from dash_app.public_surface import register_public_surface

    from dash_app.auth.config import load_auth_config, validate_runtime_auth_config
    from dash_app.auth.middleware import MaterialScopeAuthMiddleware
    from dash_app.auth.providers import build_provider
    from dash_app.auth.routes import build_auth_router
    from dash_app.auth.session import SessionStore

    auth = auth_config or load_auth_config()
    # Defense in depth: enforce the production deployment contract even for
    # directly-constructed configs that bypassed load_auth_config.
    validate_runtime_auth_config(auth)
    if auth.production and auth.auth_enabled:
        # Stateful production mode: user records, settings, presets,
        # workspaces, and journals all resolve to local storage, so an
        # explicitly configured, writable durable root is mandatory — never
        # the ~/.materialscope fallback or ephemeral image storage.
        from backend.persistence import require_durable_storage_root

        require_durable_storage_root()
    sessions = SessionStore(auth.session_ttl_seconds)
    provider = build_provider(auth)
    users = None
    if provider is not None:
        from backend.users import UserStore

        users = UserStore()

    api = create_backend(
        api_token=api_token,
        session_secret=auth.session_secret,
        # When web auth is enabled the data plane must not stay open: API
        # routes then require a verified user principal or the service token.
        principal_required=auth.auth_enabled,
    )
    dash_app = create_dash_app(server=api)
    register_public_surface(
        api, app_prefix=dash_app.config.routes_pathname_prefix
    )
    if provider is not None:
        api.include_router(build_auth_router(auth, sessions, provider, users))
    _register_dash_catchall(dash_app)
    api.state.dash_app = dash_app
    api.state.auth_config = auth
    api.state.session_store = sessions
    api.state.auth_provider = provider
    api.state.user_store = users
    api.add_middleware(_WebAssetGZip, app_prefix=dash_app.config.routes_pathname_prefix)
    # Guards /app/* (session cookie -> request-scoped principal).
    api.add_middleware(
        MaterialScopeAuthMiddleware,
        config=auth,
        sessions=sessions,
        app_prefix=dash_app.config.routes_pathname_prefix,
    )
    # Baseline security headers on every response; HSTS only in HTTPS-first
    # deployments (cookie_secure implies a TLS-terminating proxy in front).
    api.add_middleware(_SecurityHeadersMiddleware, hsts=auth.cookie_secure)
    # Registered last so it is the outermost middleware: proxy-shaped targets
    # are normalized before Dash's middleware and FastAPI's router see them.
    api.add_middleware(_AbsoluteFormTargetMiddleware)
    return api


def main() -> None:
    load_dotenv(dotenv_path=REPO_ROOT / ".env", override=False)
    args = parse_args()

    from core.library_combined_bootstrap import (
        apply_combined_dash_server_library_env,
        sanitize_library_path_env_vars,
    )

    for line in sanitize_library_path_env_vars():
        print(line, flush=True)
    for line in apply_combined_dash_server_library_env(listen_host=args.host, listen_port=args.port):
        print(line, flush=True)
    # This entrypoint always serves Dash and the API in one process. Override
    # inherited values so callbacks cannot target a stale port from an earlier
    # desktop/backend launch and silently turn API failures into no-op 200s.
    os.environ["MATERIALSCOPE_API_URL"] = f"http://127.0.0.1:{args.port}"
    if args.token:
        os.environ["MATERIALSCOPE_API_TOKEN"] = args.token

    app = create_combined_app(api_token=args.token or None)
    print(f"MaterialScope (Dash) starting on http://{args.host}:{args.port}", flush=True)
    from backend.app import non_loopback_bind_warning

    warning = non_loopback_bind_warning(host=args.host, api_token=args.token or None)
    if warning:
        print(warning, flush=True)
    # proxy_headers=False: do not trust X-Forwarded-* from arbitrary direct
    # clients — production OAuth origins come from MATERIALSCOPE_BASE_URL,
    # never from forwarded headers.
    uvicorn.run(
        app,
        host=args.host,
        port=args.port,
        log_level="info",
        http="h11",
        proxy_headers=False,
    )


if __name__ == "__main__":
    main()
