"""Build Studio routes: models, connection test, topology, agents, and workflows."""

from __future__ import annotations

import contextlib

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from agentgate.builder.connector import test_model_connection
from agentgate.ui.middleware import read_json_object, require_auth
from agentgate.ui.state import UIState


def build_studio_router(state: UIState) -> APIRouter:
    router = APIRouter()

    @router.get("/api/studio/models", response_model=None)
    def list_models(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        return {"models": state._studio.list_models_with_status()}

    @router.post("/api/studio/models", response_model=None)
    async def save_model(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        saved_mod = state._studio.save_model(payload)
        mod_dict = saved_mod.model_dump(mode="json")
        mod_dict["status"] = state._studio.connection_status(saved_mod)
        if getattr(state._accounts, "backend_name", "") == "postgres":
            with contextlib.suppress(Exception):
                state._accounts.save_studio_model(saved_mod.model_dump(mode="json"))
        return dict(mod_dict)

    @router.post("/api/studio/models/{model_id}/test", response_model=None)
    def probe_model(model_id: str, request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        conn = state._studio.get_model(model_id)
        return dict(test_model_connection(conn))

    @router.delete("/api/studio/models/{model_id}", response_model=None)
    def delete_model(model_id: str, request: Request) -> JSONResponse:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        deleted = state._studio.delete_model(model_id)
        if deleted and getattr(state._accounts, "backend_name", "") == "postgres":
            with contextlib.suppress(Exception):
                state._accounts.delete_studio_model(model_id)
        return JSONResponse(status_code=200 if deleted else 404, content={"deleted": deleted})

    @router.get("/api/studio/topology", response_model=None)
    def topology(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        return dict(state._studio.get_topology_summary())

    @router.get("/api/studio/agents", response_model=None)
    def list_agents(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        return {"agents": [a.model_dump(mode="json") for a in state._studio.list_agents()]}

    @router.post("/api/studio/agents", response_model=None)
    async def save_agent(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        saved_agent = state._studio.save_agent(payload)
        agent_dict = saved_agent.model_dump(mode="json")
        if getattr(state._accounts, "backend_name", "") == "postgres":
            with contextlib.suppress(Exception):
                state._accounts.save_studio_agent(agent_dict)
        return dict(agent_dict)

    @router.delete("/api/studio/agents/{agent_id}", response_model=None)
    def delete_agent(agent_id: str, request: Request) -> JSONResponse:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        deleted = state._studio.delete_agent(agent_id)
        if deleted and getattr(state._accounts, "backend_name", "") == "postgres":
            with contextlib.suppress(Exception):
                state._accounts.delete_studio_agent(agent_id)
        return JSONResponse(status_code=200 if deleted else 404, content={"deleted": deleted})

    @router.get("/api/studio/workflows", response_model=None)
    def list_workflows(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        return {"workflows": [w.model_dump(mode="json") for w in state._studio.list_workflows()]}

    @router.post("/api/studio/workflows", response_model=None)
    async def save_workflow(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        saved_wf = state._studio.save_workflow(payload)
        wf_dict = saved_wf.model_dump(mode="json")
        if getattr(state._accounts, "backend_name", "") == "postgres":
            with contextlib.suppress(Exception):
                state._accounts.save_studio_workflow(wf_dict)
        return dict(wf_dict)

    @router.delete("/api/studio/workflows/{wf_id}", response_model=None)
    def delete_workflow(wf_id: str, request: Request) -> JSONResponse:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        deleted = state._studio.delete_workflow(wf_id)
        if deleted and getattr(state._accounts, "backend_name", "") == "postgres":
            with contextlib.suppress(Exception):
                state._accounts.delete_studio_workflow(wf_id)
        return JSONResponse(status_code=200 if deleted else 404, content={"deleted": deleted})

    return router
