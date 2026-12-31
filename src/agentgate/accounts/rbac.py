"""Workspace RBAC roles and permission checks."""

from __future__ import annotations

from typing import Literal

WorkspaceRole = Literal["owner", "admin", "editor", "viewer"]
Permission = Literal[
    "workspace:read",
    "runs:execute",
    "scenarios:write",
    "studio:write",
    "baseline:write",
    "apikeys:manage",
    "members:manage",
    "workspace:delete",
]

ROLE_PERMISSIONS: dict[str, frozenset[Permission]] = {
    "viewer": frozenset({"workspace:read"}),
    "editor": frozenset({"workspace:read", "runs:execute", "scenarios:write", "studio:write"}),
    "admin": frozenset(
        {
            "workspace:read",
            "runs:execute",
            "scenarios:write",
            "studio:write",
            "baseline:write",
            "apikeys:manage",
            "members:manage",
        }
    ),
    "owner": frozenset(
        {
            "workspace:read",
            "runs:execute",
            "scenarios:write",
            "studio:write",
            "baseline:write",
            "apikeys:manage",
            "members:manage",
            "workspace:delete",
        }
    ),
}


def role_has_permission(role: str | None, permission: Permission) -> bool:
    """Return True if the given workspace role grants `permission`."""
    if role is None:
        return False
    return permission in ROLE_PERMISSIONS.get(role.strip().lower(), frozenset())
