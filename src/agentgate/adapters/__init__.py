"""Agent execution adapters."""

from agentgate.adapters.base import AgentAdapter, resolve_adapter
from agentgate.adapters.http import HTTPAdapter
from agentgate.adapters.python_fn import PythonFunctionAdapter

__all__ = ["AgentAdapter", "HTTPAdapter", "PythonFunctionAdapter", "resolve_adapter"]
