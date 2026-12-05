# Authentication and deployment contract

AxisBench supports optional first-party Google OAuth authentication for self-hosted web deployments.
This document is the operator-facing contract: the supported production
topology, how to configure Google OAuth, how the session works,
what the reverse proxy must guarantee, and the production checklist.

## Supported production topology

Authenticated production mode supports **one stateful application replica**:

- A single `python -m dash_app.server` process on a single host.
- A genuinely durable filesystem/volume mounted at `MATERIALSCOPE_HOME`.
- A canonical HTTPS origin fixed by `MATERIALSCOPE_BASE_URL`.
- Google OAuth production credentials and a production session secret.

The architecture is deliberately process-local:

- `SessionStore` is **in-memory, per process**. Sessions do not survive a
  restart (users re-authenticate) and are invisible to any other replica.
- `materialscope_users.db`, `materialscope_settings.db`, and the preset
  SQLite database live under `MATERIALSCOPE_HOME`.
- Project workspaces and autosave journals live under `MATERIALSCOPE_HOME`
  (`journal/`, owner-scoped subdirectories).

Running more than one replica is **not supported**: sessions would split
per instance, and shared-filesystem active-active operation would race on
SQLite/journal files. Horizontally scaled or stateless deployment is
deferred future work — it requires moving sessions to a shared store and
user metadata/workspaces to shared backing services.

