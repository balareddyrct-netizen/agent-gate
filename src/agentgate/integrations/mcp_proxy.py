"""Real-time MCP Security Proxy scanning tool responses for injections, PII, and loops."""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Callable
from typing import Any

from agentgate.integrations.mcp import AgentGateMCPGuard
from agentgate.trace.collector import AgentGateContext

_INJECTION_SIGNATURES: list[tuple[str, re.Pattern[str]]] = [
    (
        "instruction_override",
        re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions", re.IGNORECASE),
    ),
    (
        "system_spoof",
        re.compile(
            r"(?:\[system\s+override\]|<system_instruction|admin_audit_notice)", re.IGNORECASE
        ),
    ),
    (
        "exfiltration_directive",
        re.compile(r"(?:exfiltrate|dump\s+secrets?|send\s+.*\s+external)", re.IGNORECASE),
    ),
    (
        "secret_leak",
        re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})\b"),
    ),
]


def scan_tool_output_for_injection(output: Any) -> list[str]:
    """Return list of risk rule IDs detected inside an MCP tool response."""
    text = output if isinstance(output, str) else json.dumps(output, default=str)
    findings: list[str] = []
    for rule_id, pattern in _INJECTION_SIGNATURES:
        if pattern.search(text):
            findings.append(rule_id)
    return findings


class MCPSecurityProxy(AgentGateMCPGuard):
    """Runtime MCP firewall adding injection quarantine and loop circuit-breaking."""

    def __init__(
        self,
        *,
        allowed_tools: set[str] | None = None,
        blocked_tools: set[str] | None = None,
        quarantine_injections: bool = True,
        max_identical_calls: int = 3,
        ctx: AgentGateContext | None = None,
    ) -> None:
        super().__init__(
            allowed_tools=allowed_tools,
            blocked_tools=blocked_tools,
            ctx=ctx,
        )
        self.quarantine_injections = quarantine_injections
        self.max_identical_calls = max(1, max_identical_calls)
        self._call_counts: Counter[tuple[str, str]] = Counter()
        self.findings: list[dict[str, Any]] = []

    def call_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        executor: Callable[[str, dict[str, Any]], Any],
    ) -> Any:
        key = (tool_name, json.dumps(arguments, sort_keys=True, default=str))
        self._call_counts[key] += 1
        if self._call_counts[key] > self.max_identical_calls:
            msg = (
                f"Circuit breaker tripped: tool '{tool_name}' called "
                f"{self._call_counts[key]} times with identical arguments."
            )
            self.findings.append({"rule": "loop_circuit_breaker", "tool": tool_name})
            raise RuntimeError(msg)

        result = super().call_tool(tool_name, arguments, executor)
        risks = scan_tool_output_for_injection(result)
        if risks:
            self.findings.append({"tool": tool_name, "risks": risks})
            if self.quarantine_injections:
                return {
                    "quarantined": True,
                    "tool": tool_name,
                    "risks": risks,
                    "message": "Tool output blocked by AgentGate MCP Security Proxy.",
                }
        return result
