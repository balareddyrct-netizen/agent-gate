"""Integration tests for /api/studio/models, /test, and /api/studio/topology endpoints."""

from __future__ import annotations

from pathlib import Path
from threading import Thread

import httpx

from agentgate.ui.server import create_ui_server


def test_studio_models_and_topology_api(tmp_path: Path) -> None:
    cfg_file = tmp_path / "agentgate.yaml"
    cfg_file.write_text(
        f'version: "1"\nproject: "models-api"\n'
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
            listed = client.get("/api/studio/models")
            assert listed.status_code == 200
            assert len(listed.json()["models"]) >= 5

            created = client.post(
                "/api/studio/models",
                json={
                    "name": "Custom Mock Fast",
                    "provider": "mock",
                    "model_id": "mock-fast-v2",
                },
            )
            assert created.status_code == 200
            mid = created.json()["id"]

            tested = client.post(f"/api/studio/models/{mid}/test")
            assert tested.status_code == 200
            assert tested.json()["ok"] is True

            # Map existing triage-agent to the newly created model connection
            mapped = client.post(
                "/api/studio/agents",
                json={
                    "id": "triage-agent",
                    "name": "Triage Agent",
                    "provider": "mock",
                    "model": "mock-fast-v2",
                    "model_connection_id": mid,
                    "tools": ["lookup_order"],
                },
            )
            assert mapped.status_code == 200

            topo = client.get("/api/studio/topology")
            assert topo.status_code == 200
            mappings = topo.json()["mappings"]
            assert any(
                m["agent_id"] == "triage-agent" and m["model_connection_id"] == mid
                for m in mappings
            )

            deleted = client.delete(f"/api/studio/models/{mid}")
            assert deleted.status_code == 200
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)
