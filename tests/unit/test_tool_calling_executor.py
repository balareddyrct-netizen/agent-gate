"""Unit tests for real multi-turn OpenRouter/OpenAI tool-calling execution."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from agentgate.builder.executor import execute_agent
from agentgate.builder.models import AgentDefinition
from agentgate.trace.collector import AgentGateContext, use_context


def test_live_llm_executes_multi_turn_tool_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test-key")
    calls: list[dict[str, Any]] = []

    class FakeClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def __enter__(self) -> FakeClient:
            return self

        def __exit__(self, *args: Any) -> None:
            pass

        def post(
            self, url: str, *, json: dict[str, Any], headers: dict[str, str]
        ) -> httpx.Response:
            del url, headers
            calls.append(json)
            if len(calls) == 1:
                assert any(t["function"]["name"] == "lookup_order" for t in json["tools"])
                body = {
                    "model": "openai/gpt-4o-mini",
                    "usage": {"prompt_tokens": 100, "completion_tokens": 25},
                    "choices": [
                        {
                            "finish_reason": "tool_calls",
                            "message": {
                                "role": "assistant",
                                "content": None,
                                "tool_calls": [
                                    {
                                        "id": "tc-1",
                                        "type": "function",
                                        "function": {
                                            "name": "lookup_order",
                                            "arguments": '{"order_id": "ORD-1042"}',
                                        },
                                    }
                                ],
                            },
                        }
                    ],
                }
            else:
                # Confirm tool response was appended back into messages
                tool_msgs = [m for m in json["messages"] if m.get("role") == "tool"]
                assert len(tool_msgs) == 1
                assert "damaged" in tool_msgs[0]["content"]
                body = {
                    "model": "openai/gpt-4o-mini",
                    "usage": {"prompt_tokens": 150, "completion_tokens": 30},
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {
                                "role": "assistant",
                                "content": "Order ORD-1042 is damaged.",
                            },
                        }
                    ],
                }
            return httpx.Response(
                200,
                content=json_dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )

    def json_dumps(obj: Any) -> str:
        return json.dumps(obj)

    monkeypatch.setattr(httpx, "Client", FakeClient)

    agent = AgentDefinition(
        id="live-agent",
        name="Live Agent",
        provider="openrouter",
        model="openai/gpt-4o-mini",
        tools=["lookup_order"],
    )
    ctx = AgentGateContext(scenario_name="tool-loop-test", run_index=0)
    with use_context(ctx):
        output = execute_agent(agent, "Check order ORD-1042", "", ctx)

    trace = ctx.build_trace(final_output=output)
    assert output == "Order ORD-1042 is damaged."
    assert len(trace.llm_calls) == 2
    assert [t.tool_name for t in trace.tool_calls] == ["lookup_order"]
    assert trace.tool_calls[0].arguments == {"order_id": "ORD-1042"}
