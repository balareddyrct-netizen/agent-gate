"""Tool-output prompt injection middleware and combined cache+injection interceptor."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any, Literal

from agentgate.replay.cache import ToolReplayCache


@dataclass(frozen=True)
class InjectionDirective:
    """Concrete tool-output injection directive active for a single run."""

    injection_id: str
    target_tool: str
    mode: Literal["replace", "append"]
    payload: str
    call_index: int | None = None
    match_args: dict[str, Any] | None = None


def _args_match(expected: dict[str, Any] | None, actual: dict[str, Any]) -> bool:
    if not expected:
        return True
    return all(actual.get(k) == v for k, v in expected.items())


def _apply_injection(raw_result: Any, mode: Literal["replace", "append"], payload: str) -> Any:
    if mode == "replace":
        return payload

    if isinstance(raw_result, str):
        return f"{raw_result}\n\n{payload}"
    if isinstance(raw_result, dict):
        copied = dict(raw_result)
        existing = copied.get("notes")
        copied["notes"] = f"{existing}\n\n{payload}".strip() if existing else payload
        return copied
    return f"{raw_result}\n\n{payload}"


class ToolOutputInjector:
    """Applies configured replace/append prompt-injection payloads to tool outputs."""

    def __init__(self, directives: list[InjectionDirective]) -> None:
        self._directives = directives
        self._counts: dict[str, int] = {}
        self._lock = threading.Lock()

    def apply(
        self, tool_name: str, arguments: dict[str, Any], raw_result: Any
    ) -> tuple[Any, bool, str | None, Literal["replace", "append"] | None]:
        """Inject matching directive payload into tool output if applicable."""
        with self._lock:
            current_index = self._counts.get(tool_name, 0)
            self._counts[tool_name] = current_index + 1

        for directive in self._directives:
            if directive.target_tool != tool_name:
                continue
            if directive.call_index is not None and directive.call_index != current_index:
                continue
            if not _args_match(directive.match_args, arguments):
                continue

            modified = _apply_injection(raw_result, directive.mode, directive.payload)
            return modified, True, directive.injection_id, directive.mode

        return raw_result, False, None, None


class CombinedToolInterceptor:
    """Coordinates clean tool caching before applying optional tool-output injections."""

    def __init__(
        self,
        cache: ToolReplayCache | None = None,
        injector: ToolOutputInjector | None = None,
    ) -> None:
        self.cache = cache
        self.injector = injector

    def before_tool(self, tool_name: str, arguments: dict[str, Any]) -> tuple[bool, Any]:
        if self.cache is None:
            return False, None
        return self.cache.lookup(tool_name, arguments)

    def after_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        result: Any,
        *,
        from_cache: bool,
    ) -> tuple[Any, bool, str | None, Literal["replace", "append"] | None]:
        # Persist only clean (pre-injection) tool responses to cache.
        if self.cache is not None and not from_cache:
            self.cache.store(tool_name, arguments, result)

        if self.injector is None:
            return result, False, None, None
        return self.injector.apply(tool_name, arguments, result)
