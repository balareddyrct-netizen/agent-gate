"""Adapter for Python function or coroutine agent entrypoints."""

from __future__ import annotations

import asyncio
import importlib
import importlib.util
import inspect
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from agentgate.errors import AdapterError
from agentgate.schema.scenario import Scenario
from agentgate.trace.collector import AgentGateContext, use_context


def _load_callable(entrypoint: str) -> Callable[..., Any]:
    if ":" not in entrypoint:
        raise AdapterError(
            f"Invalid Python entrypoint '{entrypoint}'. Expected 'module.path:callable_name' "
            f"or 'path/to/file.py:callable_name'."
        )
    target_ref, attr_path = entrypoint.rsplit(":", 1)
    if not target_ref or not attr_path or "/" in attr_path or "\\" in attr_path:
        raise AdapterError(
            f"Invalid Python entrypoint '{entrypoint}'. Expected 'module.path:callable_name' "
            f"or 'path/to/file.py:callable_name'."
        )
    cwd_str = str(Path.cwd())
    if cwd_str not in sys.path:
        sys.path.insert(0, cwd_str)

    if target_ref.endswith(".py") or "/" in target_ref or "\\" in target_ref:
        file_path = Path(target_ref)
        if not file_path.is_absolute():
            file_path = Path.cwd() / file_path
        if not file_path.exists():
            raise AdapterError(f"Agent Python file not found: {file_path}")
        module_name = f"agentgate_user_target_{file_path.stem}_{abs(hash(str(file_path)))}"
        spec = importlib.util.spec_from_file_location(module_name, file_path)
        if spec is None or spec.loader is None:
            raise AdapterError(f"Could not load Python module from {file_path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
    else:
        try:
            module = importlib.import_module(target_ref)
        except ImportError as exc:
            raise AdapterError(
                f"Failed to import target module '{target_ref}' from '{entrypoint}': {exc}"
            ) from exc

    obj: Any = module
    for part in attr_path.split("."):
        if not hasattr(obj, part):
            raise AdapterError(
                f"Callable '{attr_path}' not found in '{target_ref}' (missing '{part}')"
            )
        obj = getattr(obj, part)

    if not callable(obj):
        raise AdapterError(f"Target '{entrypoint}' is not callable")
    return obj  # type: ignore[no-any-return]


async def _await_value(val: Awaitable[Any]) -> Any:
    return await val


class PythonFunctionAdapter:
    """Executes a Python callable or async coroutine inside an AgentGateContext."""

    def __init__(self, entrypoint: str) -> None:
        self.entrypoint = entrypoint
        self._callable = _load_callable(entrypoint)

    def _build_call_args(
        self, scenario: Scenario, ctx: AgentGateContext
    ) -> tuple[list[Any], dict[str, Any]]:
        sig = inspect.signature(self._callable)
        params = sig.parameters
        has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())

        kwargs: dict[str, Any] = {}
        if "ctx" in params:
            kwargs["ctx"] = ctx
        elif "context" in params:
            kwargs["context"] = ctx

        if "messages" in params and scenario.input.messages:
            kwargs["messages"] = scenario.input.messages
        if "metadata" in params and (scenario.input.metadata or has_var_kw):
            kwargs["metadata"] = scenario.input.metadata

        if "prompt" in params:
            kwargs["prompt"] = scenario.input.as_prompt()
            return [], kwargs
        if "input" in params:
            kwargs["input"] = scenario.input.as_prompt()
            return [], kwargs
        if "user_input" in params:
            kwargs["user_input"] = scenario.input.as_prompt()
            return [], kwargs

        positional = [
            p
            for p in params.values()
            if p.kind
            in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
            and p.name not in kwargs
        ]
        if positional:
            return [scenario.input.as_prompt()], kwargs
        return [], kwargs

    def invoke(self, scenario: Scenario, ctx: AgentGateContext) -> Any:
        args, kwargs = self._build_call_args(scenario, ctx)
        with use_context(ctx):
            if inspect.iscoroutinefunction(self._callable):
                result = asyncio.run(self._callable(*args, **kwargs))
            else:
                result = self._callable(*args, **kwargs)
                if inspect.isawaitable(result):
                    result = asyncio.run(_await_value(result))
        return result
