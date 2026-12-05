"""Ownership resolution for user-scoped resources (PR-27).

Every mutable user-owned resource — workspaces/projects, journals, presets,
settings — is keyed by an *owner id* derived from the verified request
principal (PR-26). This module is the single resolution point:

- authenticated request → ``principal.user_id`` (``u_<hash>``);
- no principal (local dev, desktop, service token, standalone backend) →
  ``LOCAL_OWNER_ID``, the pre-existing single-user namespace.

Consequences of that mapping:

- Two authenticated users can never share an owner id.
- The shared service credential maps to ``u_local`` — it can only reach the
  local namespace, never user-owned rows, so it cannot bypass ownership.
- All existing local/test behavior is preserved: with no authenticated
  principal everything lands in the same ``u_local`` namespace as before.
"""

from __future__ import annotations

from backend.principal import get_request_principal

LOCAL_OWNER_ID = "u_local"


def request_owner_id() -> str:
    """The owner id for the current request, from the verified principal."""
    principal = get_request_principal()
    if principal is not None and principal.user_id:
        return principal.user_id
    return LOCAL_OWNER_ID


def request_accessible_owner_ids() -> list[str]:
    """Namespaces the current request may reach, primary owner first.

    An authenticated member of a lab (Phase 5) additionally reaches the lab
    namespace, which holds the projects shared into the lab workspace. The
    local namespace never gains extra namespaces.
    """
    owners = [request_owner_id()]
    if owners[0] == LOCAL_OWNER_ID:
        return owners
    from backend.plans import request_lab_owner_ids

    for lab_id in request_lab_owner_ids():
        if lab_id not in owners:
            owners.append(lab_id)
    return owners
