"""HTTP client for the co-located FastAPI backend.

Since Dash and FastAPI run in the same process, we use httpx to call
the backend endpoints at localhost. The base URL is configurable for
testing and split-deployment scenarios.
"""

from __future__ import annotations

import base64
import http.cookiejar
import os
import threading
from typing import Any

import httpx

_BASE_URL = os.environ.get("MATERIALSCOPE_API_URL", "http://127.0.0.1:8050")


def _client_token() -> str:
    """Return the outbound API token, resolved per call.

    Resolved late (not at import) so a combined server started with an
    explicit ``--token`` can synchronize this process' outbound token before
    the first request without depending on Dash import order.
    """
    return os.environ.get("MATERIALSCOPE_API_TOKEN", "")

_TIMEOUT = 60.0


def _headers() -> dict[str, str]:
    h: dict[str, str] = {"Accept": "application/json"}
    token = _client_token()
    if token:
        h["X-MaterialScope-Token"] = token
        h["X-TA-Token"] = token
    # Request-scoped user identity (PR-26): minted server-side from the
    # verified-session ContextVar, signed with the session secret. Never read
    # from browser input; absent outside a request context.
    from backend.principal import principal_headers

    h.update(principal_headers())
    return h


_SHARED_CLIENT: httpx.Client | None = None
_SHARED_CLIENT_LOCK = threading.Lock()


def _shared_client() -> httpx.Client:
    """One pooled client for the whole process, rebuilt only if the base URL changes.

    Building an ``httpx.Client`` loads the CA bundle into a fresh SSL context,
    about 200 ms of CPU, and a new client also opens a new TCP connection. A
    page opens 40-50 callbacks that each make one or more API calls, so a
    client per call made every one of them that much slower.
    """
    global _SHARED_CLIENT
    client = _SHARED_CLIENT
    if client is not None and str(client.base_url).rstrip("/") == _BASE_URL.rstrip("/"):
        return client
    with _SHARED_CLIENT_LOCK:
        client = _SHARED_CLIENT
        if client is None or str(client.base_url).rstrip("/") != _BASE_URL.rstrip("/"):
            # Calls run for different users, so nothing may carry over between
            # them: the jar refuses every cookie a response tries to set.
            jar = http.cookiejar.CookieJar(policy=http.cookiejar.DefaultCookiePolicy(allowed_domains=[]))
            client = httpx.Client(base_url=_BASE_URL, cookies=jar)
            _SHARED_CLIENT = client
        return client


class _RequestClient:
    """The shared client with this request's headers and timeout applied to every call.

    The headers carry the request-scoped user principal, so they are resolved
    when the call is made and sent per request, never stored on the shared client.
    """

    def __init__(self, client: httpx.Client, headers: dict[str, str]) -> None:
        self._client = client
        self._headers = headers

    def __enter__(self) -> _RequestClient:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        kwargs["headers"] = {**self._headers, **(kwargs.get("headers") or {})}
        kwargs.setdefault("timeout", _TIMEOUT)
        return self._client.request(method, url, **kwargs)

    def get(self, url: str, **kwargs: Any) -> httpx.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs: Any) -> httpx.Response:
        return self.request("POST", url, **kwargs)

    def put(self, url: str, **kwargs: Any) -> httpx.Response:
        return self.request("PUT", url, **kwargs)

    def delete(self, url: str, **kwargs: Any) -> httpx.Response:
        return self.request("DELETE", url, **kwargs)


def _client() -> _RequestClient:
    return _RequestClient(_shared_client(), _headers())


def _raise_with_detail(r: httpx.Response) -> None:
    """Like ``_raise_with_detail(r)`` but includes the backend error detail."""
    if r.is_success:
        return
    try:
        body = r.json().get("detail", r.text)
    except Exception:
        body = r.text
    raise httpx.HTTPStatusError(
        f"{r.status_code} {r.reason_phrase}: {body}",
        request=r.request,
        response=r,
    )


def workspace_new() -> dict[str, Any]:
    with _client() as c:
        r = c.post("/workspace/new")
        _raise_with_detail(r)
        return r.json()


