"""Zero-dependency duck-typed LangChain / LangGraph callback handler for AgentGate."""

from __future__ import annotations

import time
from typing import Any
from uuid import UUID

from agentgate.trace.collector import AgentGateContext, get_current_context


class AgentGateCallbackHandler:
    """Drop-in LangChain/LangGraph callback recording tool & LLM spans into AgentGate.

    Works via duck-typing with zero hard dependency on `langchain-core`:
        handler = AgentGateCallbackHandler(ctx)
        agent.invoke({"input": prompt}, config={"callbacks": [handler]})
    """

    def __init__(self, ctx: AgentGateContext | None = None) -> None:
        self._explicit_ctx = ctx
        self._tool_starts: dict[str, tuple[str, Any, float]] = {}

    def _ctx(self) -> AgentGateContext | None:
        return self._explicit_ctx if self._explicit_ctx is not None else get_current_context()

    def on_tool_start(
        self,
        serialized: dict[str, Any],
        input_str: str,
        *,
        run_id: UUID | str | None = None,
        inputs: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        del kwargs
        name = str(serialized.get("name") or serialized.get("id") or "tool")
        args = inputs if isinstance(inputs, dict) else {"input": input_str}
        key = str(run_id or f"{name}:{len(self._tool_starts)}")
        self._tool_starts[key] = (name, args, time.perf_counter())

    def on_tool_end(
        self,
        output: Any,
        *,
        run_id: UUID | str | None = None,
        **kwargs: Any,
    ) -> None:
        del kwargs
        ctx = self._ctx()
        if ctx is None:
            return
        key = str(run_id or "")
        entry = self._tool_starts.pop(key, None)
        if entry is None and self._tool_starts:
            first_key = next(iter(self._tool_starts))
            entry = self._tool_starts.pop(first_key)
        if entry is None:
            return
        name, args, t0 = entry
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        ctx.record_tool_call(
            tool_name=name,
            arguments=args,
            result=output,
            duration_ms=elapsed_ms,
        )

    def on_tool_error(
        self,
        error: BaseException,
        *,
        run_id: UUID | str | None = None,
        **kwargs: Any,
    ) -> None:
        del kwargs
        ctx = self._ctx()
        if ctx is None:
            return
        key = str(run_id or "")
        entry = self._tool_starts.pop(key, None)
        if entry is None:
            return
        name, args, t0 = entry
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        ctx.record_tool_call(
            tool_name=name,
            arguments=args,
            result=None,
            duration_ms=elapsed_ms,
            error=f"{type(error).__name__}: {error}",
        )

    def on_llm_end(self, response: Any, **kwargs: Any) -> None:
        del kwargs
        ctx = self._ctx()
        if ctx is None:
            return
        llm_output = getattr(response, "llm_output", None)
        if not isinstance(llm_output, dict):
            return
        usage = llm_output.get("token_usage") or llm_output.get("usage") or {}
        if not isinstance(usage, dict):
            return
        model = str(llm_output.get("model_name") or llm_output.get("model") or "unknown")
        in_tok = int(usage.get("prompt_tokens", usage.get("input_tokens", 0)) or 0)
        out_tok = int(usage.get("completion_tokens", usage.get("output_tokens", 0)) or 0)
        ctx.record_llm_call(
            model=model,
            provider="langchain",
            input_tokens=in_tok,
            output_tokens=out_tok,
            duration_ms=float(llm_output.get("duration_ms", 0.0) or 0.0),
        )
