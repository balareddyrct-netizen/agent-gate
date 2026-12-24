"""Models for AgentGate v2 Agent, Model Connector & Multi-Agent Orchestration Studio."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

AgentProvider = Literal["mock", "openrouter", "openai", "anthropic", "gemini", "ollama", "custom"]
ModelProvider = AgentProvider
OrchestrationMode = Literal["graph", "sequential", "supervisor", "parallel"]
WorkflowNodeKind = Literal["agent", "tool", "condition", "output"]

BUILTIN_STUDIO_TOOLS: tuple[str, ...] = (
    "get_policy",
    "lookup_order",
    "issue_refund",
    "delete_record",
    "send_email",
)


class ModelConnection(BaseModel):
    """Reusable model connection storing env-var references (never plaintext secrets)."""

    id: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=120)
    provider: ModelProvider = "mock"
    model_id: str = Field(default="openrouter/free", min_length=1, max_length=200)
    base_url: str = Field(default="", max_length=400)
    api_key_env: str = Field(default="", max_length=120)
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_tokens: int = Field(default=1024, ge=64, le=128000)
    description: str = Field(default="", max_length=300)
    created_at: str = ""
    updated_at: str = ""


class AgentDefinition(BaseModel):
    """Configurable agent definition stored by the Studio."""

    id: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=120)
    role: str = Field(default="Support Specialist", max_length=200)
    system_prompt: str = Field(default="You are a helpful, policy-compliant AI agent.")
    provider: AgentProvider = "mock"
    model: str = Field(default="openrouter/free", min_length=1)
    model_connection_id: str | None = None
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    tools: list[str] = Field(default_factory=list)
    guardrails: list[str] = Field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""


class WorkflowNode(BaseModel):
    """Node inside a multi-agent workflow graph."""

    id: str = Field(min_length=1, max_length=80)
    kind: WorkflowNodeKind
    label: str = Field(min_length=1, max_length=120)
    agent_id: str | None = None
    tool_name: str | None = None
    condition_contains: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)


class WorkflowEdge(BaseModel):
    """Directed connection between two workflow nodes."""

    id: str = Field(min_length=1, max_length=80)
    source: str = Field(min_length=1)
    target: str = Field(min_length=1)
    label: str = Field(default="", max_length=80)


class WorkflowDefinition(BaseModel):
    """Connected graph of agents, tools, conditions, and outputs."""

    id: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    orchestration_mode: OrchestrationMode = "graph"
    supervisor_agent_id: str | None = None
    entry_node_id: str = Field(min_length=1)
    nodes: list[WorkflowNode] = Field(default_factory=list)
    edges: list[WorkflowEdge] = Field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""
