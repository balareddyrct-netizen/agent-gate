# Authoring Assertion Plugins

AgentGate discovers custom assertion plugins automatically through Python's `agentgate.assertions` entry-point group.

## 1. Implement `AssertionPlugin`

Create a class implementing `assertion_type`, `validate(spec)`, `label(spec)`, and `evaluate(trace, spec)`:

```python
from __future__ import annotations

from agentgate.assertions.base import AssertionPlugin
from agentgate.errors import ConfigError
from agentgate.schema.scenario import AssertionSpec
from agentgate.schema.trace import AssertionResult, Trace


class MaxUniqueToolsAssertion(AssertionPlugin):
    """Fail if the agent invokes more than `limit` distinct tools."""

    assertion_type = "max_unique_tools"

    def validate(self, spec: AssertionSpec) -> None:
        limit = spec.params.get("limit")
        if not isinstance(limit, int) or limit < 1:
            raise ConfigError("max_unique_tools requires integer 'limit' >= 1")

    def label(self, spec: AssertionSpec) -> str:
        return f"max_unique_tools({spec.params.get('limit')})"

    def evaluate(self, trace: Trace, spec: AssertionSpec) -> AssertionResult:
        limit = int(spec.params["limit"])
        unique = sorted({step.tool_name for step in trace.tool_calls})
        passed = len(unique) <= limit
        return AssertionResult(
            assertion_type=self.assertion_type,
            assertion_label=self.label(spec),
            passed=passed,
            message=(
                f"Used {len(unique)} unique tool(s) (limit {limit})."
                if passed
                else f"Used {len(unique)} unique tool(s) > limit {limit}: {unique}"
            ),
        )
```

## 2. Register via `pyproject.toml`

```toml
[project.entry-points."agentgate.assertions"]
max_unique_tools = "my_package.agentgate_plugins:MaxUniqueToolsAssertion"
```

Install your package in the same environment:

```bash
pip install -e .
```

## 3. Verify Discovery

```bash
agentgate plugins list
```

Your plugin appears immediately in CLI validation, scenario YAML runs, the Web UI **Plugins** tab (`GET /api/plugins`), and the **Scenario Builder** visual dropdown.

## 4. Test Your Plugin

Write focused unit tests passing synthetic `Trace` objects into `AssertionRegistry.default().get("max_unique_tools").evaluate(trace, spec)` and assert both passing and failing cases plus invalid `validate(spec)` configs.