def my_workspaces() -> dict[str, Any]:
    """The signed-in user's personal projects with the active (editable) one."""
    with _client() as c:
        r = c.get("/workspaces")
        _raise_with_detail(r)
        return r.json()


def workspace_activate(project_id: str) -> dict[str, Any]:
    with _client() as c:
        r = c.post(f"/workspace/{project_id}/activate")
        _raise_with_detail(r)
        return r.json()


def workspace_summary(project_id: str) -> dict[str, Any]:
    with _client() as c:
        r = c.get(f"/workspace/{project_id}")
        _raise_with_detail(r)
        return r.json()


def workspace_datasets(project_id: str) -> dict[str, Any]:
    with _client() as c:
        r = c.get(f"/workspace/{project_id}/datasets")
        _raise_with_detail(r)
        return r.json()


def workspace_dataset_detail(project_id: str, dataset_key: str) -> dict[str, Any]:
    with _client() as c:
        r = c.get(f"/workspace/{project_id}/datasets/{dataset_key}")
        _raise_with_detail(r)
        return r.json()


def workspace_dataset_data(project_id: str, dataset_key: str) -> dict[str, Any]:
    with _client() as c:
        r = c.get(f"/workspace/{project_id}/datasets/{dataset_key}/data")
        _raise_with_detail(r)
        return r.json()


def workspace_delete_dataset(project_id: str, dataset_key: str) -> dict[str, Any]:
    with _client() as c:
        r = c.delete(f"/workspace/{project_id}/datasets/{dataset_key}")
        _raise_with_detail(r)
        return r.json()


def workspace_results(project_id: str) -> dict[str, Any]:
    with _client() as c:
        r = c.get(f"/workspace/{project_id}/results")
        _raise_with_detail(r)
        return r.json()


def workspace_result_detail(project_id: str, result_id: str) -> dict[str, Any]:
    with _client() as c:
        r = c.get(f"/workspace/{project_id}/results/{result_id}")
        _raise_with_detail(r)
        return r.json()


def result_recipe(project_id: str, result_id: str) -> dict[str, Any]:
    """Fetch the recorded analysis recipe of a saved result (PR-22)."""
    with _client() as c:
        r = c.get(f"/workspace/{project_id}/results/{result_id}/recipe")
        _raise_with_detail(r)
        return r.json()


def result_verify(project_id: str, result_id: str) -> dict[str, Any]:
    """Verify the saved run without creating a new one or querying cloud libraries."""
    with _client() as c:
        r = c.post(f"/workspace/{project_id}/results/{result_id}/verify")
        _raise_with_detail(r)
        return r.json()


def result_replay(
    project_id: str,
    result_id: str,
    *,
    dataset_key: str | None = None,
    allow_dataset_mismatch: bool = False,
) -> dict[str, Any]:
    """Strictly replay a result's recorded recipe via the backend (PR-22)."""
    payload: dict[str, Any] = {"allow_dataset_mismatch": bool(allow_dataset_mismatch)}
    if dataset_key:
        payload["dataset_key"] = dataset_key
    with _client() as c:
        r = c.post(f"/workspace/{project_id}/results/{result_id}/replay", json=payload)
        _raise_with_detail(r)
        return r.json()


def recipe_diff(project_id: str, left_result_id: str, right_result_id: str) -> dict[str, Any]:
    """Parameter-level run-diff of two saved results' recorded recipes (PR-22)."""
    with _client() as c:
        r = c.post(
            f"/workspace/{project_id}/recipes/diff",
            json={"left_result_id": left_result_id, "right_result_id": right_result_id},
        )
        _raise_with_detail(r)
        return r.json()


def analysis_state_curves(project_id: str, analysis_type: str, dataset_key: str) -> dict[str, Any]:
    with _client() as c:
        r = c.get(f"/workspace/{project_id}/analysis-state/{analysis_type}/{dataset_key}")
        _raise_with_detail(r)
        return r.json()


def workspace_context(project_id: str) -> dict[str, Any]:
    with _client() as c:
        r = c.get(f"/workspace/{project_id}/context")
        _raise_with_detail(r)
        return r.json()


def workspace_set_active_dataset(project_id: str, dataset_key: str) -> dict[str, Any]:
    with _client() as c:
        r = c.put(
            f"/workspace/{project_id}/active-dataset",
            json={"dataset_key": dataset_key},
        )
        _raise_with_detail(r)
        return r.json()


