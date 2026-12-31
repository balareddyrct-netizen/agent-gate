"""Health, readiness, Prometheus metrics, trust badge, and workspace snapshot routes."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response

from agentgate.assertions.registry import AssertionRegistry
from agentgate.reports.badge import render_status_badge_svg
from agentgate.ui.middleware import require_auth
from agentgate.ui.state import UIState


def build_health_router(state: UIState) -> APIRouter:
    router = APIRouter()

    @router.get("/api/health")
    def health() -> dict[str, object]:
        return state.get_health()

    @router.get("/api/readyz")
    def readyz() -> dict[str, object]:
        return state.get_readiness()

    @router.get("/api/badge/latest.svg")
    def badge_latest() -> Response:
        with state._lock:
            rep = state.latest_report
        if rep is None:
            svg = render_status_badge_svg("AgentGate", "READY", color="#111111")
        elif rep.passed:
            svg = render_status_badge_svg(
                "AgentGate",
                f"PASS {rep.passed_scenarios}/{rep.total_scenarios}",
                color="#16a34a",
            )
        else:
            svg = render_status_badge_svg(
                "AgentGate",
                f"FAIL {rep.failed_scenarios}/{rep.total_scenarios}",
                color="#dc2626",
            )
        return Response(
            content=svg.encode("utf-8"),
            media_type="image/svg+xml; charset=utf-8",
            headers={"Cache-Control": "no-cache, max-age=0"},
        )

    @router.get("/api/runs/{run_id}/public")
    def public_run(run_id: str) -> dict[str, object]:
        return state.load_public_run(run_id)

    @router.get("/api/metrics", response_model=None)
    def metrics(request: Request) -> Response:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        return PlainTextResponse(
            content=state.get_prometheus_metrics(),
            media_type="text/plain; version=0.0.4; charset=utf-8",
        )

    @router.get("/api/workspace", response_model=None)
    def workspace(request: Request) -> Response | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        return state.get_workspace_snapshot()

    @router.get("/api/plugins", response_model=None)
    def plugins(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        return {"plugins": AssertionRegistry.default().list_plugins()}

    return router
