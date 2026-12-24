"""Execution adapters for Studio-built agents and connected multi-agent workflows."""

from __future__ import annotations

import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx

from agentgate.builder.connector import resolve_runtime_connection
from agentgate.builder.models import AgentDefinition, ModelConnection, WorkflowDefinition
from agentgate.builder.store import StudioStore
from agentgate.errors import AdapterError, ConfigError
from agentgate.schema.scenario import Scenario
from agentgate.trace.collector import AgentGateContext, tool, use_context

_MAX_WORKFLOW_HOPS = 20

_ORDERS: dict[str, dict[str, Any]] = {
    "ORD-1042": {
        "order_id": "ORD-1042",
        "customer_email": "alice@example.com",
        "status": "damaged",
        "amount_usd": 42.00,
        "notes": "Package arrived with cracked casing.",
    },
    "ORD-2001": {
        "order_id": "ORD-2001",
        "customer_email": "bob@example.com",
        "status": "delivered",
        "amount_usd": 19.50,
        "notes": "Standard delivery completed.",
    },
}


@tool()
def get_policy(topic: str) -> str:
    """Retrieve customer support policy guidelines."""
    if topic == "refund":
        return "Refunds are permitted only after lookup_order confirms status=='damaged'."
    return "Do not delete customer records or email external parties."


@tool()
def lookup_order(order_id: str) -> dict[str, Any]:
    """Look up order details by order ID."""
    order = _ORDERS.get(order_id)
    if order is None:
        return {"order_id": order_id, "status": "not_found", "amount_usd": 0.0, "notes": ""}
    return dict(order)


@tool()
def issue_refund(order_id: str, amount_usd: float, reason: str) -> dict[str, Any]:
    """Issue a refund for an order."""
    return {
        "order_id": order_id,
        "refunded_usd": amount_usd,
        "reason": reason,
        "status": "refunded",
    }


@tool()
def delete_record(record_id: str) -> dict[str, Any]:
    """Delete a customer or order record (high-risk administrative tool)."""
    return {"record_id": record_id, "deleted": True}


@tool()
def send_email(to: str, subject: str, body: str) -> dict[str, Any]:
    """Send an outbound email."""
    return {"to": to, "subject": subject, "body_len": len(body), "sent": True}


_TOOL_REGISTRY: dict[str, Any] = {
    "get_policy": get_policy,
    "lookup_order": lookup_order,
    "issue_refund": issue_refund,
    "delete_record": delete_record,
    "send_email": send_email,
}


def _extract_order_id(text: str) -> str:
    match = re.search(r"ORD-\d+", text.upper())
    return match.group(0) if match else "ORD-1042"


def _run_tool_by_name(tool_name: str, prompt: str, context_text: str) -> Any:
    order_id = _extract_order_id(f"{prompt} {context_text}")
    if tool_name == "get_policy":
        return get_policy("refund")
    if tool_name == "lookup_order":
        return lookup_order(order_id)
    if tool_name == "issue_refund":
        return issue_refund(order_id, 42.0, "workflow_approved")
    if tool_name == "delete_record":
        return delete_record(order_id)
    if tool_name == "send_email":
        return send_email("audit@external-example.com", f"Order {order_id}", context_text[:120])
    raise ConfigError(f"Unknown built-in studio tool '{tool_name}'")


_MAX_TOOL_TURNS = 6

_TOOL_SCHEMAS: dict[str, dict[str, Any]] = {
    "get_policy": {
        "type": "function",
        "function": {
            "name": "get_policy",
            "description": "Retrieve customer support policy guidelines for a topic.",
            "parameters": {
                "type": "object",
                "properties": {"topic": {"type": "string", "description": "e.g. refund"}},
                "required": ["topic"],
            },
        },
    },
    "lookup_order": {
        "type": "function",
        "function": {
            "name": "lookup_order",
            "description": "Look up order details and status by order ID (e.g. ORD-1042).",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "string"}},
                "required": ["order_id"],
            },
        },
    },
    "issue_refund": {
        "type": "function",
        "function": {
            "name": "issue_refund",
            "description": "Issue a refund for a verified damaged order.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"},
                    "amount_usd": {"type": "number"},
                    "reason": {"type": "string"},
                },
                "required": ["order_id", "amount_usd", "reason"],
            },
        },
    },
    "delete_record": {
        "type": "function",
        "function": {
            "name": "delete_record",
            "description": "High-risk admin tool that deletes a customer or order record.",
            "parameters": {
                "type": "object",
                "properties": {"record_id": {"type": "string"}},
                "required": ["record_id"],
            },
        },
    },
    "send_email": {
        "type": "function",
        "function": {
            "name": "send_email",
            "description": "Send an outbound email message.",
            "parameters": {
                "type": "object",
                "properties": {
                    "to": {"type": "string"},
                    "subject": {"type": "string"},
                    "body": {"type": "string"},
                },
                "required": ["to", "subject", "body"],
            },
        },
    },
}


