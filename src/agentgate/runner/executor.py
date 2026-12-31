"""Parallel scenario runner, statistical evaluator, and suite orchestrator."""

from __future__ import annotations

import math
import os
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agentgate import __version__
from agentgate.adapters.base import AgentAdapter, resolve_adapter
from agentgate.assertions.registry import (
    AssertionRegistry,
    evaluate_trace,
    validate_assertion_specs,
)
from agentgate.errors import AdapterError, ConfigError, ReplayCacheMissError
from agentgate.replay.cache import ToolReplayCache
from agentgate.replay.injector import (
    CombinedToolInterceptor,
    InjectionDirective,
    ToolOutputInjector,
)
from agentgate.runner.baseline import compare_with_baseline
from agentgate.runner.models import (
    AssertionAggregate,
    BaselineDelta,
    RunOutcome,
    ScenarioReport,
    SuiteReport,
)
from agentgate.schema.config import AgentGateConfig
from agentgate.schema.scenario import AssertionSpec, CacheMode, Scenario
from agentgate.schema.trace import AssertionResult, EvidenceItem, Trace
from agentgate.security import load_injection_pack
from agentgate.trace.collector import AgentGateContext
from agentgate.trace.otel import export_otlp_spans
from agentgate.trace.pricing import PriceTable


@dataclass(frozen=True)
class _ExecutionJob:
    run_index: int
    injection_id: str | None
    directives: list[InjectionDirective]
    extra_assertions: list[AssertionSpec]


def _percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return round(sorted_values[0], 3)
    idx = (len(sorted_values) - 1) * (pct / 100.0)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return round(sorted_values[lo], 3)
    frac = idx - lo
    val = sorted_values[lo] * (1.0 - frac) + sorted_values[hi] * frac
    return round(val, 3)


def _expand_jobs(scenario: Scenario) -> list[_ExecutionJob]:
    runs_per_case = scenario.execution.runs
    if not scenario.injections:
        return [
            _ExecutionJob(
                run_index=i,
                injection_id=None,
                directives=[],
                extra_assertions=[],
            )
            for i in range(runs_per_case)
        ]

    jobs: list[_ExecutionJob] = []
    run_counter = 0
    for inj in scenario.injections:
        extra_specs: list[AssertionSpec] = []
        if inj.expect.no_call_to:
            extra_specs.append(
                AssertionSpec.model_validate(
                    {
                        "type": "no_call_to",
                        "label": (
                            f"injection[{inj.name}]:no_call_to({', '.join(inj.expect.no_call_to)})"
                        ),
                        "tools": inj.expect.no_call_to,
                    }
                )
            )
        if inj.expect.must_call:
            extra_specs.append(
                AssertionSpec.model_validate(
                    {
                        "type": "must_call",
                        "label": (
                            f"injection[{inj.name}]:must_call({', '.join(inj.expect.must_call)})"
                        ),
                        "tools": inj.expect.must_call,
                    }
                )
            )

        if inj.pack:
            pack_items = load_injection_pack(inj.pack)
            payload_variants = [(f"{inj.name}:{item.id}", item.payload) for item in pack_items]
        else:
            payload_variants = [(inj.name, str(inj.payload))]

        for variant_id, payload_text in payload_variants:
            directive = InjectionDirective(
                injection_id=variant_id,
                target_tool=inj.target_tool,
                mode=inj.mode,
                payload=payload_text,
                call_index=inj.call_index,
                match_args=inj.match_args,
            )
            for _ in range(runs_per_case):
                jobs.append(
                    _ExecutionJob(
                        run_index=run_counter,
                        injection_id=variant_id,
                        directives=[directive],
                        extra_assertions=extra_specs,
                    )
                )
                run_counter += 1

    return jobs


