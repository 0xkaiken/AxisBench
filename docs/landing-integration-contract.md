# Landing integration contract

AxisBench separates the public landing surface from the authenticated application so a
custom landing page can drop in without moving or rearchitecting the app.
The repository includes a bundled landing site in `landing/` by default.

## Path ownership

| Path | Owner | Contract |
| ---- | ----- | -------- |
| `/` | **Landing** | Public. Served from `MATERIALSCOPE_LANDING_DIR`, the bundled `landing/` directory, or the built-in minimal fallback (`dash_app/public_surface.py`). |
| `/landing/examples/{technique}.csv` | **Bundled landing only** | Public synthetic Run A for DSC, TGA, DTA, FTIR, Raman or XRD. `GET` and `HEAD`; never reads a project. Custom bundles own this path themselves. |
| `/landing/*` | **Landing assets** | Other public static files served from the active landing directory. |
| `/app/*` | **AxisBench app** | Dash application (all pages, callbacks, assets, deep links). Never part of the landing surface. |
| `/auth/*` | **Auth** | Login/callback/logout/me. The landing page links *into* these; it does not implement them. |
| API routes | **Backend** | Unchanged data plane. |

## CTA destinations

- **"Sign in" / "Log in" CTA** -> `GET /auth/login`
  (optionally `?return_to=<app-relative path>`).
- **"Open AxisBench" / "Launch app" CTA** -> `/app/`
  Unauthenticated visitors are deterministically redirected to
  `/auth/login?return_to=/app/` and returned after sign-in when auth is enabled.
- **"Open in AxisBench"** from a sample -> `/app/?example=TGA` (or another
  technique). `/app/compare?example=TGA` opens the A/B comparison. Both
  previews are read-only; the user must explicitly add a run to a project.

## Post-login redirect semantics

- `/auth/login` accepts `return_to` — a **same-origin, app-relative** path
  (e.g. `/app/xrd`). External URLs, protocol-relative URLs, and traversal
  are rejected; invalid values fall back to `/app/`.
- After a verified callback the user lands on `return_to` (default `/app/`).
- `GET /auth/me` returns the verified identity (`no-store`) — a landing page
  that wants an authenticated/unauthenticated CTA split can fetch it, but
  the plain `/app/` link already handles both cases safely.
- `POST /auth/logout` ends the session and redirects to `/` (the landing
  surface). Logout is POST-only.

## Static asset boundary

- Landing assets live under `MATERIALSCOPE_LANDING_DIR` (a directory or a
  deployed bundle path) and are served at `/landing/<file>`.
- The landing HTML references assets as `/landing/...` absolute paths so it
  works from `/` regardless of the app's asset pipeline.
- App assets remain under `/app/_dash-*` and `/app/assets/*` — the landing
  must not rely on them (no shared CSS/JS contract).

## How the landing replaces the placeholder

1. Put `index.html` (+ assets) into `MATERIALSCOPE_LANDING_DIR`.
2. Set the env var at deploy time. The server serves that `index.html` at
   `/` and the files under `/landing/` automatically — no routing or app
   changes.
3. If `MATERIALSCOPE_LANDING_DIR` is unset or empty, the bundled `landing/`
   directory is used. The built-in neutral placeholder links to `/app/`
   when the selected directory has no `index.html`.

The placeholder is deliberately minimal: `dash_app/public_surface.py`
returns a single static document linking to `/app/`. A landing bundle only
needs to provide `index.html`; everything else is optional assets.

## What the landing must NOT do

- No Dash internals, no `/_dash-*` endpoints, no app iframes required.
- No auth logic of its own — login/logout are owned by `/auth/*`.
- No cookies or session handling — `ms_session` is `HttpOnly` and opaque.
- No assumption that `/` shares the app's CSS/JS — it is a standalone
  document.

## Reference implementation in tests

`tests/test_app_routing.py::test_landing_drop_in_replaces_placeholder`
creates a temp `MATERIALSCOPE_LANDING_DIR`, serves a fixture `index.html`
at `/`, asserts `/landing/*.css` resolves, and asserts `/app/` is
untouched — the exact integration flow above.
