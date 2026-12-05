"""Managed cloud-library service helpers for auth, search, and coverage routes."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import threading
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Mapping

import numpy as np
from fastapi import HTTPException

from core.hosted_library import (
    HostedLibraryCatalog,
    _hosted_row_sort_key,
    demo_references_allowed,
    ensure_local_dev_hosted_catalog,
    normalize_provider_id,
)
from core.reference_library import (
    DELIVERY_TIER_FULL_PROVIDER,
    LIBRARY_MODE_CLOUD_FULL_ACCESS,
    LIBRARY_MODE_LIMITED_CACHED_FALLBACK,
    LIBRARY_MODE_NOT_CONFIGURED,
    ReferenceLibraryManager,
    get_reference_library_manager,
)
from core.spectral_demo_references import load_demo_spectral_references
from core.xrd_reference_dossier import build_xrd_reference_bundle
from core.xrd_display import xrd_candidate_display_payload
from core.xrd_demo_references import load_demo_xrd_references
from utils.license_manager import APP_VERSION, get_storage_dir, validate_encoded_license_key

logger = logging.getLogger(__name__)


_TOKEN_TTL_SECONDS = 15 * 60
_DEFAULT_RATE_LIMIT_PER_MINUTE = 60
_TOKEN_SECRET_ENV = "MATERIALSCOPE_LIBRARY_CLOUD_TOKEN_SECRET"
_TOKEN_SECRET_ENV_LEGACY = "THERMOANALYZER_LIBRARY_CLOUD_TOKEN_SECRET"
_TOKEN_TTL_ENV = "MATERIALSCOPE_LIBRARY_CLOUD_TOKEN_TTL_SECONDS"
_TOKEN_TTL_ENV_LEGACY = "THERMOANALYZER_LIBRARY_CLOUD_TOKEN_TTL_SECONDS"
_RATE_LIMIT_ENV = "MATERIALSCOPE_LIBRARY_CLOUD_RATE_LIMIT_PER_MINUTE"
_RATE_LIMIT_ENV_LEGACY = "THERMOANALYZER_LIBRARY_CLOUD_RATE_LIMIT_PER_MINUTE"
_AUDIT_FILE_NAME = "cloud_library_audit.jsonl"
# Reference libraries are open data and free on every plan (Phase 5):
# a caller without a license gets an "open" token. Tokens stay signed,
# short-lived and rate-limited per subject.
_OPEN_STATUS = "open"
_ALLOWED_STATUSES = {"trial", "activated", _OPEN_STATUS}
_REQUIRED_CLOUD_MODALITIES = ("FTIR", "RAMAN", "XRD")

def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _coerce_float_array(values: list[float] | None) -> np.ndarray:
    if not values:
        return np.asarray([], dtype=float)
    try:
        parsed = np.asarray(values, dtype=float)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid numeric array: {exc}") from exc
    if parsed.ndim != 1:
        raise HTTPException(status_code=400, detail="Input arrays must be one-dimensional.")
    return parsed


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64url_decode(token: str) -> bytes:
    padding = "=" * (-len(token) % 4)
    return base64.urlsafe_b64decode(f"{token}{padding}".encode("ascii"))


def _token_secret() -> bytes:
    secret = str(
        os.getenv(_TOKEN_SECRET_ENV, "")
        or os.getenv(_TOKEN_SECRET_ENV_LEGACY, "")
        or "materialscope-cloud-dev-secret"
    ).strip()
    return secret.encode("utf-8")


def _token_ttl_seconds() -> int:
    raw = str(os.getenv(_TOKEN_TTL_ENV, "") or os.getenv(_TOKEN_TTL_ENV_LEGACY, _TOKEN_TTL_SECONDS)).strip()
    try:
        return max(60, int(raw))
    except (TypeError, ValueError):
        return _TOKEN_TTL_SECONDS


def _rate_limit_per_minute() -> int:
    raw = str(
        os.getenv(_RATE_LIMIT_ENV, "")
        or os.getenv(_RATE_LIMIT_ENV_LEGACY, _DEFAULT_RATE_LIMIT_PER_MINUTE)
    ).strip()
    try:
        return max(1, int(raw))
    except (TypeError, ValueError):
        return _DEFAULT_RATE_LIMIT_PER_MINUTE


def _normalize_provider(value: Any) -> str:
    token = normalize_provider_id(value)
    if token in {"materialsproject", "materials_project", "mp"}:
        return "materials_project"
    if token in {"cod"}:
        return "cod"
    if token in {"openspecy"}:
        return "openspecy"
    if token in {"rod"}:
        return "rod"
    return token


def _truthy(value: Any) -> bool:
    token = str(value or "").strip().lower()
    return token in {"1", "true", "yes", "on"}


class ManagedLibraryCloudService:
    """Encapsulates managed cloud auth, search, coverage, and fallback prefetch."""

    def __init__(
        self,
        manager: ReferenceLibraryManager | None = None,
        hosted_catalog: HostedLibraryCatalog | None = None,
    ) -> None:
        self.manager = manager or get_reference_library_manager()
        if hosted_catalog is None:
            bootstrap_status = ensure_local_dev_hosted_catalog(
                dev_mode=_truthy(
                    os.getenv("MATERIALSCOPE_LIBRARY_DEV_CLOUD_AUTH", "")
                    or os.getenv("THERMOANALYZER_LIBRARY_DEV_CLOUD_AUTH", "")
                ),
            )
            self.hosted_catalog = HostedLibraryCatalog()
            if str(bootstrap_status.get("state")) in {"upgraded", "published"}:
                self.hosted_catalog.refresh()
            hosted_coverage = self.hosted_catalog.coverage()
            xrd_coverage = dict((hosted_coverage.get("XRD") or {}))
            self.bootstrap_status = {
                **bootstrap_status,
                "hosted_root": str(self.hosted_catalog.root),
                "active_xrd_count": int(xrd_coverage.get("total_candidate_count") or 0),
                "active_total_count": sum(
                    int((item or {}).get("total_candidate_count") or 0)
                    for item in hosted_coverage.values()
                    if isinstance(item, Mapping)
                ),
                "active_coverage_tier": str(xrd_coverage.get("coverage_tier") or "empty"),
                "active_provider_candidate_counts": dict(xrd_coverage.get("provider_candidate_counts") or {}),
            }
        else:
            self.bootstrap_status = {
                "state": "provided_catalog",
                "hosted_root": str(hosted_catalog.root),
            }
            self.hosted_catalog = hosted_catalog
        self._rate_windows: dict[str, list[float]] = {}

    def _audit_path(self) -> Path:
        root = get_storage_dir() / "libraries"
        root.mkdir(parents=True, exist_ok=True)
        return root / _AUDIT_FILE_NAME

    def _append_audit(self, payload: Mapping[str, Any]) -> None:
        line = json.dumps(dict(payload), ensure_ascii=False, sort_keys=True)
        with self._audit_path().open("a", encoding="utf-8") as handle:
            handle.write(f"{line}\n")

    def _issue_access_token(self, *, encoded_license: str, state: Mapping[str, Any]) -> tuple[str, str, str]:
        now_epoch = int(time.time())
        ttl_seconds = _token_ttl_seconds()
        expires_epoch = now_epoch + ttl_seconds
        license_hash = hashlib.sha256(encoded_license.encode("utf-8")).hexdigest()[:24]
        request_id = f"libreq_{uuid.uuid4().hex}"
        claims = {
            "sub": license_hash,
            "status": str(state.get("status") or ""),
            "scope": ["library.search", "library.meta", "library.prefetch"],
            "iat": now_epoch,
            "exp": expires_epoch,
            "rid": request_id,
            "app_version": APP_VERSION,
        }
        claims_bytes = json.dumps(claims, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
        claims_b64 = _b64url_encode(claims_bytes)
        signature = hmac.new(_token_secret(), claims_b64.encode("ascii"), hashlib.sha256).digest()
        token = f"{claims_b64}.{_b64url_encode(signature)}"
        expires_at = datetime.fromtimestamp(expires_epoch, tz=UTC).isoformat()
        return token, expires_at, request_id

    def issue_token(self, *, x_ta_license: str | None) -> dict[str, Any]:
        """Issue a library access token.

        A valid trial/activated license keeps its own subject (and rate-limit
        bucket). Anything else, including no license at all, receives an
        ``open`` token: reference data is never gated behind a license or plan.
        """
        state: Mapping[str, Any] = {"status": _OPEN_STATUS}
        subject_source = f"{_OPEN_STATUS}:{APP_VERSION}"
        if x_ta_license:
            try:
                decoded = validate_encoded_license_key(
                    x_ta_license,
                    app_version=APP_VERSION,
                    enforce_machine_binding=False,
                )
            except Exception:
                decoded = {}
            if str(decoded.get("status") or "") in {"trial", "activated"}:
                state = decoded
                subject_source = x_ta_license
        token, expires_at, request_id = self._issue_access_token(encoded_license=subject_source, state=state)
        return {
            "access_token": token,
            "token_type": "bearer",
            "expires_at": expires_at,
            "scope": ["library.search", "library.meta", "library.prefetch"],
            "request_id": request_id,
        }

    def _decode_bearer_token(self, authorization: str | None) -> dict[str, Any]:
        header = str(authorization or "").strip()
        if not header.lower().startswith("bearer "):
            raise HTTPException(status_code=401, detail="Missing bearer token.")
        token = header[7:].strip()
        if not token or "." not in token:
            raise HTTPException(status_code=401, detail="Malformed bearer token.")
        claims_b64, signature_b64 = token.split(".", 1)
        expected_sig = hmac.new(_token_secret(), claims_b64.encode("ascii"), hashlib.sha256).digest()
        try:
            actual_sig = _b64url_decode(signature_b64)
        except Exception as exc:
            raise HTTPException(status_code=401, detail=f"Malformed token signature: {exc}") from exc
        if not hmac.compare_digest(expected_sig, actual_sig):
            raise HTTPException(status_code=401, detail="Invalid bearer token signature.")
        try:
            claims = json.loads(_b64url_decode(claims_b64).decode("utf-8"))
        except Exception as exc:
            raise HTTPException(status_code=401, detail=f"Malformed token claims: {exc}") from exc
        if not isinstance(claims, Mapping):
            raise HTTPException(status_code=401, detail="Malformed token payload.")
        exp = int(claims.get("exp") or 0)
        if exp <= int(time.time()):
            raise HTTPException(status_code=401, detail="Bearer token is expired.")
        if str(claims.get("status") or "") not in _ALLOWED_STATUSES:
            raise HTTPException(status_code=403, detail="License status does not allow cloud search.")
        return dict(claims)

    def _enforce_rate_limit(self, *, subject_key: str, modality: str) -> None:
        now_epoch = time.time()
        key = f"{subject_key}:{modality.upper()}"
        window = [stamp for stamp in self._rate_windows.get(key, []) if (now_epoch - stamp) < 60.0]
        if len(window) >= _rate_limit_per_minute():
            raise HTTPException(status_code=429, detail="Cloud library rate limit exceeded.")
        window.append(now_epoch)
        self._rate_windows[key] = window

    def _provider_scope(self, analysis_type: str, rows: list[dict[str, Any]]) -> list[str]:
        seen: set[str] = set()
        for row in rows:
            token = _normalize_provider(row.get("library_provider"))
            if token:
                seen.add(token)
        return sorted(seen)

    def _fallback_access_mode(self) -> str:
        fallback_packages = [
            item
            for item in self.manager.installed_packages()
            if str(item.delivery_tier or "") != DELIVERY_TIER_FULL_PROVIDER
        ]
        if fallback_packages:
            return LIBRARY_MODE_LIMITED_CACHED_FALLBACK
        return LIBRARY_MODE_NOT_CONFIGURED

    def _current_library_access_mode(self, *, modality: str | None = None) -> str:
        if modality:
            if self.hosted_catalog.live_provider_count(modality=modality) > 0:
                return LIBRARY_MODE_CLOUD_FULL_ACCESS
            return self._fallback_access_mode()
        if not self.hosted_catalog.missing_modalities(_REQUIRED_CLOUD_MODALITIES):
            return LIBRARY_MODE_CLOUD_FULL_ACCESS
        return self._fallback_access_mode()

    def warm_indexes(self) -> dict[str, int]:
        """Load every modality's hosted index (and the spectral axis checks) up front."""
        from core.batch_runner import _spectral_index_regular, rank_xrd_candidates_indexed

        loaded: dict[str, int] = {}
        for modality in ("FTIR", "RAMAN", "XRD"):
            index = self.hosted_catalog.candidate_index(modality)
            if modality != "XRD":
                _spectral_index_regular(index)
            loaded[modality] = len(index)
            if modality == "XRD" and len(index):
                # One throwaway search builds the per-wavelength comparison arrays and the sort the
                # score bound needs (the Cu Kα1 default); otherwise the first user pays ~30 s.
                rank_xrd_candidates_indexed(
                    observed_peaks=[{"position": 26.64, "intensity": 1.0}],
                    index=index,
                    matching_config={"top_n": 1},
                    comparison_space="two_theta",
                    wavelength_angstrom=1.5406,
                )
        self.hosted_catalog.coverage()
        return loaded

    def warm_indexes_in_background(self) -> threading.Thread | None:
        """Warm the hosted indexes on a daemon thread so the first search is not a cold load.

        On by default in production, where the full corpus takes a minute or more to
        load; ``MATERIALSCOPE_LIBRARY_WARM_INDEXES`` overrides either way.
        """
        override = os.getenv("MATERIALSCOPE_LIBRARY_WARM_INDEXES", "").strip().lower()
        if override:
            enabled = override in {"1", "true", "yes", "on"}
        else:
            enabled = os.getenv("MATERIALSCOPE_ENV", "").strip().lower() in {"prod", "production"}
        if not enabled or not self.hosted_catalog.configured:
            return None

        def _warm() -> None:
            started = time.monotonic()
            try:
                loaded = self.warm_indexes()
            except Exception:  # noqa: BLE001 - a failed warm-up must not take the app down; searches retry
                logger.exception("Hosted library index warm-up failed")
                return
            logger.info("Hosted library indexes warm in %.1fs: %s", time.monotonic() - started, loaded)

        thread = threading.Thread(target=_warm, name="hosted-library-warmup", daemon=True)
        thread.start()
        return thread

    def empty_catalog_error(self, *, modality: str | None = None) -> str:
        if modality is None:
            missing = self.hosted_catalog.missing_modalities(_REQUIRED_CLOUD_MODALITIES)
            if missing:
                token = ", ".join(missing)
                return (
                    "Cloud backend is reachable, but hosted provider coverage is incomplete. "
                    f"Missing modalities: {token}. Hosted root: {self.hosted_catalog.root}."
                )
        return self.hosted_catalog.availability_error(modality=modality)

    def _reference_key(
        self,
        *,
        candidate_id: Any,
        provider: Any,
        package_id: Any,
        package_version: Any,
    ) -> tuple[str, str, str, str]:
        return (
            str(candidate_id or "").strip(),
            str(provider or "").strip(),
            str(package_id or "").strip(),
            str(package_version or "").strip(),
        )

    def _reference_lookup(self, references: list[dict[str, Any]]) -> dict[tuple[str, str, str, str], dict[str, Any]]:
        lookup: dict[tuple[str, str, str, str], dict[str, Any]] = {}
        for reference in references:
            key = self._reference_key(
                candidate_id=reference.get("candidate_id"),
                provider=reference.get("provider"),
                package_id=reference.get("package_id"),
                package_version=reference.get("package_version"),
            )
            lookup[key] = dict(reference)
        return lookup

    def _attach_hosted_row_provenance(
        self,
        rows: list[dict[str, Any]],
        *,
        reference_lookup: Mapping[tuple[str, str, str, str], dict[str, Any]],
    ) -> list[dict[str, Any]]:
        enriched: list[dict[str, Any]] = []
        for row in rows:
            payload = dict(row)
            reference = reference_lookup.get(
                self._reference_key(
                    candidate_id=payload.get("candidate_id"),
                    provider=payload.get("library_provider"),
                    package_id=payload.get("library_package"),
                    package_version=payload.get("library_version"),
                )
            )
            evidence = dict(payload.get("evidence") or {})
            if reference:
                display_payload = xrd_candidate_display_payload(payload, reference)
                payload.setdefault("display_name", display_payload.get("display_name"))
                payload.setdefault("phase_name", display_payload.get("phase_name"))
                payload.setdefault("formula_pretty", display_payload.get("formula_pretty"))
                payload.setdefault("formula", display_payload.get("formula"))
                payload.setdefault("source_id", display_payload.get("source_id"))
                reference_bundle = build_xrd_reference_bundle(payload, reference)
                payload["display_name_unicode"] = reference_bundle.get("display_name_unicode")
                payload["formula_unicode"] = reference_bundle.get("formula_unicode")
                payload["reference_metadata"] = reference_bundle.get("reference_metadata") or {}
                payload["reference_peaks"] = reference_bundle.get("reference_peaks") or []
                payload["structure_payload"] = reference_bundle.get("structure_payload") or {}
                payload["source_assets"] = reference_bundle.get("source_assets") or []
                evidence.setdefault("canonical_material_key", str(reference.get("canonical_material_key") or ""))
                evidence.setdefault("provider_dataset_version", str(reference.get("provider_dataset_version") or ""))
                evidence.setdefault("hosted_dataset_version", str(reference.get("hosted_dataset_version") or reference.get("package_version") or ""))
                evidence.setdefault("hosted_published_at", str(reference.get("hosted_published_at") or reference.get("published_at") or ""))
            payload["evidence"] = evidence
            enriched.append(payload)
        return enriched

    def _collapse_ranked_rows_by_material(
        self,
        rows: list[dict[str, Any]],
        *,
        reference_lookup: Mapping[tuple[str, str, str, str], dict[str, Any]],
        top_n: int,
    ) -> list[dict[str, Any]]:
        grouped: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            reference = reference_lookup.get(
                self._reference_key(
                    candidate_id=row.get("candidate_id"),
                    provider=row.get("library_provider"),
                    package_id=row.get("library_package"),
                    package_version=row.get("library_version"),
                )
            )
            material_key = str((reference or {}).get("canonical_material_key") or row.get("candidate_id") or "").strip()
            grouped.setdefault(material_key, []).append(dict(row))

        collapsed: list[dict[str, Any]] = []
        for bucket in grouped.values():
            bucket.sort(
                key=lambda item: (
                    -float(item.get("normalized_score") or 0.0),
                    str(item.get("library_provider") or ""),
                    str(item.get("candidate_id") or ""),
                )
            )
            winner = dict(bucket[0])
            alternates = [
                {
                    "provider": str(item.get("library_provider") or ""),
                    "package": str(item.get("library_package") or ""),
                    "version": str(item.get("library_version") or ""),
                    "candidate_id": str(item.get("candidate_id") or ""),
                    "candidate_name": str(item.get("candidate_name") or ""),
                    "normalized_score": float(item.get("normalized_score") or 0.0),
                }
                for item in bucket[1:]
            ]
            evidence = dict(winner.get("evidence") or {})
            if alternates:
                evidence["provider_alternates"] = alternates
            winner["evidence"] = evidence
            collapsed.append(winner)

        collapsed.sort(
            key=lambda item: (
                -float(item.get("normalized_score") or 0.0),
                str(item.get("library_provider") or ""),
                str(item.get("candidate_id") or ""),
            )
        )
        trimmed = collapsed[:top_n]
        for rank, item in enumerate(trimmed, start=1):
            item["rank"] = rank
        return trimmed

    def _attach_hosted_summary_provenance(
        self,
        response: dict[str, Any],
        *,
        reference_lookup: Mapping[tuple[str, str, str, str], dict[str, Any]],
    ) -> dict[str, Any]:
        rows = list(response.get("rows") or [])
        if not rows:
            return response
        top_row = rows[0]
        reference = reference_lookup.get(
            self._reference_key(
                candidate_id=top_row.get("candidate_id"),
                provider=top_row.get("library_provider"),
                package_id=top_row.get("library_package"),
                package_version=top_row.get("library_version"),
            )
        )
        if not reference:
            return response
        summary = dict(response.get("summary") or {})
        summary.setdefault("active_dataset_version", str(reference.get("hosted_dataset_version") or reference.get("package_version") or ""))
        summary.setdefault("active_dataset_published_at", str(reference.get("hosted_published_at") or reference.get("published_at") or ""))
        summary.setdefault("provider_dataset_version", str(reference.get("provider_dataset_version") or ""))
        response["summary"] = summary
        return response

    def _build_spectral_response(
        self,
        *,
        analysis_type: str,
        request_id: str,
        rows: list[dict[str, Any]],
        minimum_score: float,
    ) -> dict[str, Any]:
        from core.batch_runner import _spectral_match_decision

        top = rows[0] if rows else None
        top_score = float(top.get("normalized_score") or 0.0) if top else 0.0
        decision = _spectral_match_decision(top, float(minimum_score))
        matched = decision["matched"]
        provider_scope = self._provider_scope(analysis_type, rows)
        caution_code = decision["caution_code"]
        caution_message = decision["caution_message"]
        return {
            "request_id": request_id,
            "analysis_type": analysis_type,
            "match_status": decision["match_status"],
            "candidate_count": len(rows),
            "rows": rows,
            "caution_code": caution_code,
            "caution_message": caution_message,
            "library_provider": str(top.get("library_provider") or "") if top else "",
            "library_package": str(top.get("library_package") or "") if top else "",
            "library_version": str(top.get("library_version") or "") if top else "",
            "library_access_mode": self._current_library_access_mode(modality=analysis_type),
            "library_result_source": "cloud_search",
            "library_provider_scope": provider_scope,
            "library_offline_limited_mode": False,
            "summary": {
                "top_match_id": top.get("candidate_id") if matched and top else None,
                "top_match_name": top.get("candidate_name") if matched and top else None,
                "top_match_score": round(top_score, 4),
                "top_candidate_id": top.get("candidate_id") if top else None,
                "top_candidate_name": top.get("candidate_name") if top else None,
                "top_candidate_score": round(top_score, 4),
                "confidence_band": decision["confidence_band"],
                "match_status": decision["match_status"],
                "caution_code": caution_code,
                "caution_message": caution_message,
                "library_provider": str(top.get("library_provider") or "") if top else "",
                "library_package": str(top.get("library_package") or "") if top else "",
                "library_version": str(top.get("library_version") or "") if top else "",
            },
        }

    def _build_xrd_response(
        self,
        *,
        request_id: str,
        rows: list[dict[str, Any]],
        minimum_score: float,
        metadata: Mapping[str, Any],
        observed_space: str,
        reference_count: int,
        coverage_details: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        from core.batch_runner import _build_xrd_top_candidate_summary, _xrd_match_decision

        top = rows[0] if rows else None
        top_score = float(top.get("normalized_score") or 0.0) if top else 0.0
        decision = _xrd_match_decision(top, float(minimum_score))
        matched = decision["matched"]
        top_candidate_summary = _build_xrd_top_candidate_summary(
            top_match=top,
            matched=matched,
            minimum_score=float(minimum_score),
            dataset=SimpleNamespace(metadata=dict(metadata or {})),
            observed_space=str(observed_space or "two_theta"),
        )
        provider_scope = self._provider_scope("XRD", rows)
        coverage_payload = dict(coverage_details or {})
        provider_candidate_counts = {
            str(provider_id): int(count or 0)
            for provider_id, count in dict(coverage_payload.get("provider_candidate_counts") or {}).items()
            if str(provider_id).strip()
        }
        coverage_tier = str(coverage_payload.get("coverage_tier") or "").strip()
        coverage_warning_code = str(coverage_payload.get("coverage_warning_code") or "").strip()
        coverage_warning_message = str(coverage_payload.get("coverage_warning_message") or "").strip()
        if reference_count <= 0:
            match_status = "not_run"
            caution_code = "xrd_reference_library_unavailable"
            caution_message = (
                "No XRD provider index is currently available for qualitative phase matching."
            )
        else:
            match_status = decision["match_status"]
            caution_code = ""
            caution_message = ""
            if match_status == "inconclusive":
                reason = str(top_candidate_summary.get("top_candidate_reason_below_threshold") or "").strip()
                if reason:
                    reason = f" Primary limiting factors: {reason}."
                caution_code = "xrd_inconclusive"
                caution_message = (
                    "A best-ranked candidate was identified, but its match confidence is low, so phase identity was not confirmed."
                    f"{reason} Interpret as a screening result rather than a confirmed identification."
                )
                if coverage_warning_message:
                    caution_message = f"{caution_message} Hosted coverage note: {coverage_warning_message}"
            elif not matched:
                reason = str(top_candidate_summary.get("top_candidate_reason_below_threshold") or "").strip()
                if reason:
                    reason = f" Primary limiting factors: {reason}."
                caution_code = "xrd_no_match"
                caution_message = (
                    "A best-ranked candidate was identified, but it did not meet the configured qualitative acceptance threshold."
                    " The candidate shows partial peak agreement, but unmatched major peaks and/or limited coverage prevent an accepted phase call."
                    f"{reason} Interpret as a screening result rather than a confirmed identification."
                )
                if coverage_warning_message:
                    caution_message = f"{caution_message} Hosted coverage note: {coverage_warning_message}"
        return {
            "request_id": request_id,
            "analysis_type": "XRD",
            "match_status": match_status,
            "candidate_count": len(rows),
            "rows": rows,
            "caution_code": caution_code,
            "caution_message": caution_message,
            "library_provider": str(top.get("library_provider") or "") if top else "",
            "library_package": str(top.get("library_package") or "") if top else "",
            "library_version": str(top.get("library_version") or "") if top else "",
            "library_access_mode": self._current_library_access_mode(modality="XRD"),
            "library_result_source": "cloud_search",
            "library_provider_scope": provider_scope,
            "library_offline_limited_mode": False,
            "summary": {
                "match_status": match_status,
                "top_phase_id": top.get("candidate_id") if matched and top else None,
                "top_phase": top.get("candidate_name") if matched and top else None,
                "top_phase_score": round(top_score, 4),
                "reference_candidate_count": int(reference_count),
                "xrd_provider_candidate_counts": provider_candidate_counts,
                "xrd_coverage_tier": coverage_tier,
                "xrd_coverage_warning_code": coverage_warning_code,
                "xrd_coverage_warning_message": coverage_warning_message,
                "xrd_seed_coverage_only": coverage_tier == "seed_dev",
                "confidence_band": decision["confidence_band"],
                "caution_code": caution_code,
                "caution_message": caution_message,
                "library_provider": str(top.get("library_provider") or "") if top else "",
                "library_package": str(top.get("library_package") or "") if top else "",
                "library_version": str(top.get("library_version") or "") if top else "",
                **top_candidate_summary,
            },
        }

    def _authorize(self, *, authorization: str | None, modality: str) -> dict[str, Any]:
        claims = self._decode_bearer_token(authorization)
        subject_key = str(claims.get("sub") or "anonymous")
        self._enforce_rate_limit(subject_key=subject_key, modality=modality)
        return claims

    def _audit_search(
        self,
        *,
        request_id: str,
        claims: Mapping[str, Any],
        modality: str,
        provider_scope: list[str],
        candidate_count: int,
        source: str,
    ) -> None:
        self._append_audit(
            {
                "request_id": request_id,
                "modality": modality,
                "license_hash": str(claims.get("sub") or ""),
                "license_status": str(claims.get("status") or ""),
                "provider_scope": provider_scope,
                "candidate_count": int(candidate_count),
                "timestamp": _utc_now_iso(),
                "source": source,
            }
        )

    def search_spectral(
        self,
        *,
        analysis_type: str,
        request_payload: Mapping[str, Any],
        authorization: str | None,
    ) -> dict[str, Any]:
        from core.batch_runner import (
            _apply_spectral_smoothing,
            _detect_spectral_peaks,
            _normalize_spectral_signal,
            _rank_spectral_matches,
            _sorted_axis_signal,
            spectral_prerank_shortlist,
        )

        token = str(analysis_type or "").upper()
        if token not in {"FTIR", "RAMAN"}:
            raise HTTPException(status_code=400, detail=f"Unsupported analysis_type for spectral cloud search: {analysis_type}")
        claims = self._authorize(authorization=authorization, modality=token)
        request_id = f"libreq_{uuid.uuid4().hex}"
        axis = _coerce_float_array(list(request_payload.get("axis") or []))
        signal = _coerce_float_array(list(request_payload.get("signal") or []))
        if axis.size <= 2 or signal.size != axis.size:
            raise HTTPException(status_code=400, detail="axis and signal arrays are required and must have equal length.")
        axis, signal = _sorted_axis_signal(axis, signal)
        smoothed = _apply_spectral_smoothing(signal, {"method": "none"})
        normalized_signal, _, _ = _normalize_spectral_signal(smoothed, {"method": "vector"})
        top_n = max(1, int(request_payload.get("top_n") or 5))
        minimum_score = float(request_payload.get("minimum_score") or 0.45)
        metric = str(request_payload.get("metric") or "cosine").strip().lower() or "cosine"
        peak_config = {"prominence": 0.05, "min_distance": 6, "max_peaks": 12}
        preprocessing = request_payload.get("preprocessing_metadata") or {}
        requested_peaks = preprocessing.get("peak_detection") or {}
        peak_config.update({
            key: requested_peaks[key]
            for key in ("prominence", "min_distance", "max_peaks", "distance")
            if requested_peaks.get(key) is not None
        })
        observed_peaks, _, _ = _detect_spectral_peaks(axis, normalized_signal, peak_config)
        top_n_internal = top_n if token != "RAMAN" else max(top_n * 5, 10)
        matching_config = {"metric": metric, "top_n": top_n_internal, "minimum_score": minimum_score}
        # Hosted catalogs expose a flat index: rank only the candidates its bulk prerank keeps,
        # which yields the same rows as ranking all of them. Lookalike catalogs only list entries.
        build_index = getattr(self.hosted_catalog, "candidate_index", None)
        index = build_index(token) if callable(build_index) else None
        if index is not None:
            picked = spectral_prerank_shortlist(
                index, axis=axis, query_signal=normalized_signal, matching_config=matching_config
            )
            references = sorted((index.reference(int(i)) for i in picked), key=_hosted_row_sort_key)
        else:
            references = self.hosted_catalog.load_entries(token)
        demo_fallback_used = False
        if not references and (index is None or len(index) == 0) and demo_references_allowed():
            references = load_demo_spectral_references(token)
            demo_fallback_used = bool(references)
        rows = _rank_spectral_matches(
            axis=axis,
            query_signal=normalized_signal,
            observed_peaks=observed_peaks,
            references=references,
            matching_config=matching_config,
            peak_config=peak_config,
        )
        ranked_ids = {str(row.get("candidate_id") or "") for row in rows}
        reference_lookup = self._reference_lookup(
            [reference for reference in references if str(reference.get("candidate_id") or "") in ranked_ids]
        )
        rows = self._attach_hosted_row_provenance(rows, reference_lookup=reference_lookup)
        if token == "RAMAN":
            rows = self._collapse_ranked_rows_by_material(
                rows,
                reference_lookup=reference_lookup,
                top_n=top_n,
            )
        else:
            rows = rows[:top_n]
            for rank, item in enumerate(rows, start=1):
                item["rank"] = rank
        response = self._build_spectral_response(
            analysis_type=token,
            request_id=request_id,
            rows=rows,
            minimum_score=minimum_score,
        )
        if demo_fallback_used:
            response["library_access_mode"] = "limited_cached_fallback"
            response["library_result_source"] = "demo_seed_reference_library"
            response["library_offline_limited_mode"] = True
        response = self._attach_hosted_summary_provenance(
            response,
            reference_lookup=reference_lookup,
        )
        if demo_fallback_used:
            response["summary"]["library_access_mode"] = "limited_cached_fallback"
            response["summary"]["library_result_source"] = "demo_seed_reference_library"
        self._audit_search(
            request_id=request_id,
            claims=claims,
            modality=token,
            provider_scope=list(response.get("library_provider_scope") or []),
            candidate_count=int(response.get("candidate_count") or 0),
            source="cloud_search",
        )
        return response

    def search_xrd(
        self,
        *,
        request_payload: Mapping[str, Any],
        authorization: str | None,
    ) -> dict[str, Any]:
        from core.batch_runner import (
            XRD_DEFAULT_BASELINE_SMOOTHING_DEG,
            XRD_DEFAULT_BASELINE_WINDOW_DEG,
            XRD_DEFAULT_MAX_SHIFT_DEG,
            XRD_DEFAULT_PEAK_DISTANCE_DEG,
            XRD_DEFAULT_SMOOTHING_WINDOW_DEG,
            _apply_xrd_smoothing,
            _detect_xrd_peaks,
            _estimate_xrd_baseline,
            _rank_xrd_phase_candidates,
            rank_xrd_candidates_indexed,
            _sorted_axis_signal,
            resolve_xrd_degree_windows,
        )

        claims = self._authorize(authorization=authorization, modality="XRD")
        request_id = f"libreq_{uuid.uuid4().hex}"

        observed_peaks: list[dict[str, float]] = []
        for peak in list(request_payload.get("observed_peaks") or []):
            if not isinstance(peak, Mapping):
                continue
            try:
                position = float(peak.get("position")) if peak.get("position") not in (None, "") else None
            except (TypeError, ValueError):
                position = None
            try:
                d_spacing = float(peak.get("d_spacing")) if peak.get("d_spacing") not in (None, "") else None
            except (TypeError, ValueError):
                d_spacing = None
            if position is None and d_spacing is None:
                continue
            try:
                intensity = float(peak.get("intensity") or 1.0)
            except (TypeError, ValueError):
                intensity = 1.0
            payload = {"intensity": float(max(intensity, 1e-9))}
            if position is not None:
                payload["position"] = float(position)
            if d_spacing is not None:
                payload["d_spacing"] = float(d_spacing)
            observed_peaks.append(payload)

        axis_role = str(request_payload.get("xrd_axis_role") or "").strip().lower()
        axis_unit = str(request_payload.get("xrd_axis_unit") or "").strip().lower()
        observed_space = (
            "d_spacing"
            if axis_role in {"d_spacing", "d"} or axis_unit in {"angstrom", "a", "d_spacing", "d"}
            else "two_theta"
        )
        wavelength = request_payload.get("xrd_wavelength_angstrom")
        try:
            wavelength_angstrom = float(wavelength) if wavelength not in (None, "") else None
        except (TypeError, ValueError):
            wavelength_angstrom = None
        if not observed_peaks:
            axis = _coerce_float_array(list(request_payload.get("axis") or []))
            signal = _coerce_float_array(list(request_payload.get("signal") or []))
            if axis.size >= 3 and signal.size == axis.size:
                axis, signal = _sorted_axis_signal(axis, signal)
                smoothing_cfg = {"method": "savgol", "window_deg": XRD_DEFAULT_SMOOTHING_WINDOW_DEG, "polyorder": 3}
                baseline_cfg = {
                    "method": "rolling_minimum",
                    "window_deg": XRD_DEFAULT_BASELINE_WINDOW_DEG,
                    "smoothing_window_deg": XRD_DEFAULT_BASELINE_SMOOTHING_DEG,
                }
                peak_cfg = {
                    "method": "scipy_find_peaks",
                    "prominence": 0.08,
                    "distance_deg": XRD_DEFAULT_PEAK_DISTANCE_DEG,
                    "width": 2,
                    "max_peaks": 12,
                }
                resolve_xrd_degree_windows(
                    axis,
                    smoothing_cfg,
                    baseline_cfg,
                    peak_cfg,
                    observed_space=observed_space,
                    wavelength_angstrom=wavelength_angstrom,
                )
                smoothed = _apply_xrd_smoothing(signal, smoothing_cfg)
                baseline = _estimate_xrd_baseline(smoothed, baseline_cfg)
                corrected = np.maximum(smoothed - baseline, 0.0)
                observed_peaks, _resolved = _detect_xrd_peaks(axis, corrected, peak_cfg)
        minimum_score = float(request_payload.get("minimum_score") or 0.42)
        top_n = max(1, int(request_payload.get("top_n") or 5))
        client_matching = dict((request_payload.get("preprocessing_metadata") or {}).get("matching") or {})
        try:
            max_shift_deg = float(client_matching.get("max_shift_deg", XRD_DEFAULT_MAX_SHIFT_DEG))
        except (TypeError, ValueError):
            max_shift_deg = XRD_DEFAULT_MAX_SHIFT_DEG
        if not np.isfinite(max_shift_deg) or max_shift_deg < 0.0:
            max_shift_deg = XRD_DEFAULT_MAX_SHIFT_DEG
        matching_config = {
            "metric": "peak_overlap_weighted",
            "tolerance_deg": 0.28,
            "top_n": top_n,
            "minimum_score": minimum_score,
            "intensity_weight": 0.35,
            "major_peak_fraction": 0.4,
            "max_shift_deg": max_shift_deg,
        }
        # The request carries the scanned axis; reference peaks outside it
        # cannot be observed and are left out of the score.
        request_axis = _coerce_float_array(list(request_payload.get("axis") or []))
        request_axis = request_axis[np.isfinite(request_axis)] if request_axis.size else request_axis
        if request_axis.size >= 2:
            matching_config["observed_range"] = [float(np.min(request_axis)), float(np.max(request_axis))]
        matching_peaks = [dict(item) for item in observed_peaks]
        if observed_space == "d_spacing":
            for peak in matching_peaks:
                if "d_spacing" not in peak and peak.get("position") not in (None, ""):
                    peak["d_spacing"] = float(peak["position"])
                if wavelength_angstrom is not None:
                    peak["wavelength_angstrom"] = float(wavelength_angstrom)
        # Hosted catalogs expose a flat index; lookalike catalogs (tests, plugins) may only list entries.
        build_index = getattr(self.hosted_catalog, "candidate_index", None)
        index = build_index("XRD") if callable(build_index) else None
        references: list[dict[str, Any]] = [] if index is not None else self.hosted_catalog.load_entries("XRD")
        search_stats: dict[str, Any] = {}
        if not references and (index is None or len(index) == 0) and demo_references_allowed():
            references = load_demo_xrd_references()
        coverage_details = dict((self.hosted_catalog.coverage().get("XRD") or {}))
        if not coverage_details.get("total_candidate_count") and references:
            coverage_details = {
                "total_candidate_count": len(references),
                "deduped_candidate_count": len(references),
                "coverage_tier": "seed_dev",
                "coverage_warning_code": "xrd_seed_coverage_only",
                "coverage_warning_message": (
                    f"XRD hosted coverage is using the bundled demo seed ({len(references)} candidates). "
                    "Matching is available for demo screening, but no-match outcomes can still reflect insufficient corpus depth."
                ),
                "provider_candidate_counts": {
                    str(provider): sum(1 for row in references if str(row.get("provider") or "") == str(provider))
                    for provider in sorted({str(row.get("provider") or "Demo XRD") for row in references})
                },
            }
        if index is not None and len(index) > 0:
            rows, search_stats, ranked_references = rank_xrd_candidates_indexed(
                observed_peaks=matching_peaks,
                index=index,
                matching_config=matching_config,
                comparison_space=observed_space,
                wavelength_angstrom=wavelength_angstrom,
            )
            reference_lookup = self._reference_lookup(list(ranked_references.values()))
            reference_count = len(index)
        else:
            reference_lookup = self._reference_lookup(references)
            rows = _rank_xrd_phase_candidates(
                observed_peaks=matching_peaks,
                references=references,
                matching_config=matching_config,
                comparison_space=observed_space,
                wavelength_angstrom=wavelength_angstrom,
            )
            reference_count = len(references)
        rows = self._attach_hosted_row_provenance(rows, reference_lookup=reference_lookup)
        response = self._build_xrd_response(
            request_id=request_id,
            rows=rows,
            minimum_score=minimum_score,
            metadata={
                "xrd_axis_role": request_payload.get("xrd_axis_role"),
                "xrd_axis_unit": request_payload.get("xrd_axis_unit"),
                "xrd_wavelength_angstrom": wavelength_angstrom,
                "import_review_required": bool(request_payload.get("import_metadata", {}).get("import_review_required")),
            },
            observed_space=observed_space,
            reference_count=reference_count,
            coverage_details=coverage_details,
        )
        if search_stats:
            response.setdefault("summary", {})["xrd_search_stats"] = search_stats
        response = self._attach_hosted_summary_provenance(
            response,
            reference_lookup=reference_lookup,
        )
        self._audit_search(
            request_id=request_id,
            claims=claims,
            modality="XRD",
            provider_scope=list(response.get("library_provider_scope") or []),
            candidate_count=int(response.get("candidate_count") or 0),
            source="cloud_search",
        )
        return response

    def providers(self, *, authorization: str | None) -> dict[str, Any]:
        claims = self._authorize(authorization=authorization, modality="META")
        request_id = f"libreq_{uuid.uuid4().hex}"
        rows = self.hosted_catalog.providers()
        self._audit_search(
            request_id=request_id,
            claims=claims,
            modality="META",
            provider_scope=[item["provider_id"] for item in rows],
            candidate_count=len(rows),
            source="cloud_search",
        )
        return {
            "request_id": request_id,
            "providers": rows,
            "library_access_mode": self._current_library_access_mode(),
        }

    def coverage(self, *, authorization: str | None) -> dict[str, Any]:
        claims = self._authorize(authorization=authorization, modality="META")
        request_id = f"libreq_{uuid.uuid4().hex}"
        coverage = self.hosted_catalog.coverage()
        self._audit_search(
            request_id=request_id,
            claims=claims,
            modality="META",
            provider_scope=sorted(
                {
                    str(provider_id)
                    for item in coverage.values()
                    if isinstance(item, Mapping)
                    for provider_id in ((item.get("providers") or {}) if isinstance(item.get("providers"), Mapping) else {})
                }
            ),
            candidate_count=sum(int((item or {}).get("total_candidate_count") or 0) for item in coverage.values()),
            source="cloud_search",
        )
        return {
            "request_id": request_id,
            "coverage": coverage,
            "library_access_mode": self._current_library_access_mode(),
        }

    def prefetch(self, *, request_payload: Mapping[str, Any], authorization: str | None) -> dict[str, Any]:
        claims = self._authorize(authorization=authorization, modality="PREFETCH")
        request_id = f"libreq_{uuid.uuid4().hex}"
        package_ids = request_payload.get("package_ids")
        if package_ids is not None and not isinstance(package_ids, list):
            raise HTTPException(status_code=400, detail="package_ids must be an array when provided.")
        status = self.manager.sync(
            package_ids=[str(item) for item in (package_ids or [])],
            force=bool(request_payload.get("force")),
        )
        self._audit_search(
            request_id=request_id,
            claims=claims,
            modality="PREFETCH",
            provider_scope=[],
            candidate_count=int(status.get("fallback_entry_count") or 0),
            source="limited_fallback_cache",
        )
        return {
            "request_id": request_id,
            "status": "ok",
            "synced_package_ids": [item.package_id for item in self.manager.installed_packages()],
            "fallback_package_count": int(status.get("fallback_package_count") or 0),
            "fallback_entry_count": int(status.get("fallback_entry_count") or 0),
        }


_SERVICE_INSTANCE: ManagedLibraryCloudService | None = None


def get_library_cloud_service() -> ManagedLibraryCloudService:
    global _SERVICE_INSTANCE
    if _SERVICE_INSTANCE is None:
        _SERVICE_INSTANCE = ManagedLibraryCloudService()
    return _SERVICE_INSTANCE
