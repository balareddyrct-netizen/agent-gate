"""Agent adapter protocol and factory."""

from __future__ import annotations

from typing import Any, Protocol

from agentgate.schema.scenario import Scenario, TargetSpec
from agentgate.trace.collector import AgentGateContext


class AgentAdapter(Protocol):
    """Protocol implemented by target execution adapters."""

    def invoke(self, scenario: Scenario, ctx: AgentGateContext) -> Any:
        """Execute the target agent for one scenario run under the active trace context."""
        ...


def resolve_adapter(target: TargetSpec) -> AgentAdapter:
    """Instantiate the appropriate adapter for a scenario target specification."""
    if target.type == "python":
        from agentgate.adapters.python_fn import PythonFunctionAdapter

        return PythonFunctionAdapter(target.entrypoint)

    from agentgate.adapters.http import HTTPAdapter

    return HTTPAdapter(
        endpoint=target.entrypoint,
        headers=target.headers,
        timeout_seconds=target.timeout_seconds,
    )
