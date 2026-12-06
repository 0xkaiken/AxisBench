"""Server-root routes for the local AxisBench workbench.

AxisBench runs as a local-only dashboard: there is no public landing page.

- ``/`` and ``/app`` redirect to the Dash application.
- ``/app/`` owns the AxisBench Dash application (all scientific pages,
  callbacks, assets, websocket dispatch).
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import RedirectResponse


def register_public_surface(app: FastAPI, *, app_prefix: str = "/app/") -> None:
    """Send the server root straight to the dashboard.

    Must run before the Dash page catch-all is registered so the literal
    routes win route matching.
    """

    @app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    def root_redirect() -> RedirectResponse:
        return RedirectResponse(url=app_prefix, status_code=307)

    @app.get("/app", include_in_schema=False)
    def app_root_redirect() -> RedirectResponse:
        return RedirectResponse(url=app_prefix, status_code=308)
