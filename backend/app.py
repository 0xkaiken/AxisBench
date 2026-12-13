"""FastAPI app for incremental MaterialScope desktop backend tranches."""

from __future__ import annotations

import base64
import binascii
import functools
import hmac
import io
import uuid
from datetime import datetime
import ipaddress
from pathlib import Path
from collections.abc import Callable, Mapping
from typing import Any

import httpx
import plotly.graph_objects as go
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response

from backend import BACKEND_API_VERSION
from backend.detail import (
    build_dataset_data,
    build_dataset_detail,
    build_result_detail,
    normalize_compare_workspace,
    update_compare_workspace,
)
from backend.exports import (
    build_export_preparation,
    generate_methods_text,
    generate_report_docx_artifact,
    generate_results_csv_artifact,
    generate_results_xlsx_artifact,
    generate_report_pdf_artifact,
)
from backend.analysis_state import comparison_curve, resolve_analysis_state
from backend.library_cloud_service import ManagedLibraryCloudService
from backend.models import (
    ActiveDatasetResponse,
    ActiveDatasetUpdateRequest,
    AnalysisRunRequest,
    AnalysisRunResponse,
    AnalysisStateCurvesResponse,
    BatchRunRequest,
    BatchRunResponse,
    CompareCurvesRequest,
    CompareSelectionResponse,
    CompareSelectionUpdateRequest,
    CompareWorkspaceResponse,
    CompareWorkspaceUpdateRequest,
    DatasetDataResponse,
    DatasetDetailResponse,
    DatasetImportRequest,
    DatasetImportResponse,
    DatasetsListResponse,
    DeconvolutionRunRequest,
    DeconvolutionRunResponse,
    ExportArtifactResponse,
    ExportGenerateRequest,
    ExportPreparationResponse,
    HealthResponse,
    KineticsRunRequest,
    KineticsRunResponse,
    LibraryCatalogResponse,
    LibraryCloudAuthTokenResponse,
    LibraryCoverageResponse,
    LibraryPrefetchRequest,
    LibraryPrefetchResponse,
    LibraryProvidersResponse,
    LibrarySearchResponse,
    LibraryStatusResponse,
    LibrarySyncRequest,
    LibrarySyncResponse,
    LiteratureCompareRequest,
    LiteratureCompareResponse,
    MethodsTextResponse,
    PresetDeleteResponse,
    PresetExportResponse,
    PresetImportRequest,
    PresetImportResponse,
    PresetListResponse,
    PresetLoadResponse,
    PresetRestoreSummary,
    PresetSaveRequest,
    PresetSaveResponse,
    PresetSummary,
    ProjectLoadRequest,
    ProjectLoadResponse,
    ProjectSaveRequest,
    ProjectSaveResponse,
    ProjectSummary,
    RecipeCheckResponse,
    RecipeDiffRequest,
    RecipeDiffResponse,
    ResultDetailResponse,
    ResultFigureRegisterRequest,
    ResultFigureRegisterResponse,
    ResultRecipeResponse,
    ResultReplayRequest,
    ResultReplayResponse,
    ResultsListResponse,
    SpectralLibrarySearchRequest,
    UserSettingsResponse,
    UserSettingsUpdateRequest,
    OpenAlexKeyStatusResponse,
    OpenAlexKeyUpdateRequest,
    ValidationSummary,
    VersionResponse,
    WorkspaceContextResponse,
    WorkspaceBrandingResponse,
    WorkspaceBrandingUpdateRequest,
    WorkspaceCreateResponse,
    WorkspaceSummaryResponse,
    XRDLibrarySearchRequest,
)
from backend.recipe_check import check_recipe
from backend.store import ProjectStore
from backend.workspace import (
    add_history_event,
    normalize_branding_payload,
    normalize_workspace_state,
    remove_dataset_from_workspace,
    summarize_dataset,
    summarize_result,
    unique_dataset_key,
)
from backend.workspace_context import build_workspace_context, set_active_dataset, update_compare_selection
from core.axis_labels import build_axis_title
from core.data_io import read_thermal_data
from core.execution_engine import run_batch_analysis, run_single_analysis
from core.modalities import analysis_state_key, stable_analysis_types
from core.literature_compare import attach_literature_package, compare_result_to_literature
from core.processing_schema import update_method_context, update_processing_step
from core.signal_comparison import Curve
from core.figure_render import FIGURE_THEMES, is_theme_variant_key, render_plotly_figure_png, theme_variant_key
from core.literature_provider import (
    LiteratureProvider,
    MultiLiteratureProviderAggregator,
    OpenAlexLikeLiteratureProvider,
    build_openalex_like_client,
    default_literature_provider_registry,
    fetch_openalex_rate_limit,
    literature_fixture_fallback_enabled,
    openalex_literature_env_configured,
    resolve_literature_providers,
)
from core.project_io import (
    MAX_PROJECT_ARCHIVE_BYTES,
    PROJECT_EXTENSION,
    load_project_archive,
    save_project_archive,
)
from core.recipe import (
    RecipeDatasetMismatchError,
    RecipeError,
    diff_result_recipes,
    replay_result_recipe,
)
from core.open_reference_pack import OpenReferencePack
from core.reference_library import ReferenceLibraryManager, get_reference_library_manager
from core.result_serialization import split_valid_results
from core.validation import validate_thermal_dataset
from utils.diagnostics import serialize_support_snapshot
from utils.license_manager import APP_VERSION, commercial_mode_enabled, load_license_state

load_dotenv(dotenv_path=Path(__file__).resolve().parents[1] / ".env", override=False)


def _require_token(expected_token: str | None, provided_token: str | None) -> None:
    if expected_token and not (
        provided_token
        and hmac.compare_digest(
            str(provided_token).encode("utf-8"), str(expected_token).encode("utf-8")
        )
    ):
        raise HTTPException(status_code=401, detail="Invalid or missing API token.")


_PUBLIC_API_PATHS = (
    "/health",
    "/api/me",
    "/auth",
    "/app",
    "/landing",
    "/open-data",
    "/robots.txt",
    "/sitemap.xml",
    # Technique pages, dash_app.public_surface.TECHNIQUE_PAGES.
    "/xrd-phase-identification",
    "/ftir-spectrum-analysis",
    "/raman-spectrum-analysis",
    "/dsc-analysis",
    "/tga-analysis",
)


def _is_public_api_path(path: str) -> bool:
    """Routes exempt from the data-plane principal requirement (PR-26).

    When web auth is enabled everything else — workspace, datasets, analysis,
    exports, presets — requires a verified user principal or the service
    token. ``/health`` stays open for container healthchecks.
    """
    if path == "/":
        return True
    return any(path == p or path.startswith(f"{p}/") for p in _PUBLIC_API_PATHS)


# Upload ceilings. Base64 is decoded in memory before any parser sees it, so
# the limit is checked against the encoded length first and the decoded length
# again afterwards. Without this a single request can exhaust the container.
MAX_DATASET_BYTES = 32 * 1024 * 1024
MAX_DATASET_ROWS = 2_000_000
MAX_FIGURE_BYTES = 20 * 1024 * 1024
MAX_BRANDING_LOGO_BYTES = 2 * 1024 * 1024

# Ceilings on the raw HTTP body. Pydantic parses the JSON before an endpoint
# runs, so a per-field check happens after the payload is already in memory.
# These are enforced from Content-Length, before the body is read at all.
MAX_REQUEST_BODY_BYTES = 48 * 1024 * 1024
MAX_PROJECT_ARCHIVE_BODY_BYTES = 100 * 1024 * 1024
_PROJECT_ARCHIVE_PATH = "/project/load"


def _format_byte_limit(size: int) -> str:
    if size >= 1024 * 1024:
        return f"{size // (1024 * 1024)} MiB"
    if size >= 1024:
        return f"{size // 1024} KiB"
    return f"{size} bytes"


def _decode_base64_field(
    payload: str, *, field_name: str, max_bytes: int | None = None
) -> bytes:
    if max_bytes is not None:
        # Four base64 characters carry three bytes; reject oversized input
        # before it is decoded so the allocation never happens.
        max_chars = ((int(max_bytes) + 2) // 3) * 4
        if len(payload) > max_chars:
            raise HTTPException(
                status_code=413,
                detail=f"{field_name} exceeds the {_format_byte_limit(max_bytes)} limit.",
            )
    try:
        data = base64.b64decode(payload.encode("ascii"), validate=True)
    except (ValueError, binascii.Error) as exc:
        raise HTTPException(status_code=400, detail=f"{field_name} is not valid base64: {exc}") from exc
    if max_bytes is not None and len(data) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"{field_name} exceeds the {_format_byte_limit(max_bytes)} limit.",
        )
    return data


def non_loopback_bind_warning(*, host: str | None, api_token: str | None) -> str | None:
    """Return a startup warning when an unauthenticated bind may be remote.

    Local-first behavior is intentionally unchanged: the service stays open by
    default because Docker requires a non-loopback bind and an auto-generated
    token would lock out the bundled Dash UI and break existing setups. Callers
    print a non-None result at startup. ``/health`` stays unauthenticated.
    """
    if api_token:
        return None
    label = str(host or "")
    try:
        if ipaddress.ip_address(label.strip()).is_loopback:
            return None
    except ValueError:
        if label.strip().lower() == "localhost":
            return None
    return (
        f"MaterialScope is listening on {label} without an API token; it may be "
        "reachable from other hosts depending on the deployment network. "
        "Restart with --token to require X-TA-Token."
    )


def _model_payload(model: Any) -> dict[str, Any]:
    if hasattr(model, "model_dump"):
        return dict(model.model_dump())
    if hasattr(model, "dict"):
        return dict(model.dict())
    return dict(model or {})


def _project_summary(project_state: dict) -> ProjectSummary:
    valid_results, _issues = split_valid_results(project_state.get("results", {}) or {})
    return ProjectSummary(
        active_dataset=project_state.get("active_dataset"),
        dataset_count=len(project_state.get("datasets", {}) or {}),
        result_count=len(valid_results),
        figure_count=sum(1 for key in (project_state.get("figures", {}) or {}) if not is_theme_variant_key(key)),
        analysis_history_count=len(project_state.get("analysis_history", []) or []),
    )


def _normalize_stable_analysis_error(detail: str) -> str:
    token = str(detail or "")
    if token.startswith("Unsupported stable analysis_type:"):
        return f"analysis_type must be one of: {', '.join(stable_analysis_types())}."
    return token


def _finite_float_list(values: Any) -> list[float]:
    if values is None:
        return []
    out: list[float] = []
    for item in list(values):
        try:
            parsed = float(item)
        except (TypeError, ValueError):
            return []
        if parsed != parsed or parsed in (float("inf"), float("-inf")):
            return []
        out.append(parsed)
    return out


def _dataset_axis_and_signal(dataset: Any) -> tuple[list[float], list[float]]:
    frame = getattr(dataset, "data", None)
    if frame is None or "temperature" not in frame.columns or "signal" not in frame.columns:
        return [], []
    try:
        import numpy as np

        axis = np.asarray(frame["temperature"], dtype=float)
        signal = np.asarray(frame["signal"], dtype=float)
    except Exception:
        return [], []
    if axis.size == 0 or signal.size == 0:
        return [], []
    finite_mask = np.isfinite(axis) & np.isfinite(signal)
    axis = axis[finite_mask]
    signal = signal[finite_mask]
    if axis.size == 0:
        return [], []
    order = np.argsort(axis)
    axis = axis[order]
    signal = signal[order]
    unique_axis, unique_idx = np.unique(axis, return_index=True)
    return unique_axis.tolist(), signal[unique_idx].tolist()


