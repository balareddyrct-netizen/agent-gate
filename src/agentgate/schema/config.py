"""Project-level agentgate.yaml configuration schema and loader."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field, ValidationError

from agentgate.errors import ConfigError


class ModelPricing(BaseModel):
    """Per-1M token pricing in USD for a model."""

    input_per_1m: float = Field(ge=0.0)
    output_per_1m: float = Field(ge=0.0)
    cached_input_per_1m: float = Field(default=0.0, ge=0.0)


class BaselineThresholds(BaseModel):
    """Allowed regression tolerances compared to baseline main results."""

    max_pass_rate_drop: float = Field(default=0.0, ge=0.0, le=1.0)
    max_cost_increase_pct: float = Field(default=20.0, ge=0.0)
    max_latency_increase_pct: float = Field(default=25.0, ge=0.0)


class AgentGateConfig(BaseModel):
    """Project-level configuration stored in agentgate.yaml."""

    version: str = "1"
    project: str = "agentgate-project"
    scenarios: list[str] = Field(default_factory=lambda: ["scenarios/*.yaml"])
    cache_dir: str = ".agentgate/cache"
    history_dir: str = ".agentgate/history"
    baseline_file: str = ".agentgate/baseline.json"
    pricing_file: str | None = None
    pricing_overrides: dict[str, ModelPricing] = Field(default_factory=dict)
    otel_endpoint: str | None = None
    redact_secrets: bool = True
    baseline_thresholds: BaselineThresholds = Field(default_factory=BaselineThresholds)


def load_project_config(path: Path | None = None) -> AgentGateConfig:
    """Load agentgate.yaml if present, otherwise return default configuration."""
    candidate = path
    if candidate is None:
        for name in ("agentgate.yaml", "agentgate.yml"):
            p = Path.cwd() / name
            if p.exists():
                candidate = p
                break

    if candidate is None:
        return AgentGateConfig()
    if not candidate.exists():
        raise ConfigError(f"Project config file not found: {candidate}")

    try:
        raw = yaml.safe_load(candidate.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"Failed to parse {candidate}: {exc}") from exc

    if raw is None:
        return AgentGateConfig()
    if not isinstance(raw, dict):
        raise ConfigError(f"Project config {candidate} must be a YAML mapping")

    try:
        return AgentGateConfig.model_validate(raw)
    except ValidationError as exc:
        raise ConfigError(f"Invalid project config in {candidate}: {exc}") from exc
