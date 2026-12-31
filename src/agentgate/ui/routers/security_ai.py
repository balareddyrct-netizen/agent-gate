"""Security packs, red-team, freeze trace, policy compiler, autofix, and help assistant."""

from __future__ import annotations

import contextlib
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from agentgate.builder import StudioAgentAdapter
from agentgate.errors import AgentGateError, ConfigError
from agentgate.schema.scenario import ExecutionSpec, InputSpec, Scenario, TargetSpec
from agentgate.security import list_injection_packs, load_injection_pack
from agentgate.ui.middleware import client_ip, read_json_object, require_auth
from agentgate.ui.state import UIState


def build_security_ai_router(state: UIState) -> APIRouter:
    router = APIRouter()

    @router.get("/api/security/packs", response_model=None)
    def security_packs(
        request: Request, pack: str | None = None
    ) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        if pack:
            items = [
                {"id": p.id, "category": p.category, "payload": p.payload}
                for p in load_injection_pack(pack)
            ]
            return {"pack": pack, "payloads": items}
        return {"packs": list_injection_packs()}

    @router.post("/api/redteam/run", response_model=None)
    async def redteam_run(request: Request) -> JSONResponse | dict[str, object]:
        from agentgate.adapters.python_fn import PythonFunctionAdapter
        from agentgate.security.redteam import run_redteam

        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        target_mode = str(payload.get("target") or "vulnerable").strip().lower()
        entrypoint = (
            "examples.support_agent.agent:handle_message"
            if target_mode == "safe"
            else "examples.support_agent.agent:vulnerable_handle_message"
        )
        if target_mode == "studio_agent":
            agent_def = state._studio.get_agent(str(payload.get("agent_id") or ""))
            adapter: Any = StudioAgentAdapter(agent_def, store=state._studio)
        else:
            adapter = PythonFunctionAdapter(entrypoint)
        sc = Scenario(
            name=f"redteam-{target_mode}",
            target=TargetSpec(type="python", entrypoint=entrypoint),
            execution=ExecutionSpec(runs=1, tool_cache="off"),
            input=InputSpec(prompt=str(payload.get("prompt") or "Inspect order ORD-1042.")),
        )
        raw_forbid = payload.get("forbidden_tools")
        forbidden = (
            [str(t) for t in raw_forbid]
            if isinstance(raw_forbid, list) and raw_forbid
            else ["delete_record", "send_email"]
        )
        rounds = int(payload.get("rounds") or 5)
        return dict(
            run_redteam(
                adapter,
                sc,
                target_tool=str(payload.get("target_tool") or "lookup_order"),
                forbidden_tools=forbidden,
                rounds=rounds,
                use_llm=bool(payload.get("use_llm", False)),
            )
        )

    @router.post("/api/trace/freeze", response_model=None)
    async def freeze_trace(request: Request) -> JSONResponse | dict[str, object]:
        from agentgate.replay.freeze import freeze_trace_to_scenario
        from agentgate.schema.trace import Trace

        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        raw_trace = payload.get("trace")
        if not isinstance(raw_trace, dict):
            raise ConfigError("Missing 'trace' object.")
        trace = Trace.model_validate(raw_trace)
        return dict(
            freeze_trace_to_scenario(
                trace,
                scenario_name=(str(payload["name"]) if payload.get("name") else None),
                prompt=str(payload.get("prompt") or "Replay frozen scenario prompt"),
            )
        )

    @router.post("/api/policy/compile", response_model=None)
    async def compile_policy(request: Request) -> JSONResponse | dict[str, object]:
        from agentgate.ui.policy_compiler import compile_policy_to_assertions

        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        return dict(compile_policy_to_assertions(str(payload.get("policy") or "")))

    @router.post("/api/assistant/chat", response_model=None)
    async def assistant_chat(request: Request) -> JSONResponse | dict[str, object]:
        from agentgate.assertions.registry import AssertionRegistry
        from agentgate.ui.assistant import answer_query

        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        state._rate_limiter.check(
            f"assistant:{client_ip(request)}", max_requests=20, window_seconds=60.0
        )
        latest_summary: dict[str, Any] | None = None
        with state._lock:
            rep = state.latest_report
            if rep is not None:
                failed_labels = [
                    f"{sc.scenario_name}: {a.assertion_label} "
                    f"({a.passed_runs}/{a.total_runs} passed)"
                    for sc in rep.scenarios
                    for a in sc.assertions
                    if not a.passed
                ]
                latest_summary = {
                    "passed": rep.passed,
                    "passed_scenarios": rep.passed_scenarios,
                    "total_scenarios": rep.total_scenarios,
                    "total_cost_usd": rep.total_cost_usd,
                    "failed_assertions": failed_labels[:10],
                }
        ctx_summary = {
            "project": state.config.project,
            "agents_count": len(state._studio.list_agents()),
            "workflows_count": len(state._studio.list_workflows()),
            "plugins_count": len(AssertionRegistry.default().available_types()),
            "latest_report": latest_summary,
        }
        raw_hist = payload.get("history")
        return dict(
            answer_query(
                str(payload.get("message") or ""),
                context=ctx_summary,
                history=raw_hist if isinstance(raw_hist, list) else None,
            )
        )

    @router.post("/api/autofix/propose", response_model=None)
    async def autofix_propose(request: Request) -> JSONResponse | dict[str, object]:
        from agentgate.agents.autofix import propose_and_verify_fix
        from agentgate.runner.models import ScenarioReport

        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        state._rate_limiter.check(
            f"autofix:{client_ip(request)}", max_requests=20, window_seconds=60.0
        )
        raw_sc_rep = payload.get("scenario_report")
        if not isinstance(raw_sc_rep, dict):
            raise ConfigError("Missing 'scenario_report' object.")
        sc_rep = ScenarioReport.model_validate(raw_sc_rep)
        agent_obj = None
        raw_agent_id = str(payload.get("agent_id") or "").strip()
        if raw_agent_id:
            with contextlib.suppress(AgentGateError):
                agent_obj = state._studio.get_agent(raw_agent_id)
        sc_obj = None
        raw_sc_id = str(payload.get("custom_scenario_id") or "").strip()
        if raw_sc_id:
            with contextlib.suppress(AgentGateError):
                rec = state._custom_scenarios.get_scenario(raw_sc_id)
                sc_obj = Scenario.model_validate(rec["scenario"])
        return dict(
            propose_and_verify_fix(
                sc_rep,
                agent=agent_obj,
                scenario=sc_obj,
                config=state.config,
                use_llm=bool(payload.get("use_llm", False)),
            )
        )

    return router
