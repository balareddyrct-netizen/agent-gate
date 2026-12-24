"""Multi-model reliability, cost, and latency Pareto matrix evaluator."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from agentgate.adapters.base import AgentAdapter
from agentgate.runner.executor import run_suite
from agentgate.schema.config import AgentGateConfig
from agentgate.schema.scenario import Scenario


def _is_dominated(row: dict[str, Any], others: list[dict[str, Any]]) -> bool:
    for other in others:
        if other["model"] == row["model"]:
            continue
        better_or_eq_pass = other["pass_rate"] >= row["pass_rate"]
        cheaper_or_eq = other["total_cost_usd"] <= row["total_cost_usd"]
        strictly_better = (
            other["pass_rate"] > row["pass_rate"] or other["total_cost_usd"] < row["total_cost_usd"]
        )
        if better_or_eq_pass and cheaper_or_eq and strictly_better:
            return True
    return False


def run_model_matrix(
    scenarios: list[Scenario],
    models: list[str],
    adapter_factory: Callable[[str], AgentAdapter],
    *,
    config: AgentGateConfig | None = None,
    runs_override: int | None = 1,
) -> dict[str, Any]:
    """Run scenarios across multiple models and compute Pareto-optimal recommendations."""
    clean_models = [m.strip() for m in models if m.strip()]
    rows: list[dict[str, Any]] = []

    for model_id in clean_models:
        adapter = adapter_factory(model_id)
        report = run_suite(
            scenarios,
            config=config,
            runs_override=runs_override,
            cache_mode_override="off",
            adapter_override=adapter,
        )
        total_runs = max(1, report.total_runs)
        passed_runs = sum(sc.passed_runs for sc in report.scenarios)
        p95 = max((sc.p95_latency_ms for sc in report.scenarios), default=0.0)
        rows.append(
            {
                "model": model_id,
                "passed": report.passed,
                "pass_rate": round(passed_runs / total_runs, 4),
                "passed_scenarios": report.passed_scenarios,
                "total_scenarios": report.total_scenarios,
                "total_cost_usd": round(report.total_cost_usd, 8),
                "p95_latency_ms": round(p95, 2),
                "pareto_optimal": False,
            }
        )

    for row in rows:
        row["pareto_optimal"] = not _is_dominated(row, rows)

    ranked = sorted(
        rows,
        key=lambda r: (
            -float(r["pass_rate"]),
            float(r["total_cost_usd"]),
            float(r["p95_latency_ms"]),
        ),  # noqa: E501
    )
    recommended = ranked[0]["model"] if ranked else None
    return {
        "models_evaluated": len(ranked),
        "recommended_model": recommended,
        "results": ranked,
    }
