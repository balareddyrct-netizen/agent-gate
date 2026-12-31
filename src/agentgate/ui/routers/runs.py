"""Execution, history, trends, baseline, and public demo routes."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from agentgate.billing import QuotaExceededError, is_billing_enabled
from agentgate.runner.history import build_trend_series
from agentgate.ui.middleware import (
    client_ip,
    read_json_object,
    require_auth,
    require_workspace_access,
)
from agentgate.ui.state import UIState


def build_runs_router(state: UIState) -> APIRouter:
    router = APIRouter()

    @router.post("/api/demo/run")
    async def demo_run(request: Request) -> dict[str, object]:
        from agentgate.ui.demo_api import run_public_injection_demo

        payload = await read_json_object(request)
        state._rate_limiter.check(
            f"demo:{client_ip(request)}", max_requests=20, window_seconds=60.0
        )
        demo_mode = str(payload.get("mode") or "both")
        demo_cache = str(state.workspace_root / ".agentgate" / "demo_cache")
        return dict(run_public_injection_demo(demo_mode, cache_dir=demo_cache))

    @router.post("/api/run", response_model=None)
    async def run_scenarios(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        if is_billing_enabled():
            ws_id = str(payload.get("workspace_id") or "global").strip() or "global"
            if payload.get("workspace_id"):
                access = require_workspace_access(request, state, ws_id)
                if access is not None:
                    return access
            raw_paths = payload.get("scenario_paths")
            multiplier = len(raw_paths) if isinstance(raw_paths, list) and raw_paths else 1
            runs_count = max(1, int(payload.get("runs") or 1)) * multiplier
            try:
                state._billing.consume_runs(ws_id, runs_count, enforce=True)
            except QuotaExceededError as exc:
                return JSONResponse(
                    status_code=402,
                    content={
                        "error": str(exc),
                        "plan": exc.plan,
                        "used": exc.used,
                        "limit": exc.limit,
                    },
                )
        return state.run_scenarios(payload)

    @router.post("/api/test", response_model=None)
    async def run_adhoc(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        if is_billing_enabled():
            ws_id = str(payload.get("workspace_id") or "global").strip() or "global"
            if payload.get("workspace_id"):
                access = require_workspace_access(request, state, ws_id)
                if access is not None:
                    return access
            runs_count = max(1, int(payload.get("runs") or 1))
            try:
                state._billing.consume_runs(ws_id, runs_count, enforce=True)
            except QuotaExceededError as exc:
                return JSONResponse(
                    status_code=402,
                    content={
                        "error": str(exc),
                        "plan": exc.plan,
                        "used": exc.used,
                        "limit": exc.limit,
                    },
                )
        return state.run_adhoc_test(payload)

    @router.post("/api/baseline/save", response_model=None)
    async def save_baseline_route(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        return state.save_baseline_from_payload(payload)

    @router.get("/api/history", response_model=None)
    def list_history(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        return {"runs": state.list_history()}

    # Declared before /api/history/{run_id} so FastAPI matches it cleanly.
    @router.get("/api/history/trends", response_model=None)
    def history_trends(
        request: Request, branch: str | None = None, limit: int = 40
    ) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        entries = state.list_history()
        return {"points": build_trend_series(entries, branch=branch, limit=limit)}

    @router.get("/api/history/{run_id}", response_model=None)
    def load_history(run_id: str, request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        return state.load_history_run(run_id)

    @router.get("/api/alerts/rules", response_model=None)
    def list_alert_rules(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        return {"rules": state._alerts.list_rules()}

    @router.post("/api/alerts/rules", response_model=None)
    async def save_alert_rule(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        rule = state._alerts.save_rule(payload)
        state._audit.record(action="alert_rule.saved", target=rule.id, metadata={"name": rule.name})
        return dict(rule.model_dump(mode="json"))

    @router.delete("/api/alerts/rules/{rule_id}", response_model=None)
    def delete_alert_rule(rule_id: str, request: Request) -> JSONResponse:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        deleted = state._alerts.delete_rule(rule_id)
        return JSONResponse(status_code=200 if deleted else 404, content={"deleted": deleted})

    return router
