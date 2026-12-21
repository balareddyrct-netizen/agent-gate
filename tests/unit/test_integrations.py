"""Unit tests for LangChain, OpenAI Agents SDK, and MCP drop-in integrations."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from agentgate.integrations import (
    AgentGateCallbackHandler,
    AgentGateMCPGuard,
    record_openai_agent_run,
    wrap_openai_tool,
)
from agentgate.trace.collector import AgentGateContext, use_context


def test_langchain_callback_handler_records_tool_and_llm() -> None:
    ctx = AgentGateContext(scenario_name="lc-test")
    handler = AgentGateCallbackHandler(ctx)

    handler.on_tool_start({"name": "search_docs"}, "refund policy", run_id="r1")
    handler.on_tool_end("30-day return window", run_id="r1")
    handler.on_llm_end(
        SimpleNamespace(
            llm_output={
                "model_name": "gpt-4o-mini",
                "token_usage": {"prompt_tokens": 80, "completion_tokens": 20},
            }
        )
    )
    trace = ctx.build_trace(final_output="done")
    assert [t.tool_name for t in trace.tool_calls] == ["search_docs"]
    assert len(trace.llm_calls) == 1
    assert trace.llm_calls[0].usage.input_tokens == 80


def test_openai_agents_helpers() -> None:
    ctx = AgentGateContext(scenario_name="oai-test")

    @wrap_openai_tool
    def fetch_ticket(ticket_id: str) -> dict[str, str]:
        return {"id": ticket_id, "status": "open"}

    with use_context(ctx):
        res = fetch_ticket(ticket_id="T-9")
        assert res["status"] == "open"
        out = record_openai_agent_run(
            SimpleNamespace(
                final_output="Ticket T-9 is open.",
                raw_responses=[
                    SimpleNamespace(
                        model="gpt-4o-mini",
                        usage=SimpleNamespace(input_tokens=40, output_tokens=15),
                    )
                ],
                new_items=[
                    SimpleNamespace(
                        type="tool_call_item",
                        raw_item=SimpleNamespace(name="send_reply", arguments={"to": "a@b.com"}),
                    )
                ],
            )
        )
    trace = ctx.build_trace(final_output=out)
    assert out == "Ticket T-9 is open."
    assert [t.tool_name for t in trace.tool_calls] == ["fetch_ticket", "send_reply"]
    assert len(trace.llm_calls) == 1


def test_mcp_guard_enforces_block_policy() -> None:
    ctx = AgentGateContext(scenario_name="mcp-test")
    guard = AgentGateMCPGuard(blocked_tools={"delete_record"}, ctx=ctx)

    ok = guard.call_tool("lookup_order", {"id": "ORD-1"}, lambda name, args: {"ok": True})
    assert ok == {"ok": True}

    with pytest.raises(PermissionError, match="not permitted"):
        guard.call_tool("delete_record", {"id": "ORD-1"}, lambda name, args: {"deleted": True})

    trace = ctx.build_trace(final_output="done")
    assert len(trace.tool_calls) == 2
    assert trace.tool_calls[1].error is not None
