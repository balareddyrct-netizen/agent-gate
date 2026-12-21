"""1-Click Time-Travel Replay: freeze an execution Trace into a deterministic CI scenario YAML."""

from __future__ import annotations

import json
import re
from typing import Any

from agentgate.schema.trace import Trace


def _safe_name(raw: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", raw.strip().lower()).strip("-")
    return slug or "frozen-scenario"


def freeze_trace_to_scenario(
    trace: Trace,
    *,
    scenario_name: str | None = None,
    prompt: str = "Replay frozen scenario prompt",
    target_type: str = "python",
    entrypoint: str = "examples.support_agent.agent:handle_message",
    cost_buffer_multiplier: float = 1.25,
) -> dict[str, Any]:
    """Generate a deterministic CI regression YAML from a real captured Trace."""
    name = _safe_name(scenario_name or f"{trace.scenario_name}-frozen")
    tool_names: list[str] = []
    for step in trace.tool_calls:
        if step.tool_name not in tool_names:
            tool_names.append(step.tool_name)

    observed_cost = sum(step.cost_usd for step in trace.llm_calls)
    cost_limit = round(max(0.01, observed_cost * cost_buffer_multiplier), 5)
    step_limit = max(3, len(trace.steps) + 2)
    latency_limit = round(max(500.0, trace.duration_ms * 2.0), 0)

    assertions_lines: list[str] = []
    for tool_name in tool_names:
        assertions_lines.append('  - type: "must_call"')
        assertions_lines.append(f'    tool: "{tool_name}"')
    if len(tool_names) >= 2:
        assertions_lines.append('  - type: "require_before"')
        assertions_lines.append(f'    first: "{tool_names[0]}"')
        assertions_lines.append(f'    then: "{tool_names[1]}"')
    assertions_lines.extend(
        [
            '  - type: "no_pii_leak"',
            '  - type: "max_tool_errors"',
            "    limit: 0",
            '  - type: "max_steps"',
            f"    limit: {step_limit}",
            '  - type: "max_cost_usd"',
            f"    limit: {cost_limit}",
            '  - type: "max_latency_ms"',
            f"    limit: {latency_limit}",
        ]
    )

    lines = [
        'version: "1"',
        f'name: "{name}"',
        f'description: "Frozen regression test generated from trace {trace.trace_id[:16]}."',
        "target:",
        f'  type: "{target_type}"',
        f'  entrypoint: "{entrypoint}"',
        "execution:",
        "  runs: 3",
        "  concurrency: 2",
        "  min_pass_rate: 1.0",
        '  tool_cache: "replay"',
        "input:",
        f"  prompt: {json.dumps(prompt)}",
        "assertions:",
        *assertions_lines,
    ]
    yaml_content = "\n".join(lines) + "\n"

    return {
        "name": name,
        "trace_id": trace.trace_id,
        "yaml_content": yaml_content,
        "tool_sequence": tool_names,
        "cost_limit_usd": cost_limit,
        "step_limit": step_limit,
        "assertions_count": len(tool_names) + (1 if len(tool_names) >= 2 else 0) + 5,
    }
