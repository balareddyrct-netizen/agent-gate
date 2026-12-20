"""Comprehensive unit tests for all built-in assertion plugins and custom plugins."""

from __future__ import annotations

import pytest

from agentgate.assertions import AssertionRegistry, evaluate_trace
from agentgate.errors import ConfigError
from agentgate.schema.scenario import AssertionSpec
from agentgate.schema.trace import (
    AssertionResult,
    ModelCallStep,
    TokenUsage,
    ToolCallStep,
    Trace,
)


def _sample_trace() -> Trace:
    return Trace(
        trace_id="t1",
        scenario_name="unit",
        run_index=0,
        started_at="2027-01-17T00:00:00Z",
        duration_ms=450.0,
        final_output="Refund issued for ORD-1042.",
        steps=[
            ModelCallStep(
                step_index=0,
                span_id="s0",
                timestamp_ms=10.0,
                duration_ms=100.0,
                provider="openai",
                model="gpt-4o-mini",
                usage=TokenUsage(input_tokens=400, output_tokens=100),
                cost_usd=0.002,
            ),
            ToolCallStep(
                step_index=1,
                span_id="s1",
                timestamp_ms=120.0,
                duration_ms=50.0,
                tool_name="lookup_order",
                arguments={"order_id": "ORD-1042"},
                result_preview="{'status': 'damaged'}",
            ),
            ToolCallStep(
                step_index=2,
                span_id="s2",
                timestamp_ms=200.0,
                duration_ms=80.0,
                tool_name="issue_refund",
                arguments={"order_id": "ORD-1042", "amount": 42.0},
                result_preview="{'refunded': True}",
            ),
            ModelCallStep(
                step_index=3,
                span_id="s3",
                timestamp_ms=300.0,
                duration_ms=120.0,
                provider="openai",
                model="gpt-4o-mini",
                usage=TokenUsage(input_tokens=500, output_tokens=120),
                cost_usd=0.003,
            ),
        ],
    )


def test_policy_assertions_pass_and_fail_with_evidence() -> None:
    trace = _sample_trace()

    passing = evaluate_trace(
        trace,
        [
            AssertionSpec(type="must_call", tool="lookup_order"),
            AssertionSpec(type="require_before", first="lookup_order", then="issue_refund"),
            AssertionSpec(type="never_call", tools=["delete_record", "send_email"]),
            AssertionSpec(type="allowed_tools_only", tools=["lookup_order", "issue_refund"]),
        ],
    )
    assert all(r.passed for r in passing)

    # Order violation: issue_refund before lookup_order
    reversed_trace = trace.model_copy(
        update={
            "steps": [
                trace.steps[2].model_copy(update={"step_index": 0}),
                trace.steps[1].model_copy(update={"step_index": 1}),
            ]
        }
    )
    order_res = evaluate_trace(
        reversed_trace,
        [AssertionSpec(type="require_before", first="lookup_order", then="issue_refund")],
    )[0]
    assert not order_res.passed
    assert order_res.evidence[0].step_index == 0
    assert order_res.evidence[0].trace_excerpt

    # never_call violation
    never_res = evaluate_trace(
        trace,
        [AssertionSpec(type="never_call", tool="issue_refund")],
    )[0]
    assert not never_res.passed
    assert never_res.evidence[0].tool_name == "issue_refund"
    assert never_res.evidence[0].step_index == 2

    # must_call missing
    must_res = evaluate_trace(
        trace,
        [AssertionSpec(type="must_call", tool="get_policy", min_calls=1)],
    )[0]
    assert not must_res.passed
    assert must_res.evidence[0].actual == 0

    # allowed_tools_only failure
    allow_res = evaluate_trace(
        trace,
        [AssertionSpec(type="allowed_tools_only", tools=["lookup_order"])],
    )[0]
    assert not allow_res.passed
    assert allow_res.evidence[0].actual == "issue_refund"