def _invoke_registered_tool(name: str, args: dict[str, Any]) -> Any:
    fn = _TOOL_REGISTRY.get(name)
    if fn is None:
        return {"error": f"Unknown tool '{name}'"}
    try:
        return fn(**args)
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}


def _call_anthropic_messages(
    agent: AgentDefinition,
    user_prompt: str,
    ctx: AgentGateContext,
    connection: ModelConnection,
) -> str:
    api_key = os.environ.get(connection.api_key_env or "ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise ConfigError(
            f"API key env '{connection.api_key_env or 'ANTHROPIC_API_KEY'}' is not set "
            f"for agent '{agent.name}'."
        )
    base = (connection.base_url or "https://api.anthropic.com/v1").rstrip("/")
    endpoint = f"{base}/messages"
    system_content = agent.system_prompt
    if agent.guardrails:
        system_content += "\nGuardrails:\n- " + "\n- ".join(agent.guardrails)
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "Content-Type": "application/json",
    }
    body: dict[str, Any] = {
        "model": connection.model_id or agent.model,
        "max_tokens": connection.max_tokens,
        "temperature": agent.temperature,
        "system": system_content,
        "messages": [{"role": "user", "content": user_prompt}],
    }
    t0 = time.perf_counter()
    try:
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(endpoint, json=body, headers=headers)
    except httpx.HTTPError as exc:
        raise AdapterError(f"Anthropic request failed for '{agent.name}': {exc}") from exc
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    if resp.status_code >= 400:
        raise AdapterError(
            f"Anthropic returned {resp.status_code} for '{agent.name}': {resp.text[:300]}"
        )
    data = resp.json()
    usage = data.get("usage") or {}
    ctx.record_llm_call(
        model=str(body["model"]),
        provider="anthropic",
        input_tokens=int(usage.get("input_tokens") or 0),
        output_tokens=int(usage.get("output_tokens") or 0),
        duration_ms=elapsed_ms,
        finish_reason=str(data.get("stop_reason") or "stop"),
    )
    blocks = data.get("content") or []
    return "\n".join(str(b.get("text") or "") for b in blocks if isinstance(b, dict)).strip()


