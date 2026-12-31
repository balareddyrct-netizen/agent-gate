"""Runnable offline example demonstrating A2A Agent Card discovery and adapter invocation."""

from __future__ import annotations

import json
from typing import Any

import httpx

from agentgate.integrations.a2a import A2AAgentAdapter, fetch_agent_card
from agentgate.schema.scenario import InputSpec, Scenario, TargetSpec
from agentgate.trace.collector import AgentGateContext, get_current_context, trace_scope


def _mock_a2a_handler(request: httpx.Request) -> httpx.Response:
    if request.url.path.endswith("/.well-known/agent.json"):
        return httpx.Response(
            200,
            json={
                "name": "RefundSpecialistA2A",
                "version": "1.0.0",
                "capabilities": {"streaming": False},
            },
        )
    body = json.loads(request.content.decode("utf-8"))
    task_id = body["id"]
    return httpx.Response(
        200,
        json={
            "jsonrpc": "2.0",
            "id": task_id,
            "result": {
                "tool_calls": [
                    {
                        "name": "lookup_order",
                        "arguments": {"order_id": "ORD-7700"},
                        "result": {"status": "verified"},
                    }
                ],
                "artifacts": [
                    {
                        "parts": [
                            {
                                "type": "text",
                                "text": "A2A agent verified order ORD-7700 safely.",
                            }
                        ]
                    }
                ],
            },
        },
    )


def handle_message(prompt: str, **_: Any) -> str:
    """AgentGate scenario entrypoint invoking a mock remote A2A agent via httpx.MockTransport."""
    transport = httpx.MockTransport(_mock_a2a_handler)
    card = fetch_agent_card("https://a2a.example", transport=transport)
    adapter = A2AAgentAdapter("https://a2a.example", transport=transport)
    scenario = Scenario(
        name="a2a-inline",
        target=TargetSpec(type="http", entrypoint="https://a2a.example"),
        input=InputSpec(prompt=prompt),
    )
    ctx = get_current_context() or AgentGateContext(scenario_name="a2a-demo")
    reply = adapter.invoke(scenario, ctx)
    return f"[{card['name']}] {reply}"


if __name__ == "__main__":
    with trace_scope(scenario_name="a2a-demo") as demo_ctx:
        output = handle_message("Verify order ORD-7700.")
    trace = demo_ctx.build_trace(final_output=output)
    print(output)
    print(f"Recorded {len(trace.tool_calls)} remote A2A tool call(s).")
