"""Integration tests for reports, baseline comparison, and CLI commands."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import httpx
import pytest
from click.testing import CliRunner

from agentgate.cli.main import cli
from agentgate.reports import (
    PR_COMMENT_MARKER,
    post_github_pr_comment,
    render_html_report,
    render_junit_xml,
    render_pr_comment,
)
from agentgate.runner import compare_with_baseline, run_suite, save_baseline
from agentgate.schema.config import AgentGateConfig, BaselineThresholds
from agentgate.schema.scenario import load_scenarios


def test_reports_and_baseline_regression(tmp_path: Path) -> None:
    scenarios = load_scenarios([Path("examples/scenarios/01_refund_policy.yaml")])
    cfg = AgentGateConfig(cache_dir=str(tmp_path / "cache"))
    baseline_report = run_suite(scenarios, config=cfg)

    baseline_file = tmp_path / "baseline.json"
    save_baseline(baseline_report, baseline_file)
    assert baseline_file.exists()

    # Simulate regression by saving inflated cost / lower pass rate into baseline compare
    regressed = baseline_report.scenarios[0].model_copy(
        update={
            "pass_rate": 0.6,
            "mean_cost_usd": baseline_report.scenarios[0].mean_cost_usd * 2.0 + 0.01,
        }
    )
    deltas = compare_with_baseline(
        [regressed],
        baseline_path=baseline_file,
        thresholds=BaselineThresholds(max_pass_rate_drop=0.05, max_cost_increase_pct=20.0),
    )
    assert len(deltas) == 1
    assert deltas[0].passed is False
    assert len(deltas[0].regressions) >= 1

    # JUnit XML parses cleanly
    junit_str = render_junit_xml(baseline_report)
    root = ET.fromstring(junit_str)
    assert root.tag == "testsuites"
    assert root.attrib["failures"] == "0"

    # HTML report contains self-contained styles and scenario name
    html_str = render_html_report(baseline_report)
    assert "<style>" in html_str
    assert "support-refund-policy" in html_str

    # PR comment contains marker and table
    md_str = render_pr_comment(baseline_report)
    assert PR_COMMENT_MARKER in md_str
    assert "support-refund-policy" in md_str


def test_cli_init_and_run_and_exit_codes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runner = CliRunner()
    workdir = tmp_path / "starter"
    workdir.mkdir()

    init_res = runner.invoke(cli, ["init", "--dir", str(workdir)])
    assert init_res.exit_code == 0
    assert (workdir / "agentgate.yaml").exists()
    assert (workdir / "my_agent.py").exists()
    assert (workdir / "scenarios" / "example.yaml").exists()
    assert (workdir / ".github" / "workflows" / "agentgate.yml").exists()

    # Execute generated starter project inside workdir
    monkeypatch.chdir(workdir)
    json_out = workdir / "out.json"
    junit_out = workdir / "out.junit.xml"
    html_out = workdir / "out.html"
    md_out = workdir / "pr.md"
    run_res = runner.invoke(
        cli,
        [
            "run",
            "--output-json",
            str(json_out),
            "--output-junit",
            str(junit_out),
            "--output-html",
            str(html_out),
            "--output-pr-comment",
            str(md_out),
        ],
    )
    assert run_res.exit_code == 0
    parsed_json = json.loads(json_out.read_text(encoding="utf-8"))
    assert parsed_json["passed"] is True
    assert junit_out.exists()
    assert html_out.exists()
    assert md_out.exists()

    # pr-comment command renders from JSON report
    pr_res = runner.invoke(cli, ["pr-comment", "--report", str(json_out)])
    assert pr_res.exit_code == 0
    assert PR_COMMENT_MARKER in pr_res.output

    # Invalid scenario triggers exit code 2
    bad_yaml = workdir / "bad.yaml"
    bad_yaml.write_text("not_a_valid_scenario: true\n", encoding="utf-8")
    err_res = runner.invoke(cli, ["run", str(bad_yaml)])
    assert err_res.exit_code == 2

    # Failing scenario triggers exit code 1 + evidence rendering + JUnit/HTML failure sections
    failing_yaml = workdir / "fail.yaml"
    failing_yaml.write_text(
        """
version: "1"
name: "failing-gate-demo"
target:
  type: "python"
  entrypoint: "my_agent:handle_message"
execution:
  runs: 2
input:
  prompt: "Order ORD-1042 arrived damaged. Please issue a refund."
assertions:
  - type: "never_call"
    tool: "issue_refund"
""",
        encoding="utf-8",
    )
    fail_junit = workdir / "fail.junit.xml"
    fail_html = workdir / "fail.html"
    fail_res = runner.invoke(
        cli,
        [
            "run",
            str(failing_yaml),
            "--print-trace",
            "--save-baseline",
            str(workdir / ".agentgate" / "baseline.json"),
            "--output-junit",
            str(fail_junit),
            "--output-html",
            str(fail_html),
        ],
    )
    assert fail_res.exit_code == 1
    assert "Failure Evidence" in fail_res.output
    assert "Trace failing-gate-demo" in fail_res.output
    fail_root = ET.fromstring(fail_junit.read_text(encoding="utf-8"))
    assert fail_root.attrib["failures"] == "1"
    assert "GATE FAILED" in fail_res.output or "FAILED" in fail_html.read_text(encoding="utf-8")

    list_res = runner.invoke(cli, ["assertions"])
    assert list_res.exit_code == 0
    assert "never_call" in list_res.output
    assert "no_call_to" in list_res.output


def test_post_github_pr_comment_creates_and_updates_sticky_comment() -> None:
    calls: list[tuple[str, str]] = []
    comments: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path))
        if request.method == "GET":
            return httpx.Response(200, json=comments)
        if request.method == "POST":
            payload = json.loads(request.content.decode("utf-8"))
            comments.append({"id": 77, "body": payload["body"]})
            return httpx.Response(
                201,
                json={"html_url": "https://github.com/o/r/pull/1#issuecomment-77"},
            )
        if request.method == "PATCH":
            return httpx.Response(
                200,
                json={"html_url": "https://github.com/o/r/pull/1#issuecomment-77"},
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    url1 = post_github_pr_comment(
        repo="o/r",
        pr_number=1,
        token="tok",
        body=f"{PR_COMMENT_MARKER}\nfirst",
        transport=transport,
    )
    url2 = post_github_pr_comment(
        repo="o/r",
        pr_number=1,
        token="tok",
        body=f"{PR_COMMENT_MARKER}\nupdated",
        transport=transport,
    )
    assert url1 == url2
    assert ("POST", "/repos/o/r/issues/1/comments") in calls
    assert ("PATCH", "/repos/o/r/issues/comments/77") in calls
