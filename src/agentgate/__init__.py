"""AgentGate: CI policy, budget, trace, and security gate for AI agents."""

from agentgate.errors import AdapterError, AgentGateError, ConfigError, ReplayCacheMissError
from agentgate.trace.collector import (
    AgentGateContext,
    get_current_context,
    tool,
    trace_scope,
    wrap_tools,
)
from agentgate.trace.sdk_wrappers import record_sdk_response, wrap_anthropic, wrap_openai

__version__ = "0.2.0"

__all__ = [
    "AdapterError",
    "AgentGateContext",
    "AgentGateError",
    "ConfigError",
    "ReplayCacheMissError",
    "__version__",
    "get_current_context",
    "record_sdk_response",
    "tool",
    "trace_scope",
    "wrap_anthropic",
    "wrap_openai",
    "wrap_tools",
]
