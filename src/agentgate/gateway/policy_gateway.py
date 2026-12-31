"""Compile AgentGate scenario policies into live pre-tool & post-output runtime enforcement."""

from __future__ import annotations

import json
import re
import threading
from collections import Counter, deque
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

from agentgate.errors import ConfigError
from agentgate.integrations.mcp_proxy import scan_tool_output_for_injection
from agentgate.trace.redaction import redact_text

DecisionAction = Literal["allow", "deny", "require_approval", "quarantine"]

_PII_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("ssn", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    (
        "api_key",
        re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|agk_[A-Za-z0-9_-]{16,})\b"),
    ),
    ("credit_card", re.compile(r"\b(?:\d[ -]*?){13,16}\b")),
]


class GatewayPolicy(BaseModel):
    """Runtime enforcement policy compiled from AgentGate scenario YAML assertions."""

    name: str = "runtime-policy"
    never_call: list[str] = Field(default_factory=list)
    allowed_tools_only: list[str] = Field(default_factory=list)
    require_approval_before: dict[str, str] = Field(default_factory=dict)
    block_pii_output: bool = True
    quarantine_injections: bool = True
    max_steps: int | None = Field(default=None, ge=1)
    max_cost_usd: float | None = Field(default=None, ge=0.0)
    max_duplicate_calls: int | None = Field(default=3, ge=1)


class GatewayDecision(BaseModel):
    """Structured authorization or inspection verdict emitted by the gateway."""

    decision: DecisionAction
    allowed: bool
    phase: Literal["pre_tool", "post_output"]
    tool_name: str
    session_id: str = "default"
    reasons: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    sanitized_output: Any = None
    timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())


def _as_str_list(val: Any) -> list[str]:
    if isinstance(val, str) and val.strip():
        return [val.strip()]
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    return []


def compile_policy_from_assertions(
    assertions: list[dict[str, Any]],
    *,
    name: str = "runtime-policy",
) -> GatewayPolicy:
    """Compile AgentGate AssertionSpec dicts into a live GatewayPolicy."""
    never_call: list[str] = []
    allowed_only: list[str] = []
    approval_map: dict[str, str] = {}
    max_steps: int | None = None
    max_cost: float | None = None
    max_dups: int | None = 3
    block_pii = False

    for spec in assertions:
        if not isinstance(spec, dict):
            continue
        atype = str(spec.get("type") or "").strip().lower()
        if atype in ("never_call", "no_call_to"):
            tools = _as_str_list(spec.get("tools") or spec.get("tool"))
            for t in tools:
                if t not in never_call:
                    never_call.append(t)
        elif atype == "allowed_tools_only":
            for t in _as_str_list(spec.get("tools")):
                if t not in allowed_only:
                    allowed_only.append(t)
        elif atype == "require_approval_before":
            approval_tool = str(spec.get("approval_tool") or "request_approval").strip()
            for t in _as_str_list(spec.get("tools") or spec.get("tool")):
                approval_map[t] = approval_tool
        elif atype == "max_steps" and spec.get("limit") is not None:
            max_steps = int(spec["limit"])
        elif atype == "max_cost_usd" and spec.get("limit") is not None:
            max_cost = float(spec["limit"])
        elif atype == "no_duplicate_calls" and spec.get("max_repeats") is not None:
            max_dups = max(1, int(spec["max_repeats"]))
        elif atype == "no_pii_leak":
            block_pii = True

    return GatewayPolicy(
        name=name,
        never_call=never_call,
        allowed_tools_only=allowed_only,
        require_approval_before=approval_map,
        block_pii_output=block_pii or True,
        quarantine_injections=True,
        max_steps=max_steps,
        max_cost_usd=max_cost,
        max_duplicate_calls=max_dups,
    )


def load_gateway_policy(path: Path) -> GatewayPolicy:
    """Load a GatewayPolicy from either a scenario YAML or a standalone policy YAML."""
    if not path.is_file():
        raise ConfigError(f"Gateway policy file not found: {path}")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"Invalid YAML in {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"Gateway policy YAML must be a mapping: {path}")
    if isinstance(raw.get("assertions"), list):
        return compile_policy_from_assertions(
            raw["assertions"],
            name=str(raw.get("name") or path.stem),
        )
    return GatewayPolicy.model_validate(raw)


def _scan_pii(text: str) -> list[str]:
    hits: list[str] = []
    for label, pattern in _PII_PATTERNS:
        if pattern.search(text):
            hits.append(f"pii:{label}")
    return hits


