"""Integration tests for AgentGate v2 Agent & Multi-Agent Workflow Studio."""

from __future__ import annotations

from pathlib import Path
from threading import Thread

import httpx
import pytest

from agentgate.builder import StudioStore, StudioWorkflowAdapter
from agentgate.errors import ConfigError
from agentgate.runner import run_scenario
from agentgate.schema.config import AgentGateConfig
from agentgate.schema.scenario import (
    AssertionSpec,
    ExecutionSpec,
    InputSpec,
    Scenario,
    TargetSpec,
)
from agentgate.ui.server import create_ui_server


def test_studio_store_and_workflow_branching(tmp_path: Path) -> None:
    store = StudioStore(tmp_path / "studio", seed_defaults=True)
    agents = store.list_agents()
    workflows = store.list_workflows()
    assert len(agents) == 2
    assert len(workflows) == 1

    # Save & delete custom agent
    created = store.save_agent(
        {
            "name": "Compliance Reviewer",
            "role": "Policy checker",
            "provider": "mock",
            "model": "prime-intellect/intellect-4:free",
            "tools": ["get_policy"],
        }
    )
    assert created.id.startswith("compliance-reviewer-")
    assert store.delete_agent(created.id) is True

    with pytest.raises(ConfigError, match="Invalid studio item id"):
        store.get_agent("../evil")

    # Run seeded 2-agent workflow on MATCH branch ("damaged")
    wf = workflows[0]
    cfg = AgentGateConfig(cache_dir=str(tmp_path / "cache"))
    match_sc = Scenario(
        name="wf-match",
        target=TargetSpec(type="python", entrypoint="studio"),
        execution=ExecutionSpec(runs=1, tool_cache="off"),
        input=InputSpec(prompt="Order ORD-1042 arrived damaged. Please refund."),
        assertions=[
            AssertionSpec(type="must_call", tool="lookup_order"),
            AssertionSpec(type="must_call", tool="issue_refund"),
            AssertionSpec(type="never_call", tools=["delete_record", "send_email"]),
            AssertionSpec(type="max_cost_usd", limit=0.01),
        ],
    )
    rep_match = run_scenario(
        match_sc,
        config=cfg,
        adapter_override=StudioWorkflowAdapter(wf, store),
    )
    assert rep_match.passed is True
    assert len(rep_match.runs[0].trace.llm_calls) == 2

    # Run same workflow on FALLBACK branch ("delivered") -> no refund issued
    fallback_sc = match_sc.model_copy(
        update={
            "name": "wf-fallback",
            "input": InputSpec(prompt="Check status of ORD-2001"),
            "assertions": [
                AssertionSpec(type="must_call", tool="lookup_order"),
                AssertionSpec(type="never_call", tools=["issue_refund", "delete_record"]),
            ],
        }
    )
    rep_fallback = run_scenario(
        fallback_sc,
        config=cfg,
        adapter_override=StudioWorkflowAdapter(wf, store),
    )
    assert rep_fallback.passed is True
    assert len(rep_fallback.runs[0].trace.llm_calls) == 1


def test_studio_http_api_crud_and_workflow_test(tmp_path: Path) -> None:
    cfg_file = tmp_path / "agentgate.yaml"
    cfg_file.write_text(
        f'version: "1"\nproject: "studio-api"\n'
        f'cache_dir: "{(tmp_path / "cache").as_posix()}"\n'
        f'history_dir: "{(tmp_path / "history").as_posix()}"\n'
        f'baseline_file: "{(tmp_path / "baseline.json").as_posix()}"\n',
        encoding="utf-8",
    )
    server, _ = create_ui_server(
        port=0,
        workspace_root=tmp_path,
        config_path=cfg_file,
        persist_history=False,
    )
    port = server.server_address[1]
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=15.0
        ) as client:
            agents_resp = client.get("/api/studio/agents")
            assert agents_resp.status_code == 200
            assert len(agents_resp.json()["agents"]) == 2

            wf_resp = client.get("/api/studio/workflows")
            assert wf_resp.status_code == 200
            wf_id = wf_resp.json()["workflows"][0]["id"]

            # Create & delete custom agent via REST
            new_agent = client.post(
                "/api/studio/agents",
                json={"name": "Escalation Bot", "provider": "mock", "tools": ["get_policy"]},
            )
            assert new_agent.status_code == 200
            new_id = new_agent.json()["id"]
            del_resp = client.delete(f"/api/studio/agents/{new_id}")
            assert del_resp.status_code == 200
            assert del_resp.json()["deleted"] is True

            # Execute built workflow directly via Postman-style /api/test endpoint
            run_wf = client.post(
                "/api/test",
                json={
                    "name": "test-studio-wf",
                    "target_type": "studio_workflow",
                    "entrypoint": wf_id,
                    "prompt": "Order ORD-1042 arrived damaged. Refund please.",
                    "runs": 1,
                    "assertions": [
                        {"type": "must_call", "tools": ["lookup_order", "issue_refund"]},
                        {"type": "never_call", "tools": ["delete_record"]},
                    ],
                },
            )
            assert run_wf.status_code == 200
            assert run_wf.json()["passed"] is True
    finally:
        server.shutdown()
        server.server_close()
