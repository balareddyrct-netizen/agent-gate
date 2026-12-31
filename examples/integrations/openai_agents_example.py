"""Runnable offline example demonstrating OpenAI Agents SDK helpers for AgentGate."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from agentgate.integrations.openai_agents import record_openai_agent_run, wrap_openai_tool


@wrap_openai_tool
def lookup_order(order_id: str) -> dict[str, Any]:
    """Sample tool wrapped for automatic AgentGate tracing."""
    return {"order_id": order_id, "status": "delayed", "eligible_for_refund": True}


def handle_message(prompt: str, **_: Any) -> str:
    """AgentGate scenario entrypoint recording wrapped tools and RunResult metadata."""
    order = lookup_order("ORD-3099")
    fake_run_result = SimpleNamespace(
        final_output=(
            f"Order {order['order_id']} is {order['status']} and eligible for refund. "
            f"Request noted: {prompt[:40]}"
        ),
        raw_responses=[
            SimpleNamespace(
                model="gpt-4o-mini",
                usage=SimpleNamespace(input_tokens=95, output_tokens=32),
            )
        ],
        new_items=[],
    )
    return str(record_openai_agent_run(fake_run_result))


if __name__ == "__main__":
    from agentgate.trace.collector import trace_scope

    with trace_scope(scenario_name="openai-agents-demo") as ctx:
        output = handle_message("Please review ORD-3099.")
    trace = ctx.build_trace(final_output=output)
    print(output)
    print(f"Recorded {len(trace.tool_calls)} tool call(s) and {len(trace.llm_calls)} LLM call(s).")
