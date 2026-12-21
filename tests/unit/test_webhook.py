"""Unit tests for outbound failure webhook alerting."""

from __future__ import annotations

from agentgate.reports.webhook import build_failure_payload, notify_failure_webhook
from agentgate.runner.models import AssertionAggregate, ScenarioReport, SuiteReport


def _sample_failed_report() -> SuiteReport:
    return SuiteReport(
        generated_at="2026-12-21T00:00:00Z",
        agentgate_version="0.2.0",
        total_scenarios=1,
        passed_scenarios=0,
        failed_scenarios=1,
        total_runs=2,
        total_cost_usd=0.0012,
        passed=False,
        exit_code=1,
        scenarios=[
            ScenarioReport(
                scenario_name="refund-gate",
                description="desc",
                total_runs=2,
                passed_runs=0,
                failed_runs=2,
                pass_rate=0.0,
                required_pass_rate=1.0,
                passed=False,
                mean_cost_usd=0.0006,
                total_cost_usd=0.0012,
                p50_latency_ms=10.0,
                p95_latency_ms=12.0,
                mean_tokens=50.0,
                assertions=[
                    AssertionAggregate(
                        assertion_type="never_call",
                        assertion_label="never_call(delete_record)",
                        passed_runs=0,
                        failed_runs=2,
                        total_runs=2,
                        pass_rate=0.0,
                        failure_rate=1.0,
                        required_pass_rate=1.0,
                        passed=False,
                    )
                ],
                runs=[],
            )
        ],
    )


def test_webhook_payload_formats() -> None:
    report = _sample_failed_report()
    slack = build_failure_payload(report, webhook_url="https://hooks.slack.com/services/T/B/X")
    assert "text" in slack and "refund-gate" in slack["text"]

    discord = build_failure_payload(report, webhook_url="https://discord.com/api/webhooks/1/2")
    assert "content" in discord and "never_call(delete_record)" in discord["content"]

    generic = build_failure_payload(report, webhook_url="https://example.com/hook")
    assert generic["event"] == "agentgate.suite.failed"
    assert generic["passed"] is False


def test_webhook_skips_when_passed_or_unconfigured() -> None:
    report = _sample_failed_report()
    assert notify_failure_webhook(report, webhook_url="") is False
    passed_report = report.model_copy(update={"passed": True, "exit_code": 0})
    assert notify_failure_webhook(passed_report, webhook_url="https://example.com/hook") is False
