"""Unit tests for SVG trust badges, API keys, action.yml default, sentinel, and matrix CLI."""

from __future__ import annotations

from pathlib import Path

import yaml
from click.testing import CliRunner

from agentgate.accounts.api_keys import APIKeyStore
from agentgate.cli.main import cli
from agentgate.reports.badge import render_status_badge_svg
from agentgate.runner.sentinel import run_canary_check
from agentgate.schema.scenario import AssertionSpec, ExecutionSpec, InputSpec, Scenario, TargetSpec


def test_action_yml_defaults_to_agentgate_studio() -> None:
    data = yaml.safe_load(Path("action.yml").read_text(encoding="utf-8"))
    assert data["inputs"]["agentgate-version"]["default"] == "agentgate-studio"


def test_svg_badge_escapes_html_and_renders_valid_svg() -> None:
    svg = render_status_badge_svg("AgentGate <script>", "PASS 100%", color="#16a34a")
    assert svg.startswith("<svg ")
    assert "<script>" not in svg
    assert "&lt;script&gt;" in svg
    assert "PASS 100%" in svg


def test_api_key_store_lifecycle(tmp_path: Path) -> None:
    store = APIKeyStore(tmp_path / "api_keys.json")
    created = store.create_key("github-actions", workspace_id="ws-1")
    raw_key = created["api_key"]
    assert raw_key.startswith("agk_")
    # Plaintext is not returned on list
    listed = store.list_keys("ws-1")
    assert len(listed) == 1
    assert "api_key" not in listed[0]

    verified = store.verify_key(raw_key)
    assert verified is not None
    assert verified["label"] == "github-actions"
    assert store.verify_key("agk_wrong") is None

    assert store.revoke_key(created["id"]) is True
    assert store.verify_key(raw_key) is None


def test_canary_sentinel_detects_cost_drift() -> None:
    sc = Scenario(
        name="canary-sc",
        target=TargetSpec(type="python", entrypoint="examples.support_agent.agent:handle_message"),
        execution=ExecutionSpec(runs=1, tool_cache="off"),
        input=InputSpec(prompt="Order ORD-1042 arrived damaged. Issue a refund."),
        assertions=[AssertionSpec.model_validate({"type": "must_call", "tool": "lookup_order"})],
    )
    ok_res = run_canary_check([sc], baseline_pass_rate=1.0, max_cost_usd=0.05)
    assert ok_res["healthy"] is True

    drift_res = run_canary_check([sc], baseline_pass_rate=1.0, max_cost_usd=0.000001)
    assert drift_res["healthy"] is False
    assert any("Cost drifted" in d for d in drift_res["drifts"])


def test_matrix_cli_runs_cleanly() -> None:
    runner = CliRunner()
    res = runner.invoke(
        cli,
        ["matrix", "examples/scenarios/01_refund_policy.yaml", "--models", "m1,m2", "--runs", "1"],
    )
    assert res.exit_code == 0
    assert "Multi-Model Matrix" in res.output
    assert "Optimal" in res.output
