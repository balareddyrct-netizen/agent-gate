"""Threshold-based quality/cost/latency alert rules with cooldown deduplication."""

from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field

from agentgate.errors import ConfigError
from agentgate.runner.models import SuiteReport

AlertMetric = Literal["pass_rate", "cost_usd", "p95_latency_ms", "flaky_count"]
AlertOp = Literal["lt", "gt"]


class AlertRule(BaseModel):
    """Rule firing a webhook when a suite metric crosses a threshold."""

    id: str = Field(default_factory=lambda: f"alr-{uuid.uuid4().hex[:8]}")
    name: str = Field(min_length=1)
    metric: AlertMetric
    operator: AlertOp = "lt"
    threshold: float
    cooldown_minutes: int = Field(default=30, ge=0, le=1440)
    webhook_url: str = ""
    enabled: bool = True


class AlertRuleStore:
    """Thread-safe JSON store for alert rules and cooldown timestamps."""

    def __init__(self, rules_file: Path) -> None:
        self.rules_file = rules_file
        self._lock = threading.Lock()
        self._rules: dict[str, AlertRule] = {}
        self._last_fired: dict[str, float] = {}
        self._load()

    def _load(self) -> None:
        if not self.rules_file.is_file():
            return
        try:
            raw = json.loads(self.rules_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if isinstance(raw, list):
            for item in raw:
                try:
                    rule = AlertRule.model_validate(item)
                    self._rules[rule.id] = rule
                except Exception:
                    continue

    def _flush(self) -> None:
        self.rules_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.rules_file.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps([r.model_dump(mode="json") for r in self._rules.values()], indent=2),
            encoding="utf-8",
        )
        tmp.replace(self.rules_file)

    def list_rules(self) -> list[dict[str, Any]]:
        with self._lock:
            return [r.model_dump(mode="json") for r in self._rules.values()]

    def save_rule(self, payload: dict[str, Any]) -> AlertRule:
        rule = AlertRule.model_validate(payload)
        with self._lock:
            self._rules[rule.id] = rule
            self._flush()
            return rule

    def delete_rule(self, rule_id: str) -> bool:
        if not rule_id:
            raise ConfigError("Rule ID is required.")
        with self._lock:
            removed = self._rules.pop(rule_id, None) is not None
            if removed:
                self._flush()
            return removed

    def evaluate(
        self,
        report: SuiteReport,
        *,
        now_monotonic: float | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> list[dict[str, Any]]:
        """Evaluate enabled rules against `report` honoring cooldown windows."""
        total_sc = max(1, report.total_scenarios)
        pass_rate = report.passed_scenarios / total_sc
        max_p95 = max((sc.p95_latency_ms for sc in report.scenarios), default=0.0)
        flaky_count = sum(1 for sc in report.scenarios if sc.is_flaky)
        metrics: dict[str, float] = {
            "pass_rate": pass_rate,
            "cost_usd": report.total_cost_usd,
            "p95_latency_ms": max_p95,
            "flaky_count": float(flaky_count),
        }
        now = now_monotonic if now_monotonic is not None else time.monotonic()
        triggered: list[dict[str, Any]] = []

        with self._lock:
            rules = list(self._rules.values())
        for rule in rules:
            if not rule.enabled:
                continue
            val = metrics[rule.metric]
            breached = (val < rule.threshold) if rule.operator == "lt" else (val > rule.threshold)
            if not breached:
                continue
            last = self._last_fired.get(rule.id)
            if last is not None and (now - last) < (rule.cooldown_minutes * 60.0):
                continue
            self._last_fired[rule.id] = now
            delivered = False
            if rule.webhook_url.strip():
                text = (
                    f"AgentGate Alert [{rule.name}]: {rule.metric}={val:.4f} "
                    f"breached {rule.operator} {rule.threshold}"
                )
                try:
                    with httpx.Client(timeout=5.0, transport=transport) as client:
                        resp = client.post(rule.webhook_url, json={"text": text})
                        delivered = resp.status_code < 400
                except httpx.HTTPError:
                    delivered = False
            triggered.append(
                {
                    "rule_id": rule.id,
                    "name": rule.name,
                    "metric": rule.metric,
                    "actual": round(val, 5),
                    "threshold": rule.threshold,
                    "operator": rule.operator,
                    "delivered": delivered,
                }
            )
        return triggered
