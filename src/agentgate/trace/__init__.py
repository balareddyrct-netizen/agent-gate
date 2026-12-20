"""Trace capture, pricing, and OpenTelemetry span utilities."""

from agentgate.trace.collector import (
    AgentGateContext,
    ToolInterceptor,
    get_current_context,
    tool,
    trace_scope,
    use_context,
    wrap_tools,
)
from agentgate.trace.otel import export_otlp_spans
from agentgate.trace.pricing import PriceTable
from agentgate.trace.redaction import redact_text, redact_value
from agentgate.trace.sdk_wrappers import record_sdk_response, wrap_anthropic, wrap_openai

__all__ = [
    "AgentGateContext",
    "PriceTable",
    "ToolInterceptor",
    "export_otlp_spans",
    "get_current_context",
    "record_sdk_response",
    "redact_text",
    "redact_value",
    "tool",
    "trace_scope",
    "use_context",
    "wrap_anthropic",
    "wrap_openai",
    "wrap_tools",
]