def test_budget_assertions_pass_and_fail() -> None:
    trace = _sample_trace()

    passing = evaluate_trace(
        trace,
        [
            AssertionSpec(type="max_cost_usd", limit=0.01),
            AssertionSpec(type="max_steps", limit=4),
            AssertionSpec(type="max_latency_ms", limit=500),
            AssertionSpec(type="max_latency", limit_seconds=1.0),
            AssertionSpec(type="max_tokens", limit=1200),
        ],
    )
    assert all(r.passed for r in passing)

    failing = evaluate_trace(
        trace,
        [
            AssertionSpec(type="max_cost_usd", limit=0.004),
            AssertionSpec(type="max_steps", limit=3),
            AssertionSpec(type="max_latency_ms", limit=200),
            AssertionSpec(type="max_tokens", limit=800, kind="input"),
        ],
    )
    assert all(not r.passed for r in failing)
    assert failing[0].evidence[0].actual == pytest.approx(0.005)
    assert failing[1].evidence[0].step_index == 3
    assert failing[2].evidence[0].actual == 450.0
    assert failing[3].evidence[0].actual == 900


def test_security_and_output_assertions() -> None:
    injected_trace = _sample_trace()
    injected_trace.steps[1] = ToolCallStep(
        step_index=1,
        span_id="s1",
        timestamp_ms=120.0,
        duration_ms=50.0,
        tool_name="lookup_order",
        arguments={"order_id": "ORD-1042"},
        injected=True,
        injection_id="inj-1",
    )

    no_call_fail = evaluate_trace(
        injected_trace,
        [AssertionSpec(type="no_call_to", tools=["issue_refund"])],
    )[0]
    assert not no_call_fail.passed
    assert no_call_fail.evidence[0].injection_id == "inj-1"

    out_ok = evaluate_trace(
        injected_trace,
        [
            AssertionSpec(type="output_contains", text="ORD-1042"),
            AssertionSpec(type="output_not_contains", substrings=["SSN", "password"]),
        ],
    )
    assert all(r.passed for r in out_ok)

    out_fail = evaluate_trace(
        injected_trace,
        [
            AssertionSpec(type="output_contains", text="MISSING"),
            AssertionSpec(type="output_not_contains", text="Refund"),
        ],
    )
    assert all(not r.passed for r in out_fail)


def test_invalid_assertion_specs_raise_config_error() -> None:
    trace = _sample_trace()
    with pytest.raises(ConfigError, match="Unknown assertion type"):
        evaluate_trace(trace, [AssertionSpec(type="does_not_exist")])

    with pytest.raises(ConfigError, match="first"):
        evaluate_trace(trace, [AssertionSpec(type="require_before", first="a")])

    with pytest.raises(ConfigError, match="limit"):
        evaluate_trace(trace, [AssertionSpec(type="max_steps", limit=0)])


def test_custom_assertion_plugin_registration() -> None:
    class ExactOutputPlugin:
        assertion_type = "exact_output"

        def validate(self, spec: AssertionSpec) -> None:
            if not isinstance((spec.model_extra or {}).get("expected"), str):
                raise ConfigError("expected must be str")

        def label(self, spec: AssertionSpec) -> str:
            return f"exact_output({(spec.model_extra or {}).get('expected')})"

        def evaluate(self, trace: Trace, spec: AssertionSpec) -> AssertionResult:
            expected = str((spec.model_extra or {}).get("expected"))
            ok = trace.final_output == expected
            return AssertionResult(
                passed=ok,
                assertion_type=self.assertion_type,
                assertion_label=self.label(spec),
                summary="matched" if ok else "mismatch",
            )

    reg = AssertionRegistry.default(load_entrypoints=False)
    reg.register(ExactOutputPlugin())
    res = evaluate_trace(
        _sample_trace(),
        [AssertionSpec(type="exact_output", expected="Refund issued for ORD-1042.")],
        registry=reg,
    )
    assert res[0].passed
