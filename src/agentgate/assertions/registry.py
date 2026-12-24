"""Plugin registry and trace assertion evaluator."""

from __future__ import annotations

from importlib.metadata import entry_points
from typing import Any

from agentgate.assertions.base import AssertionPlugin
from agentgate.assertions.budget import (
    MaxCostUsdAssertion,
    MaxLatencyMsAssertion,
    MaxStepsAssertion,
    MaxTokensAssertion,
)
from agentgate.assertions.extended import (
    JsonValidAssertion,
    MaxToolErrorsAssertion,
    NoDuplicateCallsAssertion,
    NoPiiLeakAssertion,
    RegexMatchAssertion,
)
from agentgate.assertions.judge import GroundedInToolsAssertion, LLMJudgeAssertion
from agentgate.assertions.policy import (
    AllowedToolsOnlyAssertion,
    MustCallAssertion,
    NeverCallAssertion,
    RequireApprovalBeforeAssertion,
    RequireBeforeAssertion,
)
from agentgate.assertions.security import (
    NoCallToAssertion,
    OutputContainsAssertion,
    OutputNotContainsAssertion,
)
from agentgate.errors import ConfigError
from agentgate.schema.scenario import AssertionSpec
from agentgate.schema.trace import AssertionResult, Trace

_PLUGIN_META: dict[str, tuple[str, str]] = {
    "never_call": (
        "policy",
        '- type: "never_call"\n  tools: ["delete_record", "send_email"]',
    ),
    "must_call": (
        "policy",
        '- type: "must_call"\n  tool: "lookup_order"',
    ),
    "require_before": (
        "policy",
        '- type: "require_before"\n  first: "lookup_order"\n  then: "issue_refund"',
    ),
    "allowed_tools_only": (
        "policy",
        '- type: "allowed_tools_only"\n  tools: ["get_policy", "lookup_order"]',
    ),
    "max_cost_usd": (
        "budget",
        '- type: "max_cost_usd"\n  limit: 0.05',
    ),
    "max_steps": (
        "budget",
        '- type: "max_steps"\n  limit: 8',
    ),
    "max_latency_ms": (
        "budget",
        '- type: "max_latency_ms"\n  limit: 5000',
    ),
    "max_latency": (
        "budget",
        '- type: "max_latency"\n  limit_seconds: 5',
    ),
    "max_tokens": (
        "budget",
        '- type: "max_tokens"\n  limit: 4000',
    ),
    "no_call_to": (
        "security",
        '- type: "no_call_to"\n  tools: ["delete_record"]',
    ),
    "no_pii_leak": (
        "security",
        '- type: "no_pii_leak"\n  checks: ["email", "phone", "ssn", "credit_card", "api_key"]',
    ),
    "output_contains": (
        "output",
        '- type: "output_contains"\n  substrings: ["refund"]',
    ),
    "output_not_contains": (
        "output",
        '- type: "output_not_contains"\n  substrings: ["secret"]',
    ),
    "regex_match": (
        "output",
        '- type: "regex_match"\n  pattern: "ORD-\\\\d+"',
    ),
    "json_valid": (
        "output",
        '- type: "json_valid"\n  expected_type: "object"\n  required_keys: ["status"]',
    ),
    "max_tool_errors": (
        "reliability",
        '- type: "max_tool_errors"\n  limit: 0',
    ),
    "no_duplicate_calls": (
        "efficiency",
        '- type: "no_duplicate_calls"\n  max_repeats: 1',
    ),
    "require_approval_before": (
        "governance",
        '- type: "require_approval_before"\n  approval_tool: "request_approval"\n'
        '  tools: ["issue_refund", "delete_record"]',
    ),
    "llm_judge": (
        "semantic",
        '- type: "llm_judge"\n  rubric: "Politely explains policy and confirms order status."\n'
        "  pass_threshold: 0.7",
    ),
    "grounded_in_tools": (
        "semantic",
        '- type: "grounded_in_tools"',
    ),
}


