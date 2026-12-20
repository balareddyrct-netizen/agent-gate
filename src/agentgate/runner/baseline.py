"""Baseline persistence and regression comparison against main branch results."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agentgate.errors import ConfigError
from agentgate.runner.models import BaselineDelta, ScenarioReport, SuiteReport
from agentgate.schema.config import BaselineThresholds


def save_baseline(report: SuiteReport, path: Path) -> None:
    """Persist summary metrics per scenario from a SuiteReport as a baseline JSON file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    scenarios_map: dict[str, dict[str, Any]] = {}
    for scenario in report.scenarios:
        scenarios_map[scenario.scenario_name] = {
            "pass_rate": scenario.pass_rate,
            "mean_cost_usd": scenario.mean_cost_usd,
            "p50_latency_ms": scenario.p50_latency_ms,
            "p95_latency_ms": scenario.p95_latency_ms,
            "mean_tokens": scenario.mean_tokens,
            "total_runs": scenario.total_runs,
        }

    payload = {
        "version": "1",
        "recorded_at": datetime.now(UTC).isoformat(),
        "scenarios": scenarios_map,
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _load_baseline(path: Path) -> dict[str, dict[str, Any]]:
    if not path.exists():
        raise ConfigError(f"Baseline file not found: {path}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"Failed to read baseline file {path}: {exc}") from exc

    scenarios = raw.get("scenarios")
    if not isinstance(scenarios, dict):
        raise ConfigError(f"Invalid baseline file {path}: missing 'scenarios' mapping")
    return {str(k): v for k, v in scenarios.items() if isinstance(v, dict)}


def compare_with_baseline(
    scenarios: list[ScenarioReport],
    *,
    baseline_path: Path,
    thresholds: BaselineThresholds | None = None,
) -> list[BaselineDelta]:
    """Compare current ScenarioReports against a stored baseline and flag regressions."""
    tol = thresholds or BaselineThresholds()
    baseline_map = _load_baseline(baseline_path)
    deltas: list[BaselineDelta] = []

    for report in scenarios:
        base = baseline_map.get(report.scenario_name)
        if base is None:
            continue

        base_pass = float(base.get("pass_rate", 1.0))
        base_cost = float(base.get("mean_cost_usd", 0.0))
        base_lat = float(base.get("p95_latency_ms", 0.0))

        pass_delta = round(report.pass_rate - base_pass, 4)
        cost_delta_pct = (
            round(((report.mean_cost_usd - base_cost) / base_cost) * 100.0, 2)
            if base_cost > 0
            else None
        )
        lat_delta_pct = (
            round(((report.p95_latency_ms - base_lat) / base_lat) * 100.0, 2)
            if base_lat > 0
            else None
        )

        regressions: list[str] = []
        if pass_delta < -tol.max_pass_rate_drop:
            regressions.append(
                f"Pass rate dropped from {base_pass * 100:.1f}% to {report.pass_rate * 100:.1f}% "
                f"(allowed drop <= {tol.max_pass_rate_drop * 100:.1f}%)"
            )
        if cost_delta_pct is not None and cost_delta_pct > tol.max_cost_increase_pct:
            regressions.append(
                f"Mean cost increased by +{cost_delta_pct:.1f}% "
                f"(limit +{tol.max_cost_increase_pct:.1f}%)"
            )
        if lat_delta_pct is not None and lat_delta_pct > tol.max_latency_increase_pct:
            regressions.append(
                f"p95 latency increased by +{lat_delta_pct:.1f}% "
                f"(limit +{tol.max_latency_increase_pct:.1f}%)"
            )

        deltas.append(
            BaselineDelta(
                scenario_name=report.scenario_name,
                baseline_pass_rate=base_pass,
                current_pass_rate=report.pass_rate,
                pass_rate_delta=pass_delta,
                baseline_mean_cost_usd=base_cost,
                current_mean_cost_usd=report.mean_cost_usd,
                cost_delta_pct=cost_delta_pct,
                baseline_p95_latency_ms=base_lat,
                current_p95_latency_ms=report.p95_latency_ms,
                latency_delta_pct=lat_delta_pct,
                regressions=regressions,
                passed=len(regressions) == 0,
            )
        )

    return deltas
