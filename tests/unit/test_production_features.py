"""Unit and integration tests for production hardening features."""

from __future__ import annotations

import json
import time
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from agentgate import (
    record_sdk_response,
    tool,
    trace_scope,
    wrap_anthropic,
    wrap_openai,
)
from agentgate.errors import ConfigError
from agentgate.runner import RunHistoryStore, run_scenario, run_suite
from agentgate.schema.config import AgentGateConfig
from agentgate.schema.scenario import (
    AssertionSpec,
    ExecutionSpec,
    InputSpec,
    Scenario,
    TargetSpec,
)
from agentgate.trace.otel import build_otlp_payload, export_otlp_spans
from agentgate.trace.redaction import REDACTED_PLACEHOLDER, redact_text, redact_value


def slow_hanging_agent(prompt: str) -> str:
    """Sleeps longer than scenario timeout_seconds to verify timeout enforcement."""
    time.sleep(0.4)
    return prompt


def test_secret_redaction_in_text_and_traces() -> None:
    raw = "Authorization: Bearer abcdef1234567890XYZ and key sk-proj-supersecretkey123456"
    scrubbed = redact_text(raw)
    assert "abcdef1234567890XYZ" not in scrubbed
    assert "sk-proj-supersecretkey123456" not in scrubbed
    assert scrubbed.count(REDACTED_PLACEHOLDER) >= 2

    nested = redact_value(
        {
            "api_key": "raw-secret",
            "nested": {"password": "hunter2", "safe": "ok"},
            "token_str": "ghp_1234567890abcdefghij1234",
        }
    )
    assert nested["api_key"] == REDACTED_PLACEHOLDER
    assert nested["nested"]["password"] == REDACTED_PLACEHOLDER
    assert nested["nested"]["safe"] == "ok"
    assert nested["token_str"] == REDACTED_PLACEHOLDER

    @tool()
    def call_ext(api_key: str, query: str) -> dict[str, str]:
        return {"token": api_key, "result": f"echo:{query}"}

    with trace_scope("redact-scope", redact_secrets=True) as ctx:
        call_ext("sk-test-secret1234567890", "order-1")
        trace = ctx.build_trace(final_output={"authorization": "Bearer xyz1234567890abcdef"})

    step = trace.tool_calls[0]
    assert step.arguments["api_key"] == REDACTED_PLACEHOLDER
    assert step.arguments["query"] == "order-1"
    assert "sk-test-secret" not in (step.result_preview or "")
    assert trace.final_output["authorization"] == REDACTED_PLACEHOLDER


def test_sdk_wrappers_openai_anthropic_and_gemini() -> None:
    class FakeCompletions:
        def create(self, **kwargs: object) -> object:
            return SimpleNamespace(
                model="gpt-4o-mini",
                usage=SimpleNamespace(
                    prompt_tokens=150,
                    completion_tokens=50,
                    prompt_tokens_details=SimpleNamespace(cached_tokens=50),
                ),
                choices=[SimpleNamespace(finish_reason="stop")],
            )

    class FakeAnthropicMessages:
        def create(self, **kwargs: object) -> object:
            return SimpleNamespace(
                model="claude-3-5-sonnet",
                usage=SimpleNamespace(
                    input_tokens=200,
                    output_tokens=100,
                    cache_read_input_tokens=40,
                ),
                stop_reason="end_turn",
            )

    openai_client = wrap_openai(
        SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))
    )
    anthropic_client = wrap_anthropic(SimpleNamespace(messages=FakeAnthropicMessages()))
    gemini_resp = SimpleNamespace(
        model_version="gemini-2.5-flash",
        usage_metadata=SimpleNamespace(
            prompt_token_count=300,
            candidates_token_count=80,
            cached_content_token_count=0,
        ),
    )

    with trace_scope("sdk-wrappers") as ctx:
        openai_client.chat.completions.create(model="gpt-4o-mini")
        anthropic_client.messages.create(model="claude-3-5-sonnet")
        record_sdk_response(gemini_resp, provider="google")
        trace = ctx.build_trace()

    assert len(trace.llm_calls) == 3
    assert trace.llm_calls[0].provider == "openai"
    assert trace.llm_calls[0].usage.cached_tokens == 50
    assert trace.llm_calls[1].provider == "anthropic"
    assert trace.llm_calls[1].finish_reason == "end_turn"
    assert trace.llm_calls[2].model == "gemini-2.5-flash"
    assert trace.total_cost_usd > 0


def test_otlp_payload_and_export_with_mock_transport() -> None:
    spans = [
        {
            "name": "agentgate.scenario",
            "trace_id": "0" * 32,
            "span_id": "1" * 16,
            "parent_span_id": None,
            "start_time_ns": 1000,
            "end_time_ns": 2000,
            "attributes": {"agentgate.run_index": 0, "agentgate.cost_usd": 0.001},
            "status": "OK",
        }
    ]
    payload = build_otlp_payload(spans, service_name="my-agent")
    assert payload["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["name"] == "agentgate.scenario"

    captured_urls: list[str] = []

    def ok_handler(request: httpx.Request) -> httpx.Response:
        captured_urls.append(str(request.url))
        body = json.loads(request.content.decode("utf-8"))
        assert "resourceSpans" in body
        return httpx.Response(200, json={"partialSuccess": {}})

    assert (
        export_otlp_spans(
            spans,
            "http://collector.local:4318",
            transport=httpx.MockTransport(ok_handler),
        )
        is True
    )
    assert captured_urls == ["http://collector.local:4318/v1/traces"]

    def err_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="unavailable")

    assert (
        export_otlp_spans(
            spans,
            "http://collector.local:4318/v1/traces",
            transport=httpx.MockTransport(err_handler),
        )
        is False
    )


def test_run_history_store_save_list_load_and_prune(tmp_path: Path) -> None:
    store = RunHistoryStore(tmp_path / "history", max_entries=2)
    scenario = Scenario(
        name="hist-check",
        target=TargetSpec(type="python", entrypoint="examples.support_agent.agent:handle_message"),
        execution=ExecutionSpec(runs=1, tool_cache="off"),
        input=InputSpec(prompt="Check ORD-1042"),
        assertions=[AssertionSpec(type="must_call", tool="lookup_order")],
    )
    cfg = AgentGateConfig(cache_dir=str(tmp_path / "cache"))
    rep = run_suite([scenario], config=cfg)

    saved_ids = [store.save_run(rep)["run_id"] for _ in range(3)]
    listed = store.list_runs()
    assert len(listed) == 2
    loaded = store.load_run(saved_ids[-1])
    assert loaded.scenarios[0].scenario_name == "hist-check"

    with pytest.raises(ConfigError, match="Invalid run_id"):
        store.load_run("../evil")


def test_execution_timeout_enforced(tmp_path: Path) -> None:
    scenario = Scenario(
        name="timeout-test",
        target=TargetSpec(
            type="python",
            entrypoint="tests.unit.test_production_features:slow_hanging_agent",
        ),
        execution=ExecutionSpec(runs=1, timeout_seconds=0.05, tool_cache="off"),
        input=InputSpec(prompt="hello"),
    )
    rep = run_scenario(scenario, config=AgentGateConfig(cache_dir=str(tmp_path / "cache")))
    assert rep.passed is False
    assert rep.failed_runs == 1
    assert "TimeoutError" in (rep.runs[0].trace.error or "")
