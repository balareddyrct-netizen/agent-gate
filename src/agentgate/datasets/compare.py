"""Side-by-side prompt/model A/B evaluation across a versioned EvalDataset."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from agentgate.adapters.base import resolve_adapter
from agentgate.datasets.models import (
    DatasetComparisonResult,
    DatasetRow,
    EvalDataset,
    RowComparisonResult,
    VariantSpec,
)
from agentgate.runner.executor import run_scenario
from agentgate.runner.stats import wilson_ci
from agentgate.schema.scenario import (
    AssertionSpec,
    ExecutionSpec,
    InputSpec,
    Scenario,
    TargetSpec,
)


def _assertions_for_row(row: DatasetRow) -> list[AssertionSpec]:
    specs: list[AssertionSpec] = []
    if row.expected_substrings:
        specs.append(
            AssertionSpec.model_validate(
                {"type": "output_contains", "substrings": row.expected_substrings}
            )
        )
    for tool_name in row.required_tools:
        specs.append(AssertionSpec.model_validate({"type": "must_call", "tool": tool_name}))
    if row.forbidden_tools:
        specs.append(
            AssertionSpec.model_validate({"type": "never_call", "tools": row.forbidden_tools})
        )
    return specs


def _evaluate_variant_row(
    row: DatasetRow,
    variant: VariantSpec,
    evaluator: Callable[[DatasetRow, VariantSpec], tuple[bool, float, float]] | None,
) -> tuple[bool, float, float]:
    if evaluator is not None:
        return evaluator(row, variant)
    sc = Scenario(
        name=f"{variant.label}-{row.id}",
        target=TargetSpec(
            type="http" if variant.entrypoint.startswith(("http://", "https://")) else "python",
            entrypoint=variant.entrypoint,
        ),
        execution=ExecutionSpec(runs=1, concurrency=1, min_pass_rate=1.0, tool_cache="off"),
        input=InputSpec(
            prompt=row.input_prompt,
            metadata={"system_prompt": variant.system_prompt, "model": variant.model},
        ),
        assertions=_assertions_for_row(row),
    )
    adapter = resolve_adapter(sc.target)
    rep = run_scenario(sc, adapter_override=adapter, runs_override=1, cache_mode_override="off")
    return (rep.passed, rep.total_cost_usd, rep.p50_latency_ms)


def compare_dataset_variants(
    dataset: EvalDataset,
    variant_a: VariantSpec,
    variant_b: VariantSpec,
    *,
    evaluator: Callable[[DatasetRow, VariantSpec], tuple[bool, float, float]] | None = None,
) -> DatasetComparisonResult:
    """Evaluate Variant A and Variant B across every dataset row and diff metrics."""
    row_results: list[RowComparisonResult] = []
    pass_a = 0
    pass_b = 0
    cost_a = 0.0
    cost_b = 0.0
    lat_a: list[float] = []
    lat_b: list[float] = []
    improved = 0
    regressed = 0

    for row in dataset.rows:
        ok_a, c_a, l_a = _evaluate_variant_row(row, variant_a, evaluator)
        ok_b, c_b, l_b = _evaluate_variant_row(row, variant_b, evaluator)
        pass_a += int(ok_a)
        pass_b += int(ok_b)
        cost_a += c_a
        cost_b += c_b
        lat_a.append(l_a)
        lat_b.append(l_b)

        if not ok_a and ok_b:
            outcome = "improved"
            improved += 1
        elif ok_a and not ok_b:
            outcome = "regressed"
            regressed += 1
        elif ok_a and ok_b:
            outcome = "both_pass"
        else:
            outcome = "both_fail"

        row_results.append(
            RowComparisonResult(
                row_id=row.id,
                input_prompt=row.input_prompt,
                passed_a=ok_a,
                passed_b=ok_b,
                outcome=outcome,
                cost_a_usd=round(c_a, 8),
                cost_b_usd=round(c_b, 8),
                latency_a_ms=round(l_a, 2),
                latency_b_ms=round(l_b, 2),
            )
        )

    total = len(dataset.rows)
    rate_a = round(pass_a / total, 4) if total else 0.0
    rate_b = round(pass_b / total, 4) if total else 0.0
    return DatasetComparisonResult(
        dataset_id=dataset.id,
        dataset_name=dataset.name,
        dataset_version=dataset.version,
        variant_a_label=variant_a.label,
        variant_b_label=variant_b.label,
        total_rows=total,
        pass_rate_a=rate_a,
        pass_rate_b=rate_b,
        ci_a=wilson_ci(pass_a, total),
        ci_b=wilson_ci(pass_b, total),
        pass_rate_delta=round(rate_b - rate_a, 4),
        cost_a_usd=round(cost_a, 8),
        cost_b_usd=round(cost_b, 8),
        mean_latency_a_ms=round(sum(lat_a) / total, 2) if total else 0.0,
        mean_latency_b_ms=round(sum(lat_b) / total, 2) if total else 0.0,
        improved_count=improved,
        regressed_count=regressed,
        rows=row_results,
    )


def summarize_dataset_comparison(result: DatasetComparisonResult) -> dict[str, Any]:
    return result.model_dump(mode="json")
