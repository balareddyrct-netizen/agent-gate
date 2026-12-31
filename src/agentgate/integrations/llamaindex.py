"""Zero-dependency duck-typed LlamaIndex callback handler for AgentGate."""

from __future__ import annotations

import time
from typing import Any

from agentgate.trace.collector import AgentGateContext, get_current_context


class AgentGateLlamaIndexHandler:
    """Duck-typed LlamaIndex CallbackManager handler capturing LLM & function-call events."""

    def __init__(self, ctx: AgentGateContext | None = None) -> None:
        self._explicit_ctx = ctx
        self._starts: dict[str, tuple[str, dict[str, Any], float]] = {}

    def _ctx(self) -> AgentGateContext | None:
        return self._explicit_ctx if self._explicit_ctx is not None else get_current_context()

    def on_event_start(
        self,
        event_type: Any,
        payload: dict[str, Any] | None = None,
        event_id: str = "",
        **kwargs: Any,
    ) -> str:
        del kwargs
        name = str(event_type).lower()
        data = dict(payload or {})
        self._starts[event_id or f"{name}:{len(self._starts)}"] = (name, data, time.perf_counter())
        return event_id

    def on_event_end(
        self,
        event_type: Any,
        payload: dict[str, Any] | None = None,
        event_id: str = "",
        **kwargs: Any,
    ) -> None:
        del kwargs
        ctx = self._ctx()
        if ctx is None:
            return
        name, start_data, t0 = self._starts.pop(
            event_id, (str(event_type).lower(), {}, time.perf_counter())
        )
        end_data = dict(payload or {})
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        if "function_call" in name or "tool" in name:
            tool_meta = end_data.get("function_call") or start_data.get("function_call") or {}
            tool_name = str(
                end_data.get("tool_name")
                or (tool_meta.get("name") if isinstance(tool_meta, dict) else None)
                or "llamaindex_tool"
            )
            args = (
                end_data.get("function_call_args")
                or start_data.get("function_call_args")
                or (tool_meta.get("arguments") if isinstance(tool_meta, dict) else {})
                or {}
            )
            ctx.record_tool_call(
                tool_name=tool_name,
                arguments=args if isinstance(args, dict) else {"value": args},
                result=end_data.get("function_call_response") or end_data.get("output"),
                duration_ms=elapsed_ms,
                error=str(end_data["exception"]) if end_data.get("exception") else None,
            )
        elif "llm" in name:
            usage = end_data.get("usage") or {}
            ctx.record_llm_call(
                model=str(end_data.get("model") or start_data.get("model") or "llamaindex-llm"),
                provider="llamaindex",
                input_tokens=int(usage.get("prompt_tokens", usage.get("input_tokens", 0)) or 0),
                output_tokens=int(
                    usage.get("completion_tokens", usage.get("output_tokens", 0)) or 0
                ),
                duration_ms=elapsed_ms,
            )