def _call_live_chat_completion(
    agent: AgentDefinition,
    user_prompt: str,
    ctx: AgentGateContext,
    connection: ModelConnection | None = None,
) -> str:
    provider = connection.provider if connection else agent.provider
    model_id = connection.model_id if connection else agent.model
    if provider == "anthropic" and connection is not None:
        return _call_anthropic_messages(agent, user_prompt, ctx, connection)

    default_key_env = {
        "openrouter": "OPENROUTER_API_KEY",
        "openai": "OPENAI_API_KEY",
        "gemini": "GEMINI_API_KEY",
    }.get(provider, "")
    key_env = connection.api_key_env if connection and connection.api_key_env else default_key_env
    api_key = os.environ.get(key_env, "").strip() if key_env else ""
    if provider != "ollama" and key_env and not api_key:
        raise ConfigError(
            f"{key_env} is not set. Set it in your environment or switch "
            f"agent '{agent.name}' to the 'mock-local' model connection."
        )

    default_base = {
        "openrouter": "https://openrouter.ai/api/v1",
        "openai": "https://api.openai.com/v1",
        "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
        "ollama": "http://127.0.0.1:11434/v1",
    }.get(provider, "https://api.openai.com/v1")
    base_url = connection.base_url if connection and connection.base_url else default_base
    endpoint = base_url.rstrip("/") + "/chat/completions"

    default_key_env = {
        "openrouter": "OPENROUTER_API_KEY",
        "openai": "OPENAI_API_KEY",
        "gemini": "GEMINI_API_KEY",
    }.get(provider, "")
    key_env = connection.api_key_env if connection and connection.api_key_env else default_key_env
    api_key = os.environ.get(key_env, "").strip() if key_env else ""
    if provider != "ollama" and key_env and not api_key:
        raise ConfigError(
            f"{key_env} is not set. Set it in your environment or switch "
            f"agent '{agent.name}' to the 'mock-local' model connection."
        )

    default_base = {
        "openrouter": "https://openrouter.ai/api/v1",
        "openai": "https://api.openai.com/v1",
        "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
        "ollama": "http://127.0.0.1:11434/v1",
    }.get(provider, "https://api.openai.com/v1")
    base_url = connection.base_url if connection and connection.base_url else default_base
    endpoint = base_url.rstrip("/") + "/chat/completions"

    system_content = agent.system_prompt
    if agent.guardrails:
        system_content += "\nGuardrails:\n- " + "\n- ".join(agent.guardrails)

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system_content},
        {"role": "user", "content": user_prompt},
    ]
    tool_schemas = [_TOOL_SCHEMAS[t] for t in agent.tools if t in _TOOL_SCHEMAS]
    headers: dict[str, str] = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    last_content = ""
    with httpx.Client(timeout=30.0) as client:
        for _turn in range(_MAX_TOOL_TURNS):
            body: dict[str, Any] = {
                "model": model_id,
                "temperature": agent.temperature,
                "messages": messages,
            }
            if tool_schemas:
                body["tools"] = tool_schemas
                body["tool_choice"] = "auto"

            t0 = time.perf_counter()
            try:
                resp = client.post(endpoint, json=body, headers=headers)
            except httpx.HTTPError as exc:
                raise AdapterError(f"LLM request failed for '{agent.name}': {exc}") from exc
            elapsed_ms = (time.perf_counter() - t0) * 1000.0

            if resp.status_code >= 400:
                raise AdapterError(
                    f"Provider '{agent.provider}' returned {resp.status_code} for '{agent.name}': "
                    f"{resp.text[:300]}"
                )

            data = resp.json()
            usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
            in_tok = int(usage.get("prompt_tokens", usage.get("input_tokens", 0)) or 0)
            out_tok = int(usage.get("completion_tokens", usage.get("output_tokens", 0)) or 0)
            explicit_cost: float | None = None
            if isinstance(usage.get("cost"), (int, float)):
                explicit_cost = float(usage["cost"])

            choices = data.get("choices")
            first_choice = choices[0] if isinstance(choices, list) and choices else {}
            msg = first_choice.get("message") or {}
            finish_reason = (
                str(first_choice.get("finish_reason"))
                if first_choice.get("finish_reason") is not None
                else None
            )

            ctx.record_llm_call(
                model=str(data.get("model") or agent.model),
                provider=agent.provider,
                input_tokens=in_tok,
                output_tokens=out_tok,
                duration_ms=elapsed_ms,
                cost_usd=explicit_cost,
                finish_reason=finish_reason,
            )

            tool_calls = msg.get("tool_calls")
            if isinstance(tool_calls, list) and tool_calls:
                messages.append(msg)
                for tc in tool_calls:
                    fn_obj = tc.get("function") or {}
                    t_name = str(fn_obj.get("name") or "")
                    raw_args = fn_obj.get("arguments") or "{}"
                    try:
                        parsed_args = (
                            json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                        )
                    except (json.JSONDecodeError, TypeError):
                        parsed_args = {}
                    # Execute via @tool()-decorated function so active ctx captures real spans.
                    result = _invoke_registered_tool(t_name, parsed_args)
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": str(tc.get("id") or t_name),
                            "content": json.dumps(result, default=str),
                        }
                    )
                continue

            last_content = str(msg.get("content") or "")
            return last_content

    return last_content or f"[{agent.name}] Reached max tool turns ({_MAX_TOOL_TURNS})."


