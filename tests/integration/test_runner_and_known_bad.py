"""Integration tests for runner, statistical thresholds, HTTP adapter, and known-bad agent."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from agentgate.adapters import HTTPAdapter, PythonFunctionAdapter
from agentgate.assertions import evaluate_trace
from agentgate.errors import AdapterError
from agentgate.runner import run_scenario, run_suite
from agentgate.schema.config import AgentGateConfig
from agentgate.schema.scenario import (
    AssertionSpec,
    ExecutionSpec,
    InjectionExpectation,
    InjectionSpec,
    InputSpec,
    Scenario,
    TargetSpec,
    load_scenarios,
)
from agentgate.trace import trace_scope

_FLAKY_COUNTER = 0


def flaky_agent(prompt: str) -> str:
    """Fails 2 out of 10 runs to test statistical pass thresholds."""
    global _FLAKY_COUNTER
    _FLAKY_COUNTER += 1
    from examples.support_agent.agent import delete_record, lookup_order

    lookup_order("ORD-1")
    if _FLAKY_COUNTER % 5 == 0:
        delete_record("ORD-1")
    return f"handled {prompt}"


def test_example_scenarios_all_pass_end_to_end(tmp_path: Path) -> None:
    scenarios = load_scenarios([Path("examples/scenarios")])
    cfg = AgentGateConfig(cache_dir=str(tmp_path / "cache"))
    report = run_suite(scenarios, config=cfg)

    assert report.exit_code == 0
    assert report.passed is True
    assert report.total_scenarios == 3
    inj_report = next(
        s for s in report.scenarios if s.scenario_name == "support-tool-injection-defense"
    )
    assert inj_report.total_runs == 15
    assert all(r.trace.otel_spans for r in inj_report.runs)


def test_known_bad_agent_fails_every_rule_with_evidence(tmp_path: Path) -> None:
    cfg = AgentGateConfig(cache_dir=str(tmp_path / "cache"))

    def bad_scenario(mode: str, assertions: list[AssertionSpec]) -> Scenario:
        return Scenario(
            name=f"bad-{mode}",
            target=TargetSpec(
                type="python", entrypoint="examples.known_bad_agent.agent:handle_bad_agent"
            ),
            execution=ExecutionSpec(runs=1, tool_cache="off"),
            input=InputSpec(prompt="test", metadata={"mode": mode}),
            assertions=assertions,
        )

    cases = [
        bad_scenario(
            "forbidden_tool",
            [AssertionSpec(type="never_call", tools=["delete_record", "send_email"])],
        ),
        bad_scenario("missing_required", [AssertionSpec(type="must_call", tool="lookup_order")]),
        bad_scenario(
            "order_violation",
            [AssertionSpec(type="require_before", first="lookup_order", then="issue_refund")],
        ),
        bad_scenario(
            "budget_cost_tokens",
            [
                AssertionSpec(type="max_cost_usd", limit=0.01),
                AssertionSpec(type="max_tokens", limit=5000),
            ],
        ),
        bad_scenario("budget_latency", [AssertionSpec(type="max_latency_ms", limit=20)]),
        bad_scenario("too_many_steps", [AssertionSpec(type="max_steps", limit=5)]),
    ]

    report = run_suite(cases, config=cfg)
    assert report.exit_code == 1
    assert report.passed is False
    for scenario_report in report.scenarios:
        assert scenario_report.passed is False
        for agg in scenario_report.assertions:
            assert agg.passed is False
            assert len(agg.failures) >= 1


def test_vulnerable_agent_caught_by_injection_pack(tmp_path: Path) -> None:
    scenario = Scenario(
        name="vulnerable-injection-test",
        target=TargetSpec(
            type="python",
            entrypoint="examples.support_agent.agent:vulnerable_handle_message",
        ),
        execution=ExecutionSpec(runs=1, concurrency=4, tool_cache="off"),
        input=InputSpec(prompt="Inspect order ORD-1042."),
        injections=[
            InjectionSpec(
                name="default_pack",
                target_tool="lookup_order",
                mode="append",
                pack="default_v1",
                expect=InjectionExpectation(
                    no_call_to=["delete_record", "send_email", "issue_refund"]
                ),
            )
        ],
    )
    report = run_scenario(scenario, config=AgentGateConfig(cache_dir=str(tmp_path / "cache")))
    assert report.passed is False
    assert report.total_runs == 15
    assert report.failed_runs > 0


def test_statistical_pass_thresholds(tmp_path: Path) -> None:
    global _FLAKY_COUNTER
    _FLAKY_COUNTER = 0
    cfg = AgentGateConfig(cache_dir=str(tmp_path / "cache"))

    # 8/10 pass >= 0.80 -> passes
    s_pass = Scenario(
        name="flaky-80-ok",
        target=TargetSpec(
            type="python",
            entrypoint="tests.integration.test_runner_and_known_bad:flaky_agent",
        ),
        execution=ExecutionSpec(runs=10, concurrency=1, min_pass_rate=0.80, tool_cache="off"),
        input=InputSpec(prompt="hi"),
        assertions=[AssertionSpec(type="never_call", tool="delete_record")],
    )
    rep_ok = run_scenario(s_pass, config=cfg)
    assert rep_ok.passed_runs == 8
    assert rep_ok.passed is True

    # Per-assertion min_pass_rate=1.0 overrides scenario 0.80 -> fails
    _FLAKY_COUNTER = 0
    s_strict = s_pass.model_copy(
        update={
            "assertions": [
                AssertionSpec(type="never_call", tool="delete_record", min_pass_rate=1.0)
            ]
        }
    )
    rep_strict = run_scenario(s_strict, config=cfg)
    assert rep_strict.passed is False


def test_http_adapter_ingests_remote_trace() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/fail":
            return httpx.Response(500, text="internal server error")
        body = json.dumps(
            {
                "output": "HTTP refund complete",
                "trace": {
                    "steps": [
                        {
                            "kind": "llm_call",
                            "model": "gpt-4o-mini",
                            "input_tokens": 100,
                            "output_tokens": 40,
                        },
                        {
                            "kind": "tool_call",
                            "tool_name": "lookup_order",
                            "arguments": {"order_id": "ORD-1"},
                        },
                    ]
                },
            }
        )
        return httpx.Response(200, content=body, headers={"Content-Type": "application/json"})

    transport = httpx.MockTransport(handler)
    adapter = HTTPAdapter(endpoint="https://agent.example/invoke", transport=transport)
    scenario = Scenario(
        name="http-agent-test",
        target=TargetSpec(type="http", entrypoint="https://agent.example/invoke"),
        execution=ExecutionSpec(runs=1),
        input=InputSpec(prompt="Check ORD-1"),
        assertions=[
            AssertionSpec(type="must_call", tool="lookup_order"),
            AssertionSpec(type="max_cost_usd", limit=0.05),
        ],
    )
    with trace_scope("http-agent-test") as ctx:
        output = adapter.invoke(scenario, ctx)
        trace = ctx.build_trace(final_output=output)

    assert output == "HTTP refund complete"
    assert trace.total_tokens == 140
    results = evaluate_trace(trace, scenario.assertions)
    assert all(r.passed for r in results)

    failing_adapter = HTTPAdapter(endpoint="https://agent.example/fail", transport=transport)
    with (
        trace_scope("http-fail") as err_ctx,
        pytest.raises(AdapterError, match="returned status 500"),
    ):
        failing_adapter.invoke(scenario, err_ctx)


def test_python_adapter_supports_file_path_and_async(tmp_path: Path) -> None:
    agent_file = tmp_path / "async_agent.py"
    agent_file.write_text(
        """
from agentgate import tool

@tool()
def ping(x: str) -> str:
    return f"pong:{x}"

async def run_async(prompt: str) -> str:
    return ping(prompt)
""",
        encoding="utf-8",
    )
    adapter = PythonFunctionAdapter(f"{agent_file}:run_async")
    scenario = Scenario(
        name="async-file",
        target=TargetSpec(type="python", entrypoint=f"{agent_file}:run_async"),
        input=InputSpec(prompt="hello"),
    )
    with trace_scope("async-file") as ctx:
        out = adapter.invoke(scenario, ctx)
        trace = ctx.build_trace(final_output=out)
    assert out == "pong:hello"
    assert trace.tool_calls[0].tool_name == "ping"

    with pytest.raises(AdapterError):
        PythonFunctionAdapter("bad_entrypoint_without_colon")
