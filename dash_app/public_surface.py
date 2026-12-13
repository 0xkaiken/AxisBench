"""Server-root routes for the local AxisBench workbench.

AxisBench runs as a local-only dashboard: there is no public landing page.

- ``/`` and ``/app`` redirect to the Dash application.
- ``/app/`` owns the AxisBench Dash application (all scientific pages,
  callbacks, assets, websocket dispatch).
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse, Response

from core.example_runs import TECHNIQUES, example_run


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

    @app.api_route(f"{app_prefix}examples/{{technique}}.csv", methods=["GET", "HEAD"], include_in_schema=False)
    def example_csv(technique: str) -> Response:
        """Serve the same synthetic run A used by Import and Compare."""
        if technique.upper() not in TECHNIQUES:
            raise HTTPException(status_code=404)
        sample = example_run(technique.upper())
        return Response(
            sample.csv,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{sample.filename}"'},
        )
