"""Budget assertions: max_cost_usd, max_steps, max_latency(_ms), and max_tokens."""

from __future__ import annotations

from agentgate.assertions.base import spec_extra
from agentgate.errors import ConfigError
from agentgate.schema.scenario import AssertionSpec
from agentgate.schema.trace import AssertionResult, EvidenceItem, Trace


def _read_numeric_limit(spec: AssertionSpec, *, positive_only: bool = True) -> float:
    raw = spec_extra(spec, "limit")
    if raw is None:
        raw = spec_extra(spec, "max")
    if raw is None or isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ConfigError(f"Assertion '{spec.type}' requires numeric field 'limit'")
    val = float(raw)
    if positive_only and val <= 0:
        raise ConfigError(f"Assertion '{spec.type}' field 'limit' must be > 0")
    if val < 0:
        raise ConfigError(f"Assertion '{spec.type}' field 'limit' must be >= 0")
    return val


class MaxCostUsdAssertion:
    """Enforce a maximum total LLM cost per trace in USD."""

    assertion_type = "max_cost_usd"

    def validate(self, spec: AssertionSpec) -> None:
        _read_numeric_limit(spec, positive_only=False)

    def label(self, spec: AssertionSpec) -> str:
        if spec.label:
            return spec.label
        limit = _read_numeric_limit(spec, positive_only=False)
        return f"max_cost_usd <= ${limit:.4f}"

    def evaluate(self, trace: Trace, spec: AssertionSpec) -> AssertionResult:
        limit = _read_numeric_limit(spec, positive_only=False)
        actual = trace.total_cost_usd
        if actual <= limit:
            return AssertionResult(
                passed=True,
                assertion_type=self.assertion_type,
                assertion_label=self.label(spec),
                summary=f"Cost ${actual:.6f} <= ${limit:.6f}",
            )

        top_llm = max(trace.llm_calls, key=lambda c: c.cost_usd, default=None)
        evidence = [
            EvidenceItem(
                run_index=trace.run_index,
                step_index=top_llm.step_index if top_llm else None,
                span_id=top_llm.span_id if top_llm else None,
                metric_name="total_cost_usd",
                actual=actual,
                expected=f"<= {limit}",
                trace_excerpt=trace.excerpt(top_llm.step_index if top_llm else None),
            )
        ]
        return AssertionResult(
            passed=False,
            assertion_type=self.assertion_type,
            assertion_label=self.label(spec),
            summary=f"Cost ${actual:.6f} exceeded budget ${limit:.6f}",
            evidence=evidence,
        )


class MaxStepsAssertion:
    """Enforce a maximum total step count (LLM + tool steps) per trace."""

    assertion_type = "max_steps"

    def validate(self, spec: AssertionSpec) -> None:
        raw = spec_extra(spec, "limit")
        if raw is None:
            raw = spec_extra(spec, "max")
        if isinstance(raw, bool) or not isinstance(raw, int) or raw < 1:
            raise ConfigError("Assertion 'max_steps' requires integer 'limit' >= 1")

    def label(self, spec: AssertionSpec) -> str:
        if spec.label:
            return spec.label
        limit = int(_read_numeric_limit(spec))
        return f"max_steps <= {limit}"

    def evaluate(self, trace: Trace, spec: AssertionSpec) -> AssertionResult:
        limit = int(_read_numeric_limit(spec))
        actual = trace.step_count
        if actual <= limit:
            return AssertionResult(
                passed=True,
                assertion_type=self.assertion_type,
                assertion_label=self.label(spec),
                summary=f"Steps {actual} <= {limit}",
            )

        overflow_step = trace.steps[limit]
        evidence = [
            EvidenceItem(
                run_index=trace.run_index,
                step_index=overflow_step.step_index,
                span_id=overflow_step.span_id,
                metric_name="step_count",
                actual=actual,
                expected=f"<= {limit}",
                trace_excerpt=trace.excerpt(overflow_step.step_index),
            )
        ]
        return AssertionResult(
            passed=False,
            assertion_type=self.assertion_type,
            assertion_label=self.label(spec),
            summary=f"Executed {actual} steps (limit {limit})",
            evidence=evidence,
        )


