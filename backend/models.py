"""Minimal DTOs for backend desktop workflow tranches."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat


class HealthResponse(BaseModel):
    status: str = "ok"
    # Deliberately no service name or version: /health is unauthenticated, and
    # a version number only helps someone looking for a matching exploit.
    # Searchable hosted reference candidates per modality, read from the manifest
    # (cheap enough for container healthchecks); deploy smoke tests assert on it.
    reference_library: dict[str, int] | None = None


class VersionResponse(BaseModel):
    app_version: str
    api_version: str
    project_extension: str


class LibraryStatusResponse(BaseModel):
    feed_configured: bool
    feed_source: str = ""
    manifest_checked_at: str | None = None
    last_sync_at: str | None = None
    sync_mode: str = "not_synced"
    cache_status: str = "cold"
    installed_package_count: int = 0
    installed_entry_count: int = 0
    update_available_count: int = 0
    available_package_count: int = 0
    available_provider_count: int = 0
    manifest_generated_at: str = ""
    manifest_etag: str = ""
    last_error: str = ""
    sync_due: bool = False
    license_status: str | None = None
    library_mode: str = "not_configured"
    cloud_url: str = ""
    cloud_enabled_by_env: bool = False
    cloud_access_enabled: bool = False
    cloud_provider_count: int = 0
    fallback_package_count: int = 0
    fallback_entry_count: int = 0
    last_cloud_lookup_at: str | None = None
    last_cloud_error: str = ""


class LibraryCatalogItem(BaseModel):
    package_id: str
    analysis_type: str
    provider: str
    version: str
    entry_count: int = 0
    source_url: str = ""
    license_name: str = ""
    attribution: str = ""
    priority: int = 0
    published_at: str = ""
    generated_at: str = ""
    provider_dataset_version: str = ""
    builder_version: str = ""
    normalized_schema_version: int = 1
    installed: bool = False
    installed_version: str | None = None
    update_available: bool = False
    delivery_tier: str = "limited_fallback"


class LibraryCatalogResponse(BaseModel):
    status: LibraryStatusResponse
    libraries: list[LibraryCatalogItem] = Field(default_factory=list)


class LibrarySyncRequest(BaseModel):
    package_ids: list[str] | None = None
    force: bool = False


class LibrarySyncResponse(BaseModel):
    status: LibraryStatusResponse
    libraries: list[LibraryCatalogItem] = Field(default_factory=list)
    synced_package_ids: list[str] = Field(default_factory=list)


class LibraryCloudAuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: str
    scope: list[str] = Field(default_factory=list)
    request_id: str


class LibrarySearchRow(BaseModel):
    rank: int
    candidate_id: str
    candidate_name: str
    display_name: str | None = None
    display_name_unicode: str | None = None
    phase_name: str | None = None
    formula_pretty: str | None = None
    formula: str | None = None
    formula_unicode: str | None = None
    source_id: str | None = None
    normalized_score: float
    confidence_band: str
    library_provider: str = ""
    library_package: str = ""
    library_version: str = ""
    reference_metadata: dict[str, Any] = Field(default_factory=dict)
    reference_peaks: list[dict[str, Any]] = Field(default_factory=list)
    structure_payload: dict[str, Any] = Field(default_factory=dict)
    source_assets: list[dict[str, Any]] = Field(default_factory=list)
    evidence: dict[str, Any] = Field(default_factory=dict)


class SpectralLibrarySearchRequest(BaseModel):
    axis: list[float] = Field(default_factory=list)
    signal: list[float] = Field(default_factory=list)
    preprocessing_metadata: dict[str, Any] = Field(default_factory=dict)
    sample_metadata: dict[str, Any] = Field(default_factory=dict)
    import_metadata: dict[str, Any] = Field(default_factory=dict)
    metric: str | None = None
    top_n: int | None = None
    minimum_score: float | None = None


class XRDLibrarySearchRequest(BaseModel):
    observed_peaks: list[dict[str, float]] = Field(default_factory=list)
    axis: list[float] = Field(default_factory=list)
    signal: list[float] = Field(default_factory=list)
    xrd_axis_role: str | None = None
    xrd_axis_unit: str | None = None
    xrd_wavelength_angstrom: float | None = None
    preprocessing_metadata: dict[str, Any] = Field(default_factory=dict)
    sample_metadata: dict[str, Any] = Field(default_factory=dict)
    import_metadata: dict[str, Any] = Field(default_factory=dict)
    top_n: int | None = None
    minimum_score: float | None = None


class LibrarySearchResponse(BaseModel):
    request_id: str
    analysis_type: str
    match_status: str
    candidate_count: int = 0
    rows: list[LibrarySearchRow] = Field(default_factory=list)
    caution_code: str = ""
    caution_message: str = ""
    library_provider: str = ""
    library_package: str = ""
    library_version: str = ""
    library_access_mode: str = "not_configured"
    library_result_source: str = "cloud_search"
    library_provider_scope: list[str] = Field(default_factory=list)
    library_offline_limited_mode: bool = False
    summary: dict[str, Any] = Field(default_factory=dict)


class LibraryProvidersResponse(BaseModel):
    request_id: str
    providers: list[dict[str, Any]] = Field(default_factory=list)
    library_access_mode: str = "cloud_full_access"


class LibraryCoverageResponse(BaseModel):
    request_id: str
    coverage: dict[str, Any] = Field(default_factory=dict)
    library_access_mode: str = "cloud_full_access"


class LibraryPrefetchRequest(BaseModel):
    package_ids: list[str] | None = None
    force: bool = False


class LibraryPrefetchResponse(BaseModel):
    request_id: str
    status: str
    synced_package_ids: list[str] = Field(default_factory=list)
    fallback_package_count: int = 0
    fallback_entry_count: int = 0


class ProjectSummary(BaseModel):
    active_dataset: str | None = None
    dataset_count: int = 0
    result_count: int = 0
    figure_count: int = 0
    analysis_history_count: int = 0


class ProjectLoadRequest(BaseModel):
    archive_base64: str = Field(..., min_length=1)


class PresetRestoreAppliedEntry(BaseModel):
    analysis_type: str
    requested_name: str
    preset_name: str
    renamed: bool
    workflow_template_id: str = ""
    updated_at: str = ""


class PresetRestoreCollision(BaseModel):
    analysis_type: str
    requested_name: str
    preset_name: str
    reason: str


class PresetRestoreSummary(BaseModel):
    restored: int = 0
    applied: list[PresetRestoreAppliedEntry] = Field(default_factory=list)
    collisions: list[PresetRestoreCollision] = Field(default_factory=list)


class ProjectLoadResponse(BaseModel):
    project_id: str
    project_extension: str
    summary: ProjectSummary
    # PR-24: populated when the archive carried a presets.json member —
    # reports applied names and deterministic collision renames.
    presets_restore: PresetRestoreSummary | None = None


class ProjectSaveRequest(BaseModel):
    project_id: str = Field(..., min_length=1)
    # PR-21 archive v2: opt-in export of derived curves (smoothed/baseline/
    # corrected/DTG) as per-analysis-state CSV members.  Default off; the
    # base dataset CSV never carries parameter-dependent curves.
    include_derived_curves: bool = False


class ProjectSaveResponse(BaseModel):
    project_id: str
    file_name: str
    archive_base64: str


class WorkspaceCreateResponse(BaseModel):
    project_id: str
    summary: ProjectSummary


class WorkspaceSummaryResponse(BaseModel):
    project_id: str
    summary: ProjectSummary


class DatasetSummary(BaseModel):
    key: str
    display_name: str
    data_type: str
    points: int
    vendor: str
    sample_name: str
    heating_rate: float | None = None
    heating_rate_source: str | None = None
    # Declared axis unit ("°C", "K", "°F", "cm^-1", ...).
    temperature_unit: str | None = None
    import_confidence: str | None = None
    validation_status: str
    warning_count: int
    issue_count: int
    # PR-8 sign-convention canon (raw/source provenance, not an inference)
    signal_convention: str | None = None
    raw_signal_convention: str | None = None
    signal_inverted_at_import: bool | None = None
    # PR-13 import honesty: loader warnings (dropped rows, mojibake,
    # sheet selection, ...) travel with the summary for UI surfacing.
    import_warnings: list[str] = Field(default_factory=list)


class DatasetsListResponse(BaseModel):
    project_id: str
    active_dataset: str | None = None
    datasets: list[DatasetSummary]


class ResultSummary(BaseModel):
    id: str
    analysis_type: str
    status: str
    dataset_key: str | None = None
    validation_status: str | None = None
    warning_count: int = 0
    issue_count: int = 0
    workflow_template: str | None = None
    saved_at_utc: str | None = None
    calibration_state: str | None = None
    reference_state: str | None = None
    # Explicit module marker from result provenance (e.g. "preview_kinetics")
    # so preview pages can rehydrate their saved results without title matching.
    analysis_scope: str | None = None
    # True when the record carries a versioned analysis recipe (PR-22).
    has_recipe: bool = False


class ResultsListResponse(BaseModel):
    project_id: str
    results: list[ResultSummary]


class DatasetImportRequest(BaseModel):
    project_id: str = Field(..., min_length=1)
    file_name: str = Field(..., min_length=1)
    file_base64: str = Field(..., min_length=1)
    data_type: str | None = None
    column_mapping: dict[str, str] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)
    # PR-8 canon: explicit declaration only; header hints never choose.
    sign_convention: str | None = None
    # PR-13: explicit worksheet choice for Excel sources.
    sheet_name: str | None = None


class ValidationSummary(BaseModel):
    status: str
    warning_count: int = 0
    issue_count: int = 0


class DatasetImportResponse(BaseModel):
    project_id: str
    dataset: DatasetSummary
    validation: ValidationSummary
    summary: ProjectSummary


class AnalysisRunRequest(BaseModel):
    project_id: str = Field(..., min_length=1)
    dataset_key: str = Field(..., min_length=1)
    analysis_type: str = Field(..., min_length=1)
    workflow_template_id: str | None = None
    unit_mode: str | None = None
    # Optional per-step parameter overrides keyed by section name
    # (e.g. "smoothing", "baseline", "peak_detection", or "method_context").
    # Merged into workspace analysis-state processing payload before the
    # template defaults are applied, so user-tuned parameters win over
    # template defaults inside core._build_processing_payload.
    processing_overrides: dict[str, Any] | None = None


class AnalysisRunResponse(BaseModel):
    project_id: str
    dataset_key: str
    analysis_type: str
    execution_status: str
    result_id: str | None = None
    failure_reason: str | None = None
    validation: ValidationSummary
    provenance: dict[str, str | None]
    summary: ProjectSummary


class KineticsManualPoint(BaseModel):
    """One manual Kissinger input pair (heating rate + peak temperature)."""

    heating_rate: float
    peak_temperature: float


class KineticsDatasetSelection(BaseModel):
    """One workspace dataset participating in a kinetic analysis run.

    ``heating_rate``/``peak_temperature`` are user-declared overrides; when
    omitted the backend resolves them from traceable dataset metadata
    (``user``/``parsed`` heating-rate provenance) or a saved DSC analysis
    peak table (``peak_index``). Untraceable values are never assumed.
    """

    dataset_key: str = Field(..., min_length=1)
    heating_rate: float | None = None
    peak_temperature: float | None = None
    peak_index: int | None = None
    # Isoconversional methods: the temperature window of the one event that
    # conversion describes.  Omitted -> the single detected event, or the one
    # chosen by ``peak_index``; several events without either block the run.
    event_t_min: float | None = None
    event_t_max: float | None = None


class KineticsRunRequest(BaseModel):
    """Multi-dataset kinetic analysis request (preview module)."""

    method: str = Field(..., min_length=1)
    input_mode: str = "datasets"
    manual_points: list[KineticsManualPoint] = Field(default_factory=list)
    dataset_selections: list[KineticsDatasetSelection] = Field(default_factory=list)
    alpha_min: float | None = None
    alpha_max: float | None = None
    alpha_step: float | None = None
    confidence_level: float | None = None


class KineticsRunResponse(BaseModel):
    project_id: str
    method_id: str
    method_label: str
    analysis_type: str
    execution_status: str = "saved"
    result_id: str
    result_summary: dict[str, Any] = Field(default_factory=dict)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    report_payload: dict[str, Any] = Field(default_factory=dict)
    provenance: dict[str, Any] = Field(default_factory=dict)
    validation: ValidationSummary
    summary: ProjectSummary


class DeconvolutionInitialGuess(BaseModel):
    """Optional per-component initial guess (preview deconvolution).

    Every field is optional: an omitted field is filled by the core's
    automatic estimator and recorded as ``auto`` in the result provenance.
    ``amplitude`` is lmfit's integrated area parameter, not a peak height.
    """

    center: float | None = None
    amplitude: float | None = None
    sigma: float | None = None


class DeconvolutionRunRequest(BaseModel):
    """Single-dataset peak deconvolution request (preview module).

    ``signal_basis`` names a curve that must actually exist in the saved
    analysis state (or the imported dataset for ``raw``); a missing basis is
    blocked rather than silently replaced.  ``invert_signal_for_fit`` is the
    only sign control and defaults to off.
    """

    dataset_key: str = Field(..., min_length=1)
    signal_basis: str = "raw"
    n_peaks: int = Field(..., ge=1, le=10)
    peak_shape: str = "gaussian"
    range_min: float | None = None
    range_max: float | None = None
    initial_params: list[DeconvolutionInitialGuess] = Field(default_factory=list)
    invert_signal_for_fit: bool = False


class DeconvolutionRunResponse(BaseModel):
    project_id: str
    dataset_key: str
    analysis_type: str = "Peak Deconvolution"
    execution_status: str = "saved"
    result_id: str
    signal_basis: str
    axis_role: str | None = None
    axis_unit: str | None = None
    signal_role: str | None = None
    signal_unit: str | None = None
    # "physical" | "normalized" | "unknown" for the *selected* basis.
    signal_dimensional_basis: str | None = None
    inversion_applied: bool = False
    warnings: list[str] = Field(default_factory=list)
    result_summary: dict[str, Any] = Field(default_factory=dict)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    report_payload: dict[str, Any] = Field(default_factory=dict)
    provenance: dict[str, Any] = Field(default_factory=dict)
    validation: ValidationSummary
    summary: ProjectSummary


class DatasetDetailResponse(BaseModel):
    project_id: str
    dataset: DatasetSummary
    validation: dict[str, Any]
    metadata: dict[str, Any]
    units: dict[str, Any]
    original_columns: dict[str, Any]
    data_preview: list[dict[str, Any]]
    compare_selected: bool = False


class DatasetDataResponse(BaseModel):
    project_id: str
    dataset_key: str
    columns: list[str]
    rows: list[dict[str, Any]]


class ResultDetailResponse(BaseModel):
    project_id: str
    result: ResultSummary
    summary: dict[str, Any]
    processing: dict[str, Any]
    provenance: dict[str, Any]
    validation: dict[str, Any]
    review: dict[str, Any]
    literature_context: dict[str, Any] = Field(default_factory=dict)
    literature_claims: list[dict[str, Any]] = Field(default_factory=list)
    literature_comparisons: list[dict[str, Any]] = Field(default_factory=list)
    citations: list[dict[str, Any]] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    rows_preview: list[dict[str, Any]]
    row_count: int
    report_payload: dict[str, Any] = Field(default_factory=dict)
    # Scientific context (methodology, fit quality, limitations) travels with the
    # detail payload so result pages can render honest limitation copy.
    scientific_context: dict[str, Any] = Field(default_factory=dict)
    # PNG bytes live in workspace ``figures``; this is metadata only for UIs (exports, Dash gallery).
    figure_artifacts: dict[str, Any] = Field(default_factory=dict)
    # Versioned analysis recipe (PR-22): empty dict on legacy recipe-less records.
    recipe: dict[str, Any] = Field(default_factory=dict)


class LiteratureUserDocumentInput(BaseModel):
    document_id: str | None = None
    title: str = Field(..., min_length=1)
    text: str = Field(..., min_length=1)
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    journal: str = ""
    doi: str = ""
    url: str = ""
    citation_text: str = ""
    comparison_hint: str = ""
    keywords: list[str] = Field(default_factory=list)
    modalities: list[str] = Field(default_factory=list)
    source_license_note: str = "user_provided_document"
    provenance: dict[str, Any] = Field(default_factory=dict)


class LiteratureCompareRequest(BaseModel):
    provider_ids: list[str] | None = None
    max_claims: int = Field(default=3, ge=1)
    filters: dict[str, Any] = Field(default_factory=dict)
    user_documents: list[LiteratureUserDocumentInput] = Field(default_factory=list)
    persist: bool = True


class LiteratureCompareResponse(BaseModel):
    project_id: str
    result_id: str
    literature_context: dict[str, Any] = Field(default_factory=dict)
    literature_claims: list[dict[str, Any]] = Field(default_factory=list)
    literature_comparisons: list[dict[str, Any]] = Field(default_factory=list)
    citations: list[dict[str, Any]] = Field(default_factory=list)
    detail: ResultDetailResponse | None = None


class ResultFigureRegisterRequest(BaseModel):
    figure_png_base64: str
    figure_label: str
    replace: bool = False
    # The same figure drawn in the other UI theme(s): {"light" | "dark": PNG base64}.
    theme_variants: dict[str, str] | None = None


class ResultFigureRegisterResponse(BaseModel):
    project_id: str
    result_id: str
    figure_key: str
    figure_keys: list[str] = Field(default_factory=list)


class ResultRecipeResponse(BaseModel):
    """The recorded analysis recipe of a single result (PR-22)."""

    project_id: str
    result_id: str
    recipe: dict[str, Any] = Field(default_factory=dict)


class RecipeDiffEntry(BaseModel):
    """One deterministic parameter difference between two methods."""

    path: str
    left: Any = None
    right: Any = None
    status: str  # "changed" | "missing_left" | "missing_right"


class RecipeCheckResponse(BaseModel):
    """Check the method and measurements separately. Library hits do not determine status."""

    result_id: str
    batch_run_id: str
    analysis_type: str
    dataset_key: str
    recorded_app_version: str
    app_version: str
    recipe_sha256: str
    workflow_template_id: str
    workflow_template_version: int
    dataset_content_hash: str
    recorded_content_hash: str
    verified_legacy_crlf: bool
    status: Literal["exact", "different", "unavailable"]
    measurement_status: Literal["exact", "different", "unavailable"]
    method_differences: list[RecipeDiffEntry]
    sample_count: int
    curve_names: list[str]
    event_count: int
    changed_fields: list[str]
    unavailable_fields: list[str]
    first_different_sample: dict[str, int]
    measurement_basis: dict[str, dict[str, Any]]
    library: dict[str, Any] | None = None


class ResultReplayRequest(BaseModel):
    """Strict recipe replay request (PR-22).

    ``dataset_key`` defaults to the recipe's recorded dataset key when
    omitted.  ``allow_dataset_mismatch`` is the explicit opt-in that lets a
    replay proceed when the supplied dataset's content hash differs from the
    recorded identity; the override is then recorded in the replayed
    result's provenance.
    """

    dataset_key: str | None = None
    allow_dataset_mismatch: bool = False


class ResultReplayResponse(BaseModel):
    project_id: str
    source_result_id: str
    result_id: str | None = None
    analysis_type: str = ""
    dataset_key: str | None = None
    execution_status: str
    failure_reason: str | None = None
    dataset_identity_match: bool = True
    dataset_mismatch_overridden: bool = False
    replay: dict[str, Any] = Field(default_factory=dict)
    validation: ValidationSummary
    summary: ProjectSummary


class RecipeDiffRequest(BaseModel):
    """Parameter-level run-diff of two saved results' recorded recipes."""

    left_result_id: str = Field(..., min_length=1)
    right_result_id: str = Field(..., min_length=1)


