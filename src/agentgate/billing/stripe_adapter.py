"""Zero-SDK Stripe Checkout, Billing Portal, and webhook HMAC verification via httpx."""

from __future__ import annotations

import hashlib
import hmac
import os
import time
from dataclasses import dataclass
from typing import Any

import httpx

from agentgate.billing.plans import PlanId
from agentgate.errors import ConfigError


@dataclass(frozen=True)
class StripeConfig:
    """Stripe API configuration loaded from environment variables."""

    secret_key: str = ""
    webhook_secret: str = ""
    price_id_pro: str = ""
    price_id_enterprise: str = ""
    success_url: str = "http://localhost:8765/?billing=success"
    cancel_url: str = "http://localhost:8765/?billing=canceled"
    api_base: str = "https://api.stripe.com"

    @property
    def configured(self) -> bool:
        return bool(self.secret_key and (self.price_id_pro or self.price_id_enterprise))

    def price_id_for(self, plan: str) -> str:
        norm = plan.strip().lower()
        if norm == "pro":
            return self.price_id_pro
        if norm == "enterprise":
            return self.price_id_enterprise
        return ""


def load_stripe_config() -> StripeConfig:
    """Load Stripe configuration from environment variables."""
    return StripeConfig(
        secret_key=os.environ.get("STRIPE_SECRET_KEY", "").strip(),
        webhook_secret=os.environ.get("STRIPE_WEBHOOK_SECRET", "").strip(),
        price_id_pro=os.environ.get("STRIPE_PRICE_ID_PRO", "").strip(),
        price_id_enterprise=os.environ.get("STRIPE_PRICE_ID_ENTERPRISE", "").strip(),
        success_url=os.environ.get(
            "STRIPE_SUCCESS_URL", "http://localhost:8765/?billing=success"
        ).strip(),
        cancel_url=os.environ.get(
            "STRIPE_CANCEL_URL", "http://localhost:8765/?billing=canceled"
        ).strip(),
        api_base=os.environ.get("STRIPE_API_BASE", "https://api.stripe.com").strip().rstrip("/"),
    )


def verify_stripe_signature(
    payload: bytes,
    sig_header: str,
    secret: str,
    *,
    tolerance_seconds: int = 300,
    now_ts: int | None = None,
) -> bool:
    """Verify a Stripe-Signature HMAC-SHA256 header with replay tolerance."""
    if not secret or not sig_header:
        return False
    timestamp: int | None = None
    signatures: list[str] = []
    for part in sig_header.split(","):
        item = part.strip()
        if "=" not in item:
            continue
        k, v = item.split("=", 1)
        if k == "t":
            try:
                timestamp = int(v)
            except ValueError:
                return False
        elif k == "v1" and v:
            signatures.append(v)
    if timestamp is None or not signatures:
        return False
    current = int(time.time()) if now_ts is None else now_ts
    if abs(current - timestamp) > tolerance_seconds:
        return False
    signed_payload = f"{timestamp}.".encode() + payload
    expected = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, sig) for sig in signatures)