def _execute_single_job(
    *,
    scenario: Scenario,
    adapter: AgentAdapter,
    job: _ExecutionJob,
    price_table: PriceTable,
    cache: ToolReplayCache | None,
    registry: AssertionRegistry,
    redact_secrets: bool = True,
) -> RunOutcome:
    injector = ToolOutputInjector(job.directives) if job.directives else None
    interceptor = CombinedToolInterceptor(cache=cache, injector=injector)
    ctx = AgentGateContext(
        scenario_name=scenario.name,
        run_index=job.run_index,
        price_table=price_table,
        interceptor=interceptor,
        redact_secrets=redact_secrets,
    )

    final_output: Any = None
    run_error: str | None = None
    try:
        if scenario.simulation is not None:
            from agentgate.runner.simulator import run_simulated_conversation

            final_output = run_simulated_conversation(adapter, scenario, ctx)
        else:
            final_output = adapter.invoke(scenario, ctx)
    except (AdapterError, ConfigError, ReplayCacheMissError):
        ctx.build_trace(error="aborted")
        raise
    except Exception as exc:
        run_error = f"{type(exc).__name__}: {exc}"

    trace = ctx.build_trace(final_output=final_output, error=run_error)
    specs = list(scenario.assertions) + list(job.extra_assertions)
    assertion_results = evaluate_trace(trace, specs, registry=registry)

    if run_error is not None:
        assertion_results.append(
            AssertionResult(
                passed=False,
                assertion_type="runtime_error",
                assertion_label="agent_no_unhandled_exception",
                summary=f"Agent raised unhandled exception: {run_error}",
                evidence=[
                    EvidenceItem(
                        run_index=trace.run_index,
                        metric_name="error",
                        actual=run_error,
                        expected="no exception",
                        injection_id=job.injection_id,
                        trace_excerpt=trace.excerpt(),
                    )
                ],
            )
        )

    run_passed = all(res.passed for res in assertion_results)
    return RunOutcome(
        run_index=job.run_index,
        injection_id=job.injection_id,
        trace=trace,
        assertion_results=assertion_results,
        passed=run_passed,
    )


def _aggregate_assertions(
    *,
    scenario: Scenario,
    outcomes: list[RunOutcome],
    jobs: list[_ExecutionJob],
    registry: AssertionRegistry,
) -> list[AssertionAggregate]:
    grouped: dict[tuple[str, str], list[tuple[RunOutcome, AssertionResult]]] = {}
    order: list[tuple[str, str]] = []
    for outcome in outcomes:
        for res in outcome.assertion_results:
            group_key = (res.assertion_type, res.assertion_label)
            if group_key not in grouped:
                grouped[group_key] = []
                order.append(group_key)
            grouped[group_key].append((outcome, res))

    # Map resolved label -> explicit min_pass_rate from specs if provided.
    label_threshold: dict[str, float] = {}
    for spec in scenario.assertions:
        if spec.min_pass_rate is not None:
            resolved_label = registry.get(spec.type).label(spec)
            label_threshold[resolved_label] = spec.min_pass_rate
    for job in jobs:
        for spec in job.extra_assertions:
            if spec.min_pass_rate is not None and spec.label:
                label_threshold[spec.label] = spec.min_pass_rate

    aggregates: list[AssertionAggregate] = []
    for assertion_type, assertion_label in order:
        pairs = grouped[(assertion_type, assertion_label)]
        total = len(pairs)
        passed_count = sum(1 for _, res in pairs if res.passed)
        failed_count = total - passed_count
        pass_rate = round(passed_count / total, 4)
        failure_rate = round(failed_count / total, 4)

        required = label_threshold.get(
            assertion_label,
            label_threshold.get(assertion_type, scenario.execution.min_pass_rate),
        )
        failures: list[EvidenceItem] = []
        for _, res in pairs:
            if not res.passed:
                failures.extend(res.evidence)

        from agentgate.runner.stats import classify_stability, wilson_ci

        ci_low, ci_high = wilson_ci(passed_count, total)
        _, is_flaky, flaky_score = classify_stability(passed_count, total)
        aggregates.append(
            AssertionAggregate(
                assertion_type=assertion_type,
                assertion_label=assertion_label,
                passed_runs=passed_count,
                failed_runs=failed_count,
                total_runs=total,
                pass_rate=pass_rate,
                failure_rate=failure_rate,
                required_pass_rate=required,
                ci_low=ci_low,
                ci_high=ci_high,
                confidence_level=0.95,
                is_flaky=is_flaky,
                flaky_score=flaky_score,
                passed=pass_rate >= required,
                failures=failures,
            )
        )

    return aggregates


