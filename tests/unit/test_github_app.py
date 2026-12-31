"""Unit tests for GitHub App HMAC verification and Check Run annotation payloads."""

from __future__ import annotations

import hashlib
import hmac

import httpx

from agentgate.integrations.github_app import (
    build_check_run_payload,
    create_github_check_run,
    verify_github_webhook_signature,
)
from agentgate.runner.models import AssertionAggregate, ScenarioReport, SuiteReport


def test_webhook_hmac_verification() -> None:
    body = b'{"action":"opened"}'
    secret = "top-secret-gh"
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert verify_github_webhook_signature(body, sig, secret) is True
    assert verify_github_webhook_signature(body, "sha256=bad", secret) is False
    assert verify_github_webhook_signature(body, None, secret) is False


def test_check_run_payload_and_api_post() -> None:
    report = SuiteReport(
        generated_at="2026-12-31T00:00:00Z",
        agentgate_version="0.3.0",
        total_scenarios=1,
        passed_scenarios=0,
        failed_scenarios=1,
        total_runs=2,
        total_cost_usd=0.005,
        passed=False,
        exit_code=1,
        scenarios=[
            ScenarioReport(
                scenario_name="refund-policy",
                total_runs=2,
                passed_runs=1,
                failed_runs=1,
                pass_rate=0.5,
                required_pass_rate=1.0,
                ci_low=0.1,
                ci_high=0.9,
                passed=False,
                assertions=[
                    AssertionAggregate(
                        assertion_type="never_call",
                        assertion_label="never_call(delete_record)",
                        passed_runs=1,
                        failed_runs=1,
                        total_runs=2,
                        pass_rate=0.5,
                        failure_rate=0.5,
                        required_pass_rate=1.0,
                        ci_low=0.1,
                        ci_high=0.9,
                        passed=False,
                    )
                ],
            )
        ],
    )
    payload = build_check_run_payload(
        report,
        head_sha="deadbeef",
        scenario_paths={"refund-policy": "examples/scenarios/01_refund_policy.yaml"},
    )
    assert payload["conclusion"] == "failure"
    assert payload["output"]["annotations"][0]["path"] == "examples/scenarios/01_refund_policy.yaml"

    resp = create_github_check_run(
        repo="org/repo",
        installation_token="ghs_test",
        payload=payload,
        transport=httpx.MockTransport(lambda req: httpx.Response(201, json={"id": 42})),
    )
    assert resp["id"] == 42
