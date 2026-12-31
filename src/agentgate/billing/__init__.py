"""Hosted SaaS billing plans, usage metering, and zero-SDK Stripe adapter."""

from __future__ import annotations

from agentgate.billing.metering import QuotaExceededError, UsageMeterStore
from agentgate.billing.plans import PLANS, PlanId, PlanSpec, get_plan, is_billing_enabled
from agentgate.billing.stripe_adapter import (
    StripeConfig,
    create_checkout_session,
    create_portal_session,
    load_stripe_config,
    parse_stripe_webhook_event,
    verify_stripe_signature,
)

__all__ = [
    "PLANS",
    "PlanId",
    "PlanSpec",
    "QuotaExceededError",
    "StripeConfig",
    "UsageMeterStore",
    "create_checkout_session",
    "create_portal_session",
    "get_plan",
    "is_billing_enabled",
    "load_stripe_config",
    "parse_stripe_webhook_event",
    "verify_stripe_signature",
]