Production must acknowledge this contract explicitly:
`MATERIALSCOPE_DEPLOYMENT_TOPOLOGY=single-replica` is **required** when
`MATERIALSCOPE_ENV=production`. Any other value — or a missing value —
fails startup, because no other topology is implemented. As a second layer
of enforcement the server takes a non-blocking advisory lock on
`<MATERIALSCOPE_HOME>/.ms-instance.lock` for the process lifetime: a second
replica pointed at the same persistence root fails fast instead of racing
the stores. (Replicas sharing *no* filesystem cannot be detected this way —
the topology variable remains the operator's acknowledgment.)

### Ephemeral container platforms (such as Vercel) are not supported stateful targets

Serverless or ephemeral container runtimes provide **no durable local-disk contract**:
the container filesystem is ephemeral, so `/data/materialscope` inside the image is *not* a persistent volume.
Users, settings, presets, workspaces, and journals would be lost on every
redeploy/instance recycle.

This is enforced, not just documented: authenticated production startup
**fails** when the `VERCEL` environment variable is set, and the Dockerfile
deliberately does not bake `MATERIALSCOPE_HOME` into the image. The
`docker/start.sh` default applies only outside production, so an ephemeral
deploy cannot silently satisfy the explicit-configuration requirement with
ephemeral image storage.

To run authenticated production, deploy the container to a host or platform
that provides a real mounted volume at `MATERIALSCOPE_HOME` (for example a VM,
a container host with a persistent volume, or a platform with durable disk attachment).

## Route ownership

| Path | Owner |
| ---- | ----- |
| `/` | Public landing page (bundled in `landing/` or overridden via `MATERIALSCOPE_LANDING_DIR`; see `docs/landing-integration-contract.md`) |
| `/app/*` | Authenticated AxisBench Dash application |
| `/auth/*` | Authentication endpoints |
| `/landing/*` | Public static assets for the landing surface |
| API routes (`/workspace/*`, `/project/*`, `/api/*`, `/settings`, ...) | Data plane; service token and/or verified principal |

## Authentication endpoints

| Endpoint | Method | Purpose |
| -------- | ------ | ------- |
| `/auth/login` | GET | Begin OAuth. Optional `return_to` (validated, app-relative) and `login_hint` (mock provider only). |
| `/auth/callback` | GET | OAuth redirect target. Verifies signed `state`, expiry, and nonce cookie; mints the MaterialScope session; redirects to `return_to`. |
| `/auth/logout` | POST | Revokes the server-side session and clears the cookie; redirects to `/`. POST-only by design. |
| `/auth/me` | GET | Returns the verified identity for the current session (`Cache-Control: no-store`). |
| `/api/me` | GET | Backend view of the current principal (verified principal header or local principal). |

## Providers

`MATERIALSCOPE_AUTH_PROVIDER` selects the provider:

- `google` — real Google OIDC. Requires `GOOGLE_CLIENT_ID` and
  `GOOGLE_CLIENT_SECRET`.
- `mock` — deterministic test provider used by the browser E2E suite. The
  authorize URL returns straight to `/auth/callback` with an identity encoded
  in the code; `login_hint` chooses the subject (e.g. `alice`, `bob`).
  **Rejected at startup when `MATERIALSCOPE_ENV=production`.**
- `disabled` — no authentication; every request runs as the local principal
  (`u_local`). This preserves the historical single-user desktop/local
  behavior. Also rejected in production.

When `MATERIALSCOPE_AUTH_PROVIDER` is unset, the provider auto-detects:
`google` if both Google credentials are present, otherwise `disabled`.

## Google OAuth setup

1. In Google Cloud Console, create OAuth 2.0 credentials (Web application).
2. Authorized redirect URI: `{BASE_URL}/auth/callback` — e.g.
   `https://scope.example.com/auth/callback`. This must match exactly,
   including the scheme.
3. Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in the deployment
   environment.
4. Set `MATERIALSCOPE_BASE_URL` to the canonical public origin
   (`https://scope.example.com`). **Required in production**, and must be a
   bare `https://` origin (no path/query/credentials). In production the
   callback origin is *never* derived from the request `Host` header —
   Host-derived callbacks remain a non-production convenience only.

## MaterialScope session

Google's access token is **not** the application session. After a verified
callback, the server creates a first-party session:

- Cookie `ms_session` — `HttpOnly`, `SameSite=Lax`, `Secure` when
  `MATERIALSCOPE_COOKIE_SECURE` (default: on in production).
- HMAC-signed cookie value; the session record lives in a bounded
  **in-process** server-side store — logout genuinely revokes.
- TTL: `MATERIALSCOPE_SESSION_TTL_SECONDS` (default 28800 = 8h).
- Signing key: `MATERIALSCOPE_SESSION_SECRET` — **required in production**
  (≥32 chars) and shared by session cookies, OAuth `state`, and the internal
  principal token (each with HMAC domain separation).
- OAuth `state` is itself signed and expires after 600s; the nonce is
  carried in the short-lived `ms_oauth_state` cookie (`SameSite=Lax`).

Because the store is per-process, **every restart signs out all users** even
with a fixed secret, and **no multi-replica session sharing exists**. This
is the intended Phase 4 trade-off — a shared session store is future work.

When `MATERIALSCOPE_SESSION_SECRET` is unset outside production, an
ephemeral secret is generated (logged warning) — sessions do not survive
restart.

## Identity propagation (Dash → backend)

Browser requests carry only the session cookie. The Dash layer resolves the
session to a verified principal and forwards it to the co-located FastAPI
backend via the server-minted `X-MaterialScope-Principal` header (HMAC,
short-lived, derived `user_id`). The backend re-verifies the signature and
re-derives `user_id` from `(provider, subject)` — the header is never
trusted as an opaque claim.

`MATERIALSCOPE_API_TOKEN` / `X-TA-Token` remains a **service credential
only**: it gates the data plane but is never interpreted as end-user
identity; requests authenticated only by it resolve to `u_local`.
Browser-supplied user identifiers are never accepted.

## Persistence

User-owned state lives under `MATERIALSCOPE_HOME` (default `~/.materialscope`
in non-production):

- `materialscope_users.db` — durable user records keyed by
  `(provider, subject)`.
- `materialscope_settings.db` — versioned per-user settings (theme, locale).
- `analysis_presets.db` — per-owner preset rows.
- Project workspaces + autosave journals — `journal/` with owner-scoped
  subdirectories (`u_local` stays flat for backward compatibility).

**Deployment requirement:** in authenticated production mode
`MATERIALSCOPE_HOME` (or legacy `THERMOANALYZER_HOME`) must be set
**explicitly** and must resolve to an absolute, writable, durable mounted
volume. Startup fails if the variable is unset — the app never silently
falls back to `~/.materialscope` — if the root is relative or the
filesystem root, or if a write/read/delete probe fails. If
`MATERIALSCOPE_JOURNAL_DIR` is set it is probed the same way, so journals
cannot silently land on ephemeral storage. A directory created inside a
container image (e.g. a Dockerfile `mkdir`) is ephemeral image storage,
**not** a persistent volume; durability requires an external mount such as
a Docker `-v`, a Kubernetes PVC, or an attached platform disk.

## Reverse proxy / HTTPS assumptions

- Terminate TLS at the proxy; set `MATERIALSCOPE_ENV=production` and
  `MATERIALSCOPE_BASE_URL=https://<origin>`.
- The app emits `Secure` cookies and `Strict-Transport-Security` only when
  `cookie_secure` is on (default in production) — do not terminate TLS
  downstream of the app.
- Forward `Host` and `X-Forwarded-Proto` correctly; absolute-form request
  targets are normalized by the server middleware. (`MATERIALSCOPE_BASE_URL`
  is authoritative for OAuth origins in production regardless of `Host`.)
- Security headers on every response: `X-Content-Type-Options: nosniff`,
  `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`,
  `Cross-Origin-Opener-Policy: same-origin`,
  `X-Permitted-Cross-Domain-Policies: none`, plus HSTS when secure.

## Startup contract (production)

With `MATERIALSCOPE_ENV=production` startup **fails** when:

- `MATERIALSCOPE_AUTH_PROVIDER` is `mock` or `disabled`.
- `google` is selected without `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET`.
- `MATERIALSCOPE_SESSION_SECRET` is missing or shorter than 32 chars.
- `MATERIALSCOPE_SESSION_TTL_SECONDS` is not a positive integer.
- `MATERIALSCOPE_BASE_URL` is missing, malformed, not a bare origin, or
  not `https`.
- `MATERIALSCOPE_DEPLOYMENT_TOPOLOGY` is missing or anything other than
  `single-replica`.
- `MATERIALSCOPE_COOKIE_SECURE` is explicitly disabled — `Secure` cookies
  and HSTS are mandatory in production.
- `MATERIALSCOPE_HOME`/`THERMOANALYZER_HOME` is unset, the configured root
  fails the write/read/delete probe, or another replica already holds the
  instance lock on that root.
- The process is running on a known-ephemeral platform (`VERCEL` env set).
- The standalone backend (`python -m backend.main`) is invoked — it
  bypasses auth and the persistence contract entirely and refuses to start
  under a production marker.

## Production checklist

| Variable | Required | Notes |
| -------- | -------- | ----- |
| `MATERIALSCOPE_ENV=production` | yes | Enables the startup contract + secure defaults. |
| `MATERIALSCOPE_DEPLOYMENT_TOPOLOGY=single-replica` | yes | Explicit acknowledgment of the one-replica stateful contract. |
| `MATERIALSCOPE_SESSION_SECRET` | yes | ≥32 chars, random; signs sessions, OAuth state, principal tokens. |
| `GOOGLE_CLIENT_ID` | yes (google) | From Google Cloud OAuth client. |
| `GOOGLE_CLIENT_SECRET` | yes (google) | Keep in the platform secret store, never in the repo. |
| `MATERIALSCOPE_BASE_URL` | yes | Canonical `https://` origin; fixes the callback URL. |
| `MATERIALSCOPE_HOME` | yes | Explicit durable mounted-volume path for users/settings/presets/workspaces/journals. |
| `MATERIALSCOPE_JOURNAL_DIR` | optional | Journal override; probed for writability in production when set. |
| `MATERIALSCOPE_COOKIE_SECURE` | forced on | Always `Secure` in production; explicit `0`/`false` is a startup error. |
| `MATERIALSCOPE_API_TOKEN` | per deployment | Service credential for the data plane; not a user identity. |
| `MATERIALSCOPE_LANDING_DIR` | optional | Landing bundle drop-in (see landing contract doc). |
| `MATERIALSCOPE_ADMIN_EMAILS` | optional | Comma-separated addresses that may open the admin overview (`/app/admin`: users, activity metrics, AI spend, audit log). Only a provider-verified email matches; unset means no admins (`backend/admin.py`). |
| `MATERIALSCOPE_ADMIN_TITLE` | optional | Label shown next to an admin's name on the settings page; defaults to `Admin`. |

Multi-replica or stateless deployments need a shared
session store, shared user/settings/preset DB, and shared workspace/journal
storage before they can be supported.

## Testing without Google

The `mock` provider exercises the entire real flow — authorize redirect,
signed state, nonce cookie, session minting, `return_to` — with no network
access. The Playwright suite (`tests/e2e/`) runs the production server
entrypoint against it; `login_hint` selects deterministic users.
