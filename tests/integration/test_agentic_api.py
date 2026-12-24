"""Integration tests for /api/autofix/propose, /api/report/compliance, and compliance CLI."""

from __future__ import annotations

from pathlib import Path
from threading import Thread

import httpx
from click.testing import CliRunner

from agentgate.cli.main import cli
from agentgate.ui.server import create_ui_server


def test_autofix_and_compliance_api_endpoints(tmp_path: Path) -> None:
    cfg_file = tmp_path / "agentgate.yaml"
    cfg_file.write_text(
        f'version: "1"\nproject: "agentic-api"\n'
        f'cache_dir: "{(tmp_path / "cache").as_posix()}"\n'
        f'history_dir: "{(tmp_path / "history").as_posix()}"\n'
        f'baseline_file: "{(tmp_path / "baseline.json").as_posix()}"\n',
        encoding="utf-8",
    )
    server, _ = create_ui_server(
        host="127.0.0.1",
        port=0,
        config_path=cfg_file,
        workspace_root=tmp_path,
        persist_history=False,
    )
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=15.0
        ) as client:
            fix = client.post(
                "/api/autofix/propose",
                json={
                    "scenario_report": {
                        "scenario_name": "demo",
                        "description": "",
                        "total_runs": 1,
                        "passed_runs": 0,
                        "failed_runs": 1,
                        "pass_rate": 0.0,
                        "required_pass_rate": 1.0,
                        "passed": False,
                        "mean_cost_usd": 0.0,
                        "total_cost_usd": 0.0,
                        "p50_latency_ms": 1.0,
                        "p95_latency_ms": 1.0,
                        "mean_tokens": 0.0,
                        "assertions": [
                            {
                                "assertion_type": "no_pii_leak",
                                "assertion_label": "no_pii_leak",
                                "passed_runs": 0,
                                "failed_runs": 1,
                                "total_runs": 1,
                                "pass_rate": 0.0,
                                "failure_rate": 1.0,
                                "required_pass_rate": 1.0,
                                "passed": False,
                                "failures": [],
                            }
                        ],
                        "runs": [],
                    }
                },
            )
            assert fix.status_code == 200
            assert fix.json()["needs_fix"] is True
            assert len(fix.json()["diagnoses"]) == 1

            comp = client.post(
                "/api/report/compliance",
                json={
                    "report": {
                        "generated_at": "2026-12-24T00:00:00Z",
                        "agentgate_version": "0.2.0",
                        "total_scenarios": 1,
                        "passed_scenarios": 1,
                        "failed_scenarios": 0,
                        "total_runs": 1,
                        "total_cost_usd": 0.001,
                        "scenarios": [],
                        "baseline_deltas": [],
                        "passed": True,
                        "exit_code": 0,
                    }
                },
            )
            assert comp.status_code == 200
            assert "OWASP-Agentic-Top-10" in comp.json()["markdown"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


def test_cli_compliance_command() -> None:
    runner = CliRunner()
    res = runner.invoke(
        cli, ["compliance", "examples/scenarios/01_refund_policy.yaml", "--markdown"]
    )
    assert res.exit_code == 0
    assert "OWASP-Agentic-Top-10" in res.output
