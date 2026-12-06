"""Account, profile, workspace-listing and shared lab API routes.

Registered by ``backend.app.create_app``. Every user (local or self-hosted)
has full access to all features; shared labs are available to signed-in users.
"""

from __future__ import annotations

from typing import Any, Callable

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from backend.llm import llm_enabled
from backend.plans import (
    CATALOG,
    LOCAL,
    OPEN,
    PlanError,
    PlanStore,
    literature_top_k,
    request_plan_state,
)
from backend.principal import get_request_principal
from backend.profiles import SURVEY_FIELDS, ProfileError, ProfileStore
from backend.store import ProjectStore


class ProfileSurveyRequest(BaseModel):
    role: str = Field(min_length=1, max_length=40)
    sector: str = Field(min_length=1, max_length=40)
    material: str = Field(min_length=1, max_length=40)


class ProfileTimezoneRequest(BaseModel):
    timezone: str = Field(min_length=1, max_length=64)


class LabCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class LabUpdateRequest(BaseModel):
    name: str | None = Field(default=None, max_length=120)


class LabMemberRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class LabBrandingRequest(BaseModel):
    lab_name: str | None = None
    institution: str | None = None
    accent_color: str | None = None
    footer_text: str | None = None
    logo_name: str | None = None
    logo_b64: str | None = None


def _http(exc: PlanError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail=str(exc))


def _principal_or_403():
    principal = get_request_principal()
    if principal is None or principal.provider == "local":
        raise HTTPException(status_code=403, detail="Sign in to manage shared labs.")
    return principal


# ----------------------------------------------------------------------
# Workspace helpers used by backend routes
# ----------------------------------------------------------------------


def mark_active_project(owner_id: str, project_id: str) -> None:
    """Remember the caller's most recently created or loaded personal project."""
    principal = get_request_principal()
    if request_plan_state() is None or principal is None or owner_id != principal.user_id:
        return
    PlanStore().set_active_project(principal.user_id, project_id)


def _active_project_id(project_store: ProjectStore, user_id: str) -> str | None:
    """The caller's active personal project; falls back to the newest owned project."""
    plans = PlanStore()
    active = plans.active_project(user_id)
    owned = project_store.project_ids_for(user_id)
    if active in owned:
        return active
    if not owned:
        return None
    plans.set_active_project(user_id, owned[0])
    return owned[0]


def clamp_literature_filters(filters: dict[str, Any]) -> dict[str, Any]:
    """Keep all user literature filters and clamp result count to the safe ceiling."""
    entitlements = CATALOG[OPEN]
    clamped = dict(filters)
    clamped["top_k"] = literature_top_k(entitlements, filters.get("top_k"))
    return clamped


def lab_report_branding(branding: dict[str, Any]) -> dict[str, Any]:
    """Merge the caller's lab profile into report branding when they belong to a lab."""
    state = request_plan_state()
    if not state or not state.get("lab"):
        return branding
    import base64

    profile = dict(state["lab"]["branding"])
    merged = dict(branding or {})
    if not merged.get("lab_name"):
        merged["lab_name"] = profile.get("lab_name") or state["lab"]["name"]
    if not merged.get("company_name") and profile.get("institution"):
        merged["company_name"] = profile["institution"]
    if not merged.get("logo_bytes") and profile.get("logo_b64"):
        try:
            merged["logo_bytes"] = base64.b64decode(profile["logo_b64"])
        except (ValueError, TypeError):
            pass
    merged["lab_profile"] = {
        "lab_name": profile.get("lab_name") or state["lab"]["name"],
        "institution": profile.get("institution") or "",
        "accent_color": profile.get("accent_color") or "#c9401a",
        "footer_text": profile.get("footer_text") or "",
    }
    return merged


def report_branding(branding: dict[str, Any], *, date_format: str | None = None) -> dict[str, Any]:
    """Report branding for the caller's lab profile and report options."""
    merged = dict(lab_report_branding(branding or {}))
    merged["product_mark"] = False
    merged["date_format"] = date_format
    principal = get_request_principal()
    if principal is not None and principal.user_id:
        try:
            merged["timezone"] = ProfileStore().timezone(principal.user_id)
        except Exception:
            merged["timezone"] = None
    return merged


# ----------------------------------------------------------------------
# Routes
# ----------------------------------------------------------------------