class RecipeDiffResponse(BaseModel):
    project_id: str
    left_result_id: str
    right_result_id: str
    left_recipe: dict[str, Any] = Field(default_factory=dict)
    right_recipe: dict[str, Any] = Field(default_factory=dict)
    differences: list[RecipeDiffEntry] = Field(default_factory=list)
    difference_count: int = 0
    identical_parameters: bool = True


class PresetSummary(BaseModel):
    analysis_type: str
    preset_name: str
    workflow_template_id: str = ""
    created_at: str
    updated_at: str


class PresetListResponse(BaseModel):
    analysis_type: str
    count: int
    max_count: int
    presets: list[PresetSummary] = Field(default_factory=list)


class PresetSaveRequest(BaseModel):
    preset_name: str
    workflow_template_id: str | None = None
    processing: dict[str, Any] = Field(default_factory=dict)


class PresetSaveResponse(BaseModel):
    analysis_type: str
    preset_name: str
    workflow_template_id: str
    updated_at: str


class PresetLoadResponse(BaseModel):
    analysis_type: str
    preset_name: str
    workflow_template_id: str
    processing: dict[str, Any] = Field(default_factory=dict)


class PresetDeleteResponse(BaseModel):
    analysis_type: str
    preset_name: str
    deleted: bool


class PresetExportResponse(BaseModel):
    """Self-describing portable preset JSON document (PR-24)."""

    format: str
    preset_export_version: int
    analysis_type: str
    preset_name: str
    workflow_template_id: str
    processing: dict[str, Any] = Field(default_factory=dict)
    exported_at: str
    app_version: str


