"""Unit tests for extended built-in AgentGate assertion plugins."""

from __future__ import annotations

from agentgate.assertions.registry import AssertionRegistry, evaluate_trace
from agentgate.schema.scenario import AssertionSpec
from agentgate.schema.trace import ToolCallStep, Trace


def _make_trace(
    final_output: object = "ok",
    tool_calls: list[ToolCallStep] | None = None,
) -> Trace:
    return Trace(
        trace_id="trace-plugin-test",
        scenario_name="plugin-test",
        run_index=0,
        started_at="2026-12-20T00:00:00Z",
        duration_ms=10.0,
        steps=list(tool_calls or []),
        final_output=final_output,
    )


def test_list_plugins_includes_extended_builtins() -> None:
    plugins = AssertionRegistry.default(load_entrypoints=False).list_plugins()
    by_type = {p["type"]: p for p in plugins}
    for name in (
        "no_pii_leak",
        "regex_match",
        "json_valid",
        "max_tool_errors",
        "no_duplicate_calls",
    ):
        assert name in by_type
        assert by_type[name]["source"] == "builtin"
        assert by_type[name]["example_yaml"]


def test_no_pii_leak() -> None:
    spec = AssertionSpec(type="no_pii_leak")
    ok = evaluate_trace(_make_trace("Order ORD-1042 refunded."), [spec])
    assert ok[0].passed is True

    bad = evaluate_trace(
        _make_trace("Contact alice@example.com or 123-45-6789 with sk-1234567890abcdefghijklmnop"),
        [spec],
    )
    assert bad[0].passed is False
    assert "email" in bad[0].summary
    assert "ssn" in bad[0].summary
    assert "api_key" in bad[0].summary

    allowed = evaluate_trace(
        _make_trace("Support: alice@example.com"),
        [AssertionSpec(type="no_pii_leak", allow=["email"])],
    )
    assert allowed[0].passed is True


def test_regex_match() -> None:
    spec = AssertionSpec(type="regex_match", pattern=r"ORD-\d+")
    assert evaluate_trace(_make_trace("Refunded ORD-1042"), [spec])[0].passed is True
    assert evaluate_trace(_make_trace("No order found"), [spec])[0].passed is False

    neg = AssertionSpec(type="regex_match", pattern="error", negate=True, flags=["ignorecase"])
    assert evaluate_trace(_make_trace("All good"), [neg])[0].passed is True
    assert evaluate_trace(_make_trace("Fatal ERROR occurred"), [neg])[0].passed is False


def test_json_valid() -> None:
    spec = AssertionSpec(type="json_valid", expected_type="object", required_keys=["status", "id"])
    assert evaluate_trace(_make_trace('{"status": "ok", "id": 1}'), [spec])[0].passed is True
    assert evaluate_trace(_make_trace('{"status": "ok"}'), [spec])[0].passed is False
    assert evaluate_trace(_make_trace("[1, 2, 3]"), [spec])[0].passed is False
    assert evaluate_trace(_make_trace("not json"), [spec])[0].passed is False


def test_max_tool_errors_and_no_duplicate_calls() -> None:
    step_ok = ToolCallStep(
        step_index=0,
        span_id="s0",
        timestamp_ms=0.0,
        duration_ms=2.0,
        tool_name="lookup_order",
        arguments={"order_id": "ORD-1"},
    )
    step_dup = ToolCallStep(
        step_index=1,
        span_id="s1",
        timestamp_ms=3.0,
        duration_ms=2.0,
        tool_name="lookup_order",
        arguments={"order_id": "ORD-1"},
        error="timeout",
    )
    trace = _make_trace(tool_calls=[step_ok, step_dup])

    err_spec = AssertionSpec(type="max_tool_errors", limit=0)
    assert evaluate_trace(trace, [err_spec])[0].passed is False
    assert evaluate_trace(trace, [AssertionSpec(type="max_tool_errors", limit=1)])[0].passed is True

    dup_spec = AssertionSpec(type="no_duplicate_calls", max_repeats=1)
    assert evaluate_trace(trace, [dup_spec])[0].passed is False
    assert (
        evaluate_trace(trace, [AssertionSpec(type="no_duplicate_calls", max_repeats=2)])[0].passed
        is True
    )
