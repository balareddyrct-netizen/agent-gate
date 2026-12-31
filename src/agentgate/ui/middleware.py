"""FastAPI middleware and auth/RBAC helpers preserving exact security header contracts."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import HTTPException, Request, Response
from fastapi.responses import JSONResponse

from agentgate.accounts.rbac import Permission, role_has_permission
from agentgate.ui.state import MAX_REQUEST_BODY_BYTES, UIState

CSP_POLICY = (
    "default-src 'self'; script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
)


def apply_security_headers(request: Request, response: Response, *, is_html: bool = False) -> None:
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers.setdefault("X-Request-Id", uuid.uuid4().hex)
    if request.headers.get("X-Forwarded-Proto", "").lower() == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    if request.url.path.startswith("/api/") and "cache-control" not in {
        k.lower() for k in response.headers
    }:
        response.headers["Cache-Control"] = "no-store"
    if is_html:
        response.headers["Content-Security-Policy"] = CSP_POLICY


async def read_json_object(
    request: Request, *, max_body_bytes: int = MAX_REQUEST_BODY_BYTES
) -> dict[str, Any]:
    raw_len = request.headers.get("content-length")
    if raw_len is not None:
        try:
            length = int(raw_len)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid Content-Length header") from exc
        if length < 0:
            raise HTTPException(status_code=400, detail="Negative Content-Length header")
        if length > max_body_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"Request body exceeds limit of {max_body_bytes} bytes",
            )
    body = await request.body()
    if len(body) > max_body_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Request body exceeds limit of {max_body_bytes} bytes",
        )
    if not body:
        return {}
    import json

    try:
        parsed = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON request body: {exc}") from exc
    if not isinstance(parsed, dict):
        raise HTTPException(status_code=400, detail="Request JSON body must be an object")
    return parsed


def require_auth(request: Request, state: UIState) -> JSONResponse | None:
    if state.verify_bearer(request.headers.get("authorization")):
        return None
    return JSONResponse(
        status_code=401,
        content={"error": "Authentication required", "auth_required": True},
        headers={"WWW-Authenticate": "Bearer"},
    )


def require_workspace_access(
    request: Request,
    state: UIState,
    ws_id: str,
    *,
    permission: Permission = "workspace:read",
) -> JSONResponse | None:
    user = state.resolve_user(request.headers.get("authorization"))
    if user is None:
        return None
    if hasattr(state._accounts, "get_workspace_role"):
        role = state._accounts.get_workspace_role(ws_id, user.id)
        if role is None:
            return JSONResponse(
                status_code=403,
                content={"error": "Forbidden: you are not a member of this workspace."},
            )
        if not role_has_permission(role, permission):
            return JSONResponse(
                status_code=403,
                content={"error": f"Forbidden: role '{role}' lacks '{permission}'."},
            )
        return None
    if not state._accounts.has_workspace_member(ws_id, user.id):
        return JSONResponse(
            status_code=403,
            content={"error": "Forbidden: you are not a member of this workspace."},
        )
    return None


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"
