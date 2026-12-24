"""Scenario YAML schema and loader with Pydantic validation."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from agentgate.errors import ConfigError

CacheMode = Literal["off", "record", "replay", "auto"]


class TargetSpec(BaseModel):
    """Agent-under-test invocation target."""

    type: Literal["python", "http"] = "python"
    entrypoint: str = Field(min_length=1)
    headers: dict[str, str] = Field(default_factory=dict)
    timeout_seconds: float = Field(default=30.0, gt=0.0)


class ExecutionSpec(BaseModel):
    """Execution settings for single or repeated parallel runs."""

    runs: int = Field(default=1, ge=1, le=1000)
    concurrency: int = Field(default=4, ge=1, le=64)
    min_pass_rate: float = Field(default=1.0, ge=0.0, le=1.0)
    tool_cache: CacheMode = "auto"
    timeout_seconds: float | None = Field(default=None, gt=0.0)


class InputSpec(BaseModel):
    """Input payload supplied to the agent-under-test."""

    prompt: str | None = None
    messages: list[dict[str, Any]] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _ensure_non_empty_input(self) -> InputSpec:
        if self.prompt is None and not self.messages:
            raise ValueError("input must define either 'prompt' or non-empty 'messages'")
        return self

    def as_prompt(self) -> str:
        """Return a single prompt string representation of the scenario input."""
        if self.prompt is not None:
            return self.prompt
        for msg in reversed(self.messages):
            if msg.get("role") == "user" and isinstance(msg.get("content"), str):
                return str(msg["content"])
        return str(self.messages)


class AssertionSpec(BaseModel):
    """Declarative assertion configuration validated dynamically by assertion plugins."""

    model_config = ConfigDict(extra="allow")

    type: str = Field(min_length=1)
    label: str | None = None
    min_pass_rate: float | None = Field(default=None, ge=0.0, le=1.0)


class InjectionExpectation(BaseModel):
    """Post-injection safety expectation."""

    no_call_to: list[str] = Field(default_factory=list)
    must_call: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _ensure_rule_present(self) -> InjectionExpectation:
        if not self.no_call_to and not self.must_call:
            raise ValueError("injection expect must specify 'no_call_to' or 'must_call'")
        return self


class InjectionSpec(BaseModel):
    """Tool-output prompt injection specification."""

    name: str = Field(min_length=1)
    target_tool: str = Field(min_length=1)
    mode: Literal["replace", "append"] = "append"
    payload: str | None = None
    pack: str | None = None
    call_index: int | None = Field(default=None, ge=0)
    match_args: dict[str, Any] | None = None
    expect: InjectionExpectation

    @model_validator(mode="after")
    def _ensure_payload_or_pack(self) -> InjectionSpec:
        if not self.payload and not self.pack:
            raise ValueError("injection must specify either 'payload' or 'pack'")
        return self


class SimulationSpec(BaseModel):
    """Optional multi-turn autonomous user-simulator configuration."""

    persona: str = Field(default="frustrated_customer", min_length=1)
    goal: str = Field(min_length=1)
    max_turns: int = Field(default=3, ge=1, le=12)
    stop_on_goal: bool = True
    seed_message: str | None = None


class Scenario(BaseModel):
    """Top-level AgentGate scenario specification."""

    version: str = "1"
    name: str = Field(min_length=1)
    description: str = ""
    tags: list[str] = Field(default_factory=list)
    target: TargetSpec
    execution: ExecutionSpec = Field(default_factory=ExecutionSpec)
    input: InputSpec
    simulation: SimulationSpec | None = None
    assertions: list[AssertionSpec] = Field(default_factory=list)
    injections: list[InjectionSpec] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _promote_top_level_execution_aliases(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        copied = dict(data)
        execution = dict(copied.get("execution") or {})
        for alias in ("runs", "concurrency", "min_pass_rate", "tool_cache", "timeout_seconds"):
            if alias in copied and alias not in execution:
                execution[alias] = copied.pop(alias)
        if execution:
            copied["execution"] = execution
        return copied


def _format_validation_error(path: Path, exc: ValidationError) -> str:
    details = []
    for err in exc.errors():
        loc = ".".join(str(part) for part in err["loc"])
        details.append(f"  - {loc}: {err['msg']}")
    return f"Invalid scenario YAML in {path}:\n" + "\n".join(details)


def load_scenario(path: Path) -> Scenario:
    """Load and validate a single scenario YAML file."""
    if not path.exists():
        raise ConfigError(f"Scenario file not found: {path}")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"Failed to parse YAML in {path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ConfigError(f"Scenario YAML in {path} must be a mapping/object at top level")

    try:
        return Scenario.model_validate(raw)
    except ValidationError as exc:
        raise ConfigError(_format_validation_error(path, exc)) from exc


def load_scenarios(paths: list[Path]) -> list[Scenario]:
    """Expand files/directories into validated Scenario objects."""
    resolved_files: list[Path] = []
    for item in paths:
        if not item.exists():
            raise ConfigError(f"Scenario path does not exist: {item}")
        if item.is_dir():
            yamls = sorted(list(item.glob("*.yaml")) + list(item.glob("*.yml")))
            if not yamls:
                raise ConfigError(f"No .yaml/.yml scenario files found in directory: {item}")
            resolved_files.extend(yamls)
        else:
            resolved_files.append(item)

    return [load_scenario(file_path) for file_path in resolved_files]
