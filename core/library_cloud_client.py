"""Managed cloud-library client for runtime search and coverage calls."""

from __future__ import annotations

import http.cookiejar
import os
import threading
from datetime import UTC, datetime
from typing import Any, Mapping
from urllib.parse import urlparse

import httpx

from utils.license_manager import (
    APP_VERSION,
    commercial_mode_enabled,
    create_trial_payload,
    encode_license_key,
    load_license_state,
)


CLOUD_URL_ENV = "MATERIALSCOPE_LIBRARY_CLOUD_URL"
CLOUD_URL_ENV_LEGACY = "THERMOANALYZER_LIBRARY_CLOUD_URL"
CLOUD_ENABLED_ENV = "MATERIALSCOPE_LIBRARY_CLOUD_ENABLED"
CLOUD_ENABLED_ENV_LEGACY = "THERMOANALYZER_LIBRARY_CLOUD_ENABLED"
DEV_CLOUD_AUTH_ENV = "MATERIALSCOPE_LIBRARY_DEV_CLOUD_AUTH"
DEV_CLOUD_AUTH_ENV_LEGACY = "THERMOANALYZER_LIBRARY_DEV_CLOUD_AUTH"
LIBRARY_LICENSE_HEADER = "X-MaterialScope-License"
LIBRARY_LICENSE_HEADER_LEGACY = "X-TA-License"
AUTHORIZATION_HEADER = "Authorization"
HEALTH_PATH = "/health"
TOKEN_SKEW_SECONDS = 20
DEFAULT_TIMEOUT_SECONDS = 20.0
# A search ranks the whole hosted corpus (~600k XRD candidates); right after a restart the
# first one also builds the index, which can take well over the default timeout.
SEARCH_TIMEOUT_ENV = "MATERIALSCOPE_LIBRARY_SEARCH_TIMEOUT_SECONDS"
DEFAULT_SEARCH_TIMEOUT_SECONDS = 180.0


_SHARED_HTTP_CLIENT: httpx.Client | None = None
_SHARED_HTTP_LOCK = threading.Lock()


def _shared_http_client() -> httpx.Client:
    """One pooled client for every library call.

    ``httpx.post`` and friends build a client per call: a new SSL context (the CA
    bundle load takes about half a second on Windows) and a new connection.
    Calls carry different users' signed identity, so the client keeps no cookies.
    """
    global _SHARED_HTTP_CLIENT
    client = _SHARED_HTTP_CLIENT
    if client is None:
        with _SHARED_HTTP_LOCK:
            client = _SHARED_HTTP_CLIENT
            if client is None:
                jar = http.cookiejar.CookieJar(policy=http.cookiejar.DefaultCookiePolicy(allowed_domains=[]))
                client = httpx.Client(cookies=jar)
                _SHARED_HTTP_CLIENT = client
    return client


def _http_post(url: str, **kwargs: Any) -> httpx.Response:
    return _shared_http_client().post(url, **kwargs)


def _http_request(method: str, url: str, **kwargs: Any) -> httpx.Response:
    return _shared_http_client().request(method, url, **kwargs)


def _http_get(url: str, **kwargs: Any) -> httpx.Response:
    return _shared_http_client().get(url, **kwargs)


def _truthy(value: str | None) -> bool:
    token = str(value or "").strip().lower()
    return token in {"1", "true", "yes", "on"}


def _search_timeout_seconds() -> float:
    raw = os.getenv(SEARCH_TIMEOUT_ENV, "").strip()
    try:
        return max(float(raw), 1.0) if raw else DEFAULT_SEARCH_TIMEOUT_SECONDS
    except ValueError:
        return DEFAULT_SEARCH_TIMEOUT_SECONDS


def _forwarded_principal_headers() -> dict[str, str]:
    """The signed identity of the user whose request triggered this library call.

    When the library service runs inside the same web deployment, its routes sit
    behind the web-auth gate like every other API route; without the initiating
    user's principal the token request is rejected as unauthenticated. Outside a
    request context (desktop, scripts) this is empty.
    """
    try:
        from backend.principal import principal_headers
    except ImportError:  # pragma: no cover - backend not installed alongside core
        return {}
    return principal_headers()


def _parse_expiry_epoch(value: Any) -> float:
    if value in (None, ""):
        return 0.0
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return 0.0
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return float(parsed.timestamp())


