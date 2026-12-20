"""Custom exception hierarchy for AgentGate."""


class AgentGateError(Exception):
    """Base exception for all AgentGate errors."""


class ConfigError(AgentGateError):
    """Raised when configuration or scenario YAML is missing or invalid."""


class AdapterError(AgentGateError):
    """Raised when loading or invoking the agent-under-test fails."""


class ReplayCacheMissError(AgentGateError):
    """Raised in strict replay mode when a tool invocation has no cached response."""