def dataset_import(
    project_id: str,
    file_name: str,
    file_base64: str,
    data_type: str | None = None,
    *,
    column_mapping: dict[str, str] | None = None,
    metadata: dict[str, Any] | None = None,
    sign_convention: str | None = None,
    sheet_name: str | None = None,
) -> dict[str, Any]:
    with _client() as c:
        r = c.post(
            "/dataset/import",
            json={
                "project_id": project_id,
                "file_name": file_name,
                "file_base64": file_base64,
                "data_type": data_type,
                "column_mapping": column_mapping or {},
                "metadata": metadata or {},
                "sign_convention": sign_convention,
                "sheet_name": sheet_name,
            },
        )
        _raise_with_detail(r)
        return r.json()


def analysis_run(
    project_id: str,
    dataset_key: str,
    analysis_type: str,
    workflow_template_id: str | None = None,
    unit_mode: str | None = None,
    processing_overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "project_id": project_id,
        "dataset_key": dataset_key,
        "analysis_type": analysis_type,
    }
    if workflow_template_id:
        payload["workflow_template_id"] = workflow_template_id
    if unit_mode:
        payload["unit_mode"] = unit_mode
    if processing_overrides:
        payload["processing_overrides"] = processing_overrides
    with _client() as c:
        r = c.post("/analysis/run", json=payload)
        _raise_with_detail(r)
        return r.json()


