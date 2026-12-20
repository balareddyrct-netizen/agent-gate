"""Plugin registry and trace assertion evaluator."""

from __future__ import annotations

from importlib.metadata import entry_points

from agentgate.assertions.base import AssertionPlugin
from agentgate.assertions.budget import (
    MaxCostUsdAssertion,
    MaxLatencyMsAssertion,
    MaxStepsAssertion,
    MaxTokensAssertion,
)
from agentgate.assertions.policy import (
    AllowedToolsOnlyAssertion,
    MustCallAssertion,
    NeverCallAssertion,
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


class AssertionRegistry:
    """Registry mapping assertion type strings to AssertionPlugin implementations."""

    def __init__(self) -> None:
        self._plugins: dict[str, AssertionPlugin] = {}

    def register(self, plugin: AssertionPlugin) -> None:
        """Register an assertion plugin instance."""
        self._plugins[plugin.assertion_type] = plugin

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
            OutputContainsAssertion(),
            OutputNotContainsAssertion(),
        ]
        for plugin in builtins:
            registry.register(plugin)

        if load_entrypoints:
            for ep in entry_points(group="agentgate.assertions"):
                loaded = ep.load()
                plugin_obj = loaded() if isinstance(loaded, type) else loaded
                registry.register(plugin_obj)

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