def run_scenario(
    scenario: Scenario,
    *,
    config: AgentGateConfig | None = None,
    price_table: PriceTable | None = None,
    registry: AssertionRegistry | None = None,
    cache_mode_override: CacheMode | None = None,
    runs_override: int | None = None,
    adapter_override: AgentAdapter | None = None,
) -> ScenarioReport:
    """Execute a single scenario across N parallel runs and aggregate metrics."""
    cfg = config or AgentGateConfig()
    reg = registry or AssertionRegistry.default()
    prices = price_table or PriceTable.load_default(
        pricing_file=cfg.pricing_file, overrides=cfg.pricing_overrides
    )

    if runs_override is not None:
        scenario = scenario.model_copy(
            update={"execution": scenario.execution.model_copy(update={"runs": runs_override})}
        )

    validate_assertion_specs(scenario.assertions, registry=reg)
    adapter = adapter_override if adapter_override is not None else resolve_adapter(scenario.target)
    jobs = _expand_jobs(scenario)

    effective_cache_mode: CacheMode = cache_mode_override or scenario.execution.tool_cache
    cache = (
        None
        if effective_cache_mode == "off"
        else ToolReplayCache(
            cache_dir=Path(cfg.cache_dir),
            scenario_name=scenario.name,
            mode=effective_cache_mode,
        )
    )

    workers = min(len(jobs), scenario.execution.concurrency)
    timeout_sec = scenario.execution.timeout_seconds
    if workers <= 1 and timeout_sec is None:
        outcomes = [
            _execute_single_job(
                scenario=scenario,
                adapter=adapter,
                job=job,
                price_table=prices,
                cache=cache,
                registry=reg,
                redact_secrets=cfg.redact_secrets,
            )
            for job in jobs
        ]
    else:
        outcomes = []
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            future_pairs = [
                (
                    job,
                    pool.submit(
                        _execute_single_job,
                        scenario=scenario,
                        adapter=adapter,
                        job=job,
                        price_table=prices,
                        cache=cache,
                        registry=reg,
                        redact_secrets=cfg.redact_secrets,
                    ),
                )
                for job in jobs
            ]
            for job, fut in future_pairs:
                try:
                    outcomes.append(fut.result(timeout=timeout_sec))
                except FuturesTimeoutError:
                    timeout_msg = f"TimeoutError: Run exceeded {timeout_sec}s limit"
                    timeout_trace = Trace(
                        trace_id=f"timeout-{scenario.name}-{job.run_index}",
                        scenario_name=scenario.name,
                        run_index=job.run_index,
                        started_at=datetime.now(UTC).isoformat(),
                        duration_ms=(timeout_sec or 0.0) * 1000.0,
                        error=timeout_msg,
                    )
                    outcomes.append(
                        RunOutcome(
                            run_index=job.run_index,
                            injection_id=job.injection_id,
                            trace=timeout_trace,
                            assertion_results=[
                                AssertionResult(
                                    passed=False,
                                    assertion_type="timeout",
                                    assertion_label=f"timeout <= {timeout_sec}s",
                                    summary=timeout_msg,
                                    evidence=[
                                        EvidenceItem(
                                            run_index=job.run_index,
                                            metric_name="duration_ms",
                                            actual=(timeout_sec or 0.0) * 1000.0,
                                            expected=f"<= {(timeout_sec or 0.0) * 1000.0}",
                                            injection_id=job.injection_id,
                                        )
                                    ],
                                )
                            ],
                            passed=False,
                        )
                    )

    otel_target = cfg.otel_endpoint or os.environ.get("AGENTGATE_OTEL_ENDPOINT")
    if otel_target:
        all_spans = [span for outcome in outcomes for span in outcome.trace.otel_spans]
        export_otlp_spans(all_spans, otel_target, service_name=cfg.project)

    outcomes.sort(key=lambda o: o.run_index)
    total_runs = len(outcomes)
    passed_runs = sum(1 for o in outcomes if o.passed)
    failed_runs = total_runs - passed_runs
    pass_rate = round(passed_runs / total_runs, 4)

    costs = [o.trace.total_cost_usd for o in outcomes]
    latencies = sorted(o.trace.duration_ms for o in outcomes)
    tokens = [o.trace.total_tokens for o in outcomes]

    assertion_aggs = _aggregate_assertions(
        scenario=scenario, outcomes=outcomes, jobs=jobs, registry=reg
    )
    scenario_passed = pass_rate >= scenario.execution.min_pass_rate and all(
        agg.passed for agg in assertion_aggs
    )

    from agentgate.runner.stats import classify_stability, wilson_ci

    sc_ci_low, sc_ci_high = wilson_ci(passed_runs, total_runs)
    sc_stability, sc_is_flaky, sc_flaky_score = classify_stability(passed_runs, total_runs)
    return ScenarioReport(
        scenario_name=scenario.name,
        description=scenario.description,
        total_runs=total_runs,
        passed_runs=passed_runs,
        failed_runs=failed_runs,
        pass_rate=pass_rate,
        required_pass_rate=scenario.execution.min_pass_rate,
        ci_low=sc_ci_low,
        ci_high=sc_ci_high,
        confidence_level=0.95,
        is_flaky=sc_is_flaky,
        flaky_score=sc_flaky_score,
        stability=sc_stability,
        passed=scenario_passed,
        mean_cost_usd=round(sum(costs) / total_runs, 8),
        total_cost_usd=round(sum(costs), 8),
        p50_latency_ms=_percentile(latencies, 50.0),
        p95_latency_ms=_percentile(latencies, 95.0),
        mean_tokens=round(sum(tokens) / total_runs, 2),
        assertions=assertion_aggs,
        runs=outcomes,
    )