def create_checkout_session(
    workspace_id: str,
    plan: PlanId,
    *,
    customer_email: str | None = None,
    config: StripeConfig | None = None,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """Create a Stripe Checkout subscription session for a workspace."""
    cfg = config or load_stripe_config()
    if not cfg.secret_key:
        raise ConfigError("STRIPE_SECRET_KEY is not configured on this server.")
    if plan == "free":
        raise ConfigError("Cannot create a Stripe Checkout session for the free plan.")
    price_id = cfg.price_id_for(plan)
    if not price_id:
        env_name = "STRIPE_PRICE_ID_PRO" if plan == "pro" else "STRIPE_PRICE_ID_ENTERPRISE"
        raise ConfigError(f"{env_name} is not configured for plan '{plan}'.")

    form: dict[str, str] = {
        "mode": "subscription",
        "success_url": cfg.success_url,
        "cancel_url": cfg.cancel_url,
        "line_items[0][price]": price_id,
        "line_items[0][quantity]": "1",
        "client_reference_id": workspace_id,
        "metadata[workspace_id]": workspace_id,
        "metadata[plan]": plan,
        "subscription_data[metadata][workspace_id]": workspace_id,
        "subscription_data[metadata][plan]": plan,
    }
    if customer_email:
        form["customer_email"] = customer_email

    with httpx.Client(transport=transport, timeout=15.0) as client:
        resp = client.post(
            f"{cfg.api_base}/v1/checkout/sessions",
            data=form,
            headers={"Authorization": f"Bearer {cfg.secret_key}"},
        )
    if resp.status_code >= 400:
        raise ConfigError(f"Stripe Checkout error ({resp.status_code}): {resp.text[:300]}")
    body = resp.json()
    if not isinstance(body, dict) or not body.get("url"):
        raise ConfigError("Stripe Checkout response did not include a session URL.")
    return {"id": str(body.get("id") or ""), "url": str(body["url"])}


def create_portal_session(
    customer_id: str,
    *,
    return_url: str | None = None,
    config: StripeConfig | None = None,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """Create a Stripe Billing Portal session for managing an existing subscription."""
    cfg = config or load_stripe_config()
    if not cfg.secret_key:
        raise ConfigError("STRIPE_SECRET_KEY is not configured on this server.")
    if not customer_id:
        raise ConfigError("No Stripe customer ID is associated with this workspace.")
    form = {"customer": customer_id, "return_url": return_url or cfg.success_url}
    with httpx.Client(transport=transport, timeout=15.0) as client:
        resp = client.post(
            f"{cfg.api_base}/v1/billing_portal/sessions",
            data=form,
            headers={"Authorization": f"Bearer {cfg.secret_key}"},
        )
    if resp.status_code >= 400:
        raise ConfigError(f"Stripe Portal error ({resp.status_code}): {resp.text[:300]}")
    body = resp.json()
    if not isinstance(body, dict) or not body.get("url"):
        raise ConfigError("Stripe Portal response did not include a URL.")
    return {"id": str(body.get("id") or ""), "url": str(body["url"])}


def _plan_from_price(price_id: str, config: StripeConfig) -> str | None:
    if price_id and price_id == config.price_id_pro:
        return "pro"
    if price_id and price_id == config.price_id_enterprise:
        return "enterprise"
    return None


def parse_stripe_webhook_event(
    event: dict[str, Any],
    *,
    config: StripeConfig | None = None,
) -> dict[str, Any] | None:
    """Extract normalized workspace subscription updates from a Stripe webhook event."""
    cfg = config or load_stripe_config()
    event_type = str(event.get("type") or "")
    data = event.get("data")
    if not isinstance(data, dict):
        return None
    obj = data.get("object")
    if not isinstance(obj, dict):
        return None
    meta_raw = obj.get("metadata")
    meta: dict[str, Any] = meta_raw if isinstance(meta_raw, dict) else {}

    ws_id = str(meta.get("workspace_id") or obj.get("client_reference_id") or "").strip()
    customer_id = str(obj.get("customer") or "").strip() or None

    if event_type == "checkout.session.completed":
        plan = str(meta.get("plan") or "pro").strip().lower()
        sub_id = str(obj.get("subscription") or "").strip() or None
        return {
            "event_type": event_type,
            "workspace_id": ws_id or None,
            "plan": plan,
            "status": "active",
            "stripe_customer_id": customer_id,
            "stripe_subscription_id": sub_id,
        }

    if event_type == "customer.subscription.updated":
        sub_id = str(obj.get("id") or "").strip() or None
        status = str(obj.get("status") or "active").strip().lower()
        plan_candidate = str(meta.get("plan") or "").strip().lower() or None
        items = obj.get("items")
        if not plan_candidate and isinstance(items, dict):
            item_list = items.get("data")
            if isinstance(item_list, list) and item_list:
                first = item_list[0]
                if isinstance(first, dict):
                    price = first.get("price")
                    if isinstance(price, dict):
                        plan_candidate = _plan_from_price(str(price.get("id") or ""), cfg)
        return {
            "event_type": event_type,
            "workspace_id": ws_id or None,
            "plan": plan_candidate or "pro",
            "status": status,
            "stripe_customer_id": customer_id,
            "stripe_subscription_id": sub_id,
        }

    if event_type == "customer.subscription.deleted":
        sub_id = str(obj.get("id") or "").strip() or None
        return {
            "event_type": event_type,
            "workspace_id": ws_id or None,
            "plan": "free",
            "status": "canceled",
            "stripe_customer_id": customer_id,
            "stripe_subscription_id": sub_id,
        }

    return None