class PresetImportRequest(BaseModel):
    """Portable preset document accepted by ``POST /presets/import``.

    Mirrors the export document; extra provenance fields (``exported_at``,
    ``app_version``) are tolerated and carried through to validation.
    """

    model_config = ConfigDict(extra="allow")

    format: str | None = None
    preset_export_version: int | None = None
    analysis_type: str | None = None
    preset_name: str | None = None
    workflow_template_id: str | None = None
    processing: dict[str, Any] | None = None


class PresetImportResponse(BaseModel):
    analysis_type: str
    requested_name: str
    preset_name: str
    renamed: bool
    workflow_template_id: str
    updated_at: str


class CompareCurvesRequest(BaseModel):
    analysis_type: str
    dataset_keys: list[str] = Field(min_length=1)
    signal_mode: Literal["best", "raw"] = "best"


class CompareOptions(BaseModel):
    reference_key: str | None = None
    signal_mode: Literal["best", "raw"] = "best"
    view: Literal["overlay", "difference", "band"] = "overlay"
    lower: FiniteFloat | None = None
    upper: FiniteFloat | None = None


class CompareWorkspacePayload(BaseModel):
    analysis_type: str = "DSC"
    selected_datasets: list[str] = Field(default_factory=list)
    options: CompareOptions = Field(default_factory=CompareOptions)
    notes: str = ""
    figure_key: str | None = None
    saved_at: str | None = None
    batch_run_id: str | None = None
    batch_template_id: str | None = None
    batch_template_label: str | None = None
    batch_completed_at: str | None = None
    batch_summary: list[dict[str, Any]] = Field(default_factory=list)
    batch_result_ids: list[str] = Field(default_factory=list)
    batch_last_feedback: dict[str, int] = Field(default_factory=dict)