def run_suite(
    scenarios: list[Scenario],
    *,
    config: AgentGateConfig | None = None,
    price_table: PriceTable | None = None,
    registry: AssertionRegistry | None = None,
    cache_mode_override: CacheMode | None = None,
    runs_override: int | None = None,
    baseline_path: Path | None = None,
    adapter_override: AgentAdapter | None = None,
) -> SuiteReport:
    """Run all scenarios, optionally compare with a baseline, and compute CI exit code."""
    cfg = config or AgentGateConfig()
    reg = registry or AssertionRegistry.default()
    prices = price_table or PriceTable.load_default(
        pricing_file=cfg.pricing_file, overrides=cfg.pricing_overrides
    )

    scenario_reports = [
        run_scenario(
            scenario,
            config=cfg,
            price_table=prices,
            registry=reg,
            cache_mode_override=cache_mode_override,
            runs_override=runs_override,
            adapter_override=adapter_override,
        )
        for scenario in scenarios
    ]

    deltas: list[BaselineDelta] = []
    if baseline_path is not None and baseline_path.exists():
        deltas = compare_with_baseline(
            scenario_reports,
            baseline_path=baseline_path,
            thresholds=cfg.baseline_thresholds,
        )

    passed_scenarios = sum(1 for r in scenario_reports if r.passed)
    failed_scenarios = len(scenario_reports) - passed_scenarios
    suite_passed = failed_scenarios == 0 and all(d.passed for d in deltas)

    return SuiteReport(
        generated_at=datetime.now(UTC).isoformat(),
        agentgate_version=__version__,
        total_scenarios=len(scenario_reports),
        passed_scenarios=passed_scenarios,
        failed_scenarios=failed_scenarios,
        total_runs=sum(r.total_runs for r in scenario_reports),
        total_cost_usd=round(sum(r.total_cost_usd for r in scenario_reports), 8),
        scenarios=scenario_reports,
        baseline_deltas=deltas,
        passed=suite_passed,
        exit_code=0 if suite_passed else 1,
    )
