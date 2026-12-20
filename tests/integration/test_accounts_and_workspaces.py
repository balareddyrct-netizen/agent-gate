"""Integration tests for accounts, login sessions, workspaces, and synced environments."""

from __future__ import annotations

from pathlib import Path
from threading import Thread

import httpx

from agentgate.ui.server import create_ui_server


def test_accounts_workspaces_and_environments_flow(tmp_path: Path) -> None:
    cfg_file = tmp_path / "agentgate.yaml"
    cfg_file.write_text(
        f'version: "1"\nproject: "acct-test"\n'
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
        auth_token="admin-secret-token",
        persist_history=False,
    )
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=10.0
        ) as client:
            # Unauthenticated access to /api/workspace is blocked
            assert client.get("/api/workspace").status_code == 401

            # Register a new account (public endpoint)
            reg = client.post(
                "/api/auth/register",
                json={
                    "email": "alice@example.com",
                    "name": "Alice Smith",
                    "password": "super-secret-password",
                },
            )
            assert reg.status_code == 200
            reg_data = reg.json()
            token = reg_data["token"]
            assert token.startswith("ag_")
            assert "password_hash" not in reg_data["user"]
            assert len(reg_data["workspaces"]) == 1
            ws_id = reg_data["workspaces"][0]["id"]

            # Verify password and raw token are never stored in plaintext on disk
            state_file = tmp_path / "accounts" / "state.json"
            assert state_file.exists()
            raw_state = state_file.read_text(encoding="utf-8")
            assert "super-secret-password" not in raw_state
            assert token not in raw_state

            # Wrong password rejected
            bad_login = client.post(
                "/api/auth/login",
                json={"email": "alice@example.com", "password": "wrong-password"},
            )
            assert bad_login.status_code == 400

            # Valid session token unlocks /api/workspace
            headers = {"Authorization": f"Bearer {token}"}
            ws_snap = client.get("/api/workspace", headers=headers)
            assert ws_snap.status_code == 200

            # /api/auth/me returns user and workspaces
            me = client.get("/api/auth/me", headers=headers)
            assert me.status_code == 200
            assert me.json()["user"]["email"] == "alice@example.com"

            # Create a second workspace and save an environment in it
            new_ws = client.post("/api/workspaces", headers=headers, json={"name": "Production QA"})
            assert new_ws.status_code == 200
            ws2_id = new_ws.json()["id"]

            saved_env = client.post(
                f"/api/workspaces/{ws2_id}/environments",
                headers=headers,
                json={
                    "name": "Staging",
                    "variables": [{"key": "base_url", "value": "https://staging.example.com"}],
                },
            )
            assert saved_env.status_code == 200
            env_id = saved_env.json()["id"]

            envs_resp = client.get(f"/api/workspaces/{ws2_id}/environments", headers=headers)
            assert envs_resp.status_code == 200
            env_names = {e["name"] for e in envs_resp.json()["environments"]}
            assert "Development" in env_names
            assert "Staging" in env_names

            # Delete environment and workspace
            assert (
                client.delete(
                    f"/api/workspaces/{ws2_id}/environments/{env_id}", headers=headers
                ).status_code
                == 200
            )
            assert client.delete(f"/api/workspaces/{ws2_id}", headers=headers).status_code == 200
            assert ws_id != ws2_id

            # Logout revokes session token
            assert client.post("/api/auth/logout", headers=headers).status_code == 200
            assert client.get("/api/workspace", headers=headers).status_code == 401
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)
