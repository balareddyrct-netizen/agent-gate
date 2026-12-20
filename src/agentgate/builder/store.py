"""Thread-safe atomic JSON store for Studio agents and multi-agent workflows."""

from __future__ import annotations

import contextlib
import json
import re
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path

from agentgate.builder.models import (
    AgentDefinition,
    WorkflowDefinition,
    WorkflowEdge,
    WorkflowNode,
)
from agentgate.errors import ConfigError

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9._-]+$")


def _slug_id(name: str) -> str:
    base = re.sub(r"[^a-zA-Z0-9]+", "-", name.strip().lower()).strip("-") or "item"
    return f"{base[:40]}-{uuid.uuid4().hex[:6]}"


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
            model="prime-intellect/intellect-4:free",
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
            model="prime-intellect/intellect-4:free",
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
        self.agents_dir = studio_dir / "agents"
        self.workflows_dir = studio_dir / "workflows"
        self._lock = threading.Lock()
        if seed_defaults:
            self._seed_if_empty()

    def _seed_if_empty(self) -> None:
        with self._lock:
            now = datetime.now(UTC).isoformat()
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