_SPECTRAL_SNAPSHOT_TYPES = {"FTIR", "RAMAN"}


def _snapshot_axis_titles(
    *,
    analysis_type: str,
    dataset: Any,
    state_payload: dict[str, Any],
) -> tuple[str, str]:
    token = str(analysis_type or "").strip().upper()
    payload = state_payload if isinstance(state_payload, dict) else {}
    units = getattr(dataset, "units", {}) or {}
    metadata = getattr(dataset, "metadata", {}) or {}

    processing = payload.get("processing")
    if not isinstance(processing, Mapping):
        processing = {}
    method_context = processing.get("method_context")
    if not isinstance(method_context, Mapping):
        method_context = {}
    diagnostics = payload.get("diagnostics")
    if not isinstance(diagnostics, Mapping):
        diagnostics = {}

    x_unit = units.get("temperature")
    y_unit = units.get("signal")
    signal_kind: str | None = None

    if token in _SPECTRAL_SNAPSHOT_TYPES:
        role_key = "ftir_signal_role" if token == "FTIR" else "raman_signal_role"
        signal_kind = str(diagnostics.get("signal_role") or method_context.get(role_key) or "").strip() or None
        # The processed curves carry the effective unit (absorbance after a
        # %T conversion), not the imported one.
        y_unit = payload.get("signal_unit") or y_unit
        if diagnostics.get("inverted_for_transmittance"):
            signal_kind = "inverted_transmittance"
    elif token == "XRD":
        x_unit = (
            method_context.get("xrd_axis_unit")
            or metadata.get("xrd_axis_unit")
            or units.get("temperature")
            or x_unit
        )
        signal_kind = "intensity"

    return (
        build_axis_title(token, "x", detected_unit=x_unit),
        build_axis_title(token, "y", detected_unit=y_unit, signal_kind=signal_kind),
    )


def _build_result_snapshot_figure(
    *,
    analysis_type: str,
    dataset_key: str,
    dataset: Any,
    state_payload: dict[str, Any],
) -> go.Figure | None:
    payload = state_payload or {}
    x_axis_title, y_axis_title = _snapshot_axis_titles(
        analysis_type=analysis_type,
        dataset=dataset,
        state_payload=payload,
    )
    state_axis = _finite_float_list(payload.get("axis"))
    if not state_axis:
        state_axis = _finite_float_list(payload.get("temperature"))
    raw_axis, raw_signal = _dataset_axis_and_signal(dataset)
    axis = state_axis or raw_axis
    if not axis:
        return None

    def _series(name: str) -> list[float]:
        values = _finite_float_list((state_payload or {}).get(name))
        if values and len(values) == len(axis):
            return values
        return []

    smoothed = _series("smoothed")
    baseline = _series("baseline")
    corrected = _series("corrected")
    dtg = _series("dtg")
    if raw_signal and len(raw_signal) != len(axis):
        raw_signal = []
    # A processed spectrum is converted, inverted or normalised, so the
    # imported signal is in another unit: on one axis it pins the processed
    # curve to the floor. The FTIR/Raman pages hide it the same way.
    if str(analysis_type or "").upper() in _SPECTRAL_SNAPSHOT_TYPES and (smoothed or corrected):
        raw_signal = []

    primary = corrected or smoothed or raw_signal
    if not primary:
        return None

    fig = go.Figure()
    has_overlay = bool(corrected or smoothed)
    if raw_signal:
        fig.add_trace(
            go.Scatter(
                x=axis,
                y=raw_signal,
                mode="lines",
                name="Raw Signal",
                line=dict(color="#9CA3AF", width=1.2),
                opacity=0.32 if has_overlay else 0.9,
            )
        )
    if smoothed:
        fig.add_trace(
            go.Scatter(
                x=axis,
                y=smoothed,
                mode="lines",
                name="Smoothed",
                line=dict(color="#2563EB", width=1.8),
                opacity=0.9 if corrected else 1.0,
            )
        )
    if baseline:
        fig.add_trace(
            go.Scatter(
                x=axis,
                y=baseline,
                mode="lines",
                name="Baseline",
                line=dict(color="#64748B", width=1.1, dash="dash"),
                opacity=0.75,
            )
        )
    if corrected:
        fig.add_trace(
            go.Scatter(
                x=axis,
                y=corrected,
                mode="lines",
                name="Corrected",
                line=dict(color="#111827", width=2.6),
            )
        )
    if dtg:
        fig.add_trace(
            go.Scatter(
                x=axis,
                y=dtg,
                mode="lines",
                name="DTG",
                line=dict(color="#059669", width=1.4, dash="dot"),
                opacity=0.8,
            )
        )

    fig.update_layout(
        title=f"{str(analysis_type or '').upper()} Analysis - {dataset_key}",
        xaxis_title=x_axis_title,
        yaxis_title=y_axis_title,
        template="plotly_white",
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        margin=dict(l=64, r=28, t=72, b=58),
        width=1200,
        height=620,
    )
    return fig


def _merge_result_artifacts(
    state: dict[str, Any],
    result_id: str,
    record: dict[str, Any],
    *,
    artifacts_update: dict[str, Any],
) -> dict[str, Any]:
    """Merge artifact fields into the saved result and persist into state."""
    artifacts = dict(record.get("artifacts") or {})
    artifacts.update(artifacts_update)
    patched = dict(record)
    patched["artifacts"] = artifacts
    state.setdefault("results", {})[result_id] = patched
    return patched


def _report_figure_label(record: dict[str, Any], figures: dict[str, bytes], requested: str | None = None) -> str:
    """Route the standard Plot Studio label to the same slot as automatic capture."""
    kind = str(record.get("analysis_type") or "").upper()
    dataset_key = str(record.get("dataset_key") or "").strip()
    standard = f"{kind} Analysis - {dataset_key}"
    if requested and requested != standard:
        return requested
    if not (record.get("provenance") or {}).get("replay"):
        return standard

    # Figures (and their theme variants) are keyed project-wide, not by
    # result. A replay must never write through to the source run's PNG.
    stem = f"{kind} Replay - {dataset_key}"
    current = (record.get("artifacts") or {}).get("report_figure_key")
    if current == stem or (isinstance(current, str) and current.startswith(stem + "_")):
        return current
    return unique_dataset_key(figures, stem)


def _auto_register_result_snapshot(
    state: dict[str, Any],
    *,
    result_id: str,
    record: dict[str, Any],
    state_payload: dict[str, Any],
    analysis_type: str,
) -> dict[str, Any] | None:
    dataset_key = str(record.get("dataset_key") or "").strip()
    if not dataset_key:
        _merge_result_artifacts(
            state,
            result_id,
            record,
            artifacts_update={
                "report_figure_status": "failed",
                "report_figure_error": "missing_dataset_key",
            },
        )
        return None
    datasets = state.get("datasets") or {}
    dataset = datasets.get(dataset_key)
    if dataset is None:
        _merge_result_artifacts(
            state,
            result_id,
            record,
            artifacts_update={
                "report_figure_status": "failed",
                "report_figure_error": f"dataset_not_in_workspace:{dataset_key}",
            },
        )
        return None

    record = (state.get("results") or {}).get(result_id) or record
    figures = state.setdefault("figures", {})
    artifacts = dict(record.get("artifacts") or {})

    existing_keys = artifacts.get("figure_keys")
    keys: list[str] = []
    if isinstance(existing_keys, list):
        for item in existing_keys:
            if isinstance(item, str) and item and item not in keys:
                keys.append(item)
    for key in keys:
        if key in figures:
            if not artifacts.get("report_figure_key"):
                artifacts["report_figure_key"] = key
            artifacts["report_figure_status"] = "captured"
            artifacts["report_figure_error"] = ""
            _merge_result_artifacts(state, result_id, record, artifacts_update=artifacts)
            return {"figure_key": key, "reused": True, "status": "captured"}

    label = _report_figure_label(record, figures)
    figure = _build_result_snapshot_figure(
        analysis_type=analysis_type,
        dataset_key=dataset_key,
        dataset=dataset,
        state_payload=state_payload,
    )
    if figure is None:
        _merge_result_artifacts(
            state,
            result_id,
            record,
            artifacts_update={
                "report_figure_status": "failed",
                "report_figure_error": "snapshot_figure_unavailable: no plottable series for axis/primary",
            },
        )
        return None

    from core.figure_layout import harmonize_result_figure

    harmonize_result_figure(figure, width=1200, height=620)
    png_bytes, render_meta = render_plotly_figure_png(figure, width=1200, height=620, scale=2)
    if not png_bytes:
        _merge_result_artifacts(
            state,
            result_id,
            record,
            artifacts_update={
                "report_figure_status": "failed",
                "report_figure_error": f"png_render_failed:{render_meta or 'unknown'}",
            },
        )
        return None

    figures[label] = png_bytes
    # A new run's snapshot replaces the label; themed captures of the old run go with it.
    for theme in FIGURE_THEMES:
        figures.pop(theme_variant_key(label, theme), None)
    if label not in keys:
        keys.append(label)
    artifacts["figure_keys"] = keys
    artifacts["report_figure_key"] = label
    artifacts["report_figure_status"] = "captured"
    artifacts["report_figure_error"] = ""

    _merge_result_artifacts(state, result_id, record, artifacts_update=artifacts)
    return {"figure_key": label, "render_mode": render_meta or "kaleido", "status": "captured"}


def _request_owner_id() -> str:
    """Owner id for user-scoped resources, from the verified principal (PR-27).

    ``ProjectStore`` resolves owners itself; preset/archive helpers take it
    explicitly. With no authenticated principal this is the local namespace
    (``u_local``) — the same single-user behavior as before tenancy.
    """
    from backend.ownership import request_owner_id

    return request_owner_id()


def _require_project_state(project_store: ProjectStore, project_id: str) -> dict:
    project_state = project_store.get(project_id)
    if project_state is None:
        raise HTTPException(status_code=404, detail=f"Unknown project_id: {project_id}")
    return project_state


def _resolve_result_record(state: dict, result_id: str) -> dict:
    """Return a valid normalized result record or raise the endpoint's 404/400."""
    results = state.get("results", {}) or {}
    valid_results, issues = split_valid_results(results)
    record = valid_results.get(result_id)
    if record is None:
        if result_id in results:
            issue_text = "; ".join(
                [issue for issue in issues if issue.startswith(f"{result_id}:")]
            ) or "invalid result record"
            raise HTTPException(
                status_code=400,
                detail=f"Result '{result_id}' is present but invalid: {issue_text}",
            )
        raise HTTPException(status_code=404, detail=f"Unknown result_id: {result_id}")
    return record


def _apply_processing_overrides(
    state: dict,
    *,
    analysis_type: str,
    dataset_key: str,
    overrides: Mapping[str, Any],
) -> None:
    """Merge caller-supplied per-step overrides into the workspace analysis-state.

    Overrides are written to ``state[analysis_state_key(...)]["processing"]`` using
    the canonical ``update_processing_step`` / ``update_method_context`` helpers so
    that ``core._build_processing_payload`` picks them up as user-tuned parameters
    that win over the template defaults.
    """
    if not overrides:
        return
    normalized_type = (analysis_type or "").strip().upper()
    if not normalized_type:
        raise ValueError("analysis_type is required to apply processing overrides.")
    skey = analysis_state_key(normalized_type, dataset_key)
    existing_state = state.get(skey) or {}
    processing = dict(existing_state.get("processing") or {})
    for section_name, values in overrides.items():
        if not isinstance(values, Mapping):
            raise ValueError(
                f"processing_overrides[{section_name!r}] must be an object of parameter values."
            )
        if section_name == "method_context":
            processing = update_method_context(
                processing, dict(values), analysis_type=normalized_type
            )
            continue
        try:
            processing = update_processing_step(
                processing, section_name, dict(values), analysis_type=normalized_type
            )
        except ValueError as exc:
            raise ValueError(
                f"Unsupported processing_overrides section '{section_name}' for {normalized_type}."
            ) from exc
    existing_state["processing"] = processing
    state[skey] = existing_state


