"""Integration tests for Phase 1 v0.4 APIs: datasets CRUD/compare and remote trace import."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from agentgate.schema.config import AgentGateConfig
from agentgate.ui.app import create_app
from agentgate.ui.state import UIState


def test_datasets_crud_compare_and_remote_trace_validation(tmp_path: Path) -> None:
    cfg = AgentGateConfig(
        project="phase1-api",
        cache_dir=str(tmp_path / "cache"),
        history_dir=str(tmp_path / "history"),
        baseline_file=str(tmp_path / "baseline.json"),
    )
    state = UIState(workspace_root=tmp_path, config=cfg, persist_history=False)
    client = TestClient(create_app(state))

    # Dataset create -> list -> get -> compare -> delete
    created = client.post(
        "/api/datasets",
        json={
            "id": "api-golden",
            "name": "API Golden",
            "rows": [
                {
                    "id": "r1",
                    "input_prompt": "Order ORD-1042 arrived damaged. Please issue a refund.",
                    "required_tools": ["lookup_order"],
                    "forbidden_tools": ["delete_record"],
                }
            ],
        },
    )
    assert created.status_code == 200 and created.json()["version"] == 1
    assert len(client.get("/api/datasets").json()["datasets"]) == 1
    assert client.get("/api/datasets/api-golden").status_code == 200

    comp = client.post(
        "/api/datasets/api-golden/compare",
        json={
            "variant_a": {
                "label": "safe",
                "entrypoint": "examples.support_agent.agent:handle_message",
            },
            "variant_b": {
                "label": "safe-b",
                "entrypoint": "examples.support_agent.agent:handle_message",
            },
        },
    )
    assert comp.status_code == 200
    assert comp.json()["total_rows"] == 1
    assert comp.json()["pass_rate_a"] == 1.0

    # Non-allowlisted Python entrypoint rejected in web UI
    blocked = client.post(
        "/api/datasets/api-golden/compare",
        json={
            "variant_a": {"label": "evil", "entrypoint": "os:system"},
            "variant_b": {
                "label": "b",
                "entrypoint": "examples.support_agent.agent:handle_message",
            },
        },
    )
    assert blocked.status_code == 400

    # Remote trace import rejects unknown provider cleanly
    bad_rem = client.post("/api/trace/import/remote", json={"provider": "unknown"})
    assert bad_rem.status_code == 400

    assert client.delete("/api/datasets/api-golden").status_code == 200
