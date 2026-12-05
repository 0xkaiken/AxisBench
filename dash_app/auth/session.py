"""First-party MaterialScope session (PR-26).

The Google access token is *not* the application session. After a successful
provider callback we mint a first-party session: an opaque server-side session
record keyed by a random id, transported in an ``HttpOnly`` cookie whose value
is ``<sid>.<HMAC-SHA256(sid, session_secret)>``.

Contract:

- HttpOnly always; ``Secure`` per config (production default);
  ``SameSite=Lax`` (required so the OIDC redirect back to ``/auth/callback``
  carries nothing sensitive — and the cookie is not sent on cross-site POST).
- Expiry: ``session_ttl_seconds`` sliding renewal — a session within half its
  TTL is renewed on use.
- Server-verifiable integrity: the signature binds the cookie value; the
  server-side ``SessionStore`` is authoritative for validity — logout deletes
  the record, so a correctly-signed but revoked cookie is dead.
- Provider tokens are never put in browser storage and are discarded after
  identity exchange.

Deployment topology (Phase 4): ``SessionStore`` is an in-process, in-memory
registry. It is valid only under the supported single-replica deployment
(``MATERIALSCOPE_DEPLOYMENT_TOPOLOGY=single-replica``) — one application
process owns all session state. A restart clears every session (users simply
re-authenticate); running more than one replica would silently split sessions
per instance, which Phase 4 does not support. Migrating to a shared session
store is documented future work, not part of this contract.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from dataclasses import dataclass

from backend.principal import Principal

SESSION_COOKIE = "ms_session"
STATE_COOKIE = "ms_oauth_state"


def _sign(value: str, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), value.encode("ascii"), hashlib.sha256).hexdigest()


def sign_session_id(session_id: str, secret: str) -> str:
    # Domain-separated signature: a state token or principal token can never
    # masquerade as a session cookie even though they share the secret.
    return f"{session_id}.{_sign(f'session:{session_id}', secret)}"


def unsign_session_id(value: str | None, secret: str) -> str | None:
    """Return the session id iff the cookie value carries a valid signature."""
    if not value or "." not in value or not value.isascii():
        return None
    sid, _, signature = value.rpartition(".")
    if not sid or not signature:
        return None
    try:
        expected = _sign(f"session:{sid}", secret)
    except (UnicodeError, TypeError):
        return None
    if not hmac.compare_digest(signature, expected):
        return None
    return sid


@dataclass
class _SessionRecord:
    principal: Principal
    expires_at: float


class SessionStore:
    """Server-side session registry — authoritative for validity and revocation."""

    MAX_SESSIONS = 50_000

    def __init__(self, ttl_seconds: int) -> None:
        self._ttl = float(ttl_seconds)
        self._records: dict[str, _SessionRecord] = {}
        self._lock = threading.Lock()

    def create(self, principal: Principal) -> str:
        sid = secrets.token_urlsafe(32)
        now = time.time()
        with self._lock:
            if len(self._records) >= self.MAX_SESSIONS:
                # Evict expired records first, then oldest — bounds memory
                # against session-creation floods.
                self._records = {
                    k: v for k, v in self._records.items() if v.expires_at > now
                }
                while len(self._records) >= self.MAX_SESSIONS:
                    self._records.pop(next(iter(self._records)))
            self._records[sid] = _SessionRecord(
                principal=principal, expires_at=now + self._ttl
            )
        return sid

    def get(self, sid: str | None) -> tuple[Principal | None, bool]:
        """Return ``(principal, renewed)``; renews sliding expiry past half TTL."""
        if not sid:
            return None, False
        now = time.time()
        with self._lock:
            record = self._records.get(sid)
            if record is None:
                return None, False
            if record.expires_at <= now:
                del self._records[sid]
                return None, False
            renewed = False
            if record.expires_at - now < self._ttl / 2:
                record.expires_at = now + self._ttl
                renewed = True
            return record.principal, renewed

    def delete(self, sid: str | None) -> None:
        if not sid:
            return
        with self._lock:
            self._records.pop(sid, None)

    def __len__(self) -> int:
        return len(self._records)
