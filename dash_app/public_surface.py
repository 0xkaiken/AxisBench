"""Public web surface at the server root.

Route ownership contract:

- ``/`` serves the landing page (or a minimal neutral placeholder if no landing
  directory is present).
- ``/app/`` owns the AxisBench Dash application (all scientific pages,
  callbacks, assets, websocket dispatch).
- ``/auth/*`` is reserved for optional self-hosted authentication routes.

Landing integration seam: point ``MATERIALSCOPE_LANDING_DIR`` at a directory
containing ``index.html`` (plus its static assets) — ``/`` then serves that
file and the directory is mounted at ``/landing/`` for asset references.

``/<slug>`` for each of ``TECHNIQUE_PAGES`` serves that technique's public
page from ``landing/techniques/``.
"""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from starlette.staticfiles import StaticFiles

from core.example_runs import TECHNIQUES, example_run

LANDING_DIR_ENV = "MATERIALSCOPE_LANDING_DIR"
DEFAULT_LANDING_DIR = Path(__file__).resolve().parents[1] / "landing"
LANDING_ASSETS_PREFIX = "/landing"
# One public page per technique. Each slug is served at ``/<slug>`` from
# ``landing/techniques/<slug>.html``. Keep in sync with ``_PUBLIC_API_PATHS``
# in ``backend/app.py`` and with ``landing/sitemap.xml``.
TECHNIQUE_PAGES = (
    "xrd-phase-identification",
    "ftir-spectrum-analysis",
    "raman-spectrum-analysis",
    "dsc-analysis",
    "tga-analysis",
)

_PLACEHOLDER_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AxisBench</title>
</head>
<body>
<main>
<h1>AxisBench</h1>
<p>Open-source workbench for reproducible materials characterization.</p>
<p><a href="/app/">Open AxisBench</a></p>
</main>
</body>
</html>
"""


_ASSET_REF = re.compile(re.escape(LANDING_ASSETS_PREFIX) + r'/([\w./-]+\.(?:css|js))(?=")')


def with_asset_versions(html: str, root: Path) -> str:
    """Append ``?v=<content hash>`` to the landing's CSS/JS references."""

    def _versioned(match: re.Match[str]) -> str:
        path = root / match.group(1)
        try:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
        except OSError:
            return match.group(0)
        return f"{match.group(0)}?v={digest}"

    return _ASSET_REF.sub(_versioned, html)


def _landing_root() -> Path:
    override = str(os.environ.get(LANDING_DIR_ENV, "") or "").strip()
    return Path(override) if override else DEFAULT_LANDING_DIR


def _register_root_file(app: FastAPI, path: Path, media_type: str) -> None:
    @app.api_route(f"/{path.name}", methods=["GET", "HEAD"], include_in_schema=False)
    def root_file() -> FileResponse:
        if not path.is_file():
            raise HTTPException(status_code=404)
        return FileResponse(path, media_type=media_type)


def _document(app: FastAPI, page: Path, root: Path) -> HTMLResponse:
    html = with_asset_versions(page.read_text(encoding="utf-8"), root)
    if root == DEFAULT_LANDING_DIR and not getattr(getattr(app.state, "auth_config", None), "auth_enabled", False):
        html = html.replace('<body>', '<body data-local>', 1)
    return HTMLResponse(html)


def _register_page(app: FastAPI, slug: str, root: Path) -> None:
    page = root / "techniques" / f"{slug}.html"

    @app.api_route(f"/{slug}", methods=["GET", "HEAD"], include_in_schema=False)
    def technique_page() -> HTMLResponse:
        if not page.is_file():
            raise HTTPException(status_code=404)
        return _document(app, page, root)


def _example_csv(technique: str) -> Response:
    if technique.upper() not in TECHNIQUES:
        raise HTTPException(status_code=404)
    sample = example_run(technique.upper())
    return Response(
        sample.csv,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{sample.filename}"'},
    )


def register_public_surface(app: FastAPI, *, app_prefix: str = "/app/") -> None:
    """Register ``/`` (public) and the ``/app`` convenience redirect.

    Must run before the Dash page catch-all is registered so the literal
    routes win route matching.
    """
    landing_root = _landing_root()
    landing_index = landing_root / "index.html"
    if landing_root == DEFAULT_LANDING_DIR:
        # Only the bundled landing owns these files. A custom static bundle
        # still receives every request under /landing/.
        app.add_api_route(
            "/landing/examples/{technique}.csv", _example_csv, methods=["GET", "HEAD"], include_in_schema=False
        )
    if landing_root.is_dir():
        app.mount(
            LANDING_ASSETS_PREFIX,
            StaticFiles(directory=str(landing_root)),
            name="landing_assets",
        )

    # HEAD too: link checkers and uptime monitors probe pages with it.
    @app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    def public_root() -> HTMLResponse:
        if landing_index.is_file():
            return _document(app, landing_index, landing_root)
        return HTMLResponse(_PLACEHOLDER_HTML)

    for name, media_type in (("robots.txt", "text/plain"), ("sitemap.xml", "application/xml")):
        _register_root_file(app, landing_root / name, media_type)

    for slug in TECHNIQUE_PAGES:
        _register_page(app, slug, landing_root)

    @app.get("/app", include_in_schema=False)
    def app_root_redirect() -> RedirectResponse:
        return RedirectResponse(url=app_prefix, status_code=308)