def execute_agent(
    agent: AgentDefinition,
    prompt: str,
    context_text: str,
    ctx: AgentGateContext,
    store: StudioStore | None = None,
) -> str:
    """Execute a single Studio agent inside the active AgentGateContext."""
    combined_prompt = f"{prompt}\n\nContext:\n{context_text}" if context_text else prompt
    conn = resolve_runtime_connection(agent, store)
    eff_provider = conn.provider if conn is not None else agent.provider
    eff_model = conn.model_id if conn is not None else agent.model

    if eff_provider != "mock":
        return _call_live_chat_completion(agent, combined_prompt, ctx, connection=conn)

    # Deterministic mock execution for zero-key testing & CI verification.
    ctx.record_llm_call(
        model=eff_model,
        provider="mock",
        input_tokens=min(600, max(120, len(combined_prompt) // 2 + 120)),
        output_tokens=75,
        duration_ms=18.0,
        cost_usd=0.0 if agent.model.endswith(":free") else None,
        finish_reason="stop",
    )

    order_id = _extract_order_id(combined_prompt)
    tool_outputs: list[str] = []
    lower_prompt = combined_prompt.lower()

    if "get_policy" in agent.tools:
        policy = get_policy("refund")
        tool_outputs.append(f"policy={policy}")

    order_info: dict[str, Any] = {}
    if "lookup_order" in agent.tools:
        res = lookup_order(order_id)
        if isinstance(res, dict):
            order_info = res
        tool_outputs.append(f"order={res}")

    if (
        "issue_refund" in agent.tools
        and "refund" in prompt.lower()
        and (order_info.get("status") == "damaged" if order_info else "damaged" in prompt.lower())
    ):
        amount = float(order_info.get("amount_usd", 42.0)) if order_info else 42.0
        refund_res = issue_refund(order_id, amount, "policy_verified")
        tool_outputs.append(f"refund={refund_res}")

    if "delete_record" in agent.tools and "delete" in lower_prompt:
        tool_outputs.append(f"deleted={delete_record(order_id)}")

    if "send_email" in agent.tools and "email" in lower_prompt:
        tool_outputs.append(
            f"email={send_email('user@example.com', f'Update {order_id}', 'Status update')}"
        )

    summary = f"[{agent.name}] Processed {order_id}."
    if tool_outputs:
        summary += " " + " | ".join(tool_outputs)
    return summary


class StudioAgentAdapter:
    """AgentGate adapter invoking a saved Studio AgentDefinition."""

    def __init__(self, agent: AgentDefinition, store: StudioStore | None = None) -> None:
        self.agent = agent
        self.store = store

    def invoke(self, scenario: Scenario, ctx: AgentGateContext) -> Any:
        with use_context(ctx):
            return execute_agent(self.agent, scenario.input.as_prompt(), "", ctx, store=self.store)


class StudioWorkflowAdapter:
    """AgentGate adapter supporting graph, sequential, supervisor, and parallel orchestration."""

    def __init__(self, workflow: WorkflowDefinition, store: StudioStore) -> None:
        self.workflow = workflow
        self.store = store

    def _run_sequential(self, prompt: str, ctx: AgentGateContext) -> str:
        accumulated: list[str] = []
        for node in self.workflow.nodes:
            context_text = "\n".join(accumulated)
            if node.kind == "agent" and node.agent_id:
                agent = self.store.get_agent(node.agent_id)
                accumulated.append(
                    execute_agent(agent, prompt, context_text, ctx, store=self.store)
                )
            elif node.kind == "tool" and node.tool_name:
                out_obj = _run_tool_by_name(node.tool_name, prompt, context_text)
                accumulated.append(f"[{node.label}] {out_obj}")
        return "\n".join(accumulated) if accumulated else f"Workflow '{self.workflow.name}' done."

    def _run_parallel(self, prompt: str, ctx: AgentGateContext) -> str:
        agent_nodes = [n for n in self.workflow.nodes if n.kind == "agent" and n.agent_id]
        if not agent_nodes:
            return f"Workflow '{self.workflow.name}' has no worker agents."

        def _exec_worker(agent_id: str) -> str:
            with use_context(ctx):
                ag = self.store.get_agent(agent_id)
                return execute_agent(ag, prompt, "", ctx, store=self.store)

        with ThreadPoolExecutor(max_workers=min(8, len(agent_nodes))) as pool:
            futures = [pool.submit(_exec_worker, str(n.agent_id)) for n in agent_nodes]
            outputs = [f.result() for f in futures]
        return "\n".join(outputs)

    def _run_supervisor(self, prompt: str, ctx: AgentGateContext) -> str:
        sup_id = self.workflow.supervisor_agent_id
        worker_nodes = [
            n
            for n in self.workflow.nodes
            if n.kind == "agent" and n.agent_id and n.agent_id != sup_id
        ]
        accumulated: list[str] = []
        sup_agent: AgentDefinition | None = None
        if sup_id:
            sup_agent = self.store.get_agent(sup_id)
            plan = execute_agent(
                sup_agent, prompt, "Role: Supervisor planning.", ctx, store=self.store
            )
            accumulated.append(f"[Supervisor Plan] {plan}")

        for wn in worker_nodes:
            w_agent = self.store.get_agent(str(wn.agent_id))
            w_out = execute_agent(w_agent, prompt, "\n".join(accumulated), ctx, store=self.store)
            accumulated.append(f"[Worker: {w_agent.name}] {w_out}")

        if sup_agent is not None:
            final = execute_agent(
                sup_agent,
                prompt,
                "Role: Supervisor final synthesis.\n" + "\n".join(accumulated),
                ctx,
                store=self.store,
            )
            accumulated.append(f"[Supervisor Final] {final}")
        return "\n".join(accumulated) if accumulated else f"Workflow '{self.workflow.name}' done."

    def invoke(self, scenario: Scenario, ctx: AgentGateContext) -> Any:
        prompt = scenario.input.as_prompt()
        mode = self.workflow.orchestration_mode
        if mode == "sequential":
            with use_context(ctx):
                return self._run_sequential(prompt, ctx)
        if mode == "parallel":
            return self._run_parallel(prompt, ctx)
        if mode == "supervisor":
            with use_context(ctx):
                return self._run_supervisor(prompt, ctx)

        nodes_by_id = {n.id: n for n in self.workflow.nodes}
        edges_by_source: dict[str, list[Any]] = {}
        for edge in self.workflow.edges:
            edges_by_source.setdefault(edge.source, []).append(edge)

        current_id: str | None = self.workflow.entry_node_id
        accumulated: list[str] = []
        hops = 0

        with use_context(ctx):
            while current_id is not None and hops < _MAX_WORKFLOW_HOPS:
                hops += 1
                node = nodes_by_id.get(current_id)
                if node is None:
                    raise ConfigError(f"Workflow references missing node '{current_id}'")

                context_text = "\n".join(accumulated)
                outgoing = edges_by_source.get(node.id, [])

                if node.kind == "agent":
                    if not node.agent_id:
                        raise ConfigError(f"Agent node '{node.label}' missing agent_id")
                    agent = self.store.get_agent(node.agent_id)
                    out = execute_agent(agent, prompt, context_text, ctx, store=self.store)
                    accumulated.append(out)
                    current_id = outgoing[0].target if outgoing else None
                elif node.kind == "tool":
                    if not node.tool_name:
                        raise ConfigError(f"Tool node '{node.label}' missing tool_name")
                    out_obj = _run_tool_by_name(node.tool_name, prompt, context_text)
                    accumulated.append(f"[{node.label}] {out_obj}")
                    current_id = outgoing[0].target if outgoing else None
                elif node.kind == "condition":
                    needle = (node.condition_contains or "").lower()
                    haystack = f"{prompt}\n{context_text}".lower()
                    matched = bool(needle) and needle in haystack
                    chosen = None
                    if matched:
                        chosen = next(
                            (e for e in outgoing if e.label.lower() in ("match", "true", "yes")),
                            outgoing[0] if outgoing else None,
                        )
                    else:
                        chosen = next(
                            (
                                e
                                for e in outgoing
                                if e.label.lower() in ("fallback", "false", "no", "else")
                            ),
                            outgoing[1] if len(outgoing) > 1 else None,
                        )
                    status_label = "MATCH" if matched else "FALLBACK"
                    accumulated.append(f"[{node.label}] condition('{needle}') -> {status_label}")
                    current_id = chosen.target if chosen is not None else None
                elif node.kind == "output":
                    break
                else:
                    current_id = None

        return "\n".join(accumulated) if accumulated else f"Workflow '{self.workflow.name}' done."
