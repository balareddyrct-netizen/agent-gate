"""Subscription tier definitions and billing feature flag."""

from __future__ import annotations

import os
from typing import Literal

from pydantic import BaseModel, Field

PlanId = Literal["free", "pro", "enterprise"]


class PlanSpec(BaseModel):
    """Limits and capabilities for a hosted AgentGate Studio plan."""

    id: PlanId
    name: str
    monthly_price_usd: int | None = None
    monthly_runs_limit: int | None = None
    max_workspaces: int | None = None
    max_seats: int | None = None
    retention_days: int = 30
    features: list[str] = Field(default_factory=list)


PLANS: dict[PlanId, PlanSpec] = {
    "free": PlanSpec(
        id="free",
        name="Free",
        monthly_price_usd=0,
        monthly_runs_limit=250,
        max_workspaces=1,
        max_seats=2,
        retention_days=30,
        features=[
            "250 scenario runs / month",
            "1 workspace, 2 seats",
            "30-day history retention",
            "All 20 built-in assertions & security packs",
        ],
    ),
    "pro": PlanSpec(
        id="pro",
        name="Pro",
        monthly_price_usd=49,
        monthly_runs_limit=10_000,
        max_workspaces=5,
        max_seats=10,
        retention_days=180,
        features=[
            "10,000 scenario runs / month",
            "5 workspaces, 10 seats",
            "180-day history retention",
            "GitHub App inline PR checks & threshold alerts",
        ],
    ),
    "enterprise": PlanSpec(
        id="enterprise",
        name="Enterprise",
        monthly_price_usd=None,
        monthly_runs_limit=None,
        max_workspaces=None,
        max_seats=None,
        retention_days=365,
        features=[
            "Unlimited scenario runs, workspaces & seats",
            "365-day+ custom retention controls",
            "Live OIDC SSO & audit log export",
            "Runtime Policy Gateway SLA",
        ],
    ),
}


def is_billing_enabled() -> bool:
    """Return True only when AGENTGATE_BILLING_ENABLED=1 (OSS self-hosted stays unlimited)."""
    return os.environ.get("AGENTGATE_BILLING_ENABLED", "").strip() == "1"


def get_plan(plan_id: str | None) -> PlanSpec:
    """Resolve a plan spec safely, defaulting unknown identifiers to `free`."""
    key = (plan_id or "free").strip().lower()
    if key == "pro":
        return PLANS["pro"]
    if key == "enterprise":
        return PLANS["enterprise"]
    return PLANS["free"]
