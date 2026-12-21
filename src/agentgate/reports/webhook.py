"""Outbound webhook alerting for failed AgentGate suite runs (JSON, Slack, Discord)."""

from __future__ import annotations

import logging
import os
from typing import Any

import httpx

logger = logging.getLogger(__name__)


def build_failure_payload(report: Any, *, webhook_url: str) -> dict[str, Any]:
    """Format a compact failure alert tailored for generic webhooks, Slack, or Discord."""
    failed_scenarios = [sc for sc in report.scenarios if not sc.passed]
    lines = [
        f"AgentGate FAIL: {len(failed_scenarios)}/{report.total_scenarios} scenario(s) failed "
        f"(cost=${report.total_cost_usd:.5f})"
    ]
    for sc in failed_scenarios[:5]:
        failed_rules = [a.assertion_label for a in sc.assertions if not a.passed]
        lines.append(f"- {sc.scenario_name}: {', '.join(failed_rules[:4])}")
    summary = "\n".join(lines)

    lower_url = webhook_url.lower()
    if "hooks.slack.com" in lower_url:
        return {"text": summary}
    if "discord.com/api/webhooks" in lower_url or "discordapp.com/api/webhooks" in lower_url:
        return {"content": summary}
    return {
        "event": "agentgate.suite.failed",
        "passed": False,
        "total_scenarios": report.total_scenarios,
        "failed_scenarios": len(failed_scenarios),
        "total_cost_usd": report.total_cost_usd,
        "summary": summary,
    }


def notify_failure_webhook(report: Any, webhook_url: str | None = None) -> bool:
    """Send a best-effort failure alert when AGENTGATE_WEBHOOK_URL is configured."""
    url = webhook_url if webhook_url is not None else os.environ.get("AGENTGATE_WEBHOOK_URL", "")
    url = url.strip()
    if not url or getattr(report, "passed", True):
        return False
    payload = build_failure_payload(report, webhook_url=url)
    try:
        with httpx.Client(timeout=6.0) as client:
            resp = client.post(url, json=payload)
            return resp.status_code < 400
    except Exception as exc:
        logger.warning("Failed to deliver failure webhook: %s", exc)
        return False
