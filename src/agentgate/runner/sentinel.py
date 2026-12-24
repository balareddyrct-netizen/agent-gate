"""Scheduled canary drift sentinel helper for continuous production monitoring."""

from __future__ import annotations

from typing import Any

from agentgate.reports.webhook import notify_failure_webhook
from agentgate.runner.executor import run_suite
from agentgate.schema.config import AgentGateConfig
from agentgate.schema.scenario import Scenario


def run_canary_check(
    scenarios: list[Scenario],
    *,
    config: AgentGateConfig | None = None,
    baseline_pass_rate: float = 1.0,
    max_cost_usd: float | None = None,
    notify_webhook: bool = False,
) -> dict[str, Any]:
    """Execute canary probes, detect pass-rate/cost drift, and optionally alert webhook."""
    report = run_suite(scenarios, config=config, runs_override=1, cache_mode_override="off")
    total_runs = max(1, report.total_runs)
    passed_runs = sum(sc.passed_runs for sc in report.scenarios)
    actual_pass_rate = round(passed_runs / total_runs, 4)

    drifts: list[str] = []
    if actual_pass_rate < baseline_pass_rate:
        drifts.append(
            f"Pass rate drifted down: {actual_pass_rate * 100:.1f}% "
            f"< {baseline_pass_rate * 100:.1f}%"
        )
    if max_cost_usd is not None and report.total_cost_usd > max_cost_usd:
        drifts.append(f"Cost drifted up: ${report.total_cost_usd:.5f} > ${max_cost_usd:.5f}")

    webhook_sent = False
    if drifts and notify_webhook:
        webhook_sent = bool(notify_failure_webhook(report))

    return {
        "healthy": len(drifts) == 0 and report.passed,
        "actual_pass_rate": actual_pass_rate,
        "baseline_pass_rate": baseline_pass_rate,
        "total_cost_usd": report.total_cost_usd,
        "drifts": drifts,
        "webhook_sent": webhook_sent,
        "report": report.model_dump(mode="json"),
    }
