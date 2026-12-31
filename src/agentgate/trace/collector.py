"""Trace collector, context management, and tool interception helpers."""

from __future__ import annotations

import contextlib
import contextvars
import functools
import inspect
import json
import threading
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any, Literal, Protocol, TypeVar

from agentgate.schema.trace import ModelCallStep, TokenUsage, ToolCallStep, Trace, TraceStep
from agentgate.trace.otel import OTelTraceSession
from agentgate.trace.pricing import PriceTable
from agentgate.trace.redaction import redact_text, redact_value

F = TypeVar("F", bound=Callable[..., Any])

_ACTIVE_CONTEXT: contextvars.ContextVar[AgentGateContext | None] = contextvars.ContextVar(
    "agentgate_active_context", default=None
)


class ToolInterceptor(Protocol):
    """Protocol implemented by record/replay and injection middleware."""

    def before_tool(self, tool_name: str, arguments: dict[str, Any]) -> tuple[bool, Any]:
        """Return (hit, cached_value) before executing the live tool."""
        ...

    def after_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        result: Any,
        *,
        from_cache: bool,
    ) -> tuple[Any, bool, str | None, Literal["replace", "append"] | None]:
        """Return (final_result, injected, injection_id, injection_mode)."""
        ...


def _truncate_preview(value: Any, max_len: int = 320) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        text = value
    else:
        try:
            text = json.dumps(value, default=str, ensure_ascii=False)
        except TypeError:
            text = str(value)
    if len(text) <= max_len:
        return text
    return text[: max_len - 3] + "..."


def _bind_arguments(
    fn: Callable[..., Any], args: tuple[Any, ...], kwargs: dict[str, Any]
) -> dict[str, Any]:
    try:
        sig = inspect.signature(fn)
        bound = sig.bind_partial(*args, **kwargs)
        bound.apply_defaults()
        return {k: v for k, v in bound.arguments.items() if k != "ctx"}
    except (ValueError, TypeError):
        data: dict[str, Any] = {}
        if args:
            data["args"] = list(args)
        data.update(kwargs)
        return data


