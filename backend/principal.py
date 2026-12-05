"""Request-scoped authenticated principal contract (PR-26).

One trusted MaterialScope principal flows through the request pipeline:

    browser --(ms_session cookie)--> auth middleware --(contextvar)-->
    Dash callback --(signed X-MaterialScope-Principal header)--> backend

Rules enforced here:

- The browser can never supply ``user_id`` directly. The only browser-facing
  credential is the signed ``ms_session`` cookie resolved server-side by the
  auth middleware; the only internal credential is the HMAC-signed principal
  header minted server-side inside a request context.
- ``MATERIALSCOPE_API_TOKEN`` / ``X-TA-Token`` remain *service* credentials.
  They are never interpreted as an end-user identity and do not create a
  principal.
- No process-global "current user": identity lives in a ContextVar that is
  set per request, so concurrent requests can never cross-attribute.
"""

from __future__ import annotations

import base64
import contextvars
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import asdict, dataclass

PRINCIPAL_HEADER = "X-MaterialScope-Principal"
PRINCIPAL_SCOPE_KEY = "materialscope.principal"
_PRINCIPAL_TOKEN_TTL_SECONDS = 120


@dataclass(frozen=True)
class Principal:
    """The authenticated MaterialScope identity for one request."""

    user_id: str
    provider: str
    subject: str
    email: str | None = None
    name: str | None = None
    picture: str | None = None
    email_verified: bool = False

    def public_dict(self) -> dict:
        return {
            "user_id": self.user_id,
            "provider": self.provider,
            "email": self.email,
            "name": self.name,
            "picture": self.picture,
            "email_verified": self.email_verified,
        }


def user_id_for(provider: str, subject: str) -> str:
    """Stable MaterialScope user id derived from the provider subject.

    ``sub`` is the immutable per-user identifier issued by the IdP (Google's
    ``sub`` claim) — unlike email it cannot be reassigned or changed.
    """
    digest = hashlib.sha256(f"{provider}:{subject}".encode("utf-8")).hexdigest()
    return f"u_{digest[:24]}"


def principal_for_identity(
    provider: str,
    subject: str,
    *,
    email: str | None = None,
    name: str | None = None,
    picture: str | None = None,
    email_verified: bool = False,
) -> Principal:
    return Principal(
        user_id=user_id_for(provider, subject),
        provider=provider,
        subject=subject,
        email=email,
        name=name,
        picture=picture,
        email_verified=email_verified,
    )


LOCAL_PRINCIPAL = Principal(
    user_id="u_local",
    provider="local",
    subject="local",
    name="Local User",
)


# --- request-scoped identity context ---------------------------------------

@dataclass(frozen=True)
class _RequestAuth:
    principal: Principal
    signing_secret: str


_request_auth: contextvars.ContextVar[_RequestAuth | None] = contextvars.ContextVar(
    "materialscope_request_auth", default=None
)


def set_request_auth(principal: Principal, signing_secret: str):
    return _request_auth.set(_RequestAuth(principal, signing_secret))


def reset_request_auth(token) -> None:
    _request_auth.reset(token)


def get_request_principal() -> Principal | None:
    auth = _request_auth.get()
    return auth.principal if auth else None


# --- signed internal principal propagation ---------------------------------


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(data: str) -> bytes:
    pad = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + pad)


def _sign(value: str, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), value.encode("ascii"), hashlib.sha256).hexdigest()


def mint_principal_token(
    principal: Principal,
    secret: str,
    *,
    now: float | None = None,
    ttl_seconds: int = _PRINCIPAL_TOKEN_TTL_SECONDS,
) -> str:
    """Produce the short-lived, HMAC-signed internal principal token."""
    issued = int(now if now is not None else time.time())
    payload = {
        **asdict(principal),
        "iat": issued,
        "exp": issued + int(ttl_seconds),
    }
    body = _b64(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    # Domain-separated signature so this can never be interchanged with a
    # session cookie or OAuth state token sharing the same secret.
    return f"v1.{body}.{_sign('principal:' + body, secret)}"


def verify_principal_token(
    token: str | None, secret: str | None, *, now: float | None = None
) -> Principal | None:
    """Verify a signed principal token; ``None`` on any failure."""
    if not token or not secret or not token.isascii():
        return None
    try:
        version, body, signature = token.split(".", 2)
    except ValueError:
        return None
    if version != "v1":
        return None
    try:
        expected = _sign(f"principal:{body}", secret)
    except (UnicodeError, TypeError):
        return None
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        payload = json.loads(_unb64(body))
    except (ValueError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    exp = payload.get("exp")
    now_ts = now if now is not None else time.time()
    if not isinstance(exp, (int, float)) or now_ts > float(exp):
        return None
    try:
        provider = str(payload["provider"])
        subject = str(payload["subject"])
        # The binding between (provider, subject) and user_id is enforced at
        # verify time, not just at mint time: a token cannot claim an id that
        # is not derived from its own identity claims. ``local`` is exempt —
        # the local principal's id is a fixed namespace, not a hash.
        user_id = str(payload["user_id"])
        if provider != "local" and user_id != user_id_for(provider, subject):
            return None
        return Principal(
            user_id=user_id,
            provider=provider,
            subject=subject,
            email=payload.get("email"),
            name=payload.get("name"),
            picture=payload.get("picture"),
            email_verified=bool(payload.get("email_verified")),
        )
    except (KeyError, TypeError):
        return None


def principal_headers() -> dict[str, str]:
    """Headers carrying the current request's verified principal downstream.

    Called inside ``dash_app.api_client`` so every Dash-callback-originated
    backend call carries the initiating user's identity, signed server-side.
    Absent a request context (desktop scripts, tests) no header is emitted —
    the backend then treats the caller as anonymous, exactly like a direct
    API consumer.
    """
    auth = _request_auth.get()
    if auth is None:
        return {}
    return {PRINCIPAL_HEADER: mint_principal_token(auth.principal, auth.signing_secret)}


def new_nonce() -> str:
    return secrets.token_urlsafe(24)
