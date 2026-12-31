"""Outbound webhook alerting for failed/drifted runs (JSON, Slack, Discord, Teams)."""

from __future__ import annotations

import logging
import os
from typing import Any

import httpx

logger = logging.getLogger(__name__)


def build_failure_payload(report: Any, *, webhook_url: str) -> dict[str, Any]:
    """Format an alert payload tailored for generic JSON, Slack, Discord, or MS Teams."""
    failed_scenarios = [sc for sc in report.scenarios if not sc.passed]
    title = (
        f"AgentGate FAIL: {len(failed_scenarios)}/{report.total_scenarios} scenario(s) failed "
        f"(cost=${report.total_cost_usd:.5f})"
    )
    bullet_lines: list[str] = []
    for sc in failed_scenarios[:5]:
        failed_rules = [a.assertion_label for a in sc.assertions if not a.passed]
        bullet_lines.append(f"- {sc.scenario_name}: {', '.join(failed_rules[:4])}")
    summary = "\n".join([title, *bullet_lines])

    lower_url = webhook_url.lower()
    if "hooks.slack.com" in lower_url:
        return {
            "text": summary,
            "blocks": [
                {"type": "header", "text": {"type": "plain_text", "text": title[:150]}},
                {"type": "section", "text": {"type": "mrkdwn", "text": summary[:2900]}},
            ],
        }
    if "discord.com/api/webhooks" in lower_url or "discordapp.com/api/webhooks" in lower_url:
        return {"content": summary}
    if "webhook.office.com" in lower_url or "powerplatform.com" in lower_url:
        return {
            "type": "message",
            "attachments": [
                {
                    "contentType": "application/vnd.microsoft.card.adaptive",
                    "content": {
                        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                        "type": "AdaptiveCard",
                        "version": "1.4",
                        "body": [
                            {"type": "TextBlock", "text": title, "weight": "Bolder", "wrap": True},
                            {"type": "TextBlock", "text": "\n".join(bullet_lines), "wrap": True},
                        ],
                    },
                }
            ],
        }
    return {
        "event": "agentgate.suite.failed",
        "passed": False,
        "total_scenarios": report.total_scenarios,
        "failed_scenarios": len(failed_scenarios),
        "total_cost_usd": report.total_cost_usd,
        "summary": summary,
    }


def _should_send(report: Any, alert_on: str) -> bool:
    mode = alert_on.strip().lower() or "fail"
    if mode == "always":
        return True
    if mode == "drift":
        return not getattr(report, "passed", True) or bool(getattr(report, "baseline_deltas", []))
    return not getattr(report, "passed", True)


def notify_failure_webhook(
    report: Any,
    webhook_url: str | None = None,
    *,
    teams_webhook_url: str | None = None,
    alert_on: str | None = None,
) -> bool:
    """Deliver best-effort alerts to Slack/Discord/generic and/or MS Teams webhooks."""
    mode = alert_on if alert_on is not None else os.environ.get("AGENTGATE_ALERT_ON", "fail")
    if not _should_send(report, mode):
        return False

    targets: list[str] = []
    primary = (
        webhook_url if webhook_url is not None else os.environ.get("AGENTGATE_WEBHOOK_URL", "")
    ).strip()
    teams = (
        teams_webhook_url
        if teams_webhook_url is not None
        else os.environ.get("AGENTGATE_TEAMS_WEBHOOK_URL", "")
    ).strip()
    if primary:
        targets.append(primary)
    if teams and teams not in targets:
        targets.append(teams)
    if not targets:
        return False

    any_ok = False
    for url in targets:
        payload = build_failure_payload(report, webhook_url=url)
        try:
            with httpx.Client(timeout=6.0) as client:
                resp = client.post(url, json=payload)
                if resp.status_code < 400:
                    any_ok = True
        except Exception as exc:
            logger.warning("Failed to deliver webhook alert to %s: %s", url, exc)
    return any_ok
