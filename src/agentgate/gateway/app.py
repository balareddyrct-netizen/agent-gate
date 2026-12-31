"""Standalone FastAPI sidecar app exposing AgentGate Runtime Policy Gateway."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel, Field

from agentgate import __version__
from agentgate.gateway.policy_gateway import GatewayPolicy, RuntimePolicyGateway


class AuthorizeRequest(BaseModel):
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    session_id: str = "default"
    call_history: list[dict[str, Any]] = Field(default_factory=list)
    step_count: int = Field(default=0, ge=0)
    spent_usd: float = Field(default=0.0, ge=0.0)


class InspectOutputRequest(BaseModel):
    tool_name: str
    output: Any
    session_id: str = "default"


def create_gateway_app(policy: GatewayPolicy) -> tuple[FastAPI, RuntimePolicyGateway]:
    """Build a FastAPI runtime policy gateway sidecar wired to `policy`."""
    gw = RuntimePolicyGateway(policy)
    app = FastAPI(title="AgentGate Runtime Policy Gateway", version=__version__)

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "policy": policy.name, "version": __version__}

    @app.post("/v1/authorize")
    def authorize(req: AuthorizeRequest) -> dict[str, Any]:
        verdict = gw.authorize_tool_call(
            tool_name=req.tool_name,
            arguments=req.arguments,
            session_id=req.session_id,
            call_history=req.call_history,
            step_count=req.step_count,
            spent_usd=req.spent_usd,
        )
        return verdict.model_dump(mode="json")

    @app.post("/v1/inspect-output")
    def inspect_output(req: InspectOutputRequest) -> dict[str, Any]:
        verdict = gw.inspect_tool_output(
            tool_name=req.tool_name,
            output=req.output,
            session_id=req.session_id,
        )
        return verdict.model_dump(mode="json")

    @app.get("/v1/decisions")
    def decisions(limit: int = 100) -> dict[str, Any]:
        return {"decisions": gw.get_decisions(limit=limit)}

    return app, gw
