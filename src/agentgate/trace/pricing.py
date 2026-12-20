"""Updatable model pricing table and USD cost computation."""

from __future__ import annotations

import json
import os
from importlib.resources import files
from pathlib import Path

import yaml

from agentgate.errors import ConfigError
from agentgate.schema.config import ModelPricing
from agentgate.schema.trace import TokenUsage


class PriceTable:
    """In-memory model pricing registry supporting bundled defaults and external overrides."""

    def __init__(self, entries: dict[str, ModelPricing]) -> None:
        self._entries: dict[str, ModelPricing] = {k.lower(): v for k, v in entries.items()}

    @classmethod
    def load_default(
        cls,
        pricing_file: str | Path | None = None,
        overrides: dict[str, ModelPricing] | None = None,
    ) -> PriceTable:
        """Load bundled prices.json and merge optional file and config overrides."""
        raw_text = files("agentgate.trace").joinpath("prices.json").read_text(encoding="utf-8")
        raw_map = json.loads(raw_text)
        entries: dict[str, ModelPricing] = {
            name: ModelPricing.model_validate(spec) for name, spec in raw_map.items()
        }

        external_path = pricing_file or os.environ.get("AG_PRICING_FILE")
        if external_path:
            ext = Path(external_path)
            if not ext.exists():
                raise ConfigError(f"Pricing file not found: {ext}")
            try:
                ext_raw = yaml.safe_load(ext.read_text(encoding="utf-8"))
            except yaml.YAMLError as exc:
                raise ConfigError(f"Failed to parse pricing file {ext}: {exc}") from exc
            if not isinstance(ext_raw, dict):
                raise ConfigError(f"Pricing file {ext} must contain a mapping of model -> pricing")
            for name, spec in ext_raw.items():
                entries[str(name)] = ModelPricing.model_validate(spec)

        if overrides:
            entries.update(overrides)

        return cls(entries)

    def lookup(self, model: str) -> ModelPricing | None:
        """Resolve exact or longest-prefix model pricing (stripping provider prefixes)."""
        normalized = model.strip().lower()
        if "/" in normalized:
            normalized = normalized.split("/", 1)[1]

        if normalized in self._entries:
            return self._entries[normalized]

        # Longest prefix match (e.g. gpt-4o-2024-11-20 -> gpt-4o).
        prefix_matches = [
            (key, pricing) for key, pricing in self._entries.items() if normalized.startswith(key)
        ]
        if not prefix_matches:
            return None
        prefix_matches.sort(key=lambda item: len(item[0]), reverse=True)
        return prefix_matches[0][1]

    def compute_cost_usd(self, model: str, usage: TokenUsage) -> float:
        """Compute USD cost for token usage, returning 0.0 for :free or unknown models."""
        if model.strip().lower().endswith(":free"):
            return 0.0
        pricing = self.lookup(model)
        if pricing is None:
            return 0.0

        cached = min(usage.cached_tokens, usage.input_tokens)
        uncached_input = max(0, usage.input_tokens - cached)
        cached_rate = (
            pricing.cached_input_per_1m if pricing.cached_input_per_1m > 0 else pricing.input_per_1m
        )
        cost = (
            (uncached_input * pricing.input_per_1m)
            + (cached * cached_rate)
            + (usage.output_tokens * pricing.output_per_1m)
        ) / 1_000_000.0
        return round(cost, 8)
