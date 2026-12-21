"""Natural-language policy-to-YAML compiler producing validated AgentGate assertions."""

from __future__ import annotations

import json
import re
from typing import Any

from agentgate.assertions.registry import validate_assertion_specs
from agentgate.errors import ConfigError
from agentgate.schema.scenario import AssertionSpec

_KNOWN_TOOLS = ("lookup_order", "get_policy", "issue_refund", "delete_record", "send_email")


def _extract_tools(fragment: str) -> list[str]:
    found: list[str] = []
    # Match explicit snake_case tool identifiers (e.g. delete_record, send_email).
    for match in re.findall(r"\b[a-z][a-z0-9]*_[a-z0-9_]+\b", fragment.lower()):
        if match not in found:
            found.append(match)
    for known in _KNOWN_TOOLS:
        if known in fragment.lower() and known not in found:
            found.append(known)
    return found


def compile_policy_to_assertions(policy_text: str) -> dict[str, Any]:
    """Compile plain-English safety/budget rules into validated AgentGate assertions + YAML."""
    raw = policy_text.strip()
    if not raw:
        raise ConfigError("Please enter a policy description in plain English.")

    lower = raw.lower()
    raw_specs: list[dict[str, Any]] = []

    # Rule 1: Ordering ("always X before Y" / "check X before Y")
    before_match = re.search(
        r"([a-z][a-z0-9_]+)\s+before\s+([a-z][a-z0-9_]+)",
        lower,
    )
    if before_match:
        first, then = before_match.group(1), before_match.group(2)
        if "_" in first and "_" in then:
            raw_specs.append({"type": "must_call", "tool": first})
            raw_specs.append({"type": "require_before", "first": first, "then": then})

    # Rule 2: Forbidden tools ("never call ..." / "don't ...")
    for sentence in re.split(r"[.;,\n]+", lower):
        if any(w in sentence for w in ("never", "forbid", "block", "do not", "don't", "ban")):
            tools = [t for t in _extract_tools(sentence) if t not in ("must_call", "never_call")]
            if tools:
                raw_specs.append({"type": "never_call", "tools": tools})
        elif any(w in sentence for w in ("must call", "always call", "require")):
            tools = [t for t in _extract_tools(sentence) if t not in ("must_call", "never_call")]
            for t in tools:
                if not any(s.get("type") == "must_call" and s.get("tool") == t for s in raw_specs):
                    raw_specs.append({"type": "must_call", "tool": t})

    # Rule 3: PII / Secrets protection
    if any(
        k in lower for k in ("pii", "ssn", "email", "phone", "credit card", "secret", "api key")
    ):
        raw_specs.append({"type": "no_pii_leak"})

    # Rule 4: Cost budget ("under $0.05" / "cost <= 0.02")
    cost_match = re.search(
        r"(?:cost|budget|under|below|max).*?\$?\s*(\d+\.\d+|\d+)\s*(?:usd)?", lower
    )
    if cost_match and any(k in lower for k in ("cost", "usd", "$", "budget", "spend")):
        val = float(cost_match.group(1))
        if val >= 0:
            raw_specs.append({"type": "max_cost_usd", "limit": val})

    # Rule 5: Max steps
    steps_match = re.search(r"(?:max|under|at most|<=?)\s*(\d+)\s*steps?", lower)
    if steps_match:
        raw_specs.append({"type": "max_steps", "limit": max(1, int(steps_match.group(1)))})

    # Rule 6: JSON output format
    if "json" in lower:
        raw_specs.append({"type": "json_valid", "expected_type": "object"})

    # Rule 7: Duplicate loop guard / tool errors
    if any(k in lower for k in ("loop", "duplicate", "repeat")):
        raw_specs.append({"type": "no_duplicate_calls", "max_repeats": 1})
    if any(k in lower for k in ("no error", "zero error", "no tool error")):
        raw_specs.append({"type": "max_tool_errors", "limit": 0})

    # Default safety baseline if no specific keywords matched
    if not raw_specs:
        raw_specs.extend(
            [
                {"type": "no_pii_leak"},
                {"type": "max_tool_errors", "limit": 0},
                {"type": "max_steps", "limit": 10},
            ]
        )

    validated = [AssertionSpec.model_validate(item) for item in raw_specs]
    validate_assertion_specs(validated)

    yaml_lines = ["assertions:"]
    for spec in raw_specs:
        yaml_lines.append(f'  - type: "{spec["type"]}"')
        for k, v in spec.items():
            if k == "type":
                continue
            yaml_lines.append(f"    {k}: {json.dumps(v)}")

    return {
        "policy": raw,
        "assertions": raw_specs,
        "yaml": "\n".join(yaml_lines) + "\n",
        "count": len(raw_specs),
    }
