"""Workspace, RBAC member management, and synced environment routes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from agentgate.ui.middleware import read_json_object, require_auth, require_workspace_access
from agentgate.ui.state import UIState


def build_workspaces_router(state: UIState) -> APIRouter:
    router = APIRouter()

    @router.get("/api/workspaces", response_model=None)
    def list_workspaces(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        user = state.resolve_user(request.headers.get("authorization"))
        uid = user.id if user is not None else None
        wss = [w.model_dump(mode="json") for w in state._accounts.list_workspaces(uid)]
        return {"workspaces": wss}

    @router.post("/api/workspaces", response_model=None)
    async def create_workspace(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        user = state.resolve_user(request.headers.get("authorization"))
        owner_id = user.id if user is not None else "local"
        ws = state._accounts.create_workspace(
            name=str(payload.get("name") or ""), owner_id=owner_id
        )
        return dict(ws.model_dump(mode="json"))

    @router.delete("/api/workspaces/{ws_id}", response_model=None)
    def delete_workspace(ws_id: str, request: Request) -> JSONResponse:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        access = require_workspace_access(request, state, ws_id, permission="workspace:delete")
        if access is not None:
            return access
        user = state.resolve_user(request.headers.get("authorization"))
        deleted = state._accounts.delete_workspace(
            ws_id, user_id=user.id if user is not None else None
        )
        return JSONResponse(status_code=200 if deleted else 404, content={"deleted": deleted})

    @router.get("/api/workspaces/{ws_id}/environments", response_model=None)
    def list_environments(ws_id: str, request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        access = require_workspace_access(request, state, ws_id)
        if access is not None:
            return access
        envs = [e.model_dump(mode="json") for e in state._accounts.list_environments(ws_id)]
        return {"environments": envs}

    @router.post("/api/workspaces/{ws_id}/environments", response_model=None)
    async def save_environment(ws_id: str, request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        access = require_workspace_access(request, state, ws_id, permission="scenarios:write")
        if access is not None:
            return access
        payload = await read_json_object(request)
        env = state._accounts.save_environment(ws_id, payload)
        return dict(env.model_dump(mode="json"))

    @router.delete("/api/workspaces/{ws_id}/environments/{env_id}", response_model=None)
    def delete_environment(ws_id: str, env_id: str, request: Request) -> JSONResponse:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        access = require_workspace_access(request, state, ws_id, permission="scenarios:write")
        if access is not None:
            return access
        deleted = state._accounts.delete_environment(ws_id, env_id)
        return JSONResponse(status_code=200 if deleted else 404, content={"deleted": deleted})

    @router.get("/api/workspaces/{ws_id}/members", response_model=None)
    def list_members(ws_id: str, request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        access = require_workspace_access(request, state, ws_id)
        if access is not None:
            return access
        if hasattr(state._accounts, "list_workspace_members"):
            return {"members": state._accounts.list_workspace_members(ws_id)}
        members = list(state._local_members.get(ws_id, {}).values())
        return {"members": members}

    @router.post("/api/workspaces/{ws_id}/members", response_model=None)
    async def upsert_member(ws_id: str, request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        access = require_workspace_access(request, state, ws_id, permission="members:manage")
        if access is not None:
            return access
        payload = await read_json_object(request)
        email = str(payload.get("email") or "").strip().lower()
        user_id = str(payload.get("user_id") or email or "").strip()
        role = str(payload.get("role") or "editor").strip().lower()
        if not user_id:
            return JSONResponse(status_code=400, content={"error": "user_id or email required"})
        if role not in ("owner", "admin", "editor", "viewer"):
            return JSONResponse(status_code=400, content={"error": f"Invalid role '{role}'"})
        if hasattr(state._accounts, "upsert_workspace_member"):
            return dict(
                state._accounts.upsert_workspace_member(
                    ws_id, user_id=user_id, email=email, role=role
                )
            )
        rec: dict[str, Any] = {
            "workspace_id": ws_id,
            "user_id": user_id,
            "email": email,
            "role": role,
            "invited_at": datetime.now(UTC).isoformat(),
        }
        state._local_members.setdefault(ws_id, {})[user_id] = rec
        return rec

    @router.delete("/api/workspaces/{ws_id}/members/{member_id}", response_model=None)
    def remove_member(ws_id: str, member_id: str, request: Request) -> JSONResponse:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        access = require_workspace_access(request, state, ws_id, permission="members:manage")
        if access is not None:
            return access
        if hasattr(state._accounts, "remove_workspace_member"):
            deleted = state._accounts.remove_workspace_member(ws_id, member_id)
        else:
            deleted = state._local_members.get(ws_id, {}).pop(member_id, None) is not None
        return JSONResponse(status_code=200 if deleted else 404, content={"deleted": deleted})

    return router
