"""Drop-in AgentGate tracing & security integrations for popular AI agent frameworks."""

from agentgate.integrations.a2a import A2AAgentAdapter, fetch_agent_card
from agentgate.integrations.langchain import AgentGateCallbackHandler
from agentgate.integrations.mcp import AgentGateMCPGuard
from agentgate.integrations.mcp_proxy import MCPSecurityProxy, scan_tool_output_for_injection
from agentgate.integrations.mcp_server import handle_mcp_request
from agentgate.integrations.openai_agents import record_openai_agent_run, wrap_openai_tool

__all__ = [
    "A2AAgentAdapter",
    "AgentGateCallbackHandler",
    "AgentGateMCPGuard",
    "MCPSecurityProxy",
    "fetch_agent_card",
    "handle_mcp_request",
    "record_openai_agent_run",
    "scan_tool_output_for_injection",
    "wrap_openai_tool",
]
