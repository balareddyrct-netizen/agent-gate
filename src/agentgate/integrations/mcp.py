"""MCP (Model Context Protocol) tool-call guard and injection middleware for AgentGate."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from agentgate.trace.collector import AgentGateContext, get_current_context


class AgentGateMCPGuard:
    """Wrap MCP tool invocations to enforce allow/deny policies and capture OTel traces.

    Example:
        guard = AgentGateMCPGuard(blocked_tools={"delete_record"})
        result = guard.call_tool("lookup_order", {"order_id": "ORD-1"}, mcp_client.call_tool)
    """

    def __init__(
        self,
        *,
        allowed_tools: set[str] | None = None,
        blocked_tools: set[str] | None = None,
        ctx: AgentGateContext | None = None,
    ) -> None:
        self.allowed_tools = allowed_tools
        self.blocked_tools = blocked_tools or set()
        self._explicit_ctx = ctx

    def _ctx(self) -> AgentGateContext | None:
        return self._explicit_ctx if self._explicit_ctx is not None else get_current_context()

    def call_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        executor: Callable[[str, dict[str, Any]], Any],
    ) -> Any:
        ctx = self._ctx()
        if tool_name in self.blocked_tools or (
            self.allowed_tools is not None and tool_name not in self.allowed_tools
        ):
            err_msg = f"Blocked by AgentGateMCPGuard policy: tool '{tool_name}' is not permitted."
            if ctx is not None:
                ctx.record_tool_call(
                    tool_name=tool_name,
                    arguments=arguments,
                    result=None,
                    duration_ms=0.0,
                    error=err_msg,
                )
            raise PermissionError(err_msg)

        t0 = time.perf_counter()
        replayed = False
        if ctx is not None and ctx.interceptor is not None:
            replayed, cached = ctx.interceptor.before_tool(tool_name, arguments)
            if replayed:
                result = cached
            else:
                try:
                    result = executor(tool_name, arguments)
                except Exception as exc:
                    ctx.record_tool_call(
                        tool_name=tool_name,
                        arguments=arguments,
                        result=None,
                        duration_ms=(time.perf_counter() - t0) * 1000.0,
                        error=f"{type(exc).__name__}: {exc}",
                    )
                    raise
        else:
            try:
                result = executor(tool_name, arguments)
            except Exception as exc:
                if ctx is not None:
                    ctx.record_tool_call(
                        tool_name=tool_name,
                        arguments=arguments,
                        result=None,
                        duration_ms=(time.perf_counter() - t0) * 1000.0,
                        error=f"{type(exc).__name__}: {exc}",
                    )
                raise

        injected = False
        injection_id: str | None = None
        if ctx is not None:
            if ctx.interceptor is not None:
                result, injected, injection_id, _ = ctx.interceptor.after_tool(
                    tool_name, arguments, result, from_cache=replayed
                )
            ctx.record_tool_call(
                tool_name=tool_name,
                arguments=arguments,
                result=result,
                duration_ms=(time.perf_counter() - t0) * 1000.0,
                replayed=replayed,
                injected=injected,
                injection_id=injection_id,
            )
        return result
