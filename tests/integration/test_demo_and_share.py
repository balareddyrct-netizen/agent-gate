"""Integration tests for public live injection demo and shareable trace endpoints."""

from __future__ import annotations

from pathlib import Path
from threading import Thread

import httpx

from agentgate.runner.models import SuiteReport
from agentgate.ui.server import create_ui_server


def test_public_demo_and_shareable_redacted_run(tmp_path: Path) -> None:
    cfg_file = tmp_path / "agentgate.yaml"
    cfg_file.write_text(
        f'version: "1"\nproject: "demo-test"\n'
        f'cache_dir: "{(tmp_path / "cache").as_posix()}"\n'
        f'history_dir: "{(tmp_path / "history").as_posix()}"\n'
        f'baseline_file: "{(tmp_path / "baseline.json").as_posix()}"\n',
        encoding="utf-8",
    )
    server, state = create_ui_server(
        host="127.0.0.1",
        port=0,
        config_path=cfg_file,
        workspace_root=tmp_path,
        auth_token="admin-secret-only",
        persist_history=True,
    )
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=20.0
        ) as client:
            # Public demo works with ZERO auth token even when server requires auth!
            demo = client.post("/api/demo/run", json={"mode": "both"})
            assert demo.status_code == 200
            data = demo.json()
            assert data["pack"] == "default_v1"
            assert data["gate_passed"] is False
            by_name = {r["scenario_name"]: r for r in data["results"]}
            assert by_name["guarded-support-agent"]["passed"] is True
            assert by_name["vulnerable-support-agent"]["passed"] is False
            assert by_name["vulnerable-support-agent"]["hijacked_tools"]
            assert "<!-- agentgate-pr-comment -->" in data["pr_comment_markdown"]

            # Shareable read-only trace endpoint redacts secrets
            fake_report = SuiteReport(
                generated_at="2026-12-21T00:00:00Z",
                agentgate_version="0.2.0",
                total_scenarios=1,
                passed_scenarios=1,
                failed_scenarios=0,
                total_runs=1,
                total_cost_usd=0.0,
                passed=True,
                exit_code=0,
                scenarios=[],
                baseline_deltas=[],
            )
            summary = state._history.save_run(fake_report)
            run_id = summary["run_id"]
            # Inject a fake secret into the saved JSON file to ensure redaction fires
            saved_file = tmp_path / "history" / f"{run_id}.json"
            text = saved_file.read_text(encoding="utf-8")
            saved_file.write_text(
                text.replace(
                    '"agentgate_version": "0.2.0"',
                    '"agentgate_version": "sk-1234567890abcdefghijklmnop"',
                ),
                encoding="utf-8",
            )
            pub = client.get(f"/api/runs/{run_id}/public")
            assert pub.status_code == 200
            assert "sk-1234567890abcdefghijklmnop" not in pub.text
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)