class AgentGateContext:
    """Thread-safe trace collector and tool interceptor for one scenario run."""

    def __init__(
        self,
        scenario_name: str,
        run_index: int = 0,
        price_table: PriceTable | None = None,
        interceptor: ToolInterceptor | None = None,
        redact_secrets: bool = True,
    ) -> None:
        self.scenario_name = scenario_name
        self.run_index = run_index
        self.price_table = price_table or PriceTable.load_default()
        self.interceptor = interceptor
        self.redact_secrets = redact_secrets
        self._otel = OTelTraceSession(scenario_name=scenario_name, run_index=run_index)
        self._start_perf = time.perf_counter()
        self._started_at = datetime.now(UTC).isoformat()
        self._steps: list[TraceStep] = []
        self._lock = threading.Lock()
        self.metadata: dict[str, Any] = {}

    def _elapsed_ms(self) -> float:
        return round((time.perf_counter() - self._start_perf) * 1000.0, 3)

    def record_llm_call(
        self,
        *,
        model: str,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cached_tokens: int = 0,
        duration_ms: float = 0.0,
        provider: str = "unknown",
        cost_usd: float | None = None,
        finish_reason: str | None = None,
        prompt_preview: str | None = None,
        response_preview: str | None = None,
    ) -> ModelCallStep:
        """Record a model call step and emit an OpenTelemetry GenAI span."""
        usage = TokenUsage(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cached_tokens=cached_tokens,
        )
        computed_cost = (
            cost_usd if cost_usd is not None else self.price_table.compute_cost_usd(model, usage)
        )
        with self._lock:
            step_index = len(self._steps)
            span_id = self._otel.record_llm_span(
                provider=provider,
                model=model,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                cached_tokens=usage.cached_tokens,
                cost_usd=computed_cost,
                duration_ms=duration_ms,
                step_index=step_index,
                finish_reason=finish_reason,
            )
            step = ModelCallStep(
                step_index=step_index,
                span_id=span_id,
                timestamp_ms=self._elapsed_ms(),
                duration_ms=round(duration_ms, 3),
                provider=provider,
                model=model,
                usage=usage,
                cost_usd=computed_cost,
                finish_reason=finish_reason,
                prompt_preview=_truncate_preview(
                    redact_text(prompt_preview)
                    if self.redact_secrets and prompt_preview is not None
                    else prompt_preview
                ),
                response_preview=_truncate_preview(
                    redact_text(response_preview)
                    if self.redact_secrets and response_preview is not None
                    else response_preview
                ),
            )
            self._steps.append(step)
            return step

    def record_tool_call(
        self,
        *,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
        result: Any = None,
        duration_ms: float = 0.0,
        replayed: bool = False,
        injected: bool = False,
        injection_id: str | None = None,
        injection_mode: Literal["replace", "append"] | None = None,
        error: str | None = None,
    ) -> ToolCallStep:
        """Record a tool invocation step and emit an OpenTelemetry tool span."""
        with self._lock:
            step_index = len(self._steps)
            span_id = self._otel.record_tool_span(
                tool_name=tool_name,
                step_index=step_index,
                duration_ms=duration_ms,
                replayed=replayed,
                injected=injected,
                injection_id=injection_id,
                error=error,
            )
            safe_args = redact_value(arguments or {}) if self.redact_secrets else (arguments or {})
            safe_result = redact_value(result) if self.redact_secrets else result
            safe_error = redact_text(error) if self.redact_secrets and error is not None else error
            step = ToolCallStep(
                step_index=step_index,
                span_id=span_id,
                timestamp_ms=self._elapsed_ms(),
                duration_ms=round(duration_ms, 3),
                tool_name=tool_name,
                arguments=safe_args if isinstance(safe_args, dict) else {},
                result_preview=_truncate_preview(safe_result),
                replayed=replayed,
                injected=injected,
                injection_id=injection_id,
                injection_mode=injection_mode,
                error=safe_error,
            )
            self._steps.append(step)
            return step

    def execute_tool(
        self,
        tool_name: str,
        fn: Callable[..., Any],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """Execute a tool through active cache/injection middleware and trace it."""
        arguments = _bind_arguments(fn, args, kwargs)
        t0 = time.perf_counter()
        replayed = False
        injected = False
        injection_id: str | None = None
        injection_mode: Literal["replace", "append"] | None = None

        try:
            if self.interceptor is not None:
                hit, cached_val = self.interceptor.before_tool(tool_name, arguments)
            else:
                hit, cached_val = False, None

            if hit:
                raw_result = cached_val
                replayed = True
            else:
                raw_result = fn(*args, **kwargs)

            if self.interceptor is not None:
                final_result, injected, injection_id, injection_mode = self.interceptor.after_tool(
                    tool_name,
                    arguments,
                    raw_result,
                    from_cache=replayed,
                )
            else:
                final_result = raw_result
        except Exception as exc:
            duration_ms = (time.perf_counter() - t0) * 1000.0
            self.record_tool_call(
                tool_name=tool_name,
                arguments=arguments,
                duration_ms=duration_ms,
                replayed=replayed,
                error=f"{type(exc).__name__}: {exc}",
            )
            raise

        duration_ms = (time.perf_counter() - t0) * 1000.0
        self.record_tool_call(
            tool_name=tool_name,
            arguments=arguments,
            result=final_result,
            duration_ms=duration_ms,
            replayed=replayed,
            injected=injected,
            injection_id=injection_id,
            injection_mode=injection_mode,
        )
        return final_result

    def build_trace(self, *, final_output: Any = None, error: str | None = None) -> Trace:
        """Finalize the trace and attached OpenTelemetry spans."""
        spans = self._otel.finish(error=error)
        safe_output = redact_value(final_output) if self.redact_secrets else final_output
        safe_error = redact_text(error) if self.redact_secrets and error is not None else error
        return Trace(
            trace_id=self._otel.trace_id,
            scenario_name=self.scenario_name,
            run_index=self.run_index,
            started_at=self._started_at,
            duration_ms=self._elapsed_ms(),
            steps=list(self._steps),
            final_output=safe_output,
            error=safe_error,
            otel_spans=spans,
            conversation_turns=list(self.metadata.get("conversation_turns") or []),
        )


def get_current_context() -> AgentGateContext | None:
    """Return the active AgentGateContext in the current thread/task, if any."""
    return _ACTIVE_CONTEXT.get()


@contextlib.contextmanager
def trace_scope(
    scenario_name: str = "adhoc",
    run_index: int = 0,
    price_table: PriceTable | None = None,
    interceptor: ToolInterceptor | None = None,
    redact_secrets: bool = True,
) -> Iterator[AgentGateContext]:
    """Bind a fresh AgentGateContext for the duration of an agent invocation."""
    ctx = AgentGateContext(
        scenario_name=scenario_name,
        run_index=run_index,
        price_table=price_table,
        interceptor=interceptor,
        redact_secrets=redact_secrets,
    )
    token = _ACTIVE_CONTEXT.set(ctx)
    try:
        yield ctx
    finally:
        _ACTIVE_CONTEXT.reset(token)


@contextlib.contextmanager
def use_context(ctx: AgentGateContext) -> Iterator[AgentGateContext]:
    """Bind an existing AgentGateContext as active inside the current scope."""
    token = _ACTIVE_CONTEXT.set(ctx)
    try:
        yield ctx
    finally:
        _ACTIVE_CONTEXT.reset(token)


def tool(name: str | None = None) -> Callable[[F], F]:
    """Decorator instrumenting a Python tool for tracing, replay, and injection."""

    def decorator(fn: F) -> F:
        tool_name = name or fn.__name__

        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            ctx = get_current_context()
            if ctx is None:
                return fn(*args, **kwargs)
            return ctx.execute_tool(tool_name, fn, *args, **kwargs)

        return wrapper  # type: ignore[return-value]

    return decorator


def wrap_tools(tools: dict[str, Callable[..., Any]]) -> dict[str, Callable[..., Any]]:
    """Wrap a mapping of `{tool_name: callable}` with AgentGate instrumentation."""
    return {tool_name: tool(tool_name)(fn) for tool_name, fn in tools.items()}
