"""Smoke-test every bundled example scenario and integration script."""

from __future__ import annotations

from pathlib import Path

from agentgate.runner.executor import run_suite
from agentgate.schema.scenario import load_scenarios

_EXAMPLES_DIR = Path(__file__).resolve().parents[2] / "examples" / "scenarios"


def test_all_integration_and_simulation_examples_pass() -> None:
    scenario_paths = sorted(_EXAMPLES_DIR.glob("*.yaml"))
    assert len(scenario_paths) >= 8
    scenarios = load_scenarios(scenario_paths)
    report = run_suite(scenarios, runs_override=1, cache_mode_override="off")
    failed = [sc.scenario_name for sc in report.scenarios if not sc.passed]
    assert report.passed, f"Example scenario(s) failed: {failed}"
