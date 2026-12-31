"""Pydantic models for accounts, sessions, workspaces, and synced environments."""

from __future__ import annotations

from pydantic import BaseModel, Field


class EnvVarItem(BaseModel):
    """Single key/value environment variable."""

    key: str = ""
    value: str = ""
    secret: bool = False


class ServerEnvironment(BaseModel):
    """Named environment scoped to a workspace."""

    id: str
    workspace_id: str
    name: str
    variables: list[EnvVarItem] = Field(default_factory=list)
    updated_at: str = ""


class WorkspaceMember(BaseModel):
    """Role assignment linking a user to a workspace."""

    workspace_id: str
    user_id: str
    email: str = ""
    role: str = "editor"
    invited_at: str = ""


class Workspace(BaseModel):
    """Logical workspace owning agents, workflows, and environments."""

    id: str
    name: str
    owner_id: str
    member_ids: list[str] = Field(default_factory=list)
    created_at: str = ""


class UserPublic(BaseModel):
    """Safe user profile returned to API clients (never includes secrets)."""

    id: str
    email: str
    name: str
    phone: str | None = None
    auth_provider: str = "password"
    role: str = "member"
    created_at: str = ""


class UserRecord(UserPublic):
    """Internal stored user record including scrypt password hash and salt."""

    password_hash: str
    salt: str


class SessionRecord(BaseModel):
    """Hashed session token bound to a user account."""

    token_hash: str
    user_id: str
    created_at: str
    expires_at: float