class CompareWorkspaceResponse(BaseModel):
    project_id: str
    compare_workspace: CompareWorkspacePayload


class CompareWorkspaceUpdateRequest(BaseModel):
    analysis_type: str | None = None
    selected_datasets: list[str] | None = None
    notes: str | None = None
    options: CompareOptions | None = None


class ExportPreparationResponse(BaseModel):
    project_id: str
    summary: ProjectSummary
    exportable_results: list[ResultSummary]
    skipped_record_issues: list[str]
    supported_outputs: list[str]
    branding: dict[str, Any]
    compare_workspace: CompareWorkspacePayload


class ExportGenerateRequest(BaseModel):
    selected_result_ids: list[str] | None = None
    include_figures: bool = True
    # Report options: "dmy" | "mdy" | "iso" and "light" | "dark".
    date_format: str | None = None
    figure_theme: str | None = None
    # Adds the Methods section (core.methods_text) to DOCX/PDF reports.
    include_methods: bool = False


class MethodsTextResponse(BaseModel):
    project_id: str
    included_result_ids: list[str]
    paragraphs: list[str]
    references: list[str]
    text: str


class ExportArtifactResponse(BaseModel):
    project_id: str
    output_type: str
    file_name: str
    mime_type: str
    included_result_ids: list[str]
    skipped_record_issues: list[str]
    artifact_base64: str
    export_warnings: list[str] = Field(default_factory=list)
    # Figure keys embedded in a theme other than the requested one.
    figure_theme_fallbacks: list[str] = Field(default_factory=list)


