"""Tests for YAML schemas, config loading, and model pricing table."""

from __future__ import annotations

from pathlib import Path

import pytest

from agentgate.errors import ConfigError
from agentgate.schema.config import ModelPricing, load_project_config
from agentgate.schema.scenario import load_scenario, load_scenarios
from agentgate.schema.trace import TokenUsage
from agentgate.trace.pricing import PriceTable


def test_load_valid_scenario_and_top_level_aliases(tmp_path: Path) -> None:
    scenario_file = tmp_path / "test.yaml"
    scenario_file.write_text(
        """
version: "1"
name: "alias-check"
runs: 5
min_pass_rate: 0.8
target:
  type: python
  entrypoint: "examples.support_agent.agent:handle_message"
input:
  prompt: "Check order ORD-1042"
assertions:
  - type: must_call
    tool: lookup_order
""",
        encoding="utf-8",
    )
    scenario = load_scenario(scenario_file)
    assert scenario.name == "alias-check"
    assert scenario.execution.runs == 5
    assert scenario.execution.min_pass_rate == 0.8


def test_load_invalid_scenario_raises_config_error(tmp_path: Path) -> None:
    bad_file = tmp_path / "bad.yaml"
    bad_file.write_text(
        """
name: "missing-input"
target:
  entrypoint: "foo:bar"
input: {}
""",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="Invalid scenario YAML"):
        load_scenario(bad_file)


def test_load_scenarios_empty_directory_raises(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="No .yaml/.yml scenario files"):
        load_scenarios([tmp_path])


def test_project_config_defaults_and_override(tmp_path: Path) -> None:
    cfg_file = tmp_path / "agentgate.yaml"
    cfg_file.write_text(
        """
version: "1"
project: "demo"
baseline_thresholds:
  max_cost_increase_pct: 15.0
""",
        encoding="utf-8",
    )
    cfg = load_project_config(cfg_file)
    assert cfg.project == "demo"
    assert cfg.baseline_thresholds.max_cost_increase_pct == 15.0


def test_price_table_lookup_and_cost_computation(tmp_path: Path) -> None:
    ext_prices = tmp_path / "prices.yaml"
    ext_prices.write_text(
        """
custom-model-v1:
  input_per_1m: 1.0
  output_per_1m: 4.0
  cached_input_per_1m: 0.25
""",
        encoding="utf-8",
    )
    table = PriceTable.load_default(
        pricing_file=ext_prices,
        overrides={
            "override-model": ModelPricing(input_per_1m=2.0, output_per_1m=6.0),
        },
    )

    assert table.lookup("openai/gpt-4o-2024-11-20") is not None
    assert table.lookup("custom-model-v1") is not None
    assert table.lookup("override-model") is not None
    assert table.lookup("nonexistent-model") is None

    cost = table.compute_cost_usd(
        "custom-model-v1",
        TokenUsage(input_tokens=1_000_000, cached_tokens=500_000, output_tokens=250_000),
    )
    # 500k uncached * 1.0 + 500k cached * 0.25 + 250k output * 4.0 = 0.5 + 0.125 + 1.0 = 1.625
    assert cost == pytest.approx(1.625)
    assert table.compute_cost_usd("nonexistent-model", TokenUsage(input_tokens=100)) == 0.0