def kinetics_run(project_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Run a preview kinetics analysis (Kissinger/OFW/Friedman) via the backend."""
    with _client() as c:
        r = c.post(f"/workspace/{project_id}/kinetics/run", json=dict(payload))
        _raise_with_detail(r)
        return r.json()


def deconvolution_run(project_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Run a preview peak deconvolution via the backend."""
    with _client() as c:
        r = c.post(f"/workspace/{project_id}/deconvolution/run", json=dict(payload))
        _raise_with_detail(r)
        return r.json()


def deconvolution_options(project_id: str, dataset_key: str) -> dict[str, Any]:
    """Selectable signal bases and effective axis semantics for a dataset."""
    with _client() as c:
        r = c.get(f"/workspace/{project_id}/deconvolution/options/{dataset_key}")
        _raise_with_detail(r)
        return r.json()


def literature_compare(
    project_id: str,
    result_id: str,
    *,
    provider_ids: list[str] | None = None,
    max_claims: int = 3,
    filters: dict[str, Any] | None = None,
    user_documents: list[dict[str, Any]] | None = None,
    persist: bool = False,
) -> dict[str, Any]:
    """Fetch literature comparison for a saved result via the backend endpoint."""
    payload: dict[str, Any] = {
        "max_claims": int(max_claims),
        "persist": bool(persist),
    }
    if provider_ids is not None:
        payload["provider_ids"] = list(provider_ids)
    if filters is not None:
        payload["filters"] = dict(filters)
    if user_documents is not None:
        payload["user_documents"] = [dict(doc) for doc in user_documents]
    with _client() as c:
        r = c.post(
            f"/workspace/{project_id}/results/{result_id}/literature/compare",
            json=payload,
        )
        _raise_with_detail(r)
        return r.json()


def register_result_figure(
    project_id: str,
    result_id: str,
    png_bytes: bytes,
    *,
    label: str,
    replace: bool = False,
    theme_variants: dict[str, bytes] | None = None,
) -> dict[str, Any]:
    """Register a PNG figure for a saved result in the backend project state.

    ``theme_variants`` holds the same figure drawn in the other UI theme(s),
    keyed ``"light"`` / ``"dark"``; reports pick their figure theme from them.
    """
    figure_b64 = base64.b64encode(bytes(png_bytes)).decode("ascii")
    payload: dict[str, Any] = {
        "figure_png_base64": figure_b64,
        "figure_label": label,
        "replace": bool(replace),
    }
    if theme_variants:
        payload["theme_variants"] = {
            theme: base64.b64encode(bytes(data)).decode("ascii") for theme, data in theme_variants.items() if data
        }
    with _client() as c:
        r = c.post(
            f"/workspace/{project_id}/results/{result_id}/figure",
            json=payload,
        )
        _raise_with_detail(r)
        return r.json()


def fetch_result_figure_png(
    project_id: str,
    result_id: str,
    figure_key: str,
    *,
    max_edge: int | None = None,
) -> bytes:
    """Download a registered PNG for this result (GET; same auth as other workspace calls).

    When ``max_edge`` is set, the server may return a downscaled PNG (long edge <= max_edge).
    """
    params: dict[str, str | int] = {"figure_key": str(figure_key or "").strip()}
    if max_edge is not None:
        params["max_edge"] = int(max_edge)
    with _client() as c:
        r = c.get(
            f"/workspace/{project_id}/results/{result_id}/figure",
            params=params,
        )
        _raise_with_detail(r)
        return r.content


def list_analysis_presets(analysis_type: str) -> dict[str, Any]:
    """List saved processing presets for an analysis type."""
    with _client() as c:
        r = c.get(f"/presets/{analysis_type}")
        _raise_with_detail(r)
        return r.json()


def save_analysis_preset(
    analysis_type: str,
    preset_name: str,
    *,
    workflow_template_id: str | None,
    processing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Save or overwrite a processing preset for an analysis type."""
    payload: dict[str, Any] = {
        "preset_name": preset_name,
        "workflow_template_id": workflow_template_id,
        "processing": dict(processing or {}),
    }
    with _client() as c:
        r = c.post(f"/presets/{analysis_type}", json=payload)
        _raise_with_detail(r)
        return r.json()


def load_analysis_preset(analysis_type: str, preset_name: str) -> dict[str, Any]:
    """Load the full payload for a saved processing preset."""
    with _client() as c:
        r = c.get(f"/presets/{analysis_type}/{preset_name}")
        _raise_with_detail(r)
        return r.json()


def delete_analysis_preset(analysis_type: str, preset_name: str) -> dict[str, Any]:
    """Delete a saved processing preset."""
    with _client() as c:
        r = c.delete(f"/presets/{analysis_type}/{preset_name}")
        _raise_with_detail(r)
        return r.json()


def export_analysis_preset(analysis_type: str, preset_name: str) -> dict[str, Any]:
    """Fetch the self-describing portable JSON document for a saved preset."""
    with _client() as c:
        r = c.get(f"/presets/{analysis_type}/{preset_name}/export")
        _raise_with_detail(r)
        return r.json()


def import_analysis_preset(document: dict[str, Any]) -> dict[str, Any]:
    """Import a portable preset JSON document; returns the applied identity."""
    with _client() as c:
        r = c.post("/presets/import", json=dict(document))
        _raise_with_detail(r)
        return r.json()


def export_preparation(project_id: str) -> dict[str, Any]:
    with _client() as c:
        r = c.get(f"/workspace/{project_id}/exports/preparation")
        _raise_with_detail(r)
        return r.json()


def export_support_snapshot(project_id: str) -> bytes:
    with _client() as c:
        r = c.get(f"/workspace/{project_id}/exports/support-snapshot")
        _raise_with_detail(r)
        return r.content


def export_results_csv(
    project_id: str,
    selected_result_ids: list[str] | None = None,
) -> dict[str, Any]:
    with _client() as c:
        r = c.post(
            f"/workspace/{project_id}/exports/results-csv",
            json={"selected_result_ids": selected_result_ids},
        )
        _raise_with_detail(r)
        return r.json()


def export_results_xlsx(
    project_id: str,
    selected_result_ids: list[str] | None = None,
) -> dict[str, Any]:
    with _client() as c:
        r = c.post(
            f"/workspace/{project_id}/exports/results-xlsx",
            json={"selected_result_ids": selected_result_ids},
        )
        _raise_with_detail(r)
        return r.json()


def export_report_docx(
    project_id: str,
    selected_result_ids: list[str] | None = None,
    *,
    include_figures: bool = True,
    date_format: str | None = None,
    figure_theme: str | None = None,
    include_methods: bool = False,
) -> dict[str, Any]:
    with _client() as c:
        r = c.post(
            f"/workspace/{project_id}/exports/report-docx",
            json={
                "selected_result_ids": selected_result_ids,
                "include_figures": include_figures,
                "date_format": date_format,
                "figure_theme": figure_theme,
                "include_methods": include_methods,
            },
        )
        _raise_with_detail(r)
        return r.json()


def export_report_pdf(
    project_id: str,
    selected_result_ids: list[str] | None = None,
    *,
    include_figures: bool = True,
    date_format: str | None = None,
    figure_theme: str | None = None,
    include_methods: bool = False,
) -> dict[str, Any]:
    with _client() as c:
        r = c.post(
            f"/workspace/{project_id}/exports/report-pdf",
            json={
                "selected_result_ids": selected_result_ids,
                "include_figures": include_figures,
                "date_format": date_format,
                "figure_theme": figure_theme,
                "include_methods": include_methods,
            },
        )
        _raise_with_detail(r)
        return r.json()


def export_methods_text(project_id: str, selected_result_ids: list[str] | None = None) -> dict[str, Any]:
    with _client() as c:
        r = c.post(
            f"/workspace/{project_id}/exports/methods-text",
            json={"selected_result_ids": selected_result_ids},
        )
        _raise_with_detail(r)
        return r.json()


def workspace_branding(project_id: str) -> dict[str, Any]:
    with _client() as c:
        r = c.get(f"/workspace/{project_id}/branding")
        _raise_with_detail(r)
        return r.json()


def update_workspace_branding(project_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    with _client() as c:
        r = c.put(f"/workspace/{project_id}/branding", json=payload)
        _raise_with_detail(r)
        return r.json()


def compare_workspace(project_id: str) -> dict[str, Any]:
    with _client() as c:
        r = c.get(f"/workspace/{project_id}/compare")
        _raise_with_detail(r)
        return r.json()


def compare_curves(project_id: str, analysis_type: str, keys: list[str], mode: str) -> list[dict[str, Any]]:
    with _client() as c:
        r = c.post(
            f"/workspace/{project_id}/compare/curves",
            json={"analysis_type": analysis_type, "dataset_keys": keys, "signal_mode": mode},
        )
        _raise_with_detail(r)
        return r.json()


def workspace_batch_run(
    project_id: str,
    *,
    analysis_type: str,
    workflow_template_id: str | None = None,
    dataset_keys: list[str] | None = None,
) -> dict[str, Any]:
    """Run stable batch analysis for compare workspace (uses selected datasets when keys omitted)."""
    payload: dict[str, Any] = {"analysis_type": analysis_type}
    if workflow_template_id:
        payload["workflow_template_id"] = workflow_template_id
    if dataset_keys is not None:
        payload["dataset_keys"] = dataset_keys
    with _client() as c:
        r = c.post(f"/workspace/{project_id}/batch/run", json=payload)
        _raise_with_detail(r)
        return r.json()


def update_compare_workspace(
    project_id: str,
    *,
    analysis_type: str | None = None,
    selected_datasets: list[str] | None = None,
    notes: str | None = None,
    options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    if analysis_type is not None:
        payload["analysis_type"] = analysis_type
    if selected_datasets is not None:
        payload["selected_datasets"] = selected_datasets
    if notes is not None:
        payload["notes"] = notes
    if options is not None:
        payload["options"] = options
    with _client() as c:
        r = c.put(f"/workspace/{project_id}/compare", json=payload)
        _raise_with_detail(r)
        return r.json()


def project_save(project_id: str, include_derived_curves: bool = False) -> dict[str, Any]:
    with _client() as c:
        r = c.post(
            "/project/save",
            json={
                "project_id": project_id,
                "include_derived_curves": bool(include_derived_curves),
            },
        )
        _raise_with_detail(r)
        return r.json()


def project_load(archive_base64: str) -> dict[str, Any]:
    with _client() as c:
        r = c.post("/project/load", json={"archive_base64": archive_base64})
        _raise_with_detail(r)
        return r.json()


def health() -> dict[str, Any]:
    with _client() as c:
        r = c.get("/health")
        _raise_with_detail(r)
        return r.json()


def current_user() -> dict[str, Any]:
    """Server-verified principal for the current request (PR-26/28)."""
    with _client() as c:
        r = c.get("/api/me")
        _raise_with_detail(r)
        return r.json()


def get_user_settings() -> dict[str, Any]:
    """Durable per-user preferences for the current owner (PR-28)."""
    with _client() as c:
        r = c.get("/settings")
        _raise_with_detail(r)
        return r.json()


def update_user_settings(
    *, theme: str | None = None, locale: str | None = None
) -> dict[str, Any]:
    """Persist validated preference updates for the current owner (PR-28)."""
    payload = {
        key: value
        for key, value in {"theme": theme, "locale": locale}.items()
        if value is not None
    }
    with _client() as c:
        r = c.put("/settings", json=payload)
        _raise_with_detail(r)
        return r.json()


def openalex_key_status() -> dict[str, Any]:
    """Whether the current user stored their own OpenAlex key (never the key)."""
    with _client() as c:
        r = c.get("/settings/openalex-key")
        _raise_with_detail(r)
        return r.json()


def save_openalex_key(api_key: str) -> dict[str, Any]:
    """Verify with OpenAlex and store the current user's key, encrypted."""
    with _client() as c:
        r = c.put("/settings/openalex-key", json={"api_key": api_key})
        _raise_with_detail(r)
        return r.json()


def delete_openalex_key() -> dict[str, Any]:
    with _client() as c:
        r = c.delete("/settings/openalex-key")
        _raise_with_detail(r)
        return r.json()


# --- Account entitlements and shared lab workspace --------------------------


def account_plan() -> dict[str, Any]:
    """Open entitlements and optional shared lab for the current user."""
    with _client() as c:
        r = c.get("/account/plan")
        _raise_with_detail(r)
        return r.json()


def lab_create(name: str) -> dict[str, Any]:
    with _client() as c:
        r = c.post("/lab", json={"name": name})
        _raise_with_detail(r)
        return r.json()


def lab_update(*, name: str | None = None) -> dict[str, Any]:
    payload = {k: v for k, v in {"name": name}.items() if v is not None}
    with _client() as c:
        r = c.put("/lab", json=payload)
        _raise_with_detail(r)
        return r.json()


def lab_add_member(email: str) -> dict[str, Any]:
    with _client() as c:
        r = c.post("/lab/members", json={"email": email})
        _raise_with_detail(r)
        return r.json()


def lab_remove_member(email: str) -> dict[str, Any]:
    with _client() as c:
        r = c.delete(f"/lab/members/{email}")
        _raise_with_detail(r)
        return r.json()


def lab_update_branding(**fields: Any) -> dict[str, Any]:
    payload = {k: v for k, v in fields.items() if v is not None}
    with _client() as c:
        r = c.put("/lab/branding", json=payload)
        _raise_with_detail(r)
        return r.json()


def lab_projects() -> dict[str, Any]:
    with _client() as c:
        r = c.get("/lab/projects")
        _raise_with_detail(r)
        return r.json()


def share_project_to_lab(project_id: str) -> dict[str, Any]:
    with _client() as c:
        r = c.post(f"/workspace/{project_id}/share-to-lab")
        _raise_with_detail(r)
        return r.json()


# --- First sign-in survey and time zone -----------------------------------


def account_profile() -> dict[str, Any]:
    with _client() as c:
        r = c.get("/account/profile")
        _raise_with_detail(r)
        return r.json()


def complete_profile_survey(role: str, sector: str, material: str) -> dict[str, Any]:
    with _client() as c:
        r = c.put("/account/profile", json={"role": role, "sector": sector, "material": material})
        _raise_with_detail(r)
        return r.json()


def set_account_timezone(timezone: str) -> dict[str, Any]:
    with _client() as c:
        r = c.put("/account/timezone", json={"timezone": timezone})
        _raise_with_detail(r)
        return r.json()


def submit_feedback(payload: dict[str, Any]) -> dict[str, Any]:
    """In-app feedback; the backend adds the user, version and time itself."""
    with _client() as c:
        r = c.post("/feedback", json=payload)
        _raise_with_detail(r)
        return r.json()


# --- Admin panel ------------------------------------------------------------


def admin_overview() -> dict[str, Any]:
    """Users, metrics and audit log; 404 unless the caller is an admin."""
    with _client() as c:
        r = c.get("/admin/overview")
        _raise_with_detail(r)
        return r.json()
