"""URL helpers for the mounted MaterialScope application surface (PR-25).

The Dash app is mounted under ``requests_pathname_prefix="/app/"`` so the
server root ``/`` stays reserved for the public/landing surface and ``/auth/*``
for authentication. Components that emit URLs (nav links) must go through
``app_href``; callbacks that inspect ``dcc.Location.pathname`` must normalize
through ``page_pathname`` — both are prefix-aware so they keep working if the
mount prefix ever changes.
"""

from __future__ import annotations

import dash

DEFAULT_APP_PREFIX = "/app/"


def _app() -> dash.Dash | None:
    try:
        return dash.get_app()
    except Exception:
        return None


def app_url_prefix() -> str:
    """Return the active app's ``requests_pathname_prefix`` (trailing slash)."""
    app = _app()
    prefix = getattr(getattr(app, "config", None), "requests_pathname_prefix", None)
    if not prefix:
        return "/"
    return prefix if prefix.endswith("/") else f"{prefix}/"


def app_href(path: str) -> str:
    """Map a page-relative path (``"/dsc"``) to its mounted URL (``"/app/dsc"``)."""
    prefix = app_url_prefix()
    suffix = "/" + str(path or "").lstrip("/")
    if prefix == "/":
        return suffix
    return prefix.rstrip("/") + suffix


def page_pathname(pathname: str | None) -> str | None:
    """Normalize a ``dcc.Location`` pathname to a page-relative path.

    ``"/app/kinetics"`` → ``"/kinetics"`` under the ``/app/`` prefix. Pathnames
    outside the prefix (or under a default ``/`` prefix) pass through unchanged
    so direct unit calls with page paths keep working.
    """
    if pathname is None:
        return None
    raw = str(pathname)
    if not raw:
        return "/"
    app = _app()
    stripped = None
    if app is not None:
        try:
            stripped = app.strip_relative_path(raw)
        except Exception:
            stripped = None
    if stripped is None:
        return raw
    return "/" + stripped.lstrip("/")
