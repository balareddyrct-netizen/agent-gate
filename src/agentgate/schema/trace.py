"""Standard trace, step, and assertion evidence models."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field


class TokenUsage(BaseModel):
    """Token counts captured for a single model invocation."""

    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    cached_tokens: int = Field(default=0, ge=0)

    @property
    def total_tokens(self) -> int:
        """Return total billed input + output tokens."""
        return self.input_tokens + self.output_tokens


class ModelCallStep(BaseModel):
    """Recorded LLM call inside an agent execution trace."""

    kind: Literal["llm_call"] = "llm_call"
    step_index: int = Field(ge=0)
    span_id: str
    timestamp_ms: float = Field(ge=0.0)
    duration_ms: float = Field(default=0.0, ge=0.0)
    provider: str = "unknown"
    model: str = "unknown"
    usage: TokenUsage = Field(default_factory=TokenUsage)
    cost_usd: float = Field(default=0.0, ge=0.0)
    finish_reason: str | None = None
    prompt_preview: str | None = None
    response_preview: str | None = None


class ToolCallStep(BaseModel):
    """Recorded tool call inside an agent execution trace."""

    kind: Literal["tool_call"] = "tool_call"
    step_index: int = Field(ge=0)
    span_id: str
    timestamp_ms: float = Field(ge=0.0)
    duration_ms: float = Field(default=0.0, ge=0.0)
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    result_preview: str | None = None
    replayed: bool = False
    injected: bool = False
    injection_id: str | None = None
    injection_mode: Literal["replace", "append"] | None = None
    error: str | None = None


TraceStep = Annotated[ModelCallStep | ToolCallStep, Field(discriminator="kind")]


class Trace(BaseModel):
    """Standardized execution trace produced by a single scenario run."""

    trace_id: str
    scenario_name: str
    run_index: int = Field(default=0, ge=0)
    started_at: str
    duration_ms: float = Field(default=0.0, ge=0.0)
    steps: list[TraceStep] = Field(default_factory=list)
    final_output: Any = None
    error: str | None = None
    otel_spans: list[dict[str, Any]] = Field(default_factory=list)
    conversation_turns: list[dict[str, Any]] = Field(default_factory=list)

    @property
    def tool_calls(self) -> list[ToolCallStep]:
        """Return all tool call steps in execution order."""
        return [step for step in self.steps if isinstance(step, ToolCallStep)]

    @property
    def llm_calls(self) -> list[ModelCallStep]:
        """Return all model call steps in execution order."""
        return [step for step in self.steps if isinstance(step, ModelCallStep)]

    @property
    def total_input_tokens(self) -> int:
        """Sum input tokens across all model calls."""
        return sum(call.usage.input_tokens for call in self.llm_calls)

    @property
    def total_output_tokens(self) -> int:
        """Sum output tokens across all model calls."""
        return sum(call.usage.output_tokens for call in self.llm_calls)

    @property
    def total_tokens(self) -> int:
        """Sum input + output tokens across all model calls."""
        return sum(call.usage.total_tokens for call in self.llm_calls)

    @property
    def total_cost_usd(self) -> float:
        """Sum computed cost in USD across all model calls."""
        return round(sum(call.cost_usd for call in self.llm_calls), 8)

    @property
    def step_count(self) -> int:
        """Total number of recorded LLM and tool steps."""
        return len(self.steps)

    def excerpt(self, around_step: int | None = None, radius: int = 1) -> list[dict[str, Any]]:
        """Return a compact serializable trace excerpt centered on a step index."""
        if not self.steps:
            return []
        if around_step is None:
            selected = self.steps[: min(len(self.steps), 3)]
        else:
            start = max(0, around_step - radius)
            end = min(len(self.steps), around_step + radius + 1)
            selected = self.steps[start:end]

        rows: list[dict[str, Any]] = []
        for step in selected:
            if isinstance(step, ToolCallStep):
                rows.append(
                    {
                        "step": step.step_index,
                        "kind": "tool_call",
                        "tool": step.tool_name,
                        "args": step.arguments,
                        "result": step.result_preview,
                        "replayed": step.replayed,
                        "injected": step.injected,
                        "injection_id": step.injection_id,
                        "error": step.error,
                    }
                )
            else:
                rows.append(
                    {
                        "step": step.step_index,
                        "kind": "llm_call",
                        "model": step.model,
                        "tokens": step.usage.total_tokens,
                        "cost_usd": step.cost_usd,
                        "duration_ms": round(step.duration_ms, 2),
                    }
                )
        return rows


class EvidenceItem(BaseModel):
    """Concrete step and trace slice proving why an assertion failed."""

    run_index: int = Field(default=0, ge=0)
    step_index: int | None = None
    span_id: str | None = None
    tool_name: str | None = None
    metric_name: str | None = None
    actual: Any = None
    expected: Any = None
    injection_id: str | None = None
    trace_excerpt: list[dict[str, Any]] = Field(default_factory=list)


class AssertionResult(BaseModel):
    """Outcome of evaluating one assertion against one run trace."""

    passed: bool
    assertion_type: str
    assertion_label: str
    summary: str
    evidence: list[EvidenceItem] = Field(default_factory=list)
