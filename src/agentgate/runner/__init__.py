"""Scenario execution runner and baseline regression package."""

from agentgate.runner.baseline import compare_with_baseline, save_baseline
from agentgate.runner.executor import run_scenario, run_suite
from agentgate.runner.history import RunHistoryStore
from agentgate.runner.models import (
    AssertionAggregate,
    BaselineDelta,
    RunOutcome,
    ScenarioReport,
    SuiteReport,
)

__all__ = [
    "AssertionAggregate",
    "BaselineDelta",
    "RunHistoryStore",
    "RunOutcome",
    "ScenarioReport",
    "SuiteReport",
    "compare_with_baseline",
    "run_scenario",
    "run_suite",
    "save_baseline",
]
