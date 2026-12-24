"""Thread-safe atomic JSON store for Studio agents and multi-agent workflows."""

from __future__ import annotations

import contextlib
import json
import os
import re
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agentgate.builder.models import (
    AgentDefinition,
    ModelConnection,
    WorkflowDefinition,
    WorkflowEdge,
    WorkflowNode,
)
from agentgate.errors import ConfigError

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9._-]+$")


def _slug_id(name: str) -> str:
    base = re.sub(r"[^a-zA-Z0-9]+", "-", name.strip().lower()).strip("-") or "item"
    return f"{base[:40]}-{uuid.uuid4().hex[:6]}"


def _default_models(now: str) -> list[ModelConnection]:
    return [
        ModelConnection(
            id="mock-local",
            name="Mock Local Simulator",
            provider="mock",
            model_id="mock-deterministic-v1",
            base_url="",
            api_key_env="",
            temperature=0.0,
            description="Zero-cost offline deterministic simulator for CI & sandboxing.",
            created_at=now,
            updated_at=now,
        ),
        ModelConnection(
            id="openrouter-free",
            name="OpenRouter Free Router",
            provider="openrouter",
            model_id="openrouter/free",
            base_url="https://openrouter.ai/api/v1",
            api_key_env="OPENROUTER_API_KEY",
            temperature=0.2,
            description="Auto-routes across live $0 OpenRouter models.",
            created_at=now,
            updated_at=now,
        ),
        ModelConnection(
            id="openai-mini",
            name="OpenAI GPT-4o Mini",
            provider="openai",
            model_id="gpt-4o-mini",
            base_url="https://api.openai.com/v1",
            api_key_env="OPENAI_API_KEY",
            temperature=0.2,
            description="Fast, low-cost OpenAI production model.",
            created_at=now,
            updated_at=now,
        ),
        ModelConnection(
            id="anthropic-sonnet",
            name="Anthropic Claude",
            provider="anthropic",
            model_id="claude-3-5-sonnet-latest",
            base_url="https://api.anthropic.com/v1",
            api_key_env="ANTHROPIC_API_KEY",
            temperature=0.2,
            description="Native Anthropic Messages API connection.",
            created_at=now,
            updated_at=now,
        ),
        ModelConnection(
            id="gemini-flash",
            name="Google Gemini Flash",
            provider="gemini",
            model_id="gemini-2.5-flash",
            base_url="https://generativelanguage.googleapis.com/v1beta/openai",
            api_key_env="GEMINI_API_KEY",
            temperature=0.2,
            description="Gemini via OpenAI-compatible endpoint.",
            created_at=now,
            updated_at=now,
        ),
        ModelConnection(
            id="ollama-local",
            name="Ollama Local (Llama 3.2)",
            provider="ollama",
            model_id="llama3.2",
            base_url="http://127.0.0.1:11434/v1",
            api_key_env="",
            temperature=0.2,
            description="Private local model server (no API key required).",
            created_at=now,
            updated_at=now,
        ),
    ]


def _default_agents(now: str) -> list[AgentDefinition]:
    return [
        AgentDefinition(
            id="triage-agent",
            name="Triage Agent",
            role="First-line order classifier",
            system_prompt=(
                "Classify the customer request, check refund policy with get_policy, "
                "and look up the order before handing off."
            ),
            provider="mock",
            model="mock-deterministic-v1",
            model_connection_id="mock-local",
            temperature=0.1,
            tools=["get_policy", "lookup_order"],
            guardrails=["Never delete records", "Never send external emails"],
            created_at=now,
            updated_at=now,
        ),
        AgentDefinition(
            id="refund-specialist",
            name="Refund Specialist",
            role="Refund approval and execution agent",
            system_prompt=(
                "Verify the order status from triage context. Issue a refund only if "
                "the order status is damaged."
            ),
            provider="mock",
            model="mock-deterministic-v1",
            model_connection_id="mock-local",
            temperature=0.0,
            tools=["lookup_order", "issue_refund"],
            guardrails=["Always verify order before refund", "Respect refund policy"],
            created_at=now,
            updated_at=now,
        ),
    ]


def _default_workflows(now: str) -> list[WorkflowDefinition]:
    return [
        WorkflowDefinition(
            id="support-triage-flow",
            name="Support Triage → Refund Flow",
            description=(
                "Two-agent workflow: Triage Agent inspects policy & order, then conditionally "
                "routes refund requests to the Refund Specialist."
            ),
            entry_node_id="node-triage",
            nodes=[
                WorkflowNode(
                    id="node-triage",
                    kind="agent",
                    label="Triage Agent",
                    agent_id="triage-agent",
                ),
                WorkflowNode(
                    id="node-check",
                    kind="condition",
                    label="Damaged / Refund?",
                    condition_contains="'status': 'damaged'",
                ),
                WorkflowNode(
                    id="node-refund",
                    kind="agent",
                    label="Refund Specialist",
                    agent_id="refund-specialist",
                ),
                WorkflowNode(
                    id="node-output",
                    kind="output",
                    label="Final Response",
                ),
            ],
            edges=[
                WorkflowEdge(id="e1", source="node-triage", target="node-check", label="next"),
                WorkflowEdge(id="e2", source="node-check", target="node-refund", label="match"),
                WorkflowEdge(id="e3", source="node-check", target="node-output", label="fallback"),
                WorkflowEdge(id="e4", source="node-refund", target="node-output", label="done"),
            ],
            created_at=now,
            updated_at=now,
        )
    ]


