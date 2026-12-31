"""Unit tests for threshold alert rules and cooldown deduplication."""

from __future__ import annotations

from pathlib import Path

import httpx

from agentgate.reports.alerts import AlertRuleStore
from agentgate.runner.models import SuiteReport


def test_alert_rule_triggers_once_within_cooldown(tmp_path: Path) -> None:
    store = AlertRuleStore(tmp_path / "alerts.json")
    rule = store.save_rule(
        {
            "name": "Low pass rate",
            "metric": "pass_rate",
            "operator": "lt",
            "threshold": 0.9,
            "cooldown_minutes": 30,
            "webhook_url": "https://hooks.slack.com/services/a/b/c",
        }
    )
    assert len(store.list_rules()) == 1

    bad_report = SuiteReport(
        generated_at="2026-12-31T00:00:00Z",
        agentgate_version="0.3.0",
        total_scenarios=2,
        passed_scenarios=1,
        failed_scenarios=1,
        total_runs=2,
        total_cost_usd=0.02,
        passed=False,
        exit_code=1,
    )
    transport = httpx.MockTransport(lambda req: httpx.Response(200))
    first = store.evaluate(bad_report, now_monotonic=100.0, transport=transport)
    assert len(first) == 1 and first[0]["delivered"] is True

    # Within 30m cooldown -> suppressed
    second = store.evaluate(bad_report, now_monotonic=200.0, transport=transport)
    assert len(second) == 0

    # After cooldown expires -> fires again
    third = store.evaluate(bad_report, now_monotonic=2000.0, transport=transport)
    assert len(third) == 1
    assert store.delete_rule(rule.id) is True