def _library_status_payload(manager: ReferenceLibraryManager) -> dict:
    license_state = _backend_license_state()
    try:
        if manager.client.configured and (manager.load_manifest() is None or manager.needs_manifest_refresh()):
            status = manager.check_manifest(license_state=license_state, force=True)
        else:
            status = manager.status()
    except Exception:
        status = manager.status()
    return {
        **status,
        "license_status": license_state.get("status"),
    }


def _backend_license_state() -> dict:
    try:
        return load_license_state(app_version=APP_VERSION)
    except Exception as exc:
        return {
            "status": "unlicensed" if commercial_mode_enabled() else "development",
            "message": f"Stored license could not be loaded: {exc}",
            "license": None,
            "source": None,
            "commercial_mode": commercial_mode_enabled(),
        }


def create_app(
    *,
    api_token: str | None = None,
    store: ProjectStore | None = None,
    library_manager: ReferenceLibraryManager | None = None,
    literature_provider_registry: Mapping[str, Callable[[], LiteratureProvider]] | None = None,
    session_secret: str | None = None,
    principal_required: bool = False,
) -> FastAPI:
    """Create a backend app instance with an in-memory project store."""
    app = FastAPI(title="AxisBench Backend", version=BACKEND_API_VERSION)
    project_store = store or ProjectStore()
    global_library_manager = library_manager or get_reference_library_manager()
    cloud_library_service = ManagedLibraryCloudService(global_library_manager)
    literature_provider_registry = dict(literature_provider_registry or default_literature_provider_registry())
    app.state.cloud_library_bootstrap_status = dict(cloud_library_service.bootstrap_status or {})
    cloud_library_service.warm_indexes_in_background()
    open_reference_pack = OpenReferencePack(cloud_library_service.hosted_catalog)

    def _atomic(endpoint: Callable[..., Any]) -> Callable[..., Any]:
        """Run a read-modify-write endpoint under its project's store lock.

        The project id comes from the ``project_id`` path parameter or the
        request body. Only for endpoints without long network waits: every
        other request on that project waits while the lock is held.
        """

        @functools.wraps(endpoint)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            project_id = kwargs.get("project_id") or getattr(kwargs.get("request"), "project_id", None)
            if not project_id:
                return endpoint(*args, **kwargs)
            with project_store.transaction(str(project_id)):
                return endpoint(*args, **kwargs)

        return wrapper

    @app.middleware("http")
    async def _compatibility_header_aliases(request: Request, call_next):
        # Accept MaterialScope header names while preserving legacy backend contracts.
        headers = list(request.scope.get("headers") or [])
        header_lookup = {key.lower(): value for key, value in headers}
        materialscope_token = header_lookup.get(b"x-materialscope-token")
        materialscope_license = header_lookup.get(b"x-materialscope-license")
        if materialscope_token and b"x-ta-token" not in header_lookup:
            headers.append((b"x-ta-token", materialscope_token))
        if materialscope_license and b"x-ta-license" not in header_lookup:
            headers.append((b"x-ta-license", materialscope_license))
        request.scope["headers"] = headers
        return await call_next(request)

    @app.middleware("http")
    async def _resolve_request_principal(request: Request, call_next):
        """Establish the request-scoped authenticated principal (PR-26).

        Trust order: (1) the combined app's auth middleware may have already
        resolved the session cookie into the ASGI scope; (2) a signed
        ``X-MaterialScope-Principal`` header minted server-side for the
        co-located Dash → backend hop. Anything else — including a forged
        header, a service token, or a browser-supplied ``user_id`` — yields an
        anonymous request. The service token never produces a principal.
        """
        from backend.principal import (
            PRINCIPAL_HEADER,
            PRINCIPAL_SCOPE_KEY,
            reset_request_auth,
            set_request_auth,
            verify_principal_token,
        )

        principal = request.scope.get(PRINCIPAL_SCOPE_KEY)
        if principal is None:
            principal = verify_principal_token(
                request.headers.get(PRINCIPAL_HEADER), session_secret
            )
        if principal_required and principal is None:
            # When web auth is enabled, the data plane is not open: every API
            # route outside the public allowlist needs either a verified
            # user principal or the service token (which stays a *service*
            # credential — it grants API access but never a user identity).
            # Authorize the path used by routing. Reconstructing a URL from
            # the untrusted Host header can make a private route look public
            # on older Starlette versions (CVE-2026-48710 / BadHost).
            if not _is_public_api_path(request.scope["path"]):
                provided = (
                    request.headers.get("X-TA-Token")
                    or request.headers.get("X-MaterialScope-Token")
                )
                if not (
                    api_token
                    and provided
                    and hmac.compare_digest(
                        str(provided).encode("utf-8"), str(api_token).encode("utf-8")
                    )
                ):
                    return Response(
                        content='{"detail":"unauthenticated"}',
                        status_code=401,
                        media_type="application/json",
                    )
        request.state.principal = principal
        if principal is not None:
            # The ContextVar drives owner resolution for this request. It is
            # set whenever a principal exists — not only when a signing secret
            # is configured — so request.state.principal and owner attribution
            # can never diverge.
            token = set_request_auth(principal, session_secret or "")
            try:
                return await call_next(request)
            finally:
                reset_request_auth(token)
        return await call_next(request)

    @app.middleware("http")
    async def _reject_oversized_bodies(request: Request, call_next):
        """Refuse an oversized body from Content-Length, before reading it.

        Reading first and validating later costs the allocation the limit is
        meant to prevent: Starlette buffers the body and Pydantic parses it
        before the endpoint's own check runs. Returns without consuming the
        stream, so nothing larger than the ceiling is ever materialised.
        """
        raw_length = request.headers.get("content-length")
        if raw_length and raw_length.isdigit():
            is_archive = request.scope.get("path") == _PROJECT_ARCHIVE_PATH
            limit = MAX_PROJECT_ARCHIVE_BODY_BYTES if is_archive else MAX_REQUEST_BODY_BYTES
            if int(raw_length) > limit:
                return Response(
                    content='{"detail":"Request body is too large."}',
                    status_code=413,
                    media_type="application/json",
                )
        return await call_next(request)

    def _record_cloud_lookup_success(payload: dict[str, Any]) -> None:
        access_mode = str(payload.get("library_access_mode") or "").strip()
        modality = str(payload.get("analysis_type") or "").strip().upper() or None
        if access_mode and access_mode != "cloud_full_access":
            global_library_manager.record_cloud_lookup(
                success=False,
                error=cloud_library_service.empty_catalog_error(modality=modality),
            )
            return
        provider_count: int | None = None
        provider_scope = [str(item).strip() for item in (payload.get("library_provider_scope") or []) if str(item).strip()]
        if provider_scope:
            provider_count = len(set(provider_scope))
        elif isinstance(payload.get("providers"), list):
            provider_count = len(payload["providers"])
        elif isinstance(payload.get("coverage"), dict):
            coverage = payload.get("coverage") or {}
            seen: set[str] = set()
            for row in coverage.values():
                if not isinstance(row, dict):
                    continue
                providers = row.get("providers") or {}
                if isinstance(providers, dict):
                    for provider_id in providers:
                        token = str(provider_id).strip()
                        if token:
                            seen.add(token)
                else:
                    for provider in providers:
                        token = str(provider).strip()
                        if token:
                            seen.add(token)
            provider_count = len(seen)
        if provider_count is not None and provider_count <= 0:
            global_library_manager.record_cloud_lookup(
                success=False,
                error=cloud_library_service.empty_catalog_error(),
            )
            return
        global_library_manager.record_cloud_lookup(success=True, provider_count=provider_count)

    def _record_cloud_lookup_failure(exc: Exception) -> None:
        if isinstance(exc, HTTPException):
            detail = str(exc.detail or "").strip() or str(exc)
        else:
            detail = str(exc or "").strip()
        global_library_manager.record_cloud_lookup(success=False, error=detail)

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(
            reference_library=cloud_library_service.hosted_catalog.searchable_counts(),
        )

    @app.get("/open-data/openspecy.zip", include_in_schema=False)
    def openspecy_reference_pack() -> Response:
        """The Open Specy spectra the library searches, free to download without an account."""
        if not open_reference_pack.available():
            raise HTTPException(status_code=404, detail="No Open Specy data is published on this server.")
        path = open_reference_pack.ready_path()
        if path is None:
            return JSONResponse(
                {"detail": "The pack is being prepared. Try again in a few minutes."},
                status_code=503,
                headers={"Retry-After": "120"},
            )
        return FileResponse(path, media_type="application/zip", filename="axisbench-openspecy-reference-pack.zip")

    @app.get("/api/me", include_in_schema=False)
    def api_me(request: Request):
        """Echo the verified request principal for the co-located app shell.

        Answers the *server-verified* identity only — a forged principal
        header, a service token, or nothing at all yields ``authenticated:
        false``; it never reflects client-supplied identity claims.
        """
        principal = getattr(request.state, "principal", None)
        if principal is None:
            return {"authenticated": False, "user": None}
        from backend.admin import admin_title, is_admin

        admin = is_admin(principal)
        return {
            "authenticated": True,
            "user": principal.public_dict(),
            "is_admin": admin,
            "admin_title": admin_title() if admin else None,
        }

    @app.get("/settings", response_model=UserSettingsResponse)
    def settings_get(
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> UserSettingsResponse:
        """Effective durable preferences for the requesting owner (PR-28).

        First access returns deterministic schema defaults; values are
        owner-scoped — one user's settings can never surface to another.
        """
        _require_token(api_token, x_ta_token)
        from backend.settings import get_user_settings

        return UserSettingsResponse(
            **get_user_settings(owner_id=_request_owner_id())
        )

    @app.put("/settings", response_model=UserSettingsResponse)
    def settings_update(
        request: UserSettingsUpdateRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> UserSettingsResponse:
        """Merge validated preferences into the owner's settings row."""
        _require_token(api_token, x_ta_token)
        from backend.settings import SettingsStoreError, update_user_settings

        try:
            result = update_user_settings(
                request.model_dump(exclude_none=True),
                owner_id=_request_owner_id(),
            )
        except SettingsStoreError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return UserSettingsResponse(**result)

    @app.get("/settings/openalex-key", response_model=OpenAlexKeyStatusResponse)
    def openalex_key_get(
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> OpenAlexKeyStatusResponse:
        """Whether the requesting user stored their own OpenAlex key (BYOK)."""
        _require_token(api_token, x_ta_token)
        from backend.user_secrets import OPENALEX_API_KEY, user_secret_status

        return OpenAlexKeyStatusResponse(
            **user_secret_status(OPENALEX_API_KEY, owner_id=_request_owner_id())
        )

    @app.put("/settings/openalex-key", response_model=OpenAlexKeyStatusResponse)
    def openalex_key_put(
        request: OpenAlexKeyUpdateRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> OpenAlexKeyStatusResponse:
        """Verify a user's OpenAlex key against the provider, then store it encrypted.

        A key OpenAlex rejects is never stored (400). When OpenAlex cannot be
        reached the key is not stored either (502), so a saved key is always
        one that worked at save time.
        """
        _require_token(api_token, x_ta_token)
        from backend.user_secrets import (
            OPENALEX_API_KEY,
            UserSecretError,
            UserSecretsUnavailable,
            clean_secret_value,
            set_user_secret,
        )

        try:
            api_key = clean_secret_value(request.api_key)
        except UserSecretError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        usage = fetch_openalex_rate_limit(api_key)
        if usage.get("status") == "invalid":
            raise HTTPException(status_code=400, detail="OpenAlex rejected this API key.")
        if usage.get("status") != "valid":
            raise HTTPException(status_code=502, detail="OpenAlex could not be reached to verify the key.")
        try:
            status = set_user_secret(OPENALEX_API_KEY, api_key, owner_id=_request_owner_id())
        except UserSecretsUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        budget = (usage.get("rate_limit") or {}).get("daily_budget_usd")
        return OpenAlexKeyStatusResponse(
            **status,
            daily_budget_usd=float(budget) if isinstance(budget, (int, float)) else None,
        )

    @app.delete("/settings/openalex-key", response_model=OpenAlexKeyStatusResponse)
    def openalex_key_delete(
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> OpenAlexKeyStatusResponse:
        _require_token(api_token, x_ta_token)
        from backend.user_secrets import OPENALEX_API_KEY, delete_user_secret, user_secret_status

        owner = _request_owner_id()
        delete_user_secret(OPENALEX_API_KEY, owner_id=owner)
        return OpenAlexKeyStatusResponse(**user_secret_status(OPENALEX_API_KEY, owner_id=owner))

    @app.get("/version", response_model=VersionResponse)
    def version(x_ta_token: str | None = Header(default=None, alias="X-TA-Token")) -> VersionResponse:
        _require_token(api_token, x_ta_token)
        return VersionResponse(
            app_version=APP_VERSION,
            api_version=BACKEND_API_VERSION,
            project_extension=PROJECT_EXTENSION,
        )

    @app.get("/library/status", response_model=LibraryStatusResponse)
    def library_status(x_ta_token: str | None = Header(default=None, alias="X-TA-Token")) -> LibraryStatusResponse:
        _require_token(api_token, x_ta_token)
        return LibraryStatusResponse(**_library_status_payload(global_library_manager))

    @app.get("/library/catalog", response_model=LibraryCatalogResponse)
    def library_catalog(x_ta_token: str | None = Header(default=None, alias="X-TA-Token")) -> LibraryCatalogResponse:
        _require_token(api_token, x_ta_token)
        return LibraryCatalogResponse(
            status=LibraryStatusResponse(**_library_status_payload(global_library_manager)),
            libraries=global_library_manager.catalog(),
        )

    @app.post("/library/sync", response_model=LibrarySyncResponse)
    def library_sync(
        request: LibrarySyncRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> LibrarySyncResponse:
        _require_token(api_token, x_ta_token)
        license_state = _backend_license_state()
        try:
            status = global_library_manager.sync(
                license_state=license_state,
                package_ids=request.package_ids,
                force=request.force,
            )
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text or str(exc)
            raise HTTPException(status_code=exc.response.status_code, detail=detail) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return LibrarySyncResponse(
            status=LibraryStatusResponse(**{**status, "license_status": license_state.get("status")}),
            libraries=global_library_manager.catalog(),
            synced_package_ids=[item.package_id for item in global_library_manager.installed_packages()],
        )

    @app.post("/v1/library/auth/token", response_model=LibraryCloudAuthTokenResponse)
    def library_auth_token(
        x_ta_license: str | None = Header(default=None, alias="X-TA-License"),
    ) -> LibraryCloudAuthTokenResponse:
        return LibraryCloudAuthTokenResponse(**cloud_library_service.issue_token(x_ta_license=x_ta_license))

    @app.post("/v1/library/search/ftir", response_model=LibrarySearchResponse)
    def library_search_ftir(
        request: SpectralLibrarySearchRequest,
        authorization: str | None = Header(default=None, alias="Authorization"),
    ) -> LibrarySearchResponse:
        try:
            payload = cloud_library_service.search_spectral(
                analysis_type="FTIR",
                request_payload=_model_payload(request),
                authorization=authorization,
            )
        except Exception as exc:
            _record_cloud_lookup_failure(exc)
            raise
        _record_cloud_lookup_success(payload)
        return LibrarySearchResponse(**payload)

    @app.post("/v1/library/search/raman", response_model=LibrarySearchResponse)
    def library_search_raman(
        request: SpectralLibrarySearchRequest,
        authorization: str | None = Header(default=None, alias="Authorization"),
    ) -> LibrarySearchResponse:
        try:
            payload = cloud_library_service.search_spectral(
                analysis_type="RAMAN",
                request_payload=_model_payload(request),
                authorization=authorization,
            )
        except Exception as exc:
            _record_cloud_lookup_failure(exc)
            raise
        _record_cloud_lookup_success(payload)
        return LibrarySearchResponse(**payload)

    @app.post("/v1/library/search/xrd", response_model=LibrarySearchResponse)
    def library_search_xrd(
        request: XRDLibrarySearchRequest,
        authorization: str | None = Header(default=None, alias="Authorization"),
    ) -> LibrarySearchResponse:
        try:
            payload = cloud_library_service.search_xrd(
                request_payload=_model_payload(request),
                authorization=authorization,
            )
        except Exception as exc:
            _record_cloud_lookup_failure(exc)
            raise
        _record_cloud_lookup_success(payload)
        return LibrarySearchResponse(**payload)

    @app.get("/v1/library/providers", response_model=LibraryProvidersResponse)
    def library_providers(
        authorization: str | None = Header(default=None, alias="Authorization"),
    ) -> LibraryProvidersResponse:
        try:
            payload = cloud_library_service.providers(authorization=authorization)
        except Exception as exc:
            _record_cloud_lookup_failure(exc)
            raise
        _record_cloud_lookup_success(payload)
        return LibraryProvidersResponse(**payload)

    @app.get("/v1/library/coverage", response_model=LibraryCoverageResponse)
    def library_coverage(
        authorization: str | None = Header(default=None, alias="Authorization"),
    ) -> LibraryCoverageResponse:
        try:
            payload = cloud_library_service.coverage(authorization=authorization)
        except Exception as exc:
            _record_cloud_lookup_failure(exc)
            raise
        _record_cloud_lookup_success(payload)
        return LibraryCoverageResponse(**payload)

    @app.post("/v1/library/prefetch", response_model=LibraryPrefetchResponse)
    def library_prefetch(
        request: LibraryPrefetchRequest,
        authorization: str | None = Header(default=None, alias="Authorization"),
    ) -> LibraryPrefetchResponse:
        try:
            payload = cloud_library_service.prefetch(
                request_payload=_model_payload(request),
                authorization=authorization,
            )
        except Exception as exc:
            _record_cloud_lookup_failure(exc)
            raise
        _record_cloud_lookup_success(payload)
        return LibraryPrefetchResponse(**payload)

    @app.post("/project/load", response_model=ProjectLoadResponse)
    def project_load(
        request: ProjectLoadRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> ProjectLoadResponse:
        _require_token(api_token, x_ta_token)
        archive_bytes = _decode_base64_field(
            request.archive_base64,
            field_name="archive_base64",
            max_bytes=MAX_PROJECT_ARCHIVE_BYTES,
        )

        from core.preset_store import PresetStoreError, commit_preset_restore

        try:
            project_state = load_project_archive(
                io.BytesIO(archive_bytes), owner_id=_request_owner_id()
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Project archive could not be loaded: {exc}") from exc

        # PR-24: the validated preset restore plan is committed only after
        # the workspace state has been normalized AND stored — a failure
        # anywhere in the load path must never leave global presets mutated.
        preset_plan = project_state.pop("presets_restore_plan", None)
        normalized_state = normalize_workspace_state(project_state)
        project_id = project_store.put(normalized_state)
        presets_restore = None
        if preset_plan is not None:
            try:
                presets_restore = commit_preset_restore(
                    preset_plan, owner_id=_request_owner_id()
                )
            except PresetStoreError as exc:
                # Roll back the already-stored workspace so a failed load
                # leaves neither presets nor an orphaned project behind.
                project_store.discard(project_id)
                raise HTTPException(
                    status_code=400, detail=f"presets.json could not be restored: {exc}"
                ) from exc
        from backend.plan_routes import mark_active_project

        mark_active_project(_request_owner_id(), project_id)
        return ProjectLoadResponse(
            project_id=project_id,
            project_extension=PROJECT_EXTENSION,
            summary=_project_summary(normalized_state),
            presets_restore=PresetRestoreSummary(**presets_restore) if isinstance(presets_restore, dict) else None,
        )

    @app.post("/project/save", response_model=ProjectSaveResponse)
    def project_save(
        request: ProjectSaveRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> ProjectSaveResponse:
        _require_token(api_token, x_ta_token)

        project_state = _require_project_state(project_store, request.project_id)

        try:
            archive_bytes = save_project_archive(
                project_state,
                include_derived_curves=bool(request.include_derived_curves),
                owner_id=_request_owner_id(),
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Project archive could not be saved: {exc}") from exc

        archive_base64 = base64.b64encode(archive_bytes).decode("ascii")
        return ProjectSaveResponse(
            project_id=request.project_id,
            file_name=f"axisbench_project{PROJECT_EXTENSION}",
            archive_base64=archive_base64,
        )

    @app.post("/workspace/new", response_model=WorkspaceCreateResponse)
    def workspace_new(x_ta_token: str | None = Header(default=None, alias="X-TA-Token")) -> WorkspaceCreateResponse:
        _require_token(api_token, x_ta_token)
        state = normalize_workspace_state({})
        project_id = project_store.put(state)
        from backend.plan_routes import mark_active_project

        mark_active_project(_request_owner_id(), project_id)
        return WorkspaceCreateResponse(project_id=project_id, summary=_project_summary(state))

    @app.get("/workspace/{project_id}", response_model=WorkspaceSummaryResponse)
    def workspace_summary(
        project_id: str,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> WorkspaceSummaryResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        return WorkspaceSummaryResponse(project_id=project_id, summary=_project_summary(state))

    @app.get("/workspace/{project_id}/context", response_model=WorkspaceContextResponse)
    def workspace_context(
        project_id: str,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> WorkspaceContextResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        payload = build_workspace_context(state)
        return WorkspaceContextResponse(project_id=project_id, summary=_project_summary(state), **payload)

    @app.get("/workspace/{project_id}/datasets", response_model=DatasetsListResponse)
    def workspace_datasets(
        project_id: str,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> DatasetsListResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        datasets = state.get("datasets", {}) or {}
        items = [summarize_dataset(dataset_key, dataset) for dataset_key, dataset in datasets.items()]
        return DatasetsListResponse(
            project_id=project_id,
            active_dataset=state.get("active_dataset"),
            datasets=items,
        )

    @app.get("/workspace/{project_id}/results", response_model=ResultsListResponse)
    def workspace_results(
        project_id: str,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> ResultsListResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        valid_results, issues = split_valid_results(state.get("results", {}))
        items = [summarize_result(record) for record in valid_results.values()]
        items.sort(key=lambda item: item.id)
        return ResultsListResponse(project_id=project_id, results=items, issues=issues)

    @app.get("/workspace/{project_id}/datasets/{dataset_key}", response_model=DatasetDetailResponse)
    def dataset_detail(
        project_id: str,
        dataset_key: str,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> DatasetDetailResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        try:
            payload = build_dataset_detail(state, dataset_key)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return DatasetDetailResponse(project_id=project_id, **payload)

    @app.get("/workspace/{project_id}/datasets/{dataset_key}/data", response_model=DatasetDataResponse)
    def dataset_data(
        project_id: str,
        dataset_key: str,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> DatasetDataResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        try:
            payload = build_dataset_data(state, dataset_key)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return DatasetDataResponse(project_id=project_id, **payload)

    @app.get("/workspace/{project_id}/results/{result_id}", response_model=ResultDetailResponse)
    def result_detail(
        project_id: str,
        result_id: str,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> ResultDetailResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        try:
            payload = build_result_detail(state, result_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return ResultDetailResponse(project_id=project_id, **payload)

    @app.get("/workspace/{project_id}/results/{result_id}/recipe", response_model=ResultRecipeResponse)
    def result_recipe(
        project_id: str,
        result_id: str,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> ResultRecipeResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        record = _resolve_result_record(state, result_id)
        recipe = record.get("recipe")
        if not isinstance(recipe, dict) or not recipe:
            raise HTTPException(
                status_code=404,
                detail=f"Result '{result_id}' has no recorded recipe.",
            )
        return ResultRecipeResponse(project_id=project_id, result_id=result_id, recipe=recipe)

    @app.post("/workspace/{project_id}/results/{result_id}/verify", response_model=RecipeCheckResponse)
    def result_verify(
        project_id: str,
        result_id: str,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> RecipeCheckResponse:
        """Recompute locally on the store's isolated copy. No result, figure or history writes."""
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        record = _resolve_result_record(state, result_id)
        try:
            return check_recipe(state, record)
        except RecipeDatasetMismatchError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except RecipeError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except (TypeError, ValueError, KeyError, OverflowError) as exc:
            raise HTTPException(status_code=400, detail="The saved analysis could not be verified.") from exc

    @app.post("/workspace/{project_id}/results/{result_id}/replay", response_model=ResultReplayResponse)
    @_atomic
    def result_replay(
        project_id: str,
        result_id: str,
        request: ResultReplayRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> ResultReplayResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        record = _resolve_result_record(state, result_id)
        recipe = record.get("recipe")
        if not isinstance(recipe, dict) or not recipe:
            raise HTTPException(
                status_code=400,
                detail=f"Result '{result_id}' has no recorded recipe; it cannot be replayed.",
            )

        dataset_key = str(request.dataset_key or recipe.get("dataset_key") or record.get("dataset_key") or "").strip()
        if not dataset_key:
            raise HTTPException(
                status_code=400,
                detail=f"Recipe for result '{result_id}' records no dataset_key; supply dataset_key explicitly.",
            )
        dataset = (state.get("datasets") or {}).get(dataset_key)
        if dataset is None:
            raise HTTPException(status_code=404, detail=f"Unknown dataset_key: {dataset_key}")

        try:
            outcome = replay_result_recipe(
                recipe=recipe,
                dataset_key=dataset_key,
                dataset=dataset,
                analysis_history=state.get("analysis_history") or [],
                analyst_name=(state.get("branding") or {}).get("analyst_name"),
                app_version=APP_VERSION,
                batch_run_id=f"replay_{result_id}_{uuid.uuid4().hex[:8]}",
                allow_dataset_mismatch=bool(request.allow_dataset_mismatch),
                source_result_id=result_id,
            )
        except RecipeDatasetMismatchError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except RecipeError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=_normalize_stable_analysis_error(str(exc))) from exc

        record_out = outcome.get("record") or {}
        execution_status = str(outcome.get("status") or "failed")
        summary_row = outcome.get("summary_row") or {}
        replay_meta = dict((record_out.get("provenance") or {}).get("replay") or {})
        new_result_id: str | None = None
        failure_reason: str | None = None

        if execution_status == "saved" and record_out.get("id"):
            new_result_id = unique_dataset_key(state.get("results") or {}, str(record_out["id"]))
            record_out["id"] = new_result_id
            provenance = record_out.setdefault("provenance", {})
            provenance.setdefault("replay", {}).update(
                {"replay_result_id": new_result_id, "source_result_id": result_id}
            )
            replay_meta = dict(provenance.get("replay") or {})
            state.setdefault("results", {})[new_result_id] = record_out
            analysis_type = str(outcome.get("analysis_type") or record_out.get("analysis_type") or "").upper()
            state[analysis_state_key(analysis_type, dataset_key)] = outcome.get("state") or {}
            try:
                state_payload = state.get(analysis_state_key(analysis_type, dataset_key)) or {}
                _auto_register_result_snapshot(
                    state,
                    result_id=new_result_id,
                    record=record_out,
                    state_payload=state_payload if isinstance(state_payload, dict) else {},
                    analysis_type=analysis_type,
                )
            except Exception as exc:
                _merge_result_artifacts(
                    state,
                    new_result_id,
                    record_out,
                    artifacts_update={
                        "report_figure_status": "failed",
                        "report_figure_error": f"exception:{exc.__class__.__name__}:{exc}",
                    },
                )
            add_history_event(
                state,
                action="Recipe Replayed",
                details=(
                    f"Result '{result_id}' recipe replayed on '{dataset_key}'; new result '{new_result_id}' saved."
                ),
                dataset_key=dataset_key,
                result_id=new_result_id,
            )
        else:
            failure_reason = str(
                summary_row.get("failure_reason")
                or (outcome.get("validation") or {}).get("issues")
                or "Replay did not save a result."
            )
            add_history_event(
                state,
                action="Recipe Replay Failed",
                details=f"Replay of result '{result_id}' on '{dataset_key}' failed: {failure_reason}",
                dataset_key=dataset_key,
                result_id=result_id,
            )
        project_store.set(project_id, state)

        return ResultReplayResponse(
            project_id=project_id,
            source_result_id=result_id,
            result_id=new_result_id,
            analysis_type=str(outcome.get("analysis_type") or record_out.get("analysis_type") or ""),
            dataset_key=dataset_key,
            execution_status=execution_status,
            failure_reason=failure_reason,
            dataset_identity_match=not bool(replay_meta.get("dataset_identity_mismatch")),
            dataset_mismatch_overridden=bool(replay_meta.get("dataset_mismatch_overridden")),
            replay=replay_meta,
            validation=ValidationSummary(
                status=str((outcome.get("validation") or {}).get("status") or "pass"),
                warning_count=len((outcome.get("validation") or {}).get("warnings") or []),
                issue_count=len((outcome.get("validation") or {}).get("issues") or []),
            ),
            summary=_project_summary(state),
        )

    @app.post("/workspace/{project_id}/recipes/diff", response_model=RecipeDiffResponse)
    def recipes_diff(
        project_id: str,
        request: RecipeDiffRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> RecipeDiffResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        left_record = _resolve_result_record(state, request.left_result_id)
        right_record = _resolve_result_record(state, request.right_result_id)
        try:
            payload = diff_result_recipes(left_record, right_record)
        except RecipeError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return RecipeDiffResponse(
            project_id=project_id,
            left_result_id=request.left_result_id,
            right_result_id=request.right_result_id,
            **payload,
        )

    @app.get("/workspace/{project_id}/analysis-state/{analysis_type}/{dataset_key}", response_model=AnalysisStateCurvesResponse)
    def analysis_state_curves(
        project_id: str,
        analysis_type: str,
        dataset_key: str,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> AnalysisStateCurvesResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        try:
            resolved = resolve_analysis_state(state, analysis_type, dataset_key)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Unknown dataset_key: {exc.args[0]}") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        if not resolved.has_analysis_state:
            # Backward-compatible empty surface for a dataset that has no
            # saved analysis state yet.
            return AnalysisStateCurvesResponse(
                project_id=project_id,
                dataset_key=dataset_key,
                analysis_type=resolved.analysis_type,
            )

        series = resolved.series
        return AnalysisStateCurvesResponse(
            project_id=project_id,
            dataset_key=dataset_key,
            analysis_type=resolved.analysis_type,
            x_unit=resolved.axis_unit,
            y_unit=resolved.signal_unit,
            axis_role=resolved.axis_role,
            signal_role=resolved.signal_role,
            temperature=resolved.axis,
            raw_signal=series["raw_signal"],
            smoothed=series["smoothed"],
            baseline=series["baseline"],
            corrected=series["corrected"],
            normalized=series["normalized"],
            dtg=series["dtg"],
            dtg_per_min=series["dtg_per_min"],
            peaks=resolved.peaks,
            has_smoothed=bool(series["smoothed"]),
            has_baseline=bool(series["baseline"]),
            has_corrected=bool(series["corrected"]),
            has_normalized=bool(series["normalized"]),
            has_dtg=bool(series["dtg"]),
            has_dtg_per_min=bool(series["dtg_per_min"]),
            has_peaks=bool(resolved.peaks),
            diagnostics=resolved.diagnostics,
        )

    @app.post("/workspace/{project_id}/results/{result_id}/literature/compare", response_model=LiteratureCompareResponse)
    def result_literature_compare(
        project_id: str,
        result_id: str,
        request: LiteratureCompareRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> LiteratureCompareResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        valid_results, issues = split_valid_results(state.get("results", {}))
        record = valid_results.get(result_id)
        if record is None:
            if result_id in (state.get("results", {}) or {}):
                issue_text = "; ".join([issue for issue in issues if issue.startswith(f"{result_id}:")]) or "invalid result record"
                raise HTTPException(status_code=400, detail=f"Result '{result_id}' is present but invalid: {issue_text}")
            raise HTTPException(status_code=404, detail=f"Unknown result_id: {result_id}")

        provider_ids = [str(item).strip() for item in (request.provider_ids or []) if str(item).strip()]
        if not provider_ids and str(record.get("analysis_type") or "").upper() in {
            "XRD",
            "DSC",
            "DTA",
            "TGA",
            "FTIR",
            "RAMAN",
        }:
            provider_ids = ["openalex_like_provider"]
        # BYOK: a user's own OpenAlex key replaces the deployment key for their
        # searches. Only the stock registry entry is swapped, so an injected
        # registry (tests, embedders) stays authoritative.
        registry = literature_provider_registry
        user_openalex_key = None
        if (
            "openalex_like_provider" in provider_ids
            and registry.get("openalex_like_provider") == OpenAlexLikeLiteratureProvider.from_env
        ):
            from backend.user_secrets import OPENALEX_API_KEY, get_user_secret

            user_openalex_key = get_user_secret(OPENALEX_API_KEY, owner_id=_request_owner_id())
        if user_openalex_key:
            registry = {
                **registry,
                "openalex_like_provider": lambda: OpenAlexLikeLiteratureProvider(
                    client=build_openalex_like_client(user_openalex_key)
                ),
            }
        use_fixture_fallback = (
            provider_ids == ["openalex_like_provider"]
            and not user_openalex_key
            and not openalex_literature_env_configured()
            and literature_fixture_fallback_enabled()
        )
        if use_fixture_fallback:
            provider_ids = ["openalex_like_provider", "fixture_provider"]
        compare_filters: dict[str, Any] = dict(request.filters or {})
        if use_fixture_fallback:
            compare_filters["allow_fixture_fallback"] = True
        from backend.plan_routes import clamp_literature_filters

        compare_filters = clamp_literature_filters(compare_filters)
        try:
            providers, provider_scope = resolve_literature_providers(
                provider_ids,
                registry=registry,
            )
            provider = providers[0] if len(providers) == 1 else MultiLiteratureProviderAggregator(providers)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        package = compare_result_to_literature(
            record,
            provider=provider,
            provider_scope=provider_scope,
            max_claims=request.max_claims,
            filters=compare_filters,
            user_documents=[_model_payload(item) for item in request.user_documents],
        )
        if "openalex_like_provider" in provider_scope and isinstance(package.get("literature_context"), dict):
            # Lets the UI word a spent budget for the key that actually ran out.
            package["literature_context"]["api_key_source"] = "user" if user_openalex_key else "server"

        detail_payload: dict[str, Any] | None = None
        if request.persist:
            # The provider call above can take many seconds, so the store is
            # re-read here rather than holding the project lock across it.
            with project_store.transaction(project_id):
                state = _require_project_state(project_store, project_id)
                state.setdefault("results", {})[result_id] = attach_literature_package(
                    state.get("results", {}).get(result_id) or record,
                    package,
                )
                add_history_event(
                    state,
                    action="Literature Compared",
                    details=f"Literature comparison persisted for {result_id}",
                    dataset_key=record.get("dataset_key"),
                    result_id=result_id,
                )
                project_store.set(project_id, state)
            detail_payload = build_result_detail(state, result_id)

        return LiteratureCompareResponse(
            project_id=project_id,
            result_id=result_id,
            literature_context=package.get("literature_context") or {},
            literature_claims=package.get("literature_claims") or [],
            literature_comparisons=package.get("literature_comparisons") or [],
            citations=package.get("citations") or [],
            detail=ResultDetailResponse(project_id=project_id, **detail_payload) if detail_payload else None,
        )

    @app.post(
        "/workspace/{project_id}/results/{result_id}/figure",
        response_model=ResultFigureRegisterResponse,
    )
    @_atomic
    def result_register_figure(
        project_id: str,
        result_id: str,
        request: ResultFigureRegisterRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> ResultFigureRegisterResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)

        label = (request.figure_label or "").strip()
        if not label:
            raise HTTPException(status_code=400, detail="figure_label must be non-empty.")

        results = state.get("results") or {}
        record = results.get(result_id)
        if record is None:
            raise HTTPException(status_code=404, detail=f"Unknown result_id: {result_id}")

        png_bytes = _decode_base64_field(
            request.figure_png_base64,
            field_name="figure_png_base64",
            max_bytes=MAX_FIGURE_BYTES,
        )
        if not png_bytes:
            raise HTTPException(status_code=400, detail="figure_png_base64 decoded to empty bytes.")

        figures = state.setdefault("figures", {})
        if request.replace:
            label = _report_figure_label(record, figures, label)
        if label in figures and not request.replace:
            raise HTTPException(
                status_code=409,
                detail=f"figure_label '{label}' already exists; pass replace=true to overwrite.",
            )
        variants = {
            theme: _decode_base64_field(
                encoded, field_name="theme_variants", max_bytes=MAX_FIGURE_BYTES
            )
            for theme, encoded in (request.theme_variants or {}).items()
            if theme in FIGURE_THEMES and encoded
        }
        figures[label] = png_bytes
        # Variants belong to the PNG they were drawn with; a replaced figure drops the old ones.
        for theme in FIGURE_THEMES:
            figures.pop(theme_variant_key(label, theme), None)
        for theme, variant_bytes in variants.items():
            if variant_bytes:
                figures[theme_variant_key(label, theme)] = variant_bytes

        artifacts = dict(record.get("artifacts") or {})
        existing = artifacts.get("figure_keys")
        keys: list[str] = []
        if isinstance(existing, list):
            for key in existing:
                if isinstance(key, str) and key and key not in keys:
                    keys.append(key)
        if label not in keys:
            keys.append(label)
        artifacts["figure_keys"] = keys
        current_primary = artifacts.get("report_figure_key")
        if request.replace or not (isinstance(current_primary, str) and current_primary):
            artifacts["report_figure_key"] = label
        artifacts["report_figure_status"] = "captured"
        artifacts["report_figure_error"] = ""
        record = dict(record)
        record["artifacts"] = artifacts
        state.setdefault("results", {})[result_id] = record

        add_history_event(
            state,
            action="Figure Captured",
            details=f"Figure '{label}' registered for {result_id}",
            dataset_key=record.get("dataset_key"),
            result_id=result_id,
        )
        project_store.set(project_id, state)

        return ResultFigureRegisterResponse(
            project_id=project_id,
            result_id=result_id,
            figure_key=label,
            figure_keys=keys,
        )

    @app.get("/workspace/{project_id}/results/{result_id}/figure")
    def result_get_figure_png(
        project_id: str,
        result_id: str,
        figure_key: str = Query(..., min_length=1, description="Registered figure label for this result"),
        max_edge: int | None = Query(
            default=None,
            ge=16,
            le=4096,
            description="Optional: downscale so max(width,height) <= max_edge (Slice 6 previews).",
        ),
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> Response:
        """Return stored PNG bytes for a figure key linked to this result (Slice 5 previews)."""
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        results = state.get("results") or {}
        record = results.get(result_id)
        if record is None:
            raise HTTPException(status_code=404, detail=f"Unknown result_id: {result_id}")

        label = str(figure_key or "").strip()
        if not label:
            raise HTTPException(status_code=400, detail="figure_key must be non-empty.")

        artifacts = dict(record.get("artifacts") or {})
        allowed: set[str] = set()
        raw_keys = artifacts.get("figure_keys")
        if isinstance(raw_keys, list):
            for item in raw_keys:
                if isinstance(item, str) and item.strip():
                    allowed.add(item.strip())
        pk = artifacts.get("report_figure_key")
        if isinstance(pk, str) and pk.strip():
            allowed.add(pk.strip())

        if label not in allowed:
            raise HTTPException(
                status_code=404,
                detail="figure_key is not registered for this result.",
            )

        figures = state.get("figures") or {}
        png_bytes = figures.get(label)
        if not isinstance(png_bytes, (bytes, bytearray)) or len(png_bytes) == 0:
            raise HTTPException(status_code=404, detail="Figure bytes are not available in the workspace store.")

        body = bytes(png_bytes)
        if max_edge is not None:
            from core.figure_preview_resize import maybe_downscale_png_to_max_edge

            body = maybe_downscale_png_to_max_edge(body, int(max_edge))

        return Response(
            content=body,
            media_type="image/png",
            headers={"Cache-Control": "private, max-age=60"},
        )

    @app.post("/presets/import", response_model=PresetImportResponse)
    def presets_import(
        request: PresetImportRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> PresetImportResponse:
        """Import a portable preset document (PR-24).

        Declared before ``POST /presets/{analysis_type}`` so the literal
        ``/presets/import`` path wins over the templated save route.
        Re-validates the payload through ``ensure_processing_payload`` and
        never overwrites an existing preset — collisions are renamed
        deterministically and reported in the response identity.
        """
        _require_token(api_token, x_ta_token)
        from core.preset_store import PresetLimitError, PresetStoreError, import_preset

        try:
            result = import_preset(_model_payload(request), owner_id=_request_owner_id())
        except PresetLimitError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except PresetStoreError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        return PresetImportResponse(**result)

    @app.get("/presets/{analysis_type}", response_model=PresetListResponse)
    def presets_list(
        analysis_type: str,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> PresetListResponse:
        _require_token(api_token, x_ta_token)
        from core.preset_store import (
            MAX_PRESETS_PER_ANALYSIS,
            PresetStoreError,
            count_presets,
            list_presets,
        )

        try:
            items = list_presets(analysis_type, owner_id=_request_owner_id())
            count = count_presets(analysis_type, owner_id=_request_owner_id())
        except PresetStoreError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        return PresetListResponse(
            analysis_type=analysis_type.strip().upper(),
            count=count,
            max_count=MAX_PRESETS_PER_ANALYSIS,
            presets=[PresetSummary(**row) for row in items],
        )

    @app.post("/presets/{analysis_type}", response_model=PresetSaveResponse)
    def presets_save(
        analysis_type: str,
        request: PresetSaveRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> PresetSaveResponse:
        _require_token(api_token, x_ta_token)
        from core.preset_store import PresetLimitError, PresetStoreError, save_preset

        payload = {
            "workflow_template_id": request.workflow_template_id,
            "processing": dict(request.processing or {}),
        }
        try:
            result = save_preset(analysis_type, request.preset_name, payload, owner_id=_request_owner_id())
        except PresetLimitError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except PresetStoreError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        return PresetSaveResponse(**result)

    @app.get("/presets/{analysis_type}/{preset_name}", response_model=PresetLoadResponse)
    def presets_load(
        analysis_type: str,
        preset_name: str,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> PresetLoadResponse:
        _require_token(api_token, x_ta_token)
        from core.preset_store import PresetStoreError, load_preset

        try:
            payload = load_preset(analysis_type, preset_name, owner_id=_request_owner_id())
        except PresetStoreError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if payload is None:
            raise HTTPException(status_code=404, detail=f"Preset not found: {preset_name}")

        return PresetLoadResponse(
            analysis_type=analysis_type.strip().upper(),
            preset_name=preset_name.strip(),
            workflow_template_id=str(payload.get("workflow_template_id") or ""),
            processing=dict(payload.get("processing") or {}),
        )

    @app.delete("/presets/{analysis_type}/{preset_name}", response_model=PresetDeleteResponse)
    def presets_delete(
        analysis_type: str,
        preset_name: str,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> PresetDeleteResponse:
        _require_token(api_token, x_ta_token)
        from core.preset_store import PresetStoreError, delete_preset

        try:
            deleted = delete_preset(analysis_type, preset_name, owner_id=_request_owner_id())
        except PresetStoreError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Preset not found: {preset_name}")

        return PresetDeleteResponse(
            analysis_type=analysis_type.strip().upper(),
            preset_name=preset_name.strip(),
            deleted=True,
        )

    @app.get("/presets/{analysis_type}/{preset_name}/export", response_model=PresetExportResponse)
    def presets_export(
        analysis_type: str,
        preset_name: str,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> PresetExportResponse:
        """Return the self-describing portable JSON document for a preset (PR-24)."""
        _require_token(api_token, x_ta_token)
        from core.preset_store import PresetStoreError, export_preset

        try:
            document = export_preset(analysis_type, preset_name, owner_id=_request_owner_id())
        except PresetStoreError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if document is None:
            raise HTTPException(status_code=404, detail=f"Preset not found: {preset_name}")

        return PresetExportResponse(**document)

    @app.get("/workspace/{project_id}/compare", response_model=CompareWorkspaceResponse)
    def compare_workspace_get(
        project_id: str,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> CompareWorkspaceResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        payload = normalize_compare_workspace(state)
        return CompareWorkspaceResponse(project_id=project_id, compare_workspace=payload)

    @app.post("/workspace/{project_id}/compare/curves")
    def compare_curves(
        project_id: str,
        request: CompareCurvesRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> list[Curve]:
        """Resolve all runs from one project snapshot, without saving a selection."""
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        if len(set(request.dataset_keys)) != len(request.dataset_keys):
            raise HTTPException(status_code=400, detail="Choose distinct runs.")
        try:
            return [
                comparison_curve(state, request.analysis_type.upper(), key, request.signal_mode)
                for key in request.dataset_keys
            ]
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Selected data is unavailable.") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.put("/workspace/{project_id}/compare", response_model=CompareWorkspaceResponse)
    @_atomic
    def compare_workspace_put(
        project_id: str,
        request: CompareWorkspaceUpdateRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> CompareWorkspaceResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        try:
            payload = update_compare_workspace(
                state,
                analysis_type=request.analysis_type,
                selected_datasets=request.selected_datasets,
                notes=request.notes,
                options=request.options,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        project_store.set(project_id, state)
        return CompareWorkspaceResponse(project_id=project_id, compare_workspace=payload)

    @app.post("/workspace/{project_id}/compare/selection", response_model=CompareSelectionResponse)
    @_atomic
    def compare_selection_update(
        project_id: str,
        request: CompareSelectionUpdateRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> CompareSelectionResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        try:
            payload = update_compare_selection(
                state,
                operation=request.operation,
                dataset_keys=request.dataset_keys,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        project_store.set(project_id, state)
        return CompareSelectionResponse(
            project_id=project_id,
            summary=_project_summary(state),
            compare_workspace=payload,
            selected_dataset_count=len(payload.selected_datasets),
        )

    @app.put("/workspace/{project_id}/active-dataset", response_model=ActiveDatasetResponse)
    @_atomic
    def workspace_active_dataset_set(
        project_id: str,
        request: ActiveDatasetUpdateRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> ActiveDatasetResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        try:
            active_dataset = set_active_dataset(state, request.dataset_key)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        project_store.set(project_id, state)
        return ActiveDatasetResponse(
            project_id=project_id,
            summary=_project_summary(state),
            active_dataset_key=state.get("active_dataset"),
            active_dataset=active_dataset,
        )

    @app.delete("/workspace/{project_id}/datasets/{dataset_key}", response_model=WorkspaceSummaryResponse)
    @_atomic
    def workspace_dataset_delete(
        project_id: str,
        dataset_key: str,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> WorkspaceSummaryResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        removed = remove_dataset_from_workspace(state, dataset_key)
        if not removed:
            raise HTTPException(status_code=404, detail=f"Unknown dataset_key: {dataset_key}")
        project_store.set(project_id, state)
        return WorkspaceSummaryResponse(project_id=project_id, summary=_project_summary(state))

    @app.post("/workspace/{project_id}/batch/run", response_model=BatchRunResponse)
    @_atomic
    def batch_run(
        project_id: str,
        request: BatchRunRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> BatchRunResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        try:
            execution = run_batch_analysis(
                state=state,
                analysis_type=request.analysis_type,
                workflow_template_id=request.workflow_template_id,
                dataset_keys=request.dataset_keys,
                app_version=APP_VERSION,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=_normalize_stable_analysis_error(str(exc))) from exc

        analysis_type = execution["analysis_type"]
        workflow_template_id = execution["workflow_template_id"]
        workflow_template_label = execution["workflow_template_label"]
        batch_run_id = execution["batch_run_id"]
        selected_dataset_keys = execution["selected_dataset_keys"]
        normalized_rows = execution["batch_summary"]
        outcomes = execution["outcomes"]
        saved_result_ids = execution["saved_result_ids"]

        if saved_result_ids:
            for saved_result_id in saved_result_ids:
                record = (state.get("results") or {}).get(saved_result_id)
                if not isinstance(record, dict):
                    continue
                dataset_key = str(record.get("dataset_key") or "").strip()
                if not dataset_key:
                    continue
                state_payload = state.get(analysis_state_key(analysis_type, dataset_key)) or {}
                try:
                    _auto_register_result_snapshot(
                        state,
                        result_id=saved_result_id,
                        record=record,
                        state_payload=state_payload if isinstance(state_payload, dict) else {},
                        analysis_type=analysis_type,
                    )
                except Exception as exc:
                    rec = (state.get("results") or {}).get(saved_result_id) or record
                    _merge_result_artifacts(
                        state,
                        saved_result_id,
                        rec,
                        artifacts_update={
                            "report_figure_status": "failed",
                            "report_figure_error": f"exception:{exc.__class__.__name__}:{exc}",
                        },
                    )

        completed_at = datetime.now().isoformat(timespec="seconds")

        compare_workspace = state.setdefault("comparison_workspace", {})
        if compare_workspace.get("analysis_type") != analysis_type:
            compare_workspace.pop("options", None)
        compare_workspace["analysis_type"] = analysis_type
        compare_workspace["selected_datasets"] = selected_dataset_keys
        compare_workspace["saved_at"] = completed_at
        compare_workspace["batch_run_id"] = batch_run_id
        compare_workspace["batch_template_id"] = workflow_template_id
        compare_workspace["batch_template_label"] = workflow_template_label
        compare_workspace["batch_completed_at"] = completed_at
        compare_workspace["batch_summary"] = normalized_rows
        compare_workspace["batch_result_ids"] = saved_result_ids
        compare_workspace["batch_last_feedback"] = outcomes

        add_history_event(
            state,
            action="Batch Template Executed",
            details=f"{analysis_type} {workflow_template_id}: saved={outcomes['saved']}, blocked={outcomes['blocked']}, failed={outcomes['failed']}",
            dataset_key=state.get("active_dataset"),
            status="warning" if outcomes["failed"] or outcomes["blocked"] else "info",
        )
        project_store.set(project_id, state)

        return BatchRunResponse(
            project_id=project_id,
            analysis_type=analysis_type,
            workflow_template_id=workflow_template_id,
            workflow_template_label=workflow_template_label,
            batch_run_id=batch_run_id,
            selected_dataset_keys=selected_dataset_keys,
            batch_summary=normalized_rows,
            outcomes=outcomes,
            saved_result_ids=saved_result_ids,
            compare_workspace=normalize_compare_workspace(state),
            summary=_project_summary(state),
        )

    @app.get("/workspace/{project_id}/exports/preparation", response_model=ExportPreparationResponse)
    def export_preparation(
        project_id: str,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> ExportPreparationResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        payload = build_export_preparation(state)
        return ExportPreparationResponse(project_id=project_id, summary=_project_summary(state), **payload)

    @app.get("/workspace/{project_id}/exports/support-snapshot")
    def export_support_snapshot(
        project_id: str,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> Response:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        snapshot_state = dict(state)
        snapshot_state["license_state"] = _backend_license_state()
        try:
            # No log_file: the process log is shared, so a user request only
            # gets this project's own support events.
            body = serialize_support_snapshot(snapshot_state, app_version=APP_VERSION)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Support snapshot failed: {exc}") from exc
        return Response(
            content=body,
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="axisbench_support_snapshot.json"'},
        )

    @app.get("/workspace/{project_id}/branding", response_model=WorkspaceBrandingResponse)
    def workspace_branding_get(
        project_id: str,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> WorkspaceBrandingResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        branding = normalize_branding_payload(state.get("branding"))
        return WorkspaceBrandingResponse(
            project_id=project_id,
            summary=_project_summary(state),
            branding={
                "report_title": branding.get("report_title") or "AxisBench Professional Report",
                "company_name": branding.get("company_name") or "",
                "lab_name": branding.get("lab_name") or "",
                "analyst_name": branding.get("analyst_name") or "",
                "report_notes": branding.get("report_notes") or "",
                "logo_name": branding.get("logo_name") or "",
                "logo_base64": (
                    base64.b64encode(branding["logo_bytes"]).decode("ascii")
                    if branding.get("logo_bytes")
                    else None
                ),
            },
        )

    @app.put("/workspace/{project_id}/branding", response_model=WorkspaceBrandingResponse)
    @_atomic
    def workspace_branding_put(
        project_id: str,
        request: WorkspaceBrandingUpdateRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> WorkspaceBrandingResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        branding = normalize_branding_payload(state.get("branding"))
        request_payload = _model_payload(request)
        for key in ("report_title", "company_name", "lab_name", "analyst_name", "report_notes", "logo_name"):
            value = request_payload.get(key)
            if value is not None:
                branding[key] = str(value)
        if request.clear_logo:
            branding["logo_bytes"] = None
            branding["logo_name"] = ""
        elif request.logo_base64 is not None:
            branding["logo_bytes"] = _decode_base64_field(
                request.logo_base64,
                field_name="logo_base64",
                max_bytes=MAX_BRANDING_LOGO_BYTES,
            )
            branding["logo_name"] = str(request.logo_name or branding.get("logo_name") or "branding_logo")
        state["branding"] = branding
        project_store.set(project_id, state)
        return WorkspaceBrandingResponse(
            project_id=project_id,
            summary=_project_summary(state),
            branding={
                "report_title": branding.get("report_title") or "AxisBench Professional Report",
                "company_name": branding.get("company_name") or "",
                "lab_name": branding.get("lab_name") or "",
                "analyst_name": branding.get("analyst_name") or "",
                "report_notes": branding.get("report_notes") or "",
                "logo_name": branding.get("logo_name") or "",
                "logo_base64": (
                    base64.b64encode(branding["logo_bytes"]).decode("ascii")
                    if branding.get("logo_bytes")
                    else None
                ),
            },
        )

    @app.post("/workspace/{project_id}/exports/results-csv", response_model=ExportArtifactResponse)
    def export_results_csv(
        project_id: str,
        request: ExportGenerateRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> ExportArtifactResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        try:
            payload = generate_results_csv_artifact(state, selected_result_ids=request.selected_result_ids)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return ExportArtifactResponse(project_id=project_id, **payload)

    @app.post("/workspace/{project_id}/exports/results-xlsx", response_model=ExportArtifactResponse)
    def export_results_xlsx(
        project_id: str,
        request: ExportGenerateRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> ExportArtifactResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        try:
            payload = generate_results_xlsx_artifact(state, selected_result_ids=request.selected_result_ids)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return ExportArtifactResponse(project_id=project_id, **payload)

    @app.post("/workspace/{project_id}/exports/report-docx", response_model=ExportArtifactResponse)
    def export_report_docx(
        project_id: str,
        request: ExportGenerateRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> ExportArtifactResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        from backend.plan_routes import report_branding

        state["branding"] = report_branding(state.get("branding") or {}, date_format=request.date_format)
        try:
            payload = generate_report_docx_artifact(
                state,
                selected_result_ids=request.selected_result_ids,
                include_figures=bool(request.include_figures),
                figure_theme=request.figure_theme,
                include_methods=bool(request.include_methods),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return ExportArtifactResponse(project_id=project_id, **payload)

    @app.post("/workspace/{project_id}/exports/report-pdf", response_model=ExportArtifactResponse)
    def export_report_pdf(
        project_id: str,
        request: ExportGenerateRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> ExportArtifactResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        from backend.plan_routes import report_branding

        state["branding"] = report_branding(state.get("branding") or {}, date_format=request.date_format)
        try:
            payload = generate_report_pdf_artifact(
                state,
                selected_result_ids=request.selected_result_ids,
                include_figures=bool(request.include_figures),
                figure_theme=request.figure_theme,
                include_methods=bool(request.include_methods),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return ExportArtifactResponse(project_id=project_id, **payload)

    @app.post("/workspace/{project_id}/exports/methods-text", response_model=MethodsTextResponse)
    def export_methods_text(
        project_id: str,
        request: ExportGenerateRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> MethodsTextResponse:
        # Every plan (D2/D3): deterministic text from recorded values, no model cost.
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)
        try:
            payload = generate_methods_text(state, selected_result_ids=request.selected_result_ids)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return MethodsTextResponse(project_id=project_id, **payload)

    @app.post("/dataset/import", response_model=DatasetImportResponse)
    @_atomic
    def dataset_import(
        request: DatasetImportRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> DatasetImportResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, request.project_id)

        file_bytes = _decode_base64_field(
            request.file_base64,
            field_name="file_base64",
            max_bytes=MAX_DATASET_BYTES,
        )
        source = io.BytesIO(file_bytes)
        source.name = request.file_name

        try:
            dataset = read_thermal_data(
                source,
                column_mapping=request.column_mapping or None,
                data_type=request.data_type,
                metadata=request.metadata,
                sign_convention=request.sign_convention,
                sheet_name=request.sheet_name,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Dataset import failed: {exc}") from exc

        dataset_frame = getattr(dataset, "data", None)
        row_count = len(dataset_frame) if dataset_frame is not None else 0
        if row_count > MAX_DATASET_ROWS:
            raise HTTPException(
                status_code=413,
                detail=(
                    f"Dataset has {row_count:,} rows; the limit is "
                    f"{MAX_DATASET_ROWS:,}."
                ),
            )

        normalized_dataset_type = str(getattr(dataset, "data_type", "unknown") or "unknown").upper()
        if normalized_dataset_type in {"FTIR", "RAMAN", "XRD"}:
            import_warnings = [str(item) for item in (dataset.metadata or {}).get("import_warnings", []) if item]
            validation = {
                "status": "warn" if ((dataset.metadata or {}).get("import_review_required") or import_warnings) else "pass",
                "warnings": import_warnings,
                "issues": [],
            }
        else:
            validation = validate_thermal_dataset(dataset, analysis_type=dataset.data_type)
            if validation.get("status") == "fail":
                issues = "; ".join(validation.get("issues") or [])
                raise HTTPException(status_code=400, detail=f"Dataset blocked by validation: {issues}")

        dataset_key = unique_dataset_key(state.get("datasets", {}), request.file_name)
        dataset.metadata.setdefault("file_name", request.file_name)
        dataset.metadata.setdefault("display_name", request.file_name)
        state.setdefault("datasets", {})[dataset_key] = dataset
        state["active_dataset"] = dataset_key
        add_history_event(
            state,
            action="Data Imported",
            details=f"{request.file_name} -> {dataset.data_type}",
            dataset_key=dataset_key,
        )
        project_store.set(request.project_id, state)

        return DatasetImportResponse(
            project_id=request.project_id,
            dataset=summarize_dataset(dataset_key, dataset),
            validation=ValidationSummary(
                status=validation.get("status", "unknown"),
                warning_count=len(validation.get("warnings") or []),
                issue_count=len(validation.get("issues") or []),
            ),
            summary=_project_summary(state),
        )

    @app.post("/analysis/run", response_model=AnalysisRunResponse)
    @_atomic
    def analysis_run(
        request: AnalysisRunRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> AnalysisRunResponse:
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, request.project_id)
        if request.processing_overrides:
            try:
                _apply_processing_overrides(
                    state,
                    analysis_type=request.analysis_type,
                    dataset_key=request.dataset_key,
                    overrides=request.processing_overrides,
                )
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        try:
            execution = run_single_analysis(
                state=state,
                dataset_key=request.dataset_key,
                analysis_type=request.analysis_type,
                workflow_template_id=request.workflow_template_id,
                app_version=APP_VERSION,
                unit_mode=request.unit_mode,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=_normalize_stable_analysis_error(str(exc))) from exc

        analysis_type = execution["analysis_type"]
        execution_status = execution["execution_status"]
        result_id = execution["result_id"]
        failure_reason = execution["failure_reason"]
        validation = execution["validation"]
        record = execution["record"] or {}
        state_key = execution["state_key"]
        state_payload = execution["state_payload"] or {}

        if execution_status == "saved" and result_id:
            state.setdefault("results", {})[result_id] = record
            state[state_key] = state_payload
            try:
                _auto_register_result_snapshot(
                    state,
                    result_id=result_id,
                    record=record,
                    state_payload=state_payload if isinstance(state_payload, dict) else {},
                    analysis_type=analysis_type,
                )
            except Exception as exc:
                rec = (state.get("results") or {}).get(result_id) or record
                _merge_result_artifacts(
                    state,
                    result_id,
                    rec,
                    artifacts_update={
                        "report_figure_status": "failed",
                        "report_figure_error": f"exception:{exc.__class__.__name__}:{exc}",
                    },
                )
            add_history_event(
                state,
                action="Analysis Saved",
                details=f"{analysis_type} result saved with {execution['workflow_template_id']}",
                dataset_key=request.dataset_key,
                result_id=result_id,
            )
        elif execution_status == "blocked":
            add_history_event(
                state,
                action="Analysis Blocked",
                details=failure_reason or "Validation blocked analysis.",
                dataset_key=request.dataset_key,
                status="warning",
            )
        else:
            add_history_event(
                state,
                action="Analysis Failed",
                details=failure_reason or "Unknown analysis failure.",
                dataset_key=request.dataset_key,
                status="error",
            )

        project_store.set(request.project_id, state)
        provenance = execution["provenance"] or {}
        return AnalysisRunResponse(
            project_id=request.project_id,
            dataset_key=request.dataset_key,
            analysis_type=analysis_type,
            execution_status=execution_status,
            result_id=result_id,
            failure_reason=failure_reason,
            validation=ValidationSummary(
                status=validation.get("status", "unknown"),
                warning_count=len(validation.get("warnings") or []),
                issue_count=len(validation.get("issues") or []),
            ),
            provenance={
                "saved_at_utc": provenance.get("saved_at_utc"),
                "calibration_state": provenance.get("calibration_state"),
                "reference_state": provenance.get("reference_state"),
            },
            summary=_project_summary(state),
        )

    @app.post("/workspace/{project_id}/kinetics/run", response_model=KineticsRunResponse)
    @_atomic
    def kinetics_run(
        project_id: str,
        request: KineticsRunRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> KineticsRunResponse:
        """Preview module: multi-dataset kinetic analysis (Kissinger/OFW/Friedman).

        All scientific prerequisites are validated server-side; the normalized
        result is persisted in the workspace ``results`` map with a history
        event.
        """
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)

        from backend.kinetics_service import KineticsValidationError, run_kinetics_workflow

        try:
            outcome = run_kinetics_workflow(
                state=state,
                request=request,
                app_version=APP_VERSION,
                analyst_name=(state.get("branding") or {}).get("analyst_name"),
            )
        except KineticsValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        project_store.set(project_id, state)
        record = outcome["record"]
        validation = outcome["validation"] or {}
        provenance = outcome["provenance"] or {}
        return KineticsRunResponse(
            project_id=project_id,
            method_id=outcome["method_id"],
            method_label=outcome["method_label"],
            analysis_type=str(outcome["analysis_type"] or ""),
            execution_status="saved",
            result_id=outcome["result_id"],
            result_summary=dict(record.get("summary") or {}),
            rows=list(record.get("rows") or []),
            report_payload=dict(record.get("report_payload") or {}),
            provenance={
                "saved_at_utc": provenance.get("saved_at_utc"),
                "calibration_state": provenance.get("calibration_state"),
                "reference_state": provenance.get("reference_state"),
            },
            validation=ValidationSummary(
                status=validation.get("status", "unknown"),
                warning_count=len(validation.get("warnings") or []),
                issue_count=len(validation.get("issues") or []),
            ),
            summary=_project_summary(state),
        )

    @app.get("/workspace/{project_id}/deconvolution/options/{dataset_key}")
    def deconvolution_options(
        project_id: str,
        dataset_key: str,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> dict:
        """Preview module: selectable signal bases and effective axis semantics.

        Read-only companion to the run endpoint so the Dash page can label the
        axis honestly and explain why a basis is unavailable.
        """
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)

        from backend.deconvolution_service import describe_options

        datasets = state.get("datasets", {}) or {}
        dataset = datasets.get(dataset_key)
        if dataset is None:
            raise HTTPException(status_code=404, detail=f"Unknown dataset_key: {dataset_key}")
        analysis_type = str(getattr(dataset, "data_type", "") or "").strip().upper()
        if analysis_type not in stable_analysis_types():
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Unsupported modality for peak deconvolution: {analysis_type or 'unknown'}. "
                    f"Supported modalities: {', '.join(stable_analysis_types())}."
                ),
            )
        resolved = resolve_analysis_state(state, analysis_type, dataset_key)
        return describe_options(resolved)

    @app.post("/workspace/{project_id}/deconvolution/run", response_model=DeconvolutionRunResponse)
    @_atomic
    def deconvolution_run(
        project_id: str,
        request: DeconvolutionRunRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> DeconvolutionRunResponse:
        """Preview module: workspace-backed multi-component peak deconvolution.

        Every scientific prerequisite is validated server-side; the normalized
        result — including the fitted arrays needed to re-render without
        re-running lmfit — is persisted in the workspace ``results`` map with a
        history event.
        """
        _require_token(api_token, x_ta_token)
        state = _require_project_state(project_store, project_id)

        from backend.deconvolution_service import DeconvolutionValidationError, run_deconvolution_workflow

        try:
            outcome = run_deconvolution_workflow(
                state=state,
                request=request,
                app_version=APP_VERSION,
                analyst_name=(state.get("branding") or {}).get("analyst_name"),
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Unknown dataset_key: {exc.args[0]}") from exc
        except DeconvolutionValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        project_store.set(project_id, state)
        record = outcome["record"]
        validation = outcome["validation"] or {}
        provenance = outcome["provenance"] or {}
        return DeconvolutionRunResponse(
            project_id=project_id,
            dataset_key=record.get("dataset_key") or request.dataset_key,
            analysis_type=str(record.get("analysis_type") or ""),
            execution_status="saved",
            result_id=outcome["result_id"],
            signal_basis=outcome["signal_basis"],
            axis_role=outcome["axis_role"],
            axis_unit=outcome["axis_unit"],
            signal_role=outcome["signal_role"],
            signal_unit=outcome["signal_unit"],
            signal_dimensional_basis=outcome.get("signal_dimensional_basis"),
            inversion_applied=bool(outcome["inversion_applied"]),
            warnings=list(outcome["warnings"] or []),
            result_summary=dict(record.get("summary") or {}),
            rows=list(record.get("rows") or []),
            report_payload=dict(record.get("report_payload") or {}),
            provenance={
                "saved_at_utc": provenance.get("saved_at_utc"),
                "analysis_scope": provenance.get("analysis_scope"),
                "signal_basis": provenance.get("signal_basis"),
            },
            validation=ValidationSummary(
                status=validation.get("status", "unknown"),
                warning_count=len(validation.get("warnings") or []),
                issue_count=len(validation.get("issues") or []),
            ),
            summary=_project_summary(state),
        )

    from backend.plan_routes import register_plan_routes

    register_plan_routes(
        app,
        project_store=project_store,
        require_token=lambda token: _require_token(api_token, token),
        project_summary=_project_summary,
    )

    from backend.admin_routes import register_admin_routes

    register_admin_routes(app, require_token=lambda token: _require_token(api_token, token))

    from backend.feedback_routes import register_feedback_routes

    register_feedback_routes(
        app,
        project_store=project_store,
        require_token=lambda token: _require_token(api_token, token),
    )

    from backend.ai_reporting import register_ai_routes

    register_ai_routes(
        app,
        project_store=project_store,
        require_token=lambda token: _require_token(api_token, token),
        add_history_event=add_history_event,
    )

    return app