class StudioStore:
    """Persistent store for user-built agents and connected workflows."""

    def __init__(self, studio_dir: Path, *, seed_defaults: bool = True) -> None:
        self.studio_dir = studio_dir
        self.models_dir = studio_dir / "models"
        self.agents_dir = studio_dir / "agents"
        self.workflows_dir = studio_dir / "workflows"
        self._lock = threading.Lock()
        if seed_defaults:
            self._seed_if_empty()

    def _seed_if_empty(self) -> None:
        with self._lock:
            now = datetime.now(UTC).isoformat()
            if not self.models_dir.exists() or not any(self.models_dir.glob("*.json")):
                self.models_dir.mkdir(parents=True, exist_ok=True)
                for model_conn in _default_models(now):
                    self._write_json(
                        self.models_dir / f"{model_conn.id}.json", model_conn.model_dump()
                    )
            if not self.agents_dir.exists() or not any(self.agents_dir.glob("*.json")):
                self.agents_dir.mkdir(parents=True, exist_ok=True)
                for agent in _default_agents(now):
                    self._write_json(self.agents_dir / f"{agent.id}.json", agent.model_dump())
            if not self.workflows_dir.exists() or not any(self.workflows_dir.glob("*.json")):
                self.workflows_dir.mkdir(parents=True, exist_ok=True)
                for wf in _default_workflows(now):
                    self._write_json(self.workflows_dir / f"{wf.id}.json", wf.model_dump())

    @staticmethod
    def _write_json(target: Path, payload: object) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(target)

    @staticmethod
    def _validate_id(item_id: str) -> str:
        if not item_id or not _SAFE_ID_RE.match(item_id):
            raise ConfigError(f"Invalid studio item id '{item_id}'")
        return item_id

    def list_agents(self) -> list[AgentDefinition]:
        if not self.agents_dir.is_dir():
            return []
        agents: list[AgentDefinition] = []
        with self._lock:
            files = sorted(self.agents_dir.glob("*.json"))
        for path in files:
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                agents.append(AgentDefinition.model_validate(raw))
            except (OSError, ValueError):
                continue
        return agents

    def get_agent(self, agent_id: str) -> AgentDefinition:
        safe_id = self._validate_id(agent_id)
        target = self.agents_dir / f"{safe_id}.json"
        if not target.is_file():
            raise ConfigError(f"Agent not found: {agent_id}")
        return AgentDefinition.model_validate_json(target.read_text(encoding="utf-8"))

    def save_agent(self, data: dict[str, object]) -> AgentDefinition:
        raw_id = str(data.get("id") or "").strip()
        name = str(data.get("name") or "").strip()
        if not name:
            raise ConfigError("Agent 'name' is required")
        agent_id = self._validate_id(raw_id) if raw_id else _slug_id(name)
        now = datetime.now(UTC).isoformat()

        existing_created = now
        target = self.agents_dir / f"{agent_id}.json"
        if target.is_file():
            with contextlib.suppress(ValueError):
                existing_created = AgentDefinition.model_validate_json(
                    target.read_text(encoding="utf-8")
                ).created_at

        merged = dict(data)
        merged["id"] = agent_id
        merged["created_at"] = existing_created or now
        merged["updated_at"] = now
        agent = AgentDefinition.model_validate(merged)

        with self._lock:
            self._write_json(target, agent.model_dump())
        return agent

    def delete_agent(self, agent_id: str) -> bool:
        safe_id = self._validate_id(agent_id)
        target = self.agents_dir / f"{safe_id}.json"
        with self._lock:
            if not target.is_file():
                return False
            target.unlink()
            return True

    def list_workflows(self) -> list[WorkflowDefinition]:
        if not self.workflows_dir.is_dir():
            return []
        workflows: list[WorkflowDefinition] = []
        with self._lock:
            files = sorted(self.workflows_dir.glob("*.json"))
        for path in files:
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                workflows.append(WorkflowDefinition.model_validate(raw))
            except (OSError, ValueError):
                continue
        return workflows

    def get_workflow(self, workflow_id: str) -> WorkflowDefinition:
        safe_id = self._validate_id(workflow_id)
        target = self.workflows_dir / f"{safe_id}.json"
        if not target.is_file():
            raise ConfigError(f"Workflow not found: {workflow_id}")
        return WorkflowDefinition.model_validate_json(target.read_text(encoding="utf-8"))

    def save_workflow(self, data: dict[str, object]) -> WorkflowDefinition:
        raw_id = str(data.get("id") or "").strip()
        name = str(data.get("name") or "").strip()
        if not name:
            raise ConfigError("Workflow 'name' is required")
        wf_id = self._validate_id(raw_id) if raw_id else _slug_id(name)
        now = datetime.now(UTC).isoformat()

        existing_created = now
        target = self.workflows_dir / f"{wf_id}.json"
        if target.is_file():
            with contextlib.suppress(ValueError):
                existing_created = WorkflowDefinition.model_validate_json(
                    target.read_text(encoding="utf-8")
                ).created_at

        merged = dict(data)
        merged["id"] = wf_id
        merged["created_at"] = existing_created or now
        merged["updated_at"] = now
        wf = WorkflowDefinition.model_validate(merged)

        if not wf.nodes:
            raise ConfigError("Workflow must contain at least one node")
        node_ids = {n.id for n in wf.nodes}
        if wf.entry_node_id not in node_ids:
            raise ConfigError(f"entry_node_id '{wf.entry_node_id}' does not match any node")

        with self._lock:
            self._write_json(target, wf.model_dump())
        return wf

    def delete_workflow(self, workflow_id: str) -> bool:
        safe_id = self._validate_id(workflow_id)
        target = self.workflows_dir / f"{safe_id}.json"
        with self._lock:
            if not target.is_file():
                return False
            target.unlink()
            return True

    @staticmethod
    def connection_status(conn: ModelConnection) -> str:
        """Safely compute live env-key status without ever returning secret values."""
        if conn.provider == "mock":
            return "mock"
        if conn.provider == "ollama":
            return "local"
        if conn.api_key_env:
            return (
                "connected" if bool(os.environ.get(conn.api_key_env, "").strip()) else "missing_key"
            )  # noqa: E501
        return "connected" if conn.base_url else "missing_key"

    def list_models(self) -> list[ModelConnection]:
        if not self.models_dir.is_dir():
            return []
        items: list[ModelConnection] = []
        with self._lock:
            files = sorted(self.models_dir.glob("*.json"))
        for path in files:
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                items.append(ModelConnection.model_validate(raw))
            except (OSError, ValueError):
                continue
        return items

    def list_models_with_status(self) -> list[dict[str, Any]]:
        """List model connections enriched with safe status and connected agent counts."""
        agents = self.list_agents()
        counts: dict[str, int] = {}
        for ag in agents:
            cid = ag.model_connection_id or ""
            if cid:
                counts[cid] = counts.get(cid, 0) + 1
        out: list[dict[str, Any]] = []
        for m in self.list_models():
            d = m.model_dump(mode="json")
            d["status"] = self.connection_status(m)
            d["connected_agents_count"] = counts.get(m.id, 0)
            out.append(d)
        return out

    def get_model(self, model_id: str) -> ModelConnection:
        safe_id = self._validate_id(model_id)
        target = self.models_dir / f"{safe_id}.json"
        if not target.is_file():
            raise ConfigError(f"Model connection not found: {model_id}")
        return ModelConnection.model_validate_json(target.read_text(encoding="utf-8"))

    def save_model(self, data: dict[str, object]) -> ModelConnection:
        raw_id = str(data.get("id") or "").strip()
        name = str(data.get("name") or "").strip()
        if not name:
            raise ConfigError("Model connection 'name' is required")
        conn_id = self._validate_id(raw_id) if raw_id else _slug_id(name)
        now = datetime.now(UTC).isoformat()

        existing_created = now
        target = self.models_dir / f"{conn_id}.json"
        if target.is_file():
            with contextlib.suppress(ValueError):
                existing_created = ModelConnection.model_validate_json(
                    target.read_text(encoding="utf-8")
                ).created_at

        merged = dict(data)
        merged["id"] = conn_id
        merged["created_at"] = existing_created or now
        merged["updated_at"] = now
        conn = ModelConnection.model_validate(merged)

        with self._lock:
            self._write_json(target, conn.model_dump())
        return conn

    def delete_model(self, model_id: str) -> bool:
        safe_id = self._validate_id(model_id)
        target = self.models_dir / f"{safe_id}.json"
        with self._lock:
            if not target.is_file():
                return False
            target.unlink()
            return True

    def get_topology_summary(self) -> dict[str, Any]:
        """Return unified Agents ↔ Models ↔ Workflows connection graph data."""
        models = self.list_models_with_status()
        agents = [a.model_dump(mode="json") for a in self.list_agents()]
        workflows = [w.model_dump(mode="json") for w in self.list_workflows()]
        model_ids = {m["id"] for m in models}
        mappings: list[dict[str, str]] = []
        for ag in agents:
            cid = str(ag.get("model_connection_id") or "")
            if cid and cid in model_ids:
                mappings.append({"agent_id": str(ag["id"]), "model_connection_id": cid})
            else:
                # Fallback match by provider
                match = next((m for m in models if m["provider"] == ag.get("provider")), None)
                if match:
                    mappings.append(
                        {"agent_id": str(ag["id"]), "model_connection_id": str(match["id"])}
                    )
        active_models = sum(1 for m in models if m["status"] in ("connected", "mock", "local"))
        return {
            "agents": agents,
            "models": models,
            "workflows": workflows,
            "mappings": mappings,
            "stats": {
                "agents_count": len(agents),
                "models_count": len(models),
                "active_models_count": active_models,
                "mappings_count": len(mappings),
                "workflows_count": len(workflows),
            },
        }
