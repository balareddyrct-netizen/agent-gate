"""Execution adapters for Studio-built agents and connected multi-agent workflows."""

from __future__ import annotations

import os
import re
import time
from typing import Any

import httpx

from agentgate.builder.models import AgentDefinition, WorkflowDefinition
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


def _call_live_chat_completion(
    agent: AgentDefinition,
    user_prompt: str,
    ctx: AgentGateContext,
) -> str:
    if agent.provider == "openrouter":
        api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
        if not api_key:
            raise ConfigError(
                "OPENROUTER_API_KEY is not set. Set it in your environment or switch "
                f"agent '{agent.name}' provider to 'mock'."
            )
        endpoint = "https://openrouter.ai/api/v1/chat/completions"
    else:
        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise ConfigError(
                "OPENAI_API_KEY is not set. Set it in your environment or switch "
                f"agent '{agent.name}' provider to 'mock'."
            )
        endpoint = "https://api.openai.com/v1/chat/completions"

    system_content = agent.system_prompt
    if agent.guardrails:
        system_content += "\nGuardrails:\n- " + "\n- ".join(agent.guardrails)

    body: dict[str, Any] = {
        "model": agent.model,
        "temperature": agent.temperature,
        "messages": [
            {"role": "system", "content": system_content},
            {"role": "user", "content": user_prompt},
        ],
    }
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    t0 = time.perf_counter()
    try:
        with httpx.Client(timeout=30.0) as client:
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

    ctx.record_llm_call(
        model=str(data.get("model") or agent.model),
        provider=agent.provider,
        input_tokens=in_tok,
        output_tokens=out_tok,
        duration_ms=elapsed_ms,
        cost_usd=explicit_cost,
        finish_reason=(
            str(data["choices"][0].get("finish_reason"))
            if isinstance(data.get("choices"), list) and data["choices"]
            else None
        ),
    )

    choices = data.get("choices")
    if isinstance(choices, list) and choices:
        msg = choices[0].get("message") or {}
        return str(msg.get("content") or "")
    return str(data)


def execute_agent(
    agent: AgentDefinition,
    prompt: str,
    context_text: str,
    ctx: AgentGateContext,
) -> str:
    """Execute a single Studio agent inside the active AgentGateContext."""
    combined_prompt = f"{prompt}\n\nContext:\n{context_text}" if context_text else prompt

    if agent.provider in ("openrouter", "openai"):
        return _call_live_chat_completion(agent, combined_prompt, ctx)

    # Deterministic mock execution for zero-key testing & CI verification.
    ctx.record_llm_call(
        model=agent.model,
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

    def __init__(self, agent: AgentDefinition) -> None:
        self.agent = agent

    def invoke(self, scenario: Scenario, ctx: AgentGateContext) -> Any:
        with use_context(ctx):
            return execute_agent(self.agent, scenario.input.as_prompt(), "", ctx)


class StudioWorkflowAdapter:
    """AgentGate adapter traversing a connected multi-agent WorkflowDefinition."""

    def __init__(self, workflow: WorkflowDefinition, store: StudioStore) -> None:
        self.workflow = workflow
        self.store = store

    def invoke(self, scenario: Scenario, ctx: AgentGateContext) -> Any:
        nodes_by_id = {n.id: n for n in self.workflow.nodes}
        edges_by_source: dict[str, list[Any]] = {}
        for edge in self.workflow.edges:
            edges_by_source.setdefault(edge.source, []).append(edge)

        current_id: str | None = self.workflow.entry_node_id
        prompt = scenario.input.as_prompt()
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
                    out = execute_agent(agent, prompt, context_text, ctx)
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
