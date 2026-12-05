"""Admin panel API routes for self-hosted deployments.

Registered by ``backend.app.create_app``. Every route answers 404 to anyone
who is not an admin (see ``backend.admin.is_admin``), so the panel's
existence is not revealed to other users.
"""

from __future__ import annotations

from typing import Any, Callable

from fastapi import FastAPI, Header, HTTPException

from backend.admin import AdminStore, is_admin
from backend.principal import Principal, get_request_principal


def register_admin_routes(app: FastAPI, *, require_token: Callable[[str | None], None]) -> None:
    def _admin(token: str | None) -> Principal:
        require_token(token)
        principal = get_request_principal()
        if not is_admin(principal):
            raise HTTPException(status_code=404, detail="Not Found")
        return principal

    @app.get("/admin/overview", include_in_schema=False)
    def admin_overview(x_ta_token: str | None = Header(default=None, alias="X-TA-Token")) -> dict[str, Any]:
        _admin(x_ta_token)
        store = AdminStore()
        users = store.users()
        return {
            "metrics": store.metrics(users),
            "users": users,
            "audit": store.audit(),
        }
