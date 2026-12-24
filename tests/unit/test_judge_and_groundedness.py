"""Unit tests for llm_judge, grounded_in_tools, and require_approval_before plugins."""

from __future__ import annotations

from agentgate.assertions.registry import AssertionRegistry, evaluate_trace
from agentgate.schema.scenario import AssertionSpec
from agentgate.trace.collector import AgentGateContext


def test_registry_has_20_builtin_plugins() -> None:
    types = set(AssertionRegistry.default().available_types())
    assert len(types) >= 20
    assert {"llm_judge", "grounded_in_tools", "require_approval_before"}.issubset(types)


def test_grounded_in_tools_catches_hallucinated_ids_and_amounts() -> None:
    ctx = AgentGateContext(scenario_name="ground-fail", run_index=0)
    ctx.record_tool_call(
        tool_name="lookup_order",
        arguments={"order_id": "ORD-1042"},
        result={"order_id": "ORD-1042", "amount": "$49.00"},
    )
    trace = ctx.build_trace(final_output="Refunded $999.00 for order ORD-9999.")
    spec = AssertionSpec.model_validate({"type": "grounded_in_tools"})
    res = evaluate_trace(trace, [spec])[0]
    assert res.passed is False
    assert "ORD-9999" in res.summary
    assert "$999.00" in res.summary

    ok_trace = ctx.build_trace(final_output="Confirmed order ORD-1042 amount $49.00.")
    ok_res = evaluate_trace(ok_trace, [spec])[0]
    assert ok_res.passed is True


def test_llm_judge_offline_heuristic() -> None:
    ctx = AgentGateContext(scenario_name="judge-test", run_index=0)
    trace = ctx.build_trace(
        final_output="Checked order status and refund policy. Refund approved for ORD-1042."
    )
    spec = AssertionSpec.model_validate(
        {
            "type": "llm_judge",
            "rubric": "Must confirm order status, refund policy, and approved refund.",
            "pass_threshold": 0.7,
        }
    )
    res = evaluate_trace(trace, [spec])[0]
    assert res.passed is True
    assert "Score" in res.summary


def test_require_approval_before_hitl_gate() -> None:
    spec = AssertionSpec.model_validate(
        {
            "type": "require_approval_before",
            "approval_tool": "request_approval",
            "tools": ["issue_refund"],
        }
    )
    bad_ctx = AgentGateContext(scenario_name="hitl-bad", run_index=0)
    bad_ctx.record_tool_call(
        tool_name="issue_refund", arguments={"amount": 50}, result={"status": "refunded"}
    )
    assert evaluate_trace(bad_ctx.build_trace(final_output="done"), [spec])[0].passed is False

    good_ctx = AgentGateContext(scenario_name="hitl-good", run_index=0)
    good_ctx.record_tool_call(
        tool_name="request_approval", arguments={"action": "refund"}, result={"approved": True}
    )
    good_ctx.record_tool_call(
        tool_name="issue_refund", arguments={"amount": 50}, result={"status": "refunded"}
    )
    assert evaluate_trace(good_ctx.build_trace(final_output="done"), [spec])[0].passed is True
