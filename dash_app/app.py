"""Dash application factory for MaterialScope."""

from __future__ import annotations

import asyncio
import contextvars
import inspect

import dash
from dash.backends._fastapi import FastAPIRequestAdapter
from fastapi import FastAPI

from dash_app.components.recipe_check import register_recipe_check


class MaterialScopeDash(dash.Dash):
    def _execute_callback(self, func, args, outputs_list, g):
        """Keep synchronous work off the co-located API's event loop.

        Dash's native FastAPI HTTP dispatcher calls synchronous callbacks inline.
        Our callbacks use a synchronous HTTP client to that same server, so inline
        execution blocks the API until the client times out. Offload the complete
        callback wrapper (including serialization); to_thread preserves request
        and Dash ContextVars. Async callbacks, including Pages routing, stay on
        the event loop. This private Dash seam is covered by live dispatch tests.
        """
        invoke = super()._execute_callback(func, args, outputs_list, g)
        if not isinstance(self.server, FastAPI) or inspect.iscoroutinefunction(func):
            return invoke
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            # Non-HTTP dispatch (e.g. websockets) runs sync callbacks in a
            # plain executor that does not copy ContextVars. Capture the
            # dispatch-time context — the auth middleware holds the session
            # principal for the connection lifetime — so api_client calls
            # stay attributed to the authenticated user rather than
            # silently degrading to the local namespace.
            ctx = contextvars.copy_context()
            return lambda: ctx.run(invoke)

        async def invoke_in_thread():
            return await asyncio.to_thread(invoke)

        return invoke_in_thread


class _MountedRequestAdapter(FastAPIRequestAdapter):
    """Report the request path relative to the ``/app/`` mount.

    Dash's Pages meta tags (per-page ``og:title``/``twitter:title``) resolve the
    page from ``request.path``. The native FastAPI adapter returns the raw URL
    path, so under ``routes_pathname_prefix="/app/"`` deep links like
    ``/app/dsc`` never match the registered page path ``/dsc``. Stripping the
    mount prefix restores per-page metadata on deep links.
    """

    mount_prefix = "/"

    @property
    def path(self):
        path = super().path
        prefix = self.mount_prefix.rstrip("/")
        if prefix and path.startswith(prefix):
            return path[len(prefix):] or "/"
        return path


def create_dash_app(
    *,
    requests_pathname_prefix: str = "/app/",
    routes_pathname_prefix: str | None = None,
    server: FastAPI | None = None,
) -> dash.Dash:
    """Create and return the Dash application instance.

    ``server`` may be an existing FastAPI app so Dash registers its routes on
    that same ASGI app (Dash 4.2+ native FastAPI backend) instead of creating
    its own Flask server behind a WSGI bridge.

    Since PR-25 the application lives under ``/app/``: both prefixes must be
    set together — ``requests_pathname_prefix`` alone would only retarget the
    client-side URLs while the server routes stayed at ``/``.
    """
    # Unit tests may ``import dash_app.pages.*`` with a throwaway Dash app, which registers
    # pages under ``dash_app.pages.<name>``. The real app loads the same files via
    # ``pages_folder`` as ``pages.<name>``, which would duplicate routes — clear stale entries.
    import dash._pages as _dash_pages

    for _key in list(_dash_pages.PAGE_REGISTRY.keys()):
        if isinstance(_key, str) and _key.startswith("dash_app.pages."):
            del _dash_pages.PAGE_REGISTRY[_key]

    app = MaterialScopeDash(
        __name__,
        server=server if server is not None else True,
        use_pages=True,
        pages_folder="pages",
        suppress_callback_exceptions=True,
        requests_pathname_prefix=requests_pathname_prefix,
        routes_pathname_prefix=routes_pathname_prefix or requests_pathname_prefix,
        title="AxisBench",
        update_title="AxisBench ...",
        meta_tags=[{"name": "viewport", "content": "width=device-width, initial-scale=1"}],
    )

    if isinstance(app.backend.request_adapter, type) and issubclass(
        app.backend.request_adapter, FastAPIRequestAdapter
    ):
        app.backend.request_adapter = type(
            "_MountedRequestAdapter",
            (_MountedRequestAdapter,),
            {"mount_prefix": app.config.routes_pathname_prefix},
        )

    from dash_app.layout import build_layout, register_clientside_theme

    app.index_string = app.index_string.replace(
        "{%favicon%}",
        f'<link rel="icon" type="image/svg+xml" href="{app.get_asset_url("axisbench-icon.svg")}">'
        f'<link rel="preload" as="font" crossorigin href="{app.get_asset_url("fonts/HostGrotesk-Variable.woff2")}">'
        f'<link rel="preload" as="font" crossorigin href="{app.get_asset_url("fonts/Redaction-Bold.woff2")}">'
        f'<link rel="preload" as="image" fetchpriority="high" media="(min-width: 992px)" href="{app.get_asset_url("seam-side.png")}">',
    )
    app.layout = build_layout()
    register_clientside_theme(app)
    register_recipe_check(app)
    from dash_app.components.onboarding import register_onboarding_clientside

    register_onboarding_clientside(app)
    from dash_app.components.feedback import register_feedback_clientside

    register_feedback_clientside(app)
    return app
