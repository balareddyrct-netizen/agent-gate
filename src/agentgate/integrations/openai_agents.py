"""Zero-dependency OpenAI Agents SDK tracing helpers for AgentGate."""

from __future__ import annotations

import functools
import time
from collections.abc import Callable
from typing import Any, TypeVar

from agentgate.trace.collector import AgentGateContext, get_current_context

F = TypeVar("F", bound=Callable[..., Any])


def wrap_openai_tool(func: F, *, name: str | None = None) -> F:
    """Wrap a Python tool function so calls record into the active AgentGateContext."""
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


def record_openai_agent_run(
    run_result: Any,
    ctx: AgentGateContext | None = None,
    *,
    default_model: str = "gpt-4o-mini",
) -> Any:
    """Extract LLM usage and tool-call items from an OpenAI Agents SDK RunResult."""
    target_ctx = ctx if ctx is not None else get_current_context()
    if target_ctx is None:
        return getattr(run_result, "final_output", run_result)

    raw_responses = getattr(run_result, "raw_responses", None) or []
    for resp in raw_responses:
        usage = getattr(resp, "usage", None)
        if usage is None:
            continue
        in_tok = int(getattr(usage, "input_tokens", 0) or 0)
        out_tok = int(getattr(usage, "output_tokens", 0) or 0)
        model = str(getattr(resp, "model", default_model) or default_model)
        target_ctx.record_llm_call(
            model=model,
            provider="openai",
            input_tokens=in_tok,
            output_tokens=out_tok,
            duration_ms=0.0,
        )

    new_items = getattr(run_result, "new_items", None) or []
    for item in new_items:
        item_type = str(getattr(item, "type", ""))
        if item_type == "tool_call_item":
            raw_item = getattr(item, "raw_item", None)
            t_name = str(getattr(raw_item, "name", "tool") or "tool")
            t_args = getattr(raw_item, "arguments", {})
            target_ctx.record_tool_call(
                tool_name=t_name,
                arguments=t_args if isinstance(t_args, dict) else {"raw": str(t_args)},
                result=None,
                duration_ms=0.0,
            )

    return getattr(run_result, "final_output", run_result)
