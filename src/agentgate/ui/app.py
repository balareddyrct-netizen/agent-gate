"""FastAPI application factory assembling all AgentGate Studio routers and SPA fallback."""

from __future__ import annotations

import logging
import mimetypes
from collections.abc import Awaitable, Callable
from importlib.resources import files
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response

from agentgate import __version__
from agentgate.accounts import RateLimitExceededError
from agentgate.errors import AgentGateError
from agentgate.ui.middleware import apply_security_headers
from agentgate.ui.routers.auth import build_auth_router
from agentgate.ui.routers.billing import build_billing_router
from agentgate.ui.routers.datasets import build_datasets_router
from agentgate.ui.routers.governance import build_governance_router
from agentgate.ui.routers.health import build_health_router
from agentgate.ui.routers.reports import build_reports_router
from agentgate.ui.routers.runs import build_runs_router
from agentgate.ui.routers.scenarios import build_scenarios_router
from agentgate.ui.routers.security_ai import build_security_ai_router
from agentgate.ui.routers.studio import build_studio_router
from agentgate.ui.routers.webhooks import build_webhooks_router
from agentgate.ui.routers.workspaces import build_workspaces_router
from agentgate.ui.state import UIState

logger = logging.getLogger("agentgate.ui")


def _read_static_asset(rel_path: str) -> tuple[bytes, str] | None:
    static_root = files("agentgate.ui").joinpath("static")
    clean = rel_path.lstrip("/") or "index.html"
    if clean.endswith("/"):
        clean += "index.html"
    parts = [p for p in Path(clean).parts if p not in ("", ".", "..")]
    candidate = static_root
    for part in parts:
        candidate = candidate.joinpath(part)
    if candidate.is_file() and candidate.name != "__init__.py":
        mime, _ = mimetypes.guess_type(candidate.name)
        return candidate.read_bytes(), (mime or "application/octet-stream")
    if "." not in Path(clean).name:
        index_file = static_root.joinpath("index.html")
        if index_file.is_file():
            return index_file.read_bytes(), "text/html; charset=utf-8"
    return None


def create_app(state: UIState, *, max_body_bytes: int | None = None) -> FastAPI:
    """Create the FastAPI ASGI application wired to `state`."""
    from agentgate.ui.state import MAX_REQUEST_BODY_BYTES

    body_limit = max_body_bytes if max_body_bytes is not None else MAX_REQUEST_BODY_BYTES
    app = FastAPI(
        title="AgentGate Studio API",
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )

    @app.middleware("http")
    async def security_headers_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if request.method in ("POST", "PUT", "PATCH"):
            raw_len = request.headers.get("content-length")
            if raw_len is not None:
                try:
                    if int(raw_len) > body_limit:
                        resp = JSONResponse(
                            status_code=413,
                            content={"error": f"Request body exceeds limit of {body_limit} bytes"},
                        )
                        apply_security_headers(request, resp)
                        return resp
                except ValueError:
                    pass
        response = await call_next(request)
        ctype = response.headers.get("content-type", "")
        apply_security_headers(request, response, is_html=ctype.startswith("text/html"))
        return response

    @app.exception_handler(RateLimitExceededError)
    async def _rate_limit_handler(request: Request, exc: RateLimitExceededError) -> JSONResponse:
        resp = JSONResponse(
            status_code=429,
            content={"error": str(exc)},
            headers={"Retry-After": str(exc.retry_after_seconds)},
        )
        apply_security_headers(request, resp)
        return resp

    @app.exception_handler(HTTPException)
    async def _http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        resp = JSONResponse(
            status_code=exc.status_code,
            content={"error": str(exc.detail)},
        )
        apply_security_headers(request, resp)
        return resp

    @app.exception_handler(AgentGateError)
    async def _agentgate_error_handler(request: Request, exc: AgentGateError) -> JSONResponse:
        resp = JSONResponse(status_code=400, content={"error": str(exc)})
        apply_security_headers(request, resp)
        return resp

    @app.exception_handler(ValueError)
    async def _value_error_handler(request: Request, exc: ValueError) -> JSONResponse:
        resp = JSONResponse(status_code=400, content={"error": str(exc)})
        apply_security_headers(request, resp)
        return resp

    @app.exception_handler(Exception)
    async def _unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error handling %s %s", request.method, request.url.path)
        resp = JSONResponse(status_code=500, content={"error": f"{type(exc).__name__}: {exc}"})
        apply_security_headers(request, resp)
        return resp

    app.include_router(build_health_router(state))
    app.include_router(build_auth_router(state))
    app.include_router(build_workspaces_router(state))
    app.include_router(build_studio_router(state))
    app.include_router(build_scenarios_router(state))
    app.include_router(build_datasets_router(state))
    app.include_router(build_runs_router(state))
    app.include_router(build_security_ai_router(state))
    app.include_router(build_reports_router(state))
    app.include_router(build_governance_router(state))
    app.include_router(build_billing_router(state))
    app.include_router(build_webhooks_router(state))

    @app.api_route(
        "/api/{rest:path}",
        methods=["GET", "POST", "DELETE", "PUT", "PATCH"],
        include_in_schema=False,
    )
    def unknown_api(rest: str) -> JSONResponse:
        return JSONResponse(status_code=404, content={"error": f"Unknown API route: /api/{rest}"})

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str) -> Response:
        asset = _read_static_asset(full_path)
        if asset is None:
            return PlainTextResponse(
                "AgentGate UI static assets not built. Run `npm run build` inside `frontend/`.",
                status_code=404,
            )
        content, content_type = asset
        return Response(content=content, media_type=content_type)

    return app