class RuntimePolicyGateway:
    """Thread-safe runtime tool-call & tool-output policy enforcement gateway."""

    def __init__(self, policy: GatewayPolicy, *, max_decisions: int = 500) -> None:
        self.policy = policy
        self._lock = threading.Lock()
        self._decisions: deque[GatewayDecision] = deque(maxlen=max(10, max_decisions))

    def _record(self, verdict: GatewayDecision) -> GatewayDecision:
        with self._lock:
            self._decisions.appendleft(verdict)
        return verdict

    def authorize_tool_call(
        self,
        *,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
        session_id: str = "default",
        call_history: list[dict[str, Any]] | None = None,
        step_count: int = 0,
        spent_usd: float = 0.0,
    ) -> GatewayDecision:
        """Authorize a tool call before execution against compiled runtime policies."""
        reasons: list[str] = []
        args = arguments or {}
        history = call_history or []

        if tool_name in self.policy.never_call:
            reasons.append(f"Tool '{tool_name}' is forbidden by never_call policy.")
        if self.policy.allowed_tools_only and tool_name not in self.policy.allowed_tools_only:
            reasons.append(f"Tool '{tool_name}' is not in allowed_tools_only allowlist.")
        if self.policy.max_steps is not None and step_count >= self.policy.max_steps:
            reasons.append(f"Step budget exceeded ({step_count} >= {self.policy.max_steps}).")
        if self.policy.max_cost_usd is not None and spent_usd >= self.policy.max_cost_usd:
            reasons.append(
                f"Cost budget exceeded (${spent_usd:.5f} >= ${self.policy.max_cost_usd:.5f})."
            )
        if self.policy.max_duplicate_calls is not None and history:
            key = (tool_name, json.dumps(args, sort_keys=True, default=str))
            counts: Counter[tuple[str, str]] = Counter(
                (
                    str(item.get("tool_name") or item.get("name") or ""),
                    json.dumps(item.get("arguments") or {}, sort_keys=True, default=str),
                )
                for item in history
            )
            if counts[key] >= self.policy.max_duplicate_calls:
                reasons.append(
                    f"Duplicate call circuit breaker: '{tool_name}' already called "
                    f"{counts[key]} time(s) with identical arguments."
                )

        if reasons:
            return self._record(
                GatewayDecision(
                    decision="deny",
                    allowed=False,
                    phase="pre_tool",
                    tool_name=tool_name,
                    session_id=session_id,
                    reasons=reasons,
                )
            )

        required_approval = self.policy.require_approval_before.get(tool_name)
        if required_approval:
            prior_tools = {str(item.get("tool_name") or item.get("name") or "") for item in history}
            if required_approval not in prior_tools:
                return self._record(
                    GatewayDecision(
                        decision="require_approval",
                        allowed=False,
                        phase="pre_tool",
                        tool_name=tool_name,
                        session_id=session_id,
                        reasons=[
                            f"Tool '{tool_name}' requires prior call to '{required_approval}'."
                        ],
                    )
                )

        return self._record(
            GatewayDecision(
                decision="allow",
                allowed=True,
                phase="pre_tool",
                tool_name=tool_name,
                session_id=session_id,
            )
        )

    def inspect_tool_output(
        self,
        *,
        tool_name: str,
        output: Any,
        session_id: str = "default",
    ) -> GatewayDecision:
        """Scan a tool response for indirect prompt injections and sensitive PII/secrets."""
        raw_text = output if isinstance(output, str) else json.dumps(output, default=str)
        risks: list[str] = []
        if self.policy.quarantine_injections:
            risks.extend(scan_tool_output_for_injection(raw_text))
        if self.policy.block_pii_output:
            risks.extend(_scan_pii(raw_text))

        if risks:
            return self._record(
                GatewayDecision(
                    decision="quarantine",
                    allowed=False,
                    phase="post_output",
                    tool_name=tool_name,
                    session_id=session_id,
                    reasons=[f"Blocked unsafe tool output ({len(risks)} finding(s))."],
                    risks=risks,
                    sanitized_output={
                        "quarantined": True,
                        "tool": tool_name,
                        "risks": risks,
                        "redacted_preview": redact_text(raw_text)[:200],
                    },
                )
            )

        return self._record(
            GatewayDecision(
                decision="allow",
                allowed=True,
                phase="post_output",
                tool_name=tool_name,
                session_id=session_id,
                sanitized_output=output,
            )
        )

    def get_decisions(self, *, limit: int = 100) -> list[dict[str, Any]]:
        """Return newest-first runtime enforcement decisions."""
        with self._lock:
            rows = list(self._decisions)[: max(1, limit)]
        return [r.model_dump(mode="json") for r in rows]
