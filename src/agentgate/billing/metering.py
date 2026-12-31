"""Thread-safe atomic subscription state and monthly usage metering."""

from __future__ import annotations

import json
import os
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agentgate.billing.plans import PlanId, get_plan, is_billing_enabled
from agentgate.errors import AgentGateError


class QuotaExceededError(AgentGateError):
    """Raised when a workspace exceeds its monthly run allowance."""

    def __init__(self, workspace_id: str, plan: PlanId, used: int, limit: int) -> None:
        self.workspace_id = workspace_id
        self.plan = plan
        self.used = used
        self.limit = limit
        super().__init__(
            f"Monthly run quota exceeded for workspace '{workspace_id}' "
            f"({used}/{limit} on '{plan}' plan). Upgrade to continue running evaluations."
        )


def _current_period() -> str:
    return datetime.now(UTC).strftime("%Y-%m")


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


class UsageMeterStore:
    """Atomic JSON store tracking workspace subscriptions and monthly run counts."""

    def __init__(self, state_file: Path) -> None:
        self.state_file = state_file
        self._lock = threading.Lock()

    def _load(self) -> dict[str, Any]:
        if not self.state_file.is_file():
            return {"subscriptions": {}, "usage": {}}
        try:
            raw = json.loads(self.state_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {"subscriptions": {}, "usage": {}}
        if not isinstance(raw, dict):
            return {"subscriptions": {}, "usage": {}}
        subs = raw.get("subscriptions")
        usage = raw.get("usage")
        return {
            "subscriptions": dict(subs) if isinstance(subs, dict) else {},
            "usage": dict(usage) if isinstance(usage, dict) else {},
        }

    def _save(self, data: dict[str, Any]) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.state_file.with_suffix(f"{self.state_file.suffix}.tmp")
        tmp_path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(tmp_path, self.state_file)

    def get_subscription(self, workspace_id: str) -> dict[str, Any]:
        ws_key = workspace_id or "global"
        with self._lock:
            data = self._load()
            subs = data["subscriptions"]
            entry = subs.get(ws_key)
        if not isinstance(entry, dict):
            spec = get_plan("free")
            return {
                "workspace_id": ws_key,
                "plan": spec.id,
                "status": "active",
                "stripe_customer_id": None,
                "stripe_subscription_id": None,
                "updated_at": None,
            }
        spec = get_plan(str(entry.get("plan") or "free"))
        return {
            "workspace_id": ws_key,
            "plan": spec.id,
            "status": str(entry.get("status") or "active"),
            "stripe_customer_id": entry.get("stripe_customer_id"),
            "stripe_subscription_id": entry.get("stripe_subscription_id"),
            "updated_at": entry.get("updated_at"),
        }

    def set_plan(
        self,
        workspace_id: str,
        plan: str,
        *,
        status: str = "active",
        stripe_customer_id: str | None = None,
        stripe_subscription_id: str | None = None,
    ) -> dict[str, Any]:
        ws_key = workspace_id or "global"
        spec = get_plan(plan)
        with self._lock:
            data = self._load()
            existing = data["subscriptions"].get(ws_key)
            prev = dict(existing) if isinstance(existing, dict) else {}
            record: dict[str, Any] = {
                "workspace_id": ws_key,
                "plan": spec.id,
                "status": status.strip() or "active",
                "stripe_customer_id": stripe_customer_id or prev.get("stripe_customer_id"),
                "stripe_subscription_id": (
                    stripe_subscription_id or prev.get("stripe_subscription_id")
                ),
                "updated_at": _utc_now_iso(),
            }
            data["subscriptions"][ws_key] = record
            self._save(data)
        return record

    def find_workspace_by_customer(self, customer_id: str) -> str | None:
        if not customer_id:
            return None
        with self._lock:
            data = self._load()
            for ws_id, raw in data["subscriptions"].items():
                if isinstance(raw, dict) and raw.get("stripe_customer_id") == customer_id:
                    return str(ws_id)
        return None

    def get_usage(self, workspace_id: str, *, period: str | None = None) -> dict[str, Any]:
        ws_key = workspace_id or "global"
        month = period or _current_period()
        with self._lock:
            data = self._load()
            entry = data["subscriptions"].get(ws_key)
            plan_id = str(entry.get("plan") or "free") if isinstance(entry, dict) else "free"
            ws_usage = data["usage"].get(ws_key)
            used = int(ws_usage.get(month, 0)) if isinstance(ws_usage, dict) else 0
        spec = get_plan(plan_id)
        limit = spec.monthly_runs_limit
        remaining = None if limit is None else max(0, limit - used)
        return {
            "workspace_id": ws_key,
            "period": month,
            "plan": spec.id,
            "runs_used": used,
            "runs_limit": limit,
            "remaining": remaining,
            "billing_enabled": is_billing_enabled(),
        }

    def consume_runs(
        self,
        workspace_id: str,
        count: int = 1,
        *,
        enforce: bool | None = None,
        period: str | None = None,
    ) -> dict[str, Any]:
        ws_key = workspace_id or "global"
        month = period or _current_period()
        delta = max(0, int(count))
        should_enforce = is_billing_enabled() if enforce is None else enforce
        with self._lock:
            data = self._load()
            entry = data["subscriptions"].get(ws_key)
            plan_id = str(entry.get("plan") or "free") if isinstance(entry, dict) else "free"
            spec = get_plan(plan_id)
            raw_ws = data["usage"].get(ws_key)
            ws_usage: dict[str, Any] = dict(raw_ws) if isinstance(raw_ws, dict) else {}
            used = int(ws_usage.get(month, 0))
            limit = spec.monthly_runs_limit
            if should_enforce and limit is not None and used + delta > limit:
                raise QuotaExceededError(ws_key, spec.id, used, limit)
            new_used = used + delta
            ws_usage[month] = new_used
            data["usage"][ws_key] = ws_usage
            self._save(data)
        remaining = None if limit is None else max(0, limit - new_used)
        return {
            "workspace_id": ws_key,
            "period": month,
            "plan": spec.id,
            "runs_used": new_used,
            "runs_limit": limit,
            "remaining": remaining,
            "billing_enabled": is_billing_enabled(),
        }
