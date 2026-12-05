"""``POST /feedback``: store a user report, then email it in the background."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field

from backend.feedback import (
    MAX_IMAGE_BYTES,
    FeedbackError,
    FeedbackRateLimited,
    FeedbackStore,
    clean_category,
    clean_message,
    clean_page_path,
    decode_image_payload,
    deliver,
    deliver_unsent,
    prepare_images,
)
from backend.principal import get_request_principal
from backend.store import ProjectStore
from utils.license_manager import APP_VERSION

logger = logging.getLogger(__name__)

# Base64 is 4/3 of the raw size; the data: prefix adds a little more.
_MAX_IMAGE_PAYLOAD_CHARS = MAX_IMAGE_BYTES * 4 // 3 + 200


class FeedbackImage(BaseModel):
    filename: str = Field(default="", max_length=255)
    content: str = Field(max_length=_MAX_IMAGE_PAYLOAD_CHARS)


class FeedbackClient(BaseModel):
    user_agent: str | None = Field(default=None, max_length=400)
    viewport: str | None = Field(default=None, max_length=40)


class FeedbackRequest(BaseModel):
    category: str = Field(max_length=40)
    message: str = Field(max_length=20_000)
    page_path: str | None = Field(default=None, max_length=1000)
    locale: str | None = Field(default=None, max_length=16)
    include_context: bool = False
    project_id: str | None = Field(default=None, max_length=200)
    client: FeedbackClient | None = None
    # The real cap is MAX_IMAGES, enforced with a readable error below; this
    # only stops a request with hundreds of entries before decoding them.
    images: list[FeedbackImage] = Field(default_factory=list, max_length=20)


def _error(exc: FeedbackError) -> HTTPException:
    return HTTPException(status_code=400, detail={"code": exc.code, "message": str(exc)})


def _workspace_context(project_store: ProjectStore, project_id: str | None) -> dict[str, Any] | None:
    """Summaries of the user's workspace, never the measured data itself."""
    if not project_id:
        return None
    from backend.workspace_context import build_workspace_context

    try:
        state = project_store.get(project_id)
    except Exception:
        logger.info("Feedback context: project %s not readable", project_id, exc_info=True)
        return None
    if state is None:
        return None
    context = build_workspace_context(state)
    return jsonable_encoder(
        {
            "project_id": project_id,
            "dataset_count": len(state.get("datasets") or {}),
            "result_count": len(state.get("results") or {}),
            "active_dataset": context.get("active_dataset"),
            "latest_result": context.get("latest_result"),
            "recent_history": context.get("recent_history"),
        }
    )


def _deliver_after_submit(store: FeedbackStore, feedback_id: str) -> None:
    deliver(store, feedback_id)
    # Pick up anything an earlier mail outage left behind.
    deliver_unsent(store, limit=5)


def register_feedback_routes(
    app: FastAPI,
    *,
    project_store: ProjectStore,
    require_token: Callable[[str | None], None],
) -> None:
    @app.post("/feedback", include_in_schema=False)
    def feedback_submit(
        request: FeedbackRequest,
        background_tasks: BackgroundTasks,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> dict[str, Any]:
        require_token(x_ta_token)
        principal = get_request_principal()
        try:
            category = clean_category(request.category)
            message = clean_message(request.message)
            images = prepare_images(
                [(image.filename, decode_image_payload(image.content)) for image in request.images]
            )
        except FeedbackError as exc:
            raise _error(exc) from exc
        locale = str(request.locale or "").lower()[:2]
        store = FeedbackStore()
        try:
            feedback_id = store.submit(
                user_id=principal.user_id if principal else "anonymous",
                email=principal.email if principal else None,
                category=category,
                message=message,
                attachments=images,
                page_path=clean_page_path(request.page_path),
                app_version=APP_VERSION,
                locale=locale if locale in ("en", "tr") else None,
                client=request.client.model_dump(exclude_none=True) if request.client else None,
                context=_workspace_context(project_store, request.project_id) if request.include_context else None,
            )
        except FeedbackRateLimited as exc:
            raise HTTPException(
                status_code=429,
                detail={"code": "rate_limited", "message": "Too many reports in a short time. Try again later."},
            ) from exc
        background_tasks.add_task(_deliver_after_submit, store, feedback_id)
        return {"ok": True, "feedback_id": feedback_id}