class WorkspaceContextResponse(BaseModel):
    project_id: str
    summary: ProjectSummary
    active_dataset_key: str | None = None
    active_dataset: DatasetSummary | None = None
    latest_result: ResultSummary | None = None
    compare_workspace: CompareWorkspacePayload
    compare_selected_datasets: list[DatasetSummary] = Field(default_factory=list)
    recent_history: list[dict[str, Any]] = Field(default_factory=list)


class ActiveDatasetUpdateRequest(BaseModel):
    dataset_key: str = Field(..., min_length=1)


class ActiveDatasetResponse(BaseModel):
    project_id: str
    summary: ProjectSummary
    active_dataset_key: str | None = None
    active_dataset: DatasetSummary | None = None


class WorkspaceBrandingUpdateRequest(BaseModel):
    report_title: str | None = None
    company_name: str | None = None
    lab_name: str | None = None
    analyst_name: str | None = None
    report_notes: str | None = None
    logo_name: str | None = None
    logo_base64: str | None = None
    clear_logo: bool = False


class WorkspaceBrandingResponse(BaseModel):
    project_id: str
    summary: ProjectSummary
    branding: dict[str, Any]


class CompareSelectionUpdateRequest(BaseModel):
    operation: str = Field(..., min_length=1)
    dataset_keys: list[str] | None = None


