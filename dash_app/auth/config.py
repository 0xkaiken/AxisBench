"""Auth configuration resolved from environment (PR-26).

Providers:

- ``google``   — real Google OIDC (requires ``GOOGLE_CLIENT_ID``/``SECRET``).
- ``mock``     — deterministic test provider seam; no Google network access.
- ``disabled`` — local development: every request runs as ``LOCAL_PRINCIPAL``.

Resolution: ``MATERIALSCOPE_AUTH_PROVIDER`` selects explicitly; when unset the
provider auto-detects to ``google`` if both Google credentials are present,
else ``disabled`` (preserves the existing local open-by-default behavior).

Production hardening: with ``MATERIALSCOPE_ENV=production``, a missing session
secret, missing Google credentials, a missing/invalid ``MATERIALSCOPE_BASE_URL``,
or an undeclared deployment topology is a startup error, not a silent
fallback. Outside production an ephemeral secret is generated with a warning
so local/test runs stay frictionless.

Deployment topology: Phase 4 supports exactly one stateful application
replica (``MATERIALSCOPE_DEPLOYMENT_TOPOLOGY=single-replica``). Sessions live
in an in-process store and user-owned state resolves to local storage under
``MATERIALSCOPE_HOME`` — nothing is shared between processes, so running more
than one replica would split sessions and data per instance. Production must
set the topology variable explicitly so operators acknowledge the contract;
any other value fails startup because no other topology is implemented.
"""

from __future__ import annotations

import logging
import os
import secrets
from dataclasses import dataclass
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)

PROVIDERS = ("google", "mock", "disabled")

ENV_PROVIDER = "MATERIALSCOPE_AUTH_PROVIDER"
ENV_SESSION_SECRET = "MATERIALSCOPE_SESSION_SECRET"
ENV_SESSION_TTL = "MATERIALSCOPE_SESSION_TTL_SECONDS"
ENV_COOKIE_SECURE = "MATERIALSCOPE_COOKIE_SECURE"
ENV_ENVIRONMENT = "MATERIALSCOPE_ENV"
ENV_BASE_URL = "MATERIALSCOPE_BASE_URL"
ENV_DEPLOYMENT_TOPOLOGY = "MATERIALSCOPE_DEPLOYMENT_TOPOLOGY"
ENV_GOOGLE_ID = "GOOGLE_CLIENT_ID"
ENV_GOOGLE_SECRET = "GOOGLE_CLIENT_SECRET"

SUPPORTED_TOPOLOGY = "single-replica"

DEFAULT_SESSION_TTL = 8 * 3600
STATE_TTL_SECONDS = 600


@dataclass(frozen=True)
class AuthConfig:
    provider: str
    session_secret: str
    session_ttl_seconds: int = DEFAULT_SESSION_TTL
    cookie_secure: bool = False
    base_url: str | None = None
    deployment_topology: str = SUPPORTED_TOPOLOGY
    google_client_id: str | None = None
    google_client_secret: str | None = None
    production: bool = False
    ephemeral_secret: bool = False

    @property
    def auth_enabled(self) -> bool:
        return self.provider != "disabled"


def _env(name: str) -> str:
    return str(os.environ.get(name) or "").strip()


