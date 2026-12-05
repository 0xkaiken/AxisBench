"""Workspace-state helpers for backend desktop flow."""

from __future__ import annotations

import copy
import logging
import re
from datetime import UTC, datetime
from typing import Any

from backend.models import DatasetSummary, ResultSummary
from core.modalities import analysis_state_key, stable_analysis_types
from core.modalities.state_keys import is_analysis_state_key
from core.report_layout import resolve_report_title
from core.validation import validate_thermal_dataset

logger = logging.getLogger(__name__)


WORKSPACE_DEFAULTS = {
    "ui_language": "tr",
    "datasets": {},
    "active_dataset": None,
    "results": {},
    "figures": {},
    "analysis_history": [],
    "support_events": [],
    "branding": {
        "report_title": "AxisBench Report",
        "company_name": "",
        "lab_name": "",
        "analyst_name": "",
        "report_notes": "",
        "logo_bytes": None,
        "logo_name": "",
    },
    "comparison_workspace": {
        "analysis_type": "DSC",
        "selected_datasets": [],
        "notes": "",
        "figure_key": None,
        "saved_at": None,
    },
}


def _is_workspace_key(key: Any) -> bool:
    return isinstance(key, str) and (key in WORKSPACE_DEFAULTS or is_analysis_state_key(key))


