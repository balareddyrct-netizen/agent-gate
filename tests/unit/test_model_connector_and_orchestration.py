"""Unit tests for ModelConnection store, connectivity probes, and 4 orchestration modes."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from agentgate.builder.connector import test_model_connection as probe_model_connection
from agentgate.builder.executor import StudioWorkflowAdapter
from agentgate.builder.models import (
    ModelConnection,
    WorkflowDefinition,
    WorkflowEdge,
    WorkflowNode,
)
from agentgate.builder.store import StudioStore
from agentgate.schema.scenario import InputSpec, Scenario, TargetSpec
from agentgate.trace.collector import AgentGateContext


def test_studio_store_seeds_models_and_topology(tmp_path: Path) -> None:
    store = StudioStore(tmp_path / "studio", seed_defaults=True)
    models = store.list_models_with_status()
    ids = {m["id"] for m in models}
    assert {
        "mock-local",
        "openrouter-free",
        "openai-mini",
        "anthropic-sonnet",
        "ollama-local",
    } <= ids

    topo = store.get_topology_summary()
    assert topo["stats"]["agents_count"] >= 2
    assert topo["stats"]["models_count"] >= 5
    assert topo["stats"]["mappings_count"] >= 2


def test_model_connection_probe_mock_missing_key_and_http(monkeypatch: pytest.MonkeyPatch) -> None:
    mock_conn = ModelConnection(id="m1", name="Mock", provider="mock", model_id="mock-v1")
    assert probe_model_connection(mock_conn)["ok"] is True

    monkeypatch.delenv("MISSING_TEST_KEY", raising=False)
    missing = ModelConnection(
        id="m2",
        name="Missing",
        provider="openai",
        model_id="gpt-4o-mini",
        base_url="https://api.openai.com/v1",
        api_key_env="MISSING_TEST_KEY",
    )
    res_miss = probe_model_connection(missing)
    assert res_miss["ok"] is False
    assert res_miss["status"] == "missing_key"

    monkeypatch.setenv("FAKE_ANTHROPIC_KEY", "sk-ant-test")
    anth = ModelConnection(
        id="m3",
        name="Anthropic",
        provider="anthropic",
        model_id="claude-3-5-sonnet-latest",
        base_url="https://api.anthropic.com/v1",
        api_key_env="FAKE_ANTHROPIC_KEY",
    )
    transport = httpx.MockTransport(lambda _req: httpx.Response(200, json={"data": []}))
    res_ok = probe_model_connection(anth, transport=transport)
    assert res_ok["ok"] is True
    assert res_ok["status"] == "connected"


@pytest.mark.parametrize("mode", ["graph", "sequential", "supervisor", "parallel"])
def test_workflow_orchestration_modes(tmp_path: Path, mode: str) -> None:
    store = StudioStore(tmp_path / "studio", seed_defaults=True)
    wf = WorkflowDefinition(
        id=f"wf-{mode}",
        name=f"Flow {mode}",
        orchestration_mode=mode,  # type: ignore[arg-type]
        supervisor_agent_id="triage-agent" if mode == "supervisor" else None,
        entry_node_id="n1",
        nodes=[
            WorkflowNode(id="n1", kind="agent", label="Triage", agent_id="triage-agent"),
            WorkflowNode(id="n2", kind="agent", label="Refund", agent_id="refund-specialist"),
        ],
        edges=[WorkflowEdge(id="e1", source="n1", target="n2", label="next")],
    )
    store.save_workflow(wf.model_dump())
    sc = Scenario(
        name=f"sc-{mode}",
        target=TargetSpec(type="python", entrypoint=f"studio:workflow:wf-{mode}"),
        input=InputSpec(prompt="Order ORD-1042 arrived damaged. Please issue a refund."),
    )
    ctx = AgentGateContext(scenario_name=sc.name, run_index=0)
    out = StudioWorkflowAdapter(wf, store).invoke(sc, ctx)
    assert isinstance(out, str) and len(out) > 0
    trace = ctx.build_trace(final_output=out)
    assert len(trace.llm_calls) >= 2