def _canonical_base_url(raw: str | None, *, production: bool) -> str | None:
    """Validate and normalize the public origin used for OAuth callback URIs.

    Returns ``None`` only outside production when unset. Any configured value
    must be a bare ``http(s)://host[:port]`` origin — no path, query,
    fragment, or credentials. Production additionally requires ``https``:
    the OAuth callback origin must be canonical and TLS, never derived from
    an arbitrary request ``Host`` header.
    """
    if not raw:
        if production:
            raise RuntimeError(
                f"{ENV_BASE_URL} is required in production: the OAuth callback "
                "origin must be the canonical https:// origin, never derived "
                "from a request Host header."
            )
        return None
    if any(ch.isspace() for ch in raw):
        raise RuntimeError(
            f"{ENV_BASE_URL} is not a valid URL: {raw!r}"
        )
    try:
        parts = urlsplit(raw)
        hostname = parts.hostname
        port = parts.port
    except ValueError as exc:
        raise RuntimeError(
            f"{ENV_BASE_URL} is not a valid URL: {raw!r}"
        ) from exc
    if parts.scheme not in {"http", "https"} or not hostname:
        raise RuntimeError(
            f"{ENV_BASE_URL} must be an http(s) origin like "
            f"https://scope.example.com (got {raw!r})"
        )
    if production and parts.scheme != "https":
        raise RuntimeError(
            f"{ENV_BASE_URL} must use https in production (got {raw!r}); the "
            "OAuth callback origin must be the canonical TLS origin."
        )
    if (
        parts.username is not None
        or parts.password is not None
        or parts.query
        or parts.fragment
        or parts.path not in ("", "/")
        or port == 0
    ):
        raise RuntimeError(
            f"{ENV_BASE_URL} must be a bare origin — no path, query, "
            f"fragment, or credentials (got {raw!r})"
        )
    try:
        # IDN-normalize so the returned origin is the ASCII form Google's
        # exact-match redirect_uri comparison expects.
        ascii_host = hostname.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise RuntimeError(
            f"{ENV_BASE_URL} has an invalid hostname: {raw!r}"
        ) from exc
    return f"{parts.scheme}://{ascii_host}" + (f":{port}" if port else "")


def validate_runtime_auth_config(config: AuthConfig) -> None:
    """Enforce the production deployment contract at app construction.

    ``load_auth_config`` performs these checks when resolving the
    environment; this re-validates directly-constructed configs so no code
    path can run a production deployment with a non-google provider,
    Host-derived OAuth callbacks, an unsupported topology, or a weak
    session secret.
    """
    if not config.production:
        return
    problems: list[str] = []
    if config.provider != "google":
        problems.append(f"provider must be 'google' (got {config.provider!r})")
    if config.provider == "google" and (
        not config.google_client_id or not config.google_client_secret
    ):
        problems.append("GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET are required")
    if config.deployment_topology != SUPPORTED_TOPOLOGY:
        problems.append(
            f"deployment topology must be {SUPPORTED_TOPOLOGY!r} "
            f"(got {config.deployment_topology!r})"
        )
    if not config.cookie_secure:
        problems.append(f"{ENV_COOKIE_SECURE} cannot be disabled in production")
    if config.base_url is None:
        problems.append(f"{ENV_BASE_URL} is required")
    else:
        try:
            _canonical_base_url(config.base_url, production=True)
        except RuntimeError as exc:
            problems.append(str(exc))
    if config.ephemeral_secret or len(config.session_secret) < 32:
        problems.append(f"{ENV_SESSION_SECRET} must be set and >= 32 chars")
    if problems:
        raise RuntimeError(
            "Invalid production auth configuration: " + "; ".join(problems)
        )


