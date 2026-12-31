"""Zero-dependency duck-typed AutoGen message/tool tracer for AgentGate."""

from __future__ import annotations

import functools
import time
from collections.abc import Callable
from typing import Any, TypeVar

from agentgate.trace.collector import AgentGateContext, get_current_context

F = TypeVar("F", bound=Callable[..., Any])


def wrap_autogen_function(func: F, *, name: str | None = None) -> F:
    """Wrap a registered AutoGen tool function to emit AgentGate tool spans."""
    tool_name = name or func.__name__

    @functools.wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        ctx = get_current_context()
        t0 = time.perf_counter()
        arg_map: dict[str, Any] = dict(kwargs)
        if args:
            arg_map["_args"] = list(args)
        try:
            result = func(*args, **kwargs)
        except Exception as exc:
            if ctx is not None:
                ctx.record_tool_call(
                    tool_name=tool_name,
                    arguments=arg_map,
                    result=None,
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                    error=f"{type(exc).__name__}: {exc}",
                )
            raise
        if ctx is not None:
            ctx.record_tool_call(
                tool_name=tool_name,
                arguments=arg_map,
                result=result,
                duration_ms=(time.perf_counter() - t0) * 1000.0,
            )
        return result

    return wrapper  # type: ignore[return-value]


def record_autogen_chat(
    chat_result: Any,
    ctx: AgentGateContext | None = None,
    *,
    default_model: str = "gpt-4o-mini",
) -> Any:
    """Extract AutoGen ChatResult cost/token summaries into AgentGateContext."""
    target_ctx = ctx if ctx is not None else get_current_context()
    if target_ctx is None:
        return getattr(chat_result, "summary", chat_result)

    cost = getattr(chat_result, "cost", None)
    if isinstance(cost, dict):
        usage_map = cost.get("usage_including_cached_inference") or {}
        if isinstance(usage_map, dict):
            for model, stats in usage_map.items():
                if not isinstance(stats, dict) or model == "total_cost":
                    continue
                target_ctx.record_llm_call(
                    model=str(model or default_model),
                    provider="autogen",
                    input_tokens=int(stats.get("prompt_tokens", 0) or 0),
                    output_tokens=int(stats.get("completion_tokens", 0) or 0),
                )
    return getattr(chat_result, "summary", chat_result)
