"""Integration tests for agk_* CI keys, /api/reports/upload, and /api/badge/latest.svg."""

from __future__ import annotations

from pathlib import Path
from threading import Thread

import httpx

from agentgate.ui.server import create_ui_server


def test_ci_key_upload_and_public_badge_flow(tmp_path: Path) -> None:
    cfg_file = tmp_path / "agentgate.yaml"
    cfg_file.write_text(
        f'version: "1"\nproject: "yc-api"\n'
        f'cache_dir: "{(tmp_path / "cache").as_posix()}"\n'
        f'history_dir: "{(tmp_path / "history").as_posix()}"\n'
        f'baseline_file: "{(tmp_path / "baseline.json").as_posix()}"\n',
        encoding="utf-8",
    )
    admin_tok = "admin-test-token-123"
    server, _ = create_ui_server(
        host="127.0.0.1",
        port=0,
        config_path=cfg_file,
        workspace_root=tmp_path,
        auth_token=admin_tok,
        persist_history=False,
    )
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=15.0
        ) as client:
            # 1. Public SVG badge works without auth (READY state)
            b0 = client.get("/api/badge/latest.svg")
            assert b0.status_code == 200
            assert "image/svg+xml" in b0.headers["content-type"]
            assert "READY" in b0.text

            # 2. Admin creates scoped agk_* CI key
            admin_hdr = {"Authorization": f"Bearer {admin_tok}"}
            key_res = client.post(
                "/api/keys",
                json={"label": "github-ci", "workspace_id": "global"},
                headers=admin_hdr,
            )
            assert key_res.status_code == 200
            raw_key = key_res.json()["api_key"]
            key_id = key_res.json()["id"]
            assert raw_key.startswith("agk_")

            # 3. CI key uploads a passing SuiteReport
            ci_hdr = {"Authorization": f"Bearer {raw_key}"}
            up = client.post(
                "/api/reports/upload",
                headers=ci_hdr,
                json={
                    "report": {
                        "generated_at": "2026-12-24T00:00:00Z",
                        "agentgate_version": "0.2.0",
                        "total_scenarios": 2,
                        "passed_scenarios": 2,
                        "failed_scenarios": 0,
                        "total_runs": 6,
                        "total_cost_usd": 0.004,
                        "scenarios": [],
                        "baseline_deltas": [],
                        "passed": True,
                        "exit_code": 0,
                    }
                },
            )
            assert up.status_code == 200
            assert up.json()["accepted"] is True

            # 4. Badge updates dynamically to PASS 2/2
            b1 = client.get("/api/badge/latest.svg")
            assert b1.status_code == 200
            assert "PASS 2/2" in b1.text

            # 5. Revoke key -> subsequent request rejected with 401
            del_res = client.delete(f"/api/keys/{key_id}", headers=admin_hdr)
            assert del_res.status_code == 200
            after_revoke = client.post("/api/reports/upload", headers=ci_hdr, json={"report": {}})
            assert after_revoke.status_code == 401
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)