def load_auth_config(env: dict[str, str] | None = None) -> AuthConfig:
    e = os.environ if env is None else env
    production = e.get(ENV_ENVIRONMENT, "").strip().lower() in {"prod", "production"}

    requested = e.get(ENV_PROVIDER, "").strip().lower()
    google_id = e.get(ENV_GOOGLE_ID, "").strip() or None
    google_secret = e.get(ENV_GOOGLE_SECRET, "").strip() or None

    if requested and requested != "auto":
        provider = requested
    elif google_id and google_secret:
        provider = "google"
    else:
        provider = "disabled"
    if provider not in PROVIDERS:
        raise RuntimeError(
            f"{ENV_PROVIDER} must be one of {PROVIDERS} (got {provider!r})"
        )

    if production and provider != "google":
        # The mock provider mints arbitrary identities by design, and
        # "disabled" means no authentication at all — neither may ever run
        # as a production deployment.
        raise RuntimeError(
            f"{ENV_PROVIDER}={provider!r} is not permitted when "
            f"{ENV_ENVIRONMENT}=production; use a real OIDC provider."
        )

    if provider == "google" and (not google_id or not google_secret):
        if production:
            raise RuntimeError(
                "MATERIALSCOPE_AUTH_PROVIDER=google requires GOOGLE_CLIENT_ID "
                "and GOOGLE_CLIENT_SECRET."
            )
        logger.warning(
            "Google OAuth selected but credentials are missing; auth disabled."
        )
        provider = "disabled"

    if provider == "google" and not production:
        # A mistyped MATERIALSCOPE_ENV ("produktion") silently takes the
        # relaxed path — surface it loudly rather than failing late.
        logger.warning(
            "Google OAuth is configured but %s is not 'production'; "
            "production startup guards are off. Set it for real deployments.",
            ENV_ENVIRONMENT,
        )

    secret = e.get(ENV_SESSION_SECRET, "").strip()
    ephemeral = False
    if not secret:
        if production and provider != "disabled":
            raise RuntimeError(
                "MATERIALSCOPE_SESSION_SECRET is required when auth is enabled "
                "in production."
            )
        secret = secrets.token_urlsafe(32)
        ephemeral = True
        if provider != "disabled":
            logger.warning(
                "%s is not set; generated an ephemeral secret — sessions will "
                "not survive restart.",
                ENV_SESSION_SECRET,
            )
    if production and not ephemeral and len(secret) < 32:
        raise RuntimeError(
            "MATERIALSCOPE_SESSION_SECRET must be at least 32 characters in "
            "production (it signs sessions, OAuth state, and internal "
            "principal tokens)."
        )

    ttl_raw = e.get(ENV_SESSION_TTL, "").strip()
    if ttl_raw:
        try:
            ttl = int(ttl_raw)
        except ValueError:
            raise RuntimeError(
                f"{ENV_SESSION_TTL} must be an integer number of seconds "
                f"(got {ttl_raw!r})"
            ) from None
        if ttl <= 0:
            raise RuntimeError(f"{ENV_SESSION_TTL} must be positive")
    else:
        ttl = DEFAULT_SESSION_TTL

    base_url = _canonical_base_url(
        e.get(ENV_BASE_URL, "").strip() or None, production=production
    )

    topology = e.get(ENV_DEPLOYMENT_TOPOLOGY, "").strip().lower()
    if production and not topology:
        raise RuntimeError(
            f"{ENV_DEPLOYMENT_TOPOLOGY}={SUPPORTED_TOPOLOGY} is required in "
            "production: Phase 4 sessions are in-process and user state "
            "resolves to local storage, so the deployment must explicitly "
            "acknowledge the single-replica topology."
        )
    topology = topology or SUPPORTED_TOPOLOGY
    if topology != SUPPORTED_TOPOLOGY:
        raise RuntimeError(
            f"{ENV_DEPLOYMENT_TOPOLOGY}={topology!r} is not supported. Phase 4 "
            f"supports only {SUPPORTED_TOPOLOGY!r}: sessions are in-memory "
            "per process and workspaces/users/presets resolve to local "
            "storage under MATERIALSCOPE_HOME. Horizontally scaled or "
            "stateless deployments require shared session/state backends, "
            "which are not implemented in this phase."
        )

    secure_raw = e.get(ENV_COOKIE_SECURE, "").strip().lower()
    secure_map = {"1": True, "true": True, "yes": True,
                  "0": False, "false": False, "no": False}
    if secure_raw and secure_raw not in secure_map:
        raise RuntimeError(
            f"{ENV_COOKIE_SECURE} must be a boolean value (got {secure_raw!r})"
        )
    cookie_secure = secure_map[secure_raw] if secure_raw else production
    if production and not cookie_secure:
        raise RuntimeError(
            f"{ENV_COOKIE_SECURE} cannot be disabled in production: the "
            "session cookie must carry the Secure flag (and HSTS stays on)."
        )

    return AuthConfig(
        provider=provider,
        session_secret=secret,
        session_ttl_seconds=ttl,
        cookie_secure=cookie_secure,
        base_url=base_url,
        deployment_topology=topology,
        google_client_id=google_id,
        google_client_secret=google_secret,
        production=production,
        ephemeral_secret=ephemeral,
    )