def _env_value(primary: str, legacy: str, default: str = "") -> str:
    return str(os.getenv(primary, "") or os.getenv(legacy, "") or default)


class ManagedLibraryCloudClient:
    """HTTP client for MaterialScope-managed library endpoints."""

    def __init__(self, *, base_url: str | None = None, timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS) -> None:
        self.base_url = str(base_url or _env_value(CLOUD_URL_ENV, CLOUD_URL_ENV_LEGACY)).strip().rstrip("/")
        self.timeout_seconds = float(timeout_seconds)
        self._token_value = ""
        self._token_expires_epoch = 0.0
        self._last_error = ""
        self._last_error_kind = ""
        self._last_auth_mode = ""
        self._env_signature = _client_env_signature()

    @property
    def configured(self) -> bool:
        if not self.base_url:
            return False
        enabled_override = _env_value(CLOUD_ENABLED_ENV, CLOUD_ENABLED_ENV_LEGACY).strip()
        if not enabled_override:
            return True
        return _truthy(enabled_override)

    @property
    def last_error(self) -> str:
        return self._last_error

    @property
    def last_error_kind(self) -> str:
        return self._last_error_kind

    @property
    def dev_auth_override_used(self) -> bool:
        return self._last_auth_mode == "dev_override"

    @property
    def last_auth_mode(self) -> str:
        return self._last_auth_mode

    def _dev_auth_override_enabled(self) -> bool:
        return _truthy(_env_value(DEV_CLOUD_AUTH_ENV, DEV_CLOUD_AUTH_ENV_LEGACY))

    @property
    def enabled_by_env(self) -> bool:
        enabled_override = _env_value(CLOUD_ENABLED_ENV, CLOUD_ENABLED_ENV_LEGACY).strip()
        if not enabled_override:
            return True
        return _truthy(enabled_override)

    def _local_dev_context(self) -> bool:
        if not commercial_mode_enabled():
            return True
        try:
            hostname = str(urlparse(self.base_url).hostname or "").strip().lower()
        except Exception:  # pragma: no cover - defensive URL parsing
            hostname = ""
        return hostname in {"127.0.0.1", "localhost", "0.0.0.0", "::1"}

    def _with_dev_hint(self, message: str, *, payload_hint: bool = False) -> str:
        if not self._local_dev_context() or self._dev_auth_override_enabled():
            return message
        if payload_hint:
            return (
                f"{message} Local dev override can generate a temporary trial payload "
                f"when `{DEV_CLOUD_AUTH_ENV}=1`."
            )
        return f"{message} Set `{DEV_CLOUD_AUTH_ENV}=1` for local dev override."

    def _dev_override_license(self, *, failure_message: str) -> str | None:
        if not self._dev_auth_override_enabled():
            self._last_auth_mode = ""
            return None
        try:
            payload = create_trial_payload(app_version=APP_VERSION)
            encoded = encode_license_key(payload)
        except Exception as exc:  # pragma: no cover - malformed local env edge path
            self._last_auth_mode = ""
            self._set_error(
                f"{failure_message} Dev cloud auth override is enabled, but a temporary trial payload "
                f"could not be generated: {exc}",
                kind="dev_override_failed",
            )
            return None
        self._last_auth_mode = "dev_override"
        return encoded

    def _set_error(self, message: str, *, kind: str) -> None:
        self._last_error = str(message or "").strip()
        self._last_error_kind = str(kind or "").strip()

    def _clear_error(self) -> None:
        self._last_error = ""
        self._last_error_kind = ""

    def _connection_error_message(self) -> str:
        return f"Cloud backend is not reachable at {self.base_url}"

    def _handle_request_exception(self, exc: Exception, *, path: str, auth_phase: bool) -> None:
        if isinstance(exc, httpx.TransportError):
            self._set_error(self._connection_error_message(), kind="connection_refused")
            return
        if isinstance(exc, httpx.HTTPStatusError):
            detail = (exc.response.text or "").strip()
            status_code = int(exc.response.status_code)
            if auth_phase and status_code in {401, 403}:
                suffix = f": {detail}" if detail else "."
                self._set_error(
                    f"Cloud auth/token request was rejected by {self.base_url}{suffix}",
                    kind="auth_failed",
                )
                return
            suffix = f": {detail}" if detail else "."
            self._set_error(
                f"Cloud request failed ({path}) with HTTP {status_code}{suffix}",
                kind="request_failed",
            )
            return
        self._set_error(
            f"Cloud {'auth/token' if auth_phase else 'request'} failed ({path}): {exc}",
            kind="request_failed" if not auth_phase else "auth_failed",
        )

    def _token_valid(self) -> bool:
        if not self._token_value:
            return False
        return (self._token_expires_epoch - TOKEN_SKEW_SECONDS) > datetime.now(UTC).timestamp()

    def _encoded_license(self) -> str | None:
        self._last_auth_mode = ""
        try:
            license_state = load_license_state(app_version=APP_VERSION)
        except Exception as exc:  # pragma: no cover - environment/license edge paths
            failure_message = f"License state could not be loaded: {exc}"
            encoded = self._dev_override_license(failure_message=failure_message)
            if encoded:
                return encoded
            self._set_error(self._with_dev_hint(failure_message), kind="license_state_unavailable")
            return None
        if str(license_state.get("status") or "") not in {"trial", "activated"}:
            failure_message = "Cloud library access requires trial or activated license status."
            encoded = self._dev_override_license(failure_message=failure_message)
            if encoded:
                return encoded
            self._set_error(self._with_dev_hint(failure_message), kind="license_status_invalid")
            return None
        payload = license_state.get("license")
        if not isinstance(payload, Mapping):
            failure_message = "Cloud library access requires a signed license payload."
            encoded = self._dev_override_license(failure_message=failure_message)
            if encoded:
                return encoded
            self._set_error(
                self._with_dev_hint(failure_message, payload_hint=True),
                kind="license_payload_missing",
            )
            return None
        try:
            encoded = encode_license_key(dict(payload))
        except Exception as exc:  # pragma: no cover - malformed local license payload
            failure_message = f"License payload could not be encoded: {exc}"
            encoded = self._dev_override_license(failure_message=failure_message)
            if encoded:
                return encoded
            self._set_error(
                self._with_dev_hint(failure_message, payload_hint=True),
                kind="license_payload_invalid",
            )
            return None
        self._last_auth_mode = "stored_license"
        return encoded

    def _acquire_token(self) -> str | None:
        if not self.configured:
            kind = "cloud_disabled" if self.base_url and not self.enabled_by_env else "cloud_not_configured"
            message = (
                "Cloud library access is disabled by MATERIALSCOPE_LIBRARY_CLOUD_ENABLED."
                if kind == "cloud_disabled"
                else "Cloud library URL is not configured."
            )
            self._set_error(message, kind=kind)
            self._last_auth_mode = ""
            return None
        if self._token_valid():
            return self._token_value

        encoded = self._encoded_license()
        # Reference libraries are open data: without a usable license the
        # client still asks for an "open" token instead of giving up.
        headers = (
            {LIBRARY_LICENSE_HEADER: encoded, LIBRARY_LICENSE_HEADER_LEGACY: encoded}
            if encoded
            else {}
        )
        if not encoded:
            self._last_auth_mode = "open"
        headers.update(_forwarded_principal_headers())
        try:
            response = _http_post(
                f"{self.base_url}/v1/library/auth/token",
                headers=headers,
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:
            self._handle_request_exception(exc, path="/v1/library/auth/token", auth_phase=True)
            self._last_auth_mode = ""
            return None

        token = str(payload.get("access_token") or "").strip()
        expires_epoch = _parse_expiry_epoch(payload.get("expires_at"))
        if not token or expires_epoch <= 0.0:
            self._set_error(
                "Cloud auth/token response is missing access_token or expires_at.",
                kind="auth_failed",
            )
            self._last_auth_mode = ""
            return None
        self._token_value = token
        self._token_expires_epoch = expires_epoch
        self._clear_error()
        return self._token_value

    def _request(
        self,
        *,
        method: str,
        path: str,
        json_payload: Mapping[str, Any] | None = None,
        requires_token: bool = True,
        timeout_seconds: float | None = None,
    ) -> dict[str, Any] | None:
        if not self.configured:
            kind = "cloud_disabled" if self.base_url and not self.enabled_by_env else "cloud_not_configured"
            message = (
                "Cloud library access is disabled by MATERIALSCOPE_LIBRARY_CLOUD_ENABLED."
                if kind == "cloud_disabled"
                else "Cloud library URL is not configured."
            )
            self._set_error(message, kind=kind)
            return None

        headers: dict[str, str] = _forwarded_principal_headers()
        if requires_token:
            token = self._acquire_token()
            if not token:
                return None
            headers[AUTHORIZATION_HEADER] = f"Bearer {token}"

        try:
            response = _http_request(
                method.upper(),
                f"{self.base_url}{path}",
                json=dict(json_payload or {}),
                headers=headers,
                timeout=timeout_seconds or self.timeout_seconds,
            )
            response.raise_for_status()
            payload = response.json()
            if isinstance(payload, Mapping):
                self._clear_error()
                return dict(payload)
            self._set_error(f"Cloud {path} returned non-object payload.", kind="request_failed")
            return None
        except Exception as exc:
            self._handle_request_exception(exc, path=path, auth_phase=False)
            return None

    def health_probe(self) -> dict[str, Any]:
        if not self.base_url:
            return {
                "url": "",
                "state": "not_configured",
                "message": "Cloud library URL is not configured.",
            }
        if not self.enabled_by_env:
            return {
                "url": self.base_url,
                "state": "disabled",
                "message": "Cloud library access is disabled by MATERIALSCOPE_LIBRARY_CLOUD_ENABLED.",
            }
        try:
            response = _http_get(f"{self.base_url}{HEALTH_PATH}", timeout=self.timeout_seconds)
            response.raise_for_status()
            payload = response.json() if response.headers.get("content-type", "").lower().startswith("application/json") else {}
            return {
                "url": self.base_url,
                "state": "reachable",
                "message": "Cloud backend is reachable.",
                "service": payload.get("service") if isinstance(payload, Mapping) else "",
                "api_version": payload.get("api_version") if isinstance(payload, Mapping) else "",
            }
        except Exception as exc:
            if isinstance(exc, httpx.TransportError):
                return {
                    "url": self.base_url,
                    "state": "connection_refused",
                    "message": self._connection_error_message(),
                }
            return {
                "url": self.base_url,
                "state": "unhealthy",
                "message": f"Cloud backend health probe failed at {self.base_url}: {exc}",
            }

    def search(self, *, analysis_type: str, payload: Mapping[str, Any]) -> dict[str, Any] | None:
        token = str(analysis_type or "").strip().upper()
        if token not in {"FTIR", "RAMAN", "XRD"}:
            self._last_error = f"Unsupported cloud analysis_type: {token or 'UNKNOWN'}"
            return None
        return self._request(
            method="POST",
            path=f"/v1/library/search/{token.lower()}",
            json_payload=payload,
            requires_token=True,
            timeout_seconds=_search_timeout_seconds(),
        )

    def providers(self) -> dict[str, Any] | None:
        return self._request(method="GET", path="/v1/library/providers", requires_token=True)

    def coverage(self) -> dict[str, Any] | None:
        return self._request(method="GET", path="/v1/library/coverage", requires_token=True)

    def prefetch(self, payload: Mapping[str, Any]) -> dict[str, Any] | None:
        return self._request(
            method="POST",
            path="/v1/library/prefetch",
            json_payload=payload,
            requires_token=True,
        )


_CLIENT_INSTANCE: ManagedLibraryCloudClient | None = None


def _client_env_signature() -> tuple[str, str, str]:
    return (
        _env_value(CLOUD_URL_ENV, CLOUD_URL_ENV_LEGACY).strip().rstrip("/"),
        _env_value(CLOUD_ENABLED_ENV, CLOUD_ENABLED_ENV_LEGACY).strip(),
        _env_value(DEV_CLOUD_AUTH_ENV, DEV_CLOUD_AUTH_ENV_LEGACY).strip(),
    )


def get_library_cloud_client() -> ManagedLibraryCloudClient:
    global _CLIENT_INSTANCE
    if _CLIENT_INSTANCE is None or getattr(_CLIENT_INSTANCE, "_env_signature", ()) != _client_env_signature():
        _CLIENT_INSTANCE = ManagedLibraryCloudClient()
    return _CLIENT_INSTANCE


def reset_library_cloud_client() -> None:
    """Drop the process-wide client singleton (used after mutating cloud URL env vars)."""
    global _CLIENT_INSTANCE
    _CLIENT_INSTANCE = None
