"""Combined FastAPI + Dash server entrypoint.

Run with: python -m dash_app.server
"""

from __future__ import annotations

import argparse
import inspect
import ipaddress
import os
import secrets
from pathlib import Path
from urllib.parse import unquote, urlsplit

import uvicorn
from dotenv import load_dotenv
from fastapi import Request, Response
from starlette.middleware.gzip import GZipMiddleware

REPO_ROOT = Path(__file__).resolve().parents[1]


def _is_loopback_host(host: str) -> bool:
    label = (host or "").strip().strip("[]")
    if label.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(label).is_loopback
    except ValueError:
        return False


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


class _LocalPrincipalMiddleware:
    """Every request acts as the single local user (there is no login)."""

    def __init__(self, app, *, signing_secret: str):
        self.app = app
        self.signing_secret = signing_secret

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        from backend.principal import (
            LOCAL_PRINCIPAL,
            PRINCIPAL_SCOPE_KEY,
            reset_request_auth,
            set_request_auth,
        )

        scope[PRINCIPAL_SCOPE_KEY] = LOCAL_PRINCIPAL
        token = set_request_auth(LOCAL_PRINCIPAL, self.signing_secret)
        try:
            await self.app(scope, receive, send)
        finally:
            reset_request_auth(token)


class _WebAssetGZip(GZipMiddleware):
    """Compress Dash bundles and teaching samples, not private workspace data."""

    def __init__(self, app, *, app_prefix: str):
        super().__init__(app, minimum_size=1024, compresslevel=4)
        self.static_prefixes = (f"{app_prefix}assets/", f"{app_prefix}_dash-component-suites/")
        self.samples = f"{app_prefix}examples/"
        self.dependencies = f"{app_prefix}_dash-dependencies"

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if (
            scope["type"] == "http" and scope["method"] == "GET"
            and (
                path == self.dependencies
                or (path.startswith(self.static_prefixes) and path.endswith((".js", ".css", ".svg")))
                or (path.startswith(self.samples) and path.endswith(".csv"))
            )
            and not any(name == b"range" for name, _ in scope["headers"])
        ):
            return await super().__call__(scope, receive, send)
        return await self.app(scope, receive, send)


class _SecurityHeadersMiddleware:
    """Baseline security headers on every response (PR-29).

    Deliberately modest — no CSP (Dash's inline bootstrap/eval patterns make
    a strict policy a separate, riskier change).
    """

    def __init__(self, app):
        self.app = app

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
    the server-root ``/`` redirect. The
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


def create_combined_app(*, api_token: str | None = None):
    """Create the MaterialScope FastAPI app with the native Dash FastAPI backend.

    One ASGI app serves both the REST API and the Dash UI: Dash (4.2+) registers
    its routes directly on the existing FastAPI instance, so no WSGI bridge is
    involved anywhere in the request path. There is no login: every request
    acts as the single local user.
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

    # Signs the co-located Dash -> backend principal header for this process.
    signing_secret = secrets.token_urlsafe(32)
    api = create_backend(api_token=api_token, session_secret=signing_secret)
    dash_app = create_dash_app(server=api)
    register_public_surface(
        api, app_prefix=dash_app.config.routes_pathname_prefix
    )
    _register_dash_catchall(dash_app)
    api.state.dash_app = dash_app
    api.add_middleware(_WebAssetGZip, app_prefix=dash_app.config.routes_pathname_prefix)
    api.add_middleware(_LocalPrincipalMiddleware, signing_secret=signing_secret)
    api.add_middleware(_SecurityHeadersMiddleware)
    # Registered last so it is the outermost middleware: proxy-shaped targets
    # are normalized before Dash's middleware and FastAPI's router see them.
    api.add_middleware(_AbsoluteFormTargetMiddleware)
    return api


def main() -> None:
    load_dotenv(dotenv_path=REPO_ROOT / ".env", override=False)
    args = parse_args()
    # There is no login: every visitor acts as the local user, so the
    # dashboard must never listen beyond this machine.
    if not _is_loopback_host(args.host):
        raise SystemExit(
            f"AxisBench is local-only; --host must be a loopback address (got {args.host!r})."
        )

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
    # proxy_headers=False: do not trust X-Forwarded-* from arbitrary direct
    # clients.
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