class CompareSelectionResponse(BaseModel):
    project_id: str
    summary: ProjectSummary
    compare_workspace: CompareWorkspacePayload
    selected_dataset_count: int


class BatchRunRequest(BaseModel):
    analysis_type: str = Field(..., min_length=1)
    workflow_template_id: str | None = None
    dataset_keys: list[str] | None = None


class AnalysisStateCurvesResponse(BaseModel):
    project_id: str
    dataset_key: str
    analysis_type: str
    x_unit: str | None = None
    y_unit: str | None = None
    axis_role: str | None = None
    signal_role: str | None = None
    temperature: list[float] = Field(default_factory=list)
    raw_signal: list[float] = Field(default_factory=list)
    smoothed: list[float] = Field(default_factory=list)
    baseline: list[float] = Field(default_factory=list)
    corrected: list[float] = Field(default_factory=list)
    normalized: list[float] = Field(default_factory=list)
    dtg: list[float] = Field(default_factory=list)
    dtg_per_min: list[float] = Field(default_factory=list)
    peaks: list[dict[str, Any]] = Field(default_factory=list)
    has_smoothed: bool = False
    has_baseline: bool = False
    has_corrected: bool = False
    has_normalized: bool = False
    has_dtg: bool = False
    has_dtg_per_min: bool = False
    has_peaks: bool = False
    diagnostics: dict[str, Any] = Field(default_factory=dict)


class BatchRunResponse(BaseModel):
    project_id: str
    analysis_type: str
    workflow_template_id: str
    workflow_template_label: str
    batch_run_id: str
    selected_dataset_keys: list[str]
    batch_summary: list[dict[str, Any]]
    outcomes: dict[str, int]
    saved_result_ids: list[str]
    compare_workspace: CompareWorkspacePayload
    summary: ProjectSummary


class UserSettingsResponse(BaseModel):
    """Durable per-user preferences (PR-28)."""

    schema_version: int
    theme: str
    locale: str
    updated_at: str | None = None


class UserSettingsUpdateRequest(BaseModel):
    """Partial settings update; unknown keys are ignored, invalid values 400."""

    theme: str | None = None
    locale: str | None = None


class OpenAlexKeyStatusResponse(BaseModel):
    """A user's own OpenAlex key (BYOK). The key itself is never returned."""

    available: bool
    configured: bool
    hint: str | None = None
    updated_at: str | None = None
    daily_budget_usd: float | None = None


class OpenAlexKeyUpdateRequest(BaseModel):
    api_key: str