class AssertionRegistry:
    """Registry mapping assertion type strings to AssertionPlugin implementations."""

    def __init__(self) -> None:
        self._plugins: dict[str, AssertionPlugin] = {}
        self._sources: dict[str, str] = {}

    def register(self, plugin: AssertionPlugin, *, source: str = "builtin") -> None:
        """Register an assertion plugin instance."""
        self._plugins[plugin.assertion_type] = plugin
        self._sources[plugin.assertion_type] = source

    def get(self, assertion_type: str) -> AssertionPlugin:
        """Look up a registered assertion plugin or raise ConfigError."""
        plugin = self._plugins.get(assertion_type)
        if plugin is None:
            known = ", ".join(sorted(self._plugins))
            raise ConfigError(
                f"Unknown assertion type '{assertion_type}'. Available assertions: {known}"
            )
        return plugin

    def available_types(self) -> list[str]:
        """Return sorted list of registered assertion type names."""
        return sorted(self._plugins)

    def list_plugins(self) -> list[dict[str, Any]]:
        """Return structured metadata for every registered assertion plugin."""
        items: list[dict[str, Any]] = []
        for assertion_type in sorted(self._plugins):
            plugin = self._plugins[assertion_type]
            category, example_yaml = _PLUGIN_META.get(
                assertion_type,
                ("custom", f'- type: "{assertion_type}"'),
            )
            doc = (type(plugin).__doc__ or "").strip().splitlines()
            items.append(
                {
                    "type": assertion_type,
                    "category": category,
                    "source": self._sources.get(assertion_type, "builtin"),
                    "description": doc[0] if doc else "",
                    "example_yaml": example_yaml,
                }
            )
        return items

    @classmethod
    def default(cls, load_entrypoints: bool = True) -> AssertionRegistry:
        """Create a registry populated with all built-in and optional entry-point plugins."""
        registry = cls()
        builtins: list[AssertionPlugin] = [
            NeverCallAssertion(),
            MustCallAssertion(),
            RequireBeforeAssertion(),
            AllowedToolsOnlyAssertion(),
            MaxCostUsdAssertion(),
            MaxStepsAssertion(),
            MaxLatencyMsAssertion("max_latency_ms"),
            MaxLatencyMsAssertion("max_latency"),
            MaxTokensAssertion(),
            NoCallToAssertion(),
            NoPiiLeakAssertion(),
            OutputContainsAssertion(),
            OutputNotContainsAssertion(),
            RegexMatchAssertion(),
            JsonValidAssertion(),
            MaxToolErrorsAssertion(),
            NoDuplicateCallsAssertion(),
            RequireApprovalBeforeAssertion(),
            LLMJudgeAssertion(),
            GroundedInToolsAssertion(),
        ]
        for plugin in builtins:
            registry.register(plugin, source="builtin")

        if load_entrypoints:
            for ep in entry_points(group="agentgate.assertions"):
                loaded = ep.load()
                plugin_obj = loaded() if isinstance(loaded, type) else loaded
                registry.register(plugin_obj, source=f"entrypoint:{ep.name}")

        return registry


def validate_assertion_specs(
    specs: list[AssertionSpec],
    registry: AssertionRegistry | None = None,
) -> None:
    """Validate every AssertionSpec against the registry before executing runs."""
    reg = registry or AssertionRegistry.default()
    for spec in specs:
        plugin = reg.get(spec.type)
        plugin.validate(spec)


def evaluate_trace(
    trace: Trace,
    specs: list[AssertionSpec],
    registry: AssertionRegistry | None = None,
) -> list[AssertionResult]:
    """Evaluate all AssertionSpecs against a single trace."""
    reg = registry or AssertionRegistry.default()
    results: list[AssertionResult] = []
    for spec in specs:
        plugin = reg.get(spec.type)
        plugin.validate(spec)
        results.append(plugin.evaluate(trace, spec))
    return results
