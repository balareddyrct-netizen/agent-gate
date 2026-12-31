"""Pydantic models for versioned eval datasets and A/B prompt/model comparisons."""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, Field


class DatasetRow(BaseModel):
    """Single immutable test case inside a versioned eval dataset."""

    id: str
    input_prompt: str = Field(min_length=1)
    expected_substrings: list[str] = Field(default_factory=list)
    required_tools: list[str] = Field(default_factory=list)
    forbidden_tools: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)


class EvalDataset(BaseModel):
    """Versioned golden evaluation dataset."""

    id: str
    name: str = Field(min_length=1)
    version: int = Field(default=1, ge=1)
    description: str = ""
    rows: list[DatasetRow] = Field(default_factory=list)
    updated_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())


class VariantSpec(BaseModel):
    """One prompt/model configuration evaluated against a dataset."""

    label: str = "variant"
    system_prompt: str = ""
    model: str = "mock-v1"
    entrypoint: str = "examples.support_agent.agent:handle_message"


class RowComparisonResult(BaseModel):
    """Per-row diff between Variant A and Variant B."""

    row_id: str
    input_prompt: str
    passed_a: bool
    passed_b: bool
    outcome: str  # "improved" | "regressed" | "both_pass" | "both_fail"
    cost_a_usd: float = 0.0
    cost_b_usd: float = 0.0
    latency_a_ms: float = 0.0
    latency_b_ms: float = 0.0


class DatasetComparisonResult(BaseModel):
    """Aggregate A/B comparison across all rows with Wilson 95% CIs."""

    dataset_id: str
    dataset_name: str
    dataset_version: int
    variant_a_label: str
    variant_b_label: str
    total_rows: int
    pass_rate_a: float
    pass_rate_b: float
    ci_a: tuple[float, float]
    ci_b: tuple[float, float]
    pass_rate_delta: float
    cost_a_usd: float
    cost_b_usd: float
    mean_latency_a_ms: float
    mean_latency_b_ms: float
    improved_count: int
    regressed_count: int
    rows: list[RowComparisonResult] = Field(default_factory=list)
