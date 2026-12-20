"""Zero-dependency duck-typed SDK wrappers for OpenAI, Anthropic, and Gemini responses."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from agentgate.trace.collector import AgentGateContext, get_current_context


def _attr(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def record_sdk_response(
    response: Any,
    *,
    provider: str = "unknown",
    model: str | None = None,
    duration_ms: float = 0.0,
    ctx: AgentGateContext | None = None,
) -> None:
    """Extract token usage and model metadata from OpenAI, Anthropic, or Gemini responses."""
    active = ctx or get_current_context()
    if active is None or response is None:
        return

    resolved_model = str(
        model or _attr(response, "model") or _attr(response, "model_version") or "unknown"
    )
    usage = _attr(response, "usage")
    gemini_meta = _attr(response, "usage_metadata")

    input_tokens = 0
    output_tokens = 0
    cached_tokens = 0

    if usage is not None:
        input_tokens = int(_attr(usage, "input_tokens") or _attr(usage, "prompt_tokens") or 0)
        output_tokens = int(_attr(usage, "output_tokens") or _attr(usage, "completion_tokens") or 0)
        details = _attr(usage, "prompt_tokens_details") or _attr(usage, "input_tokens_details")
        cached_tokens = int(
            _attr(usage, "cache_read_input_tokens")
            or (_attr(details, "cached_tokens") if details is not None else 0)
            or 0
        )
    elif gemini_meta is not None:
        input_tokens = int(_attr(gemini_meta, "prompt_token_count") or 0)
        output_tokens = int(_attr(gemini_meta, "candidates_token_count") or 0)
        cached_tokens = int(_attr(gemini_meta, "cached_content_token_count") or 0)

    finish_reason: str | None = None
    choices = _attr(response, "choices")
    if isinstance(choices, list) and choices:
        fr = _attr(choices[0], "finish_reason")
        if fr is not None:
            finish_reason = str(fr)
    elif _attr(response, "stop_reason") is not None:
        finish_reason = str(_attr(response, "stop_reason"))

    active.record_llm_call(
        model=resolved_model,
        provider=provider,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_tokens=cached_tokens,
        duration_ms=duration_ms,
        finish_reason=finish_reason,
    )


class _ProxyNamespace:
    def __init__(self, target: Any, overrides: dict[str, Any]) -> None:
        self._target = target
        self._overrides = overrides

    def __getattr__(self, name: str) -> Any:
        if name in self._overrides:
            return self._overrides[name]
        return getattr(self._target, name)


def _wrap_create_method(
    fn: Callable[..., Any],
    *,
    provider: str,
) -> Callable[..., Any]:
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        t0 = time.perf_counter()
        response = fn(*args, **kwargs)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        req_model = kwargs.get("model")
        record_sdk_response(
            response,
            provider=provider,
            model=str(req_model) if req_model else None,
            duration_ms=elapsed_ms,
        )
        return response

    return wrapped


def wrap_openai(client: Any) -> Any:
    """Wrap an OpenAI client to trace `.chat.completions.create` and `.responses.create`."""
    overrides: dict[str, Any] = {}
    chat = getattr(client, "chat", None)
    if chat is not None and getattr(chat, "completions", None) is not None:
        completions = chat.completions
        overrides["chat"] = _ProxyNamespace(
            chat,
            {
                "completions": _ProxyNamespace(
                    completions,
                    {"create": _wrap_create_method(completions.create, provider="openai")},
                )
            },
        )
    responses = getattr(client, "responses", None)
    if responses is not None and hasattr(responses, "create"):
        overrides["responses"] = _ProxyNamespace(
            responses,
            {"create": _wrap_create_method(responses.create, provider="openai")},
        )
    return _ProxyNamespace(client, overrides)


def wrap_anthropic(client: Any) -> Any:
    """Wrap an Anthropic client so `.messages.create` automatically emits AgentGate LLM spans."""
    overrides: dict[str, Any] = {}
    messages = getattr(client, "messages", None)
    if messages is not None and hasattr(messages, "create"):
        overrides["messages"] = _ProxyNamespace(
            messages,
            {"create": _wrap_create_method(messages.create, provider="anthropic")},
        )
    return _ProxyNamespace(client, overrides)
