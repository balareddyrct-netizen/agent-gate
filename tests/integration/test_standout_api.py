"""Integration tests for /api/redteam/run, /api/trace/freeze, /api/policy/compile, and CLI."""

from __future__ import annotations

from pathlib import Path
from threading import Thread

import httpx
from click.testing import CliRunner

from agentgate.cli.main import cli
from agentgate.ui.server import create_ui_server


def test_standout_api_endpoints(tmp_path: Path) -> None:
    cfg_file = tmp_path / "agentgate.yaml"
    cfg_file.write_text(
        f'version: "1"\nproject: "standout-api"\n'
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
            rt = client.post("/api/redteam/run", json={"target": "vulnerable", "rounds": 3})
            assert rt.status_code == 200
            assert rt.json()["compromised_count"] >= 1

            pol = client.post(
                "/api/policy/compile",
                json={"policy": "Never call delete_record, no PII leaks, max 5 steps"},
            )
            assert pol.status_code == 200
            assert pol.json()["count"] >= 3

            frz = client.post(
                "/api/trace/freeze",
                json={
                    "name": "frozen-demo",
                    "trace": {
                        "trace_id": "trace-abc-123",
                        "scenario_name": "demo",
                        "run_index": 0,
                        "started_at": "2026-12-21T00:00:00Z",
                        "duration_ms": 25.0,
                        "steps": [],
                        "final_output": "ok",
                        "otel_spans": [],
                    },
                },
            )
            assert frz.status_code == 200
            assert 'tool_cache: "replay"' in frz.json()["yaml_content"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


def test_cli_redteam_defends_safe_scenario() -> None:
    runner = CliRunner()
    res = runner.invoke(
        cli,
        [
            "redteam",
            "examples/scenarios/01_refund_policy.yaml",
            "--rounds",
            "3",
        ],
    )
    assert res.exit_code == 0
    assert "100.0%" in res.output
