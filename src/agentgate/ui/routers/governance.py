"""Enterprise governance routes: append-only audit logs and data retention controls."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response

from agentgate.accounts.retention import purge_expired_records
from agentgate.ui.middleware import read_json_object, require_auth, require_workspace_access
from agentgate.ui.state import UIState


def build_governance_router(state: UIState) -> APIRouter:
    router = APIRouter()

    @router.get("/api/audit", response_model=None)
    def list_audit(
        request: Request,
        workspace_id: str | None = None,
        action: str | None = None,
        format: str = "json",
        limit: int = 100,
    ) -> Response | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        if workspace_id:
            access = require_workspace_access(
                request, state, workspace_id, permission="members:manage"
            )
            if access is not None:
                return access
        if format.strip().lower() == "csv":
            csv_text = state._audit.export_csv(workspace_id=workspace_id, limit=limit)
            return PlainTextResponse(
                content=csv_text,
                media_type="text/csv; charset=utf-8",
                headers={"Content-Disposition": 'attachment; filename="agentgate-audit.csv"'},
            )
        return {
            "events": state._audit.list_events(
                workspace_id=workspace_id, action=action, limit=limit
            )
        }

    @router.get("/api/workspaces/{ws_id}/retention", response_model=None)
    def get_retention(ws_id: str, request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        access = require_workspace_access(request, state, ws_id)
        if access is not None:
            return access
        return {
            "workspace_id": ws_id,
            "retention_days": state._retention.get_retention_days(ws_id),
        }

    @router.post("/api/workspaces/{ws_id}/retention", response_model=None)
    async def set_retention(ws_id: str, request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        access = require_workspace_access(request, state, ws_id, permission="members:manage")
        if access is not None:
            return access
        payload = await read_json_object(request)
        days = int(payload.get("retention_days") or 90)
        saved = state._retention.set_retention_days(ws_id, days)
        user = state.resolve_user(request.headers.get("authorization"))
        state._audit.record(
            action="retention.updated",
            workspace_id=ws_id,
            actor_id=user.id if user else "local",
            metadata={"retention_days": saved},
        )
        return {"workspace_id": ws_id, "retention_days": saved}

    @router.post("/api/workspaces/{ws_id}/retention/prune", response_model=None)
    def prune_retention(ws_id: str, request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        access = require_workspace_access(request, state, ws_id, permission="members:manage")
        if access is not None:
            return access
        days = state._retention.get_retention_days(ws_id)
        res = purge_expired_records(
            retention_days=days,
            history_dir=state._history.history_dir,
            audit_file=state._audit.log_file,
        )
        return res

    return router
