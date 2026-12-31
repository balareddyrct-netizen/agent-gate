"""Unit tests for Langfuse, LangSmith, and Arize Phoenix remote trace connectors."""

from __future__ import annotations

import httpx
import pytest

from agentgate.errors import ConfigError
from agentgate.replay.connectors import import_remote_trace


def test_langfuse_langsmith_phoenix_connectors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-test")
    monkeypatch.setenv("LANGSMITH_API_KEY", "ls-test")

    lf_transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json={
                "observations": [
                    {
                        "id": "o1",
                        "type": "SPAN",
                        "name": "lookup_order",
                        "input": {"order_id": "ORD-1"},
                        "output": "ok",
                        "latency": 0.05,
                    },
                    {
                        "id": "o2",
                        "type": "GENERATION",
                        "model": "gpt-4o-mini",
                        "usage": {"input": 80, "output": 20},
                        "calculatedTotalCost": 0.001,
                    },
                ]
            },
        )
    )
    lf = import_remote_trace("langfuse", trace_id="tr-1", transport=lf_transport)
    assert lf["provider"] == "langfuse" and lf["tool_calls_imported"] == 1
    assert "lookup_order" in lf["yaml_content"]

    ls_transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json={
                "runs": [
                    {
                        "id": "r1",
                        "run_type": "tool",
                        "name": "get_policy",
                        "inputs": {"topic": "refund"},
                        "outputs": "30 days",
                        "latency_ms": 15.0,
                    }
                ]
            },
        )
    )
    ls = import_remote_trace("langsmith", project="support", transport=ls_transport)
    assert ls["provider"] == "langsmith" and "get_policy" in ls["yaml_content"]

    px_transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json={
                "data": [
                    {
                        "context": {"span_id": "sp1"},
                        "span_kind": "TOOL",
                        "name": "check_inventory",
                        "attributes": {"tool.name": "check_inventory", "latency_ms": 20.0},
                    }
                ]
            },
        )
    )
    px = import_remote_trace("phoenix", project="default", transport=px_transport)
    assert px["provider"] == "phoenix" and "check_inventory" in px["yaml_content"]

    with pytest.raises(ConfigError, match="Unknown trace provider"):
        import_remote_trace("unknown")
