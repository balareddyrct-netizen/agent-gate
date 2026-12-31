"""Scenario YAML inspection, custom scenario CRUD, generator, and Trace-to-Test importer."""

from __future__ import annotations

import contextlib

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from agentgate.replay.trace_importer import import_trace_to_scenario
from agentgate.ui.custom_scenarios import validate_scenario_yaml
from agentgate.ui.middleware import client_ip, read_json_object, require_auth
from agentgate.ui.state import UIState


def build_scenarios_router(state: UIState) -> APIRouter:
    router = APIRouter()

    @router.get("/api/scenarios/custom", response_model=None)
    def list_custom(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        return {"scenarios": state._custom_scenarios.list_scenarios()}

    @router.post("/api/scenarios/custom", response_model=None)
    async def save_custom(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        saved_sc = state._custom_scenarios.save_scenario(payload)
        if getattr(state._accounts, "backend_name", "") == "postgres":
            with contextlib.suppress(Exception):
                state._accounts.save_custom_scenario(saved_sc)
        return dict(saved_sc)

    @router.delete("/api/scenarios/custom/{sc_id}", response_model=None)
    def delete_custom(sc_id: str, request: Request) -> JSONResponse:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        deleted = state._custom_scenarios.delete_scenario(sc_id)
        if deleted and getattr(state._accounts, "backend_name", "") == "postgres":
            with contextlib.suppress(Exception):
                state._accounts.delete_custom_scenario(sc_id)
        return JSONResponse(status_code=200 if deleted else 404, content={"deleted": deleted})

    @router.post("/api/scenarios/validate", response_model=None)
    async def validate_yaml(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        _, sc_dict, norm_yaml = validate_scenario_yaml(str(payload.get("yaml_content") or ""))
        return {"valid": True, "scenario": sc_dict, "yaml_content": norm_yaml}

    @router.post("/api/scenarios/generate", response_model=None)
    async def generate(request: Request) -> JSONResponse | dict[str, object]:
        from agentgate.ui.scenario_generator import generate_scenario_from_text

        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        state._rate_limiter.check(
            f"scgen:{client_ip(request)}", max_requests=20, window_seconds=60.0
        )
        return dict(
            generate_scenario_from_text(
                str(payload.get("description") or ""),
                target_type=str(payload.get("target_type") or "python"),
                entrypoint=str(
                    payload.get("entrypoint") or "examples.support_agent.agent:handle_message"
                ),
                sample_prompt=(
                    str(payload["sample_prompt"]) if payload.get("sample_prompt") else None
                ),
                use_ai=bool(payload.get("use_ai", True)),
            )
        )

    @router.get("/api/scenario-yaml", response_model=None)
    def scenario_yaml(request: Request, path: str = "") -> JSONResponse | dict[str, str]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        if not path:
            return JSONResponse(
                status_code=400, content={"error": "Missing 'path' query parameter"}
            )
        return state.read_scenario_yaml(path)

    @router.post("/api/trace/import", response_model=None)
    async def import_trace(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        raw_trace = payload.get("trace")
        if raw_trace is None:
            return JSONResponse(status_code=400, content={"error": "Missing 'trace' JSON payload."})
        return dict(
            import_trace_to_scenario(
                raw_trace,
                scenario_name=str(payload["name"]) if payload.get("name") else None,
                prompt=str(payload.get("prompt") or "Replay imported production trace"),
                target_type=str(payload.get("target_type") or "python"),
                entrypoint=str(
                    payload.get("entrypoint") or "examples.support_agent.agent:handle_message"
                ),
            )
        )

    @router.post("/api/trace/import/remote", response_model=None)
    async def import_remote(request: Request) -> JSONResponse | dict[str, object]:
        from agentgate.replay.connectors import import_remote_trace

        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        provider = str(payload.get("provider") or "").strip().lower()
        return dict(
            import_remote_trace(
                provider,
                trace_id=str(payload["trace_id"]) if payload.get("trace_id") else None,
                project=str(payload["project"]) if payload.get("project") else None,
                scenario_name=str(payload["name"]) if payload.get("name") else None,
                prompt=str(payload.get("prompt") or "Replay imported production trace"),
            )
        )

    return router