def normalize_workspace_state(state: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return a state payload with required project/workspace keys.

    Unknown keys are dropped. A workspace is rebuilt from user-supplied
    archives, and an unrecognised key could later be read as something
    meaningful — ``diagnostics_log_path`` used to be consumed as a file path.
    Only the documented keys and the per-dataset analysis states survive.
    """
    source = state or {}
    dropped = [key for key in source if not _is_workspace_key(key)]
    if dropped:
        logger.debug(
            "Dropped %d unknown workspace key(s): %s",
            len(dropped),
            sorted(str(key) for key in dropped)[:10],
        )
    normalized = {
        key: copy.deepcopy(value) for key, value in source.items() if _is_workspace_key(key)
    }
    for key, default in WORKSPACE_DEFAULTS.items():
        if key not in normalized:
            normalized[key] = copy.deepcopy(default)
    if not isinstance(normalized.get("datasets"), dict):
        normalized["datasets"] = {}
    if not isinstance(normalized.get("results"), dict):
        normalized["results"] = {}
    if not isinstance(normalized.get("figures"), dict):
        normalized["figures"] = {}
    if not isinstance(normalized.get("analysis_history"), list):
        normalized["analysis_history"] = []
    if not isinstance(normalized.get("branding"), dict):
        normalized["branding"] = copy.deepcopy(WORKSPACE_DEFAULTS["branding"])
    if not isinstance(normalized.get("comparison_workspace"), dict):
        normalized["comparison_workspace"] = copy.deepcopy(WORKSPACE_DEFAULTS["comparison_workspace"])
    return normalized


def normalize_branding_payload(branding: dict[str, Any] | None = None) -> dict[str, Any]:
    payload = copy.deepcopy(WORKSPACE_DEFAULTS["branding"])
    payload.update(copy.deepcopy(branding or {}))
    payload["report_title"] = resolve_report_title(payload, WORKSPACE_DEFAULTS["branding"]["report_title"])
    return payload


def unique_dataset_key(existing: dict[str, Any], requested_name: str) -> str:
    """Return a collision-safe dataset key."""
    token = re.sub(r"[\\/]+", "_", requested_name.strip()) or "dataset"
    if token not in existing:
        return token
    index = 2
    while f"{token}_{index}" in existing:
        index += 1
    return f"{token}_{index}"


def add_history_event(
    state: dict[str, Any],
    *,
    action: str,
    details: str,
    page: str = "Desktop",
    dataset_key: str | None = None,
    result_id: str | None = None,
    status: str = "info",
) -> None:
    """Append a lightweight analysis-history event."""
    history = state.setdefault("analysis_history", [])
    history.append(
        {
            "step_number": len(history) + 1,
            "timestamp": datetime.now().strftime("%H:%M:%S"),
            "timestamp_utc": datetime.now(UTC).isoformat(),
            "action": action,
            "details": details,
            "page": page,
            "dataset_key": dataset_key,
            "result_id": result_id,
            "status": status,
        }
    )


def remove_dataset_from_workspace(state: dict[str, Any], dataset_key: str) -> bool:
    datasets = state.get("datasets", {}) or {}
    if dataset_key not in datasets:
        return False

    del datasets[dataset_key]

    for analysis_type in stable_analysis_types():
        try:
            state.pop(analysis_state_key(analysis_type, dataset_key), None)
        except ValueError:
            continue

    results = state.get("results", {}) or {}
    for result_key in list(results.keys()):
        if (results.get(result_key) or {}).get("dataset_key") == dataset_key:
            del results[result_key]

    workspace = state.setdefault("comparison_workspace", {})
    selected = [
        key for key in (workspace.get("selected_datasets") or [])
        if key != dataset_key
    ]
    workspace["selected_datasets"] = selected
    if not selected:
        workspace["figure_key"] = None

    if state.get("active_dataset") == dataset_key:
        state["active_dataset"] = None

    add_history_event(
        state,
        action="Dataset Removed",
        details=f"{dataset_key} removed from workspace",
        dataset_key=dataset_key,
        status="warning",
    )
    return True


def summarize_dataset(dataset_key: str, dataset) -> DatasetSummary:
    """Build a dataset summary with validation rollup for desktop list views."""
    # A freshly imported dataset has no analysis run yet, so the run-time
    # workflow context checks would mark every XRD/FTIR/Raman file "fail".
    validation = validate_thermal_dataset(
        dataset,
        analysis_type=getattr(dataset, "data_type", "unknown"),
        enforce_workflow_context=False,
    )
    metadata = getattr(dataset, "metadata", {}) or {}
    raw_convention = metadata.get("raw_signal_convention")
    declared_raw = raw_convention if raw_convention in {"exo_up", "endo_up"} else (
        "unknown" if raw_convention == "unknown" else None
    )
    return DatasetSummary(
        key=dataset_key,
        display_name=metadata.get("display_name") or metadata.get("file_name") or dataset_key,
        data_type=str(getattr(dataset, "data_type", "unknown")),
        points=len(getattr(dataset, "data", [])),
        vendor=metadata.get("vendor", "Generic"),
        sample_name=metadata.get("sample_name", ""),
        heating_rate=metadata.get("heating_rate"),
        heating_rate_source=metadata.get("heating_rate_source"),
        temperature_unit=(getattr(dataset, "units", {}) or {}).get("temperature"),
        import_confidence=metadata.get("import_confidence"),
        validation_status=validation.get("status", "unknown"),
        warning_count=len(validation.get("warnings") or []),
        issue_count=len(validation.get("issues") or []),
        signal_convention=str(getattr(dataset, "signal_convention", "unknown") or "unknown"),
        raw_signal_convention=declared_raw,
        signal_inverted_at_import=(
            bool(metadata.get("signal_inverted_at_import", False))
            if declared_raw in {"exo_up", "endo_up"}
            else None
        ),
        import_warnings=[
            str(item) for item in (metadata.get("import_warnings") or []) if item
        ],
    )


def summarize_result(record: dict[str, Any]) -> ResultSummary:
    """Build a result summary for desktop list views."""
    validation = record.get("validation") or {}
    processing = record.get("processing") or {}
    method_context = processing.get("method_context") or {}
    provenance = record.get("provenance") or {}
    return ResultSummary(
        id=record.get("id", ""),
        analysis_type=record.get("analysis_type", ""),
        status=record.get("status", ""),
        dataset_key=record.get("dataset_key"),
        validation_status=validation.get("status"),
        warning_count=len(validation.get("warnings") or []),
        issue_count=len(validation.get("issues") or []),
        workflow_template=processing.get("workflow_template"),
        saved_at_utc=provenance.get("saved_at_utc"),
        calibration_state=method_context.get("calibration_state") or provenance.get("calibration_state"),
        reference_state=method_context.get("reference_state") or provenance.get("reference_state"),
        analysis_scope=provenance.get("analysis_scope"),
        has_recipe=bool(record.get("recipe")),
    )