def register_plan_routes(
    app: FastAPI,
    *,
    project_store: ProjectStore,
    require_token: Callable[[str | None], None],
    project_summary: Callable[[dict], Any],
) -> None:
    def _lab_view(store: PlanStore, lab: dict[str, Any], user_id: str) -> dict[str, Any]:
        is_owner = lab["owner_user_id"] == user_id
        branding = dict(lab["branding"])
        branding["has_logo"] = bool(branding.pop("logo_b64", ""))
        members = store.members(lab["lab_id"])
        return {
            "lab_id": lab["lab_id"],
            "name": lab["name"],
            "role": "owner" if is_owner else "member",
            "member_count": len(members),
            "members": members,
            "branding": branding,
        }

    @app.get("/account/plan", include_in_schema=False)
    def account_plan(x_ta_token: str | None = Header(default=None, alias="X-TA-Token")) -> dict[str, Any]:
        require_token(x_ta_token)
        state = request_plan_state()
        if state is None:
            ent = CATALOG[LOCAL]
            return {
                "plan": LOCAL,
                "entitlements": ent.as_dict(),
                "lab": None,
                "can_create_lab": False,
                "ai_enabled": llm_enabled(),
            }
        principal = get_request_principal()
        store = PlanStore()
        lab = state.get("lab")
        return {
            "plan": OPEN,
            "entitlements": state["entitlements"].as_dict(),
            "lab": _lab_view(store, lab, principal.user_id) if lab else None,
            "can_create_lab": lab is None,
            "ai_enabled": llm_enabled(),
        }

    def _signed_in():
        principal = get_request_principal()
        if principal is None or not principal.user_id or principal.provider == "local":
            return None
        return principal

    @app.get("/account/profile", include_in_schema=False)
    def account_profile(x_ta_token: str | None = Header(default=None, alias="X-TA-Token")) -> dict[str, Any]:
        """First sign-in profile state; local mode never asks."""
        require_token(x_ta_token)
        principal = _signed_in()
        options = {field: list(codes) for field, codes in SURVEY_FIELDS.items()}
        if principal is None:
            return {"survey_required": False, "profile": None, "options": options}
        profile = ProfileStore().get(principal.user_id)
        return {"survey_required": not profile.get("completed_at"), "profile": profile, "options": options}

    @app.put("/account/profile", include_in_schema=False)
    def account_profile_update(
        request: ProfileSurveyRequest, x_ta_token: str | None = Header(default=None, alias="X-TA-Token")
    ) -> dict[str, Any]:
        require_token(x_ta_token)
        principal = _principal_or_403()
        try:
            profile = ProfileStore().complete_survey(principal.user_id, request.model_dump())
        except ProfileError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"survey_required": False, "profile": profile}

    @app.put("/account/timezone", include_in_schema=False)
    def account_timezone(
        request: ProfileTimezoneRequest, x_ta_token: str | None = Header(default=None, alias="X-TA-Token")
    ) -> dict[str, Any]:
        """Browser-reported IANA zone used for local dates in exported reports."""
        require_token(x_ta_token)
        principal = get_request_principal()
        if principal is None or not principal.user_id:
            return {"timezone": None}
        try:
            ProfileStore().set_timezone(principal.user_id, request.timezone)
        except ProfileError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"timezone": request.timezone}

    @app.post("/lab", include_in_schema=False)
    def lab_create(
        request: LabCreateRequest, x_ta_token: str | None = Header(default=None, alias="X-TA-Token")
    ) -> dict[str, Any]:
        require_token(x_ta_token)
        principal = _principal_or_403()
        store = PlanStore()
        try:
            lab = store.create_lab(principal.user_id, principal.email, request.name)
        except PlanError as exc:
            raise _http(exc) from exc
        return _lab_view(store, lab, principal.user_id)

    def _my_lab(store: PlanStore):
        principal = _principal_or_403()
        lab = store.lab_for_user(principal.user_id, principal.email)
        if lab is None:
            raise HTTPException(status_code=404, detail="You are not in a lab.")
        return principal, lab

    @app.put("/lab", include_in_schema=False)
    def lab_update(
        request: LabUpdateRequest, x_ta_token: str | None = Header(default=None, alias="X-TA-Token")
    ) -> dict[str, Any]:
        require_token(x_ta_token)
        store = PlanStore()
        principal, lab = _my_lab(store)
        try:
            if request.name is not None:
                store.rename_lab(lab["lab_id"], principal.user_id, request.name)
        except PlanError as exc:
            raise _http(exc) from exc
        return _lab_view(store, store.lab_for_user(principal.user_id, principal.email), principal.user_id)

    @app.post("/lab/members", include_in_schema=False)
    def lab_add_member(
        request: LabMemberRequest, x_ta_token: str | None = Header(default=None, alias="X-TA-Token")
    ) -> dict[str, Any]:
        require_token(x_ta_token)
        store = PlanStore()
        principal, lab = _my_lab(store)
        try:
            store.add_member(lab["lab_id"], principal.user_id, request.email)
        except PlanError as exc:
            raise _http(exc) from exc
        return _lab_view(store, lab, principal.user_id)

    @app.delete("/lab/members/{email}", include_in_schema=False)
    def lab_remove_member(email: str, x_ta_token: str | None = Header(default=None, alias="X-TA-Token")) -> dict[str, Any]:
        require_token(x_ta_token)
        store = PlanStore()
        principal, lab = _my_lab(store)
        try:
            store.remove_member(lab["lab_id"], principal.user_id, email)
        except PlanError as exc:
            raise _http(exc) from exc
        return _lab_view(store, lab, principal.user_id)

    @app.put("/lab/branding", include_in_schema=False)
    def lab_branding(
        request: LabBrandingRequest, x_ta_token: str | None = Header(default=None, alias="X-TA-Token")
    ) -> dict[str, Any]:
        require_token(x_ta_token)
        store = PlanStore()
        principal, lab = _my_lab(store)
        try:
            store.update_branding(lab["lab_id"], principal.user_id, request.model_dump(exclude_none=True))
        except PlanError as exc:
            raise _http(exc) from exc
        return _lab_view(store, store.get_lab(lab["lab_id"]) or lab, principal.user_id)

    @app.get("/lab/projects", include_in_schema=False)
    def lab_projects(x_ta_token: str | None = Header(default=None, alias="X-TA-Token")) -> dict[str, Any]:
        require_token(x_ta_token)
        state = request_plan_state()
        if not state or not state.get("lab"):
            raise HTTPException(status_code=403, detail="Create or join a lab to view shared lab projects.")
        lab_id = state["lab"]["lab_id"]
        items = []
        for project_id in project_store.project_ids_for(lab_id):
            project = project_store.get(project_id, owner_id=lab_id)
            if project is None:
                continue
            datasets = list((project.get("datasets") or {}).keys())
            history = project.get("analysis_history") or []
            last = history[-1] if history else {}
            items.append({
                "project_id": project_id,
                "datasets": datasets[:4],
                "dataset_count": len(datasets),
                "result_count": len(project.get("results") or {}),
                "updated_at": last.get("timestamp_utc") if isinstance(last, dict) else None,
                "shared_by": project.get("shared_by") or "",
            })
        return {"lab_id": lab_id, "projects": items}

    @app.get("/workspaces", include_in_schema=False)
    def my_workspaces(x_ta_token: str | None = Header(default=None, alias="X-TA-Token")) -> dict[str, Any]:
        """The caller's personal projects, newest first."""
        require_token(x_ta_token)
        principal = get_request_principal()
        state = request_plan_state()
        if state is None or principal is None:
            return {"active_project_id": None, "limited": False, "projects": []}
        active = _active_project_id(project_store, principal.user_id)
        items = []
        for project_id in project_store.project_ids_for(principal.user_id):
            project = project_store.get(project_id, owner_id=principal.user_id)
            if project is None:
                continue
            datasets = list((project.get("datasets") or {}).keys())
            history = project.get("analysis_history") or []
            last = history[-1] if history else {}
            items.append({
                "project_id": project_id,
                "datasets": datasets[:4],
                "dataset_count": len(datasets),
                "result_count": len(project.get("results") or {}),
                "updated_at": last.get("timestamp_utc") if isinstance(last, dict) else None,
                "active": project_id == active,
                "read_only": False,
            })
        return {"active_project_id": active, "limited": False, "projects": items}

    @app.post("/workspace/{project_id}/activate", include_in_schema=False)
    def activate_workspace(project_id: str, x_ta_token: str | None = Header(default=None, alias="X-TA-Token")) -> dict[str, Any]:
        """Remember this personal project as the user's current active project."""
        require_token(x_ta_token)
        principal = get_request_principal()
        if request_plan_state() is None or principal is None:
            return {"active_project_id": project_id}
        if project_store.owner_of(project_id) != principal.user_id:
            raise HTTPException(status_code=404, detail=f"Unknown project_id: {project_id}")
        PlanStore().set_active_project(principal.user_id, project_id)
        return {"active_project_id": project_id}

    @app.post("/workspace/{project_id}/share-to-lab", include_in_schema=False)
    def share_to_lab(project_id: str, x_ta_token: str | None = Header(default=None, alias="X-TA-Token")) -> dict[str, Any]:
        require_token(x_ta_token)
        state = request_plan_state()
        if not state or not state.get("lab"):
            raise HTTPException(status_code=403, detail="Create or join a lab to share projects.")
        lab_id = state["lab"]["lab_id"]
        with project_store.transaction(project_id):
            project = project_store.get(project_id)
            if project is None:
                raise HTTPException(status_code=404, detail=f"Unknown project_id: {project_id}")
            principal = get_request_principal()
            project["shared_by"] = principal.name or principal.email or principal.user_id
            project_store.set(project_id, project)
            if not project_store.transfer(project_id, lab_id):
                raise HTTPException(status_code=404, detail=f"Unknown project_id: {project_id}")
        return {"project_id": project_id, "lab_id": lab_id, "summary": project_summary(project)}