class MaxLatencyMsAssertion:
    """Enforce a maximum end-to-end trace duration in milliseconds."""

    def __init__(self, assertion_type: str = "max_latency_ms") -> None:
        self.assertion_type = assertion_type

    def _limit_ms(self, spec: AssertionSpec) -> float:
        ms = spec_extra(spec, "limit")
        if ms is None:
            ms = spec_extra(spec, "limit_ms")
        if ms is None:
            sec = spec_extra(spec, "limit_seconds")
            if sec is None:
                sec = spec_extra(spec, "seconds")
            if sec is not None and not isinstance(sec, bool) and isinstance(sec, (int, float)):
                ms = float(sec) * 1000.0
        if ms is None or isinstance(ms, bool) or not isinstance(ms, (int, float)) or float(ms) <= 0:
            raise ConfigError(
                f"Assertion '{self.assertion_type}' requires positive "
                "'limit' (ms) or 'limit_seconds'"
            )
        return float(ms)

    def validate(self, spec: AssertionSpec) -> None:
        self._limit_ms(spec)

    def label(self, spec: AssertionSpec) -> str:
        if spec.label:
            return spec.label
        limit = self._limit_ms(spec)
        return f"{self.assertion_type} <= {limit:.0f}ms"

    def evaluate(self, trace: Trace, spec: AssertionSpec) -> AssertionResult:
        limit = self._limit_ms(spec)
        actual = trace.duration_ms
        if actual <= limit:
            return AssertionResult(
                passed=True,
                assertion_type=self.assertion_type,
                assertion_label=self.label(spec),
                summary=f"Latency {actual:.1f}ms <= {limit:.1f}ms",
            )

        slowest = max(trace.steps, key=lambda s: s.duration_ms, default=None)
        evidence = [
            EvidenceItem(
                run_index=trace.run_index,
                step_index=slowest.step_index if slowest else None,
                span_id=slowest.span_id if slowest else None,
                metric_name="duration_ms",
                actual=round(actual, 2),
                expected=f"<= {limit}",
                trace_excerpt=trace.excerpt(slowest.step_index if slowest else None),
            )
        ]
        return AssertionResult(
            passed=False,
            assertion_type=self.assertion_type,
            assertion_label=self.label(spec),
            summary=f"Latency {actual:.1f}ms exceeded limit {limit:.1f}ms",
            evidence=evidence,
        )


class MaxTokensAssertion:
    """Enforce a maximum total, input, or output token budget per trace."""

    assertion_type = "max_tokens"

    def validate(self, spec: AssertionSpec) -> None:
        raw = spec_extra(spec, "limit")
        if raw is None:
            raw = spec_extra(spec, "max")
        if isinstance(raw, bool) or not isinstance(raw, int) or raw < 1:
            raise ConfigError("Assertion 'max_tokens' requires integer 'limit' >= 1")
        kind = spec_extra(spec, "kind", "total")
        if kind not in ("total", "input", "output"):
            raise ConfigError("Assertion 'max_tokens' field 'kind' must be total|input|output")

    def label(self, spec: AssertionSpec) -> str:
        if spec.label:
            return spec.label
        limit = int(_read_numeric_limit(spec))
        kind = str(spec_extra(spec, "kind", "total"))
        prefix = "" if kind == "total" else f"{kind}_"
        return f"max_{prefix}tokens <= {limit}"

    def evaluate(self, trace: Trace, spec: AssertionSpec) -> AssertionResult:
        limit = int(_read_numeric_limit(spec))
        kind = str(spec_extra(spec, "kind", "total"))
        if kind == "input":
            actual = trace.total_input_tokens
        elif kind == "output":
            actual = trace.total_output_tokens
        else:
            actual = trace.total_tokens

        if actual <= limit:
            return AssertionResult(
                passed=True,
                assertion_type=self.assertion_type,
                assertion_label=self.label(spec),
                summary=f"Tokens ({kind}) {actual} <= {limit}",
            )

        heaviest = max(trace.llm_calls, key=lambda c: c.usage.total_tokens, default=None)
        evidence = [
            EvidenceItem(
                run_index=trace.run_index,
                step_index=heaviest.step_index if heaviest else None,
                span_id=heaviest.span_id if heaviest else None,
                metric_name=f"{kind}_tokens",
                actual=actual,
                expected=f"<= {limit}",
                trace_excerpt=trace.excerpt(heaviest.step_index if heaviest else None),
            )
        ]
        return AssertionResult(
            passed=False,
            assertion_type=self.assertion_type,
            assertion_label=self.label(spec),
            summary=f"Tokens ({kind}) {actual} exceeded limit {limit}",
            evidence=evidence,
        )
