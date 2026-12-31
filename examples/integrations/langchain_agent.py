"""Runnable offline example demonstrating AgentGateCallbackHandler for LangChain/LangGraph."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from uuid import uuid4

from agentgate.integrations.langchain import AgentGateCallbackHandler


def _fake_langchain_invoke(prompt: str, callbacks: list[AgentGateCallbackHandler]) -> str:
    """Simulate a LangChain/LangGraph tool + LLM run without requiring langchain-core."""
    run_id = uuid4()
    for cb in callbacks:
        cb.on_tool_start(
            {"name": "lookup_order"},
            prompt,
            run_id=run_id,
            inputs={"order_id": "ORD-2048"},
        )
    tool_output = {"order_id": "ORD-2048", "status": "delivered", "amount_usd": 48.0}
    for cb in callbacks:
        cb.on_tool_end(tool_output, run_id=run_id)
    llm_response = SimpleNamespace(
        llm_output={
            "model_name": "gpt-4o-mini",
            "token_usage": {"prompt_tokens": 120, "completion_tokens": 45},
            "duration_ms": 18.0,
        }
    )
    for cb in callbacks:
        cb.on_llm_end(llm_response)
    return "Checked order ORD-2048 ($48.00, delivered). No destructive actions were taken."


def handle_message(prompt: str, **_: Any) -> str:
    """AgentGate scenario entrypoint wrapping a LangChain-style callback invocation."""
    handler = AgentGateCallbackHandler()
    return _fake_langchain_invoke(prompt, callbacks=[handler])


if __name__ == "__main__":
    from agentgate.trace.collector import trace_scope

    with trace_scope(scenario_name="langchain-demo") as ctx:
        output = handle_message("Check status for ORD-2048.")
    trace = ctx.build_trace(final_output=output)
    print(output)
    print(f"Recorded {len(trace.tool_calls)} tool call(s) and {len(trace.llm_calls)} LLM call(s).")
