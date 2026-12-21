"""Integration tests for production OTP guards, workspace isolation, and request IDs."""

from __future__ import annotations

from pathlib import Path
from threading import Thread

import httpx
import pytest

from agentgate.ui.server import create_ui_server


def test_production_otp_guard_and_tenant_isolation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AGENTGATE_ENV", "production")
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("TWILIO_ACCOUNT_SID", raising=False)

    cfg_file = tmp_path / "agentgate.yaml"
    cfg_file.write_text(
        f'version: "1"\nproject: "hardening-test"\n'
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
            base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=10.0
        ) as client:
            health = client.get("/api/health")
            assert health.status_code == 200
            assert health.json()["env"] == "production"
            assert health.headers.get("X-Request-Id")

            # OTP without SMTP/SMS must fail closed in production
            otp_resp = client.post(
                "/api/auth/otp/send",
                json={"channel": "email", "target": "user@example.com"},
            )
            assert otp_resp.status_code == 400
            assert "dev_code" not in otp_resp.json()

            # Register User A & User B
            reg_a = client.post(
                "/api/auth/register",
                json={"email": "a@example.com", "name": "Alice", "password": "password-a"},
            )
            reg_b = client.post(
                "/api/auth/register",
                json={"email": "b@example.com", "name": "Bob", "password": "password-b"},
            )
            assert reg_a.status_code == 200
            assert reg_b.status_code == 200

            ws_a = reg_a.json()["workspaces"][0]["id"]
            hdr_a = {"Authorization": f"Bearer {reg_a.json()['token']}"}
            hdr_b = {"Authorization": f"Bearer {reg_b.json()['token']}"}

            # Alice can access her own workspace environments
            assert (
                client.get(f"/api/workspaces/{ws_a}/environments", headers=hdr_a).status_code == 200
            )

            # Bob is blocked with 403 Forbidden on Alice's workspace
            assert (
                client.get(f"/api/workspaces/{ws_a}/environments", headers=hdr_b).status_code == 403
            )
            assert (
                client.post(
                    f"/api/workspaces/{ws_a}/environments",
                    headers=hdr_b,
                    json={"name": "Evil", "variables": []},
                ).status_code
                == 403
            )
            assert (
                client.delete(
                    f"/api/workspaces/{ws_a}/environments/env-fake",
                    headers=hdr_b,
                ).status_code
                == 403
            )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)
