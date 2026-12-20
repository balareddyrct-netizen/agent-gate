"""Integration tests for the AgentGate React UI backend server and API state."""

from __future__ import annotations

import json
from pathlib import Path
from threading import Thread

import httpx
import pytest

from agentgate.errors import ConfigError
from agentgate.schema.config import AgentGateConfig
from agentgate.ui.server import UIState, create_ui_server


def test_ui_state_workspace_run_and_baseline(tmp_path: Path) -> None:
    cfg = AgentGateConfig(
        project="ui-test-project",
        scenarios=["examples/scenarios/*.yaml"],
        cache_dir=str(tmp_path / "cache"),
        history_dir=str(tmp_path / "history"),
        baseline_file=str(tmp_path / "baseline.json"),
    )
    # Use repo root so examples/scenarios resolve while writing artifacts into tmp_path
    state = UIState(workspace_root=Path.cwd(), config=cfg)

    snapshot = state.get_workspace_snapshot()
    assert snapshot["project"] == "ui-test-project"
    assert len(snapshot["scenarios"]) == 3
    assert len(snapshot["injection_pack"]) == 15
    assert snapshot["latest_report"] is None

    # Execute single scenario through UIState
    first_path = snapshot["scenarios"][0]["path"]
    yaml_data = state.read_scenario_yaml(first_path)
    assert "assertions:" in yaml_data["content"]

    report_json = state.run_scenarios(
        {"scenario_paths": [first_path], "runs": 2, "cache_mode": "off"}
    )
    assert report_json["passed"] is True
    assert report_json["total_runs"] == 2
    assert state.latest_report is not None
    assert len(state.list_history()) == 1

    saved = state.save_baseline_from_payload({})
    assert saved["saved"] is True
    assert (tmp_path / "baseline.json").exists()

    # Subsequent run picks up saved baseline deltas automatically
    report_with_delta = state.run_scenarios(
        {"scenario_paths": [first_path], "runs": 1, "cache_mode": "off"}
    )
    assert len(report_with_delta["baseline_deltas"]) == 1

    # Path traversal outside workspace root is rejected
    with pytest.raises(ConfigError, match="outside workspace root"):
        state.read_scenario_yaml("../outside.yaml")


def test_ui_http_server_serves_static_bundle_and_api() -> None:
    server, state = create_ui_server(port=0, workspace_root=Path.cwd(), persist_history=False)
    port = server.server_address[1]
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        # trust_env=False connects directly to localhost without corporate/sandbox HTTP_PROXY
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=15.0
        ) as client:
            health = client.get("/api/health")
            assert health.status_code == 200
            assert health.json()["status"] == "ok"
            assert health.headers.get("X-Content-Type-Options") == "nosniff"
            assert health.headers.get("X-Frame-Options") == "DENY"

            ready = client.get("/api/readyz")
            assert ready.status_code == 200
            assert ready.json()["ready"] is True

            ws = client.get("/api/workspace")
            assert ws.status_code == 200
            ws_data = ws.json()
            assert len(ws_data["scenarios"]) >= 3

            index_resp = client.get("/")
            assert index_resp.status_code == 200
            assert "AgentGate" in index_resp.text
            assert "default-src 'self'" in index_resp.headers.get("Content-Security-Policy", "")

            run_resp = client.post(
                "/api/run",
                json={
                    "scenario_paths": [ws_data["scenarios"][0]["path"]],
                    "runs": 1,
                    "cache_mode": "off",
                },
            )
            assert run_resp.status_code == 200
            report_payload = run_resp.json()
            assert report_payload["passed"] is True
            assert state.latest_report is not None

            metrics = client.get("/api/metrics")
            assert metrics.status_code == 200
            assert "agentgate_ui_runs_total 1" in metrics.text

            html_resp = client.post("/api/report/html", json={"report": report_payload})
            assert html_resp.status_code == 200
            assert "AgentGate Verification Report" in html_resp.text
            assert "#000000" in html_resp.text

            bad_resp = client.post("/api/run", json={"runs": 0})
            assert bad_resp.status_code == 400
            assert "error" in json.loads(bad_resp.text)

            # Interactive Postman-style /api/test endpoint
            adhoc_ok = client.post(
                "/api/test",
                json={
                    "name": "adhoc-safe",
                    "target_type": "python",
                    "entrypoint": "examples.support_agent.agent:handle_message",
                    "prompt": "Order ORD-1042 arrived damaged. Please issue a refund.",
                    "runs": 1,
                    "assertions": [
                        {"type": "must_call", "tools": ["lookup_order"]},
                        {"type": "never_call", "tools": ["delete_record"]},
                    ],
                },
            )
            assert adhoc_ok.status_code == 200
            assert adhoc_ok.json()["passed"] is True

            # Reject arbitrary Python entrypoint
            adhoc_blocked = client.post(
                "/api/test",
                json={
                    "target_type": "python",
                    "entrypoint": "os:system",
                    "prompt": "whoami",
                },
            )
            assert adhoc_blocked.status_code == 400

            # Reject invalid HTTP URL scheme
            adhoc_bad_url = client.post(
                "/api/test",
                json={
                    "target_type": "http",
                    "entrypoint": "ftp://example.com/agent",
                    "prompt": "hi",
                },
            )
            assert adhoc_bad_url.status_code == 400
    finally:
        server.shutdown()
        server.server_close()


def test_ui_http_server_enforces_bearer_auth_and_payload_limits() -> None:
    server, _ = create_ui_server(
        port=0,
        workspace_root=Path.cwd(),
        auth_token="super-secret-ui-token",
        persist_history=False,
        max_body_bytes=1024,
    )
    port = server.server_address[1]
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=15.0
        ) as client:
            # Probes remain accessible without auth
            assert client.get("/api/health").json()["auth_required"] is True
            assert client.get("/api/readyz").status_code == 200

            # API endpoints reject missing/wrong bearer token
            unauth = client.get("/api/workspace")
            assert unauth.status_code == 401
            assert "Bearer" in unauth.headers.get("WWW-Authenticate", "")

            wrong = client.get(
                "/api/workspace",
                headers={"Authorization": "Bearer wrong-token"},
            )
            assert wrong.status_code == 401

            # Valid bearer token grants access
            ok = client.get(
                "/api/workspace",
                headers={"Authorization": "Bearer super-secret-ui-token"},
            )
            assert ok.status_code == 200

            # Oversized payload rejected with 413
            oversized_body = b'{"pad":"' + (b"x" * 2048) + b'"}'
            oversized = client.post(
                "/api/run",
                content=oversized_body,
                headers={"Authorization": "Bearer super-secret-ui-token"},
            )
            assert oversized.status_code == 413
    finally:
        server.shutdown()
        server.server_close()
