"""Assertion plugin protocol and shared evidence helpers."""

from __future__ import annotations

from typing import Any, Protocol

from agentgate.schema.scenario import AssertionSpec
from agentgate.schema.trace import AssertionResult, EvidenceItem, ToolCallStep, Trace


class AssertionPlugin(Protocol):
    """Plugin interface for evaluating a single trace against an assertion spec."""

    assertion_type: str

    def validate(self, spec: AssertionSpec) -> None:
        """Validate assertion parameters, raising ConfigError on invalid specs."""
        ...

    def label(self, spec: AssertionSpec) -> str:
        """Return a short human-readable label describing this assertion."""
        ...

    def evaluate(self, trace: Trace, spec: AssertionSpec) -> AssertionResult:
        """Evaluate a trace and return pass/fail status with step-level evidence."""
        ...


def spec_extra(spec: AssertionSpec, key: str, default: Any = None) -> Any:
    """Safely read an extra dynamic parameter from an AssertionSpec."""
    extras = spec.model_extra or {}
    return extras.get(key, default)


def args_match(expected: dict[str, Any] | None, actual: dict[str, Any]) -> bool:
    """Return True if all expected key-value pairs match actual tool arguments."""
    if not expected:
        return True
    return all(actual.get(k) == v for k, v in expected.items())


def tool_evidence(
    trace: Trace,
    step: ToolCallStep,
    *,
    expected: Any,
    actual: Any,
    metric_name: str | None = None,
) -> EvidenceItem:
    """Construct an EvidenceItem anchored at a concrete tool call step."""
    return EvidenceItem(
        run_index=trace.run_index,
        step_index=step.step_index,
        span_id=step.span_id,
        tool_name=step.tool_name,
        metric_name=metric_name,
        actual=actual,
        expected=expected,
        injection_id=step.injection_id,
        trace_excerpt=trace.excerpt(step.step_index),
    )
