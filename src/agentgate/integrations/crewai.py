"""Zero-dependency duck-typed CrewAI step/task callback adapter for AgentGate."""

from __future__ import annotations

from typing import Any

from agentgate.trace.collector import AgentGateContext, get_current_context


class AgentGateCrewAICallback:
    """Record CrewAI agent step/tool outputs into an AgentGateContext without importing crewai."""

    def __init__(self, ctx: AgentGateContext | None = None) -> None:
        self._explicit_ctx = ctx

    def _ctx(self) -> AgentGateContext | None:
        return self._explicit_ctx if self._explicit_ctx is not None else get_current_context()

    def on_step(self, step_output: Any) -> None:
        """Pass as `step_callback=cb.on_step` to a CrewAI Agent or Crew."""
        ctx = self._ctx()
        if ctx is None:
            return
        tool = getattr(step_output, "tool", None)
        if isinstance(step_output, dict):
            tool = step_output.get("tool", tool)
            tool_input = step_output.get("tool_input") or step_output.get("arguments") or {}
            result = step_output.get("result") or step_output.get("output")
            error = step_output.get("error")
        else:
            tool_input = getattr(step_output, "tool_input", {}) or {}
            result = getattr(step_output, "result", None) or getattr(
                step_output, "observation", None
            )
            error = getattr(step_output, "error", None)
        if tool:
            ctx.record_tool_call(
                tool_name=str(tool),
                arguments=tool_input if isinstance(tool_input, dict) else {"input": tool_input},
                result=result,
                error=str(error) if error else None,
            )

    def on_task_complete(self, task_output: Any) -> None:
        """Record final token usage from a CrewAI TaskOutput object if present."""
        ctx = self._ctx()
        if ctx is None:
            return
        usage = getattr(task_output, "token_usage", None)
        if isinstance(usage, dict):
            ctx.record_llm_call(
                model=str(usage.get("model", "crewai-llm")),
                provider="crewai",
                input_tokens=int(usage.get("prompt_tokens", usage.get("input_tokens", 0)) or 0),
                output_tokens=int(
                    usage.get("completion_tokens", usage.get("output_tokens", 0)) or 0
                ),
            )
