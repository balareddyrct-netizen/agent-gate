"""Result and aggregation models produced by the AgentGate runner."""

from __future__ import annotations

from pydantic import BaseModel, Field

from agentgate.schema.trace import AssertionResult, EvidenceItem, Trace


class RunOutcome(BaseModel):
    """Result of one executed scenario run (trace + assertion results)."""

    run_index: int = Field(ge=0)
    injection_id: str | None = None
    trace: Trace
    assertion_results: list[AssertionResult] = Field(default_factory=list)
    passed: bool


class AssertionAggregate(BaseModel):
    """Aggregated statistical pass/fail summary for a single assertion across N runs."""

    assertion_type: str
    assertion_label: str
    passed_runs: int = Field(ge=0)
    failed_runs: int = Field(ge=0)
    total_runs: int = Field(ge=1)
    pass_rate: float = Field(ge=0.0, le=1.0)
    failure_rate: float = Field(ge=0.0, le=1.0)
    required_pass_rate: float = Field(ge=0.0, le=1.0)
    ci_low: float = Field(default=0.0, ge=0.0, le=1.0)
    ci_high: float = Field(default=1.0, ge=0.0, le=1.0)
    confidence_level: float = Field(default=0.95, ge=0.5, le=0.999)
    is_flaky: bool = False
    flaky_score: float = Field(default=0.0, ge=0.0, le=1.0)
    passed: bool
    failures: list[EvidenceItem] = Field(default_factory=list)


class ScenarioReport(BaseModel):
    """Aggregated report for all runs of a single scenario."""

    scenario_name: str
    description: str = ""
    total_runs: int = Field(ge=1)
    passed_runs: int = Field(ge=0)
    failed_runs: int = Field(ge=0)
    pass_rate: float = Field(ge=0.0, le=1.0)
    required_pass_rate: float = Field(ge=0.0, le=1.0)
    ci_low: float = Field(default=0.0, ge=0.0, le=1.0)
    ci_high: float = Field(default=1.0, ge=0.0, le=1.0)
    confidence_level: float = Field(default=0.95, ge=0.5, le=0.999)
    is_flaky: bool = False
    flaky_score: float = Field(default=0.0, ge=0.0, le=1.0)
    stability: str = "stable_pass"
    passed: bool
    mean_cost_usd: float = 0.0
    total_cost_usd: float = 0.0
    p50_latency_ms: float = 0.0
    p95_latency_ms: float = 0.0
    mean_tokens: float = 0.0
    assertions: list[AssertionAggregate] = Field(default_factory=list)
    runs: list[RunOutcome] = Field(default_factory=list)


class BaselineDelta(BaseModel):
    """Comparison of current scenario metrics against a stored main-branch baseline."""

    scenario_name: str
    baseline_pass_rate: float
    current_pass_rate: float
    pass_rate_delta: float
    baseline_mean_cost_usd: float
    current_mean_cost_usd: float
    cost_delta_pct: float | None = None
    baseline_p95_latency_ms: float
    current_p95_latency_ms: float
    latency_delta_pct: float | None = None
    regressions: list[str] = Field(default_factory=list)
    passed: bool


class SuiteReport(BaseModel):
    """Top-level report covering all executed scenarios and baseline comparisons."""

    generated_at: str
    agentgate_version: str
    total_scenarios: int = Field(ge=0)
    passed_scenarios: int = Field(ge=0)
    failed_scenarios: int = Field(ge=0)
    total_runs: int = Field(ge=0)
    total_cost_usd: float = 0.0
    scenarios: list[ScenarioReport] = Field(default_factory=list)
    baseline_deltas: list[BaselineDelta] = Field(default_factory=list)
    passed: bool
    exit_code: int
