"""Unit tests for hosted SaaS billing plans, usage metering, and Stripe signature helpers."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from pathlib import Path

import httpx
import pytest

from agentgate.billing import (
    PLANS,
    QuotaExceededError,
    StripeConfig,
    UsageMeterStore,
    create_checkout_session,
    create_portal_session,
    get_plan,
    parse_stripe_webhook_event,
    verify_stripe_signature,
)
from agentgate.errors import ConfigError


def _sign(payload: bytes, secret: str, ts: int) -> str:
    mac = hmac.new(secret.encode("utf-8"), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    return f"t={ts},v1={mac}"


def test_plans_and_fallback() -> None:
    assert PLANS["free"].monthly_runs_limit == 250
    assert PLANS["pro"].monthly_runs_limit == 10_000
    assert PLANS["enterprise"].monthly_runs_limit is None
    assert get_plan("PRO").id == "pro"
    assert get_plan("unknown-plan").id == "free"


def test_usage_meter_enforces_quota_only_when_enabled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = UsageMeterStore(tmp_path / "billing.json")
    monkeypatch.delenv("AGENTGATE_BILLING_ENABLED", raising=False)

    # Self-hosted OSS mode never blocks even beyond free limit.
    res = store.consume_runs("ws-oss", 300, period="2026-12")
    assert res["runs_used"] == 300
    assert res["billing_enabled"] is False

    # Hosted billing mode enforces quota atomically.
    monkeypatch.setenv("AGENTGATE_BILLING_ENABLED", "1")
    store.consume_runs("ws-1", 249, period="2026-12")
    with pytest.raises(QuotaExceededError) as exc_info:
        store.consume_runs("ws-1", 2, period="2026-12")
    assert exc_info.value.used == 249
    assert exc_info.value.limit == 250
    assert store.get_usage("ws-1", period="2026-12")["runs_used"] == 249

    # Upgrading to Pro increases monthly allowance.
    store.set_plan("ws-1", "pro", stripe_customer_id="cus_123")
    after = store.consume_runs("ws-1", 10, period="2026-12")
    assert after["plan"] == "pro"
    assert after["runs_used"] == 259
    assert store.find_workspace_by_customer("cus_123") == "ws-1"


def test_verify_stripe_signature_and_replay_window() -> None:
    payload = b'{"id":"evt_1","type":"checkout.session.completed"}'
    now = int(time.time())
    good = _sign(payload, "whsec_test", now)
    assert verify_stripe_signature(payload, good, "whsec_test", now_ts=now) is True
    assert verify_stripe_signature(payload, good, "whsec_wrong", now_ts=now) is False
    stale = _sign(payload, "whsec_test", now - 900)
    assert verify_stripe_signature(payload, stale, "whsec_test", now_ts=now) is False


def test_checkout_portal_and_webhook_parsing() -> None:
    cfg = StripeConfig(
        secret_key="sk_test_123",
        webhook_secret="whsec_123",
        price_id_pro="price_pro",
        price_id_enterprise="price_ent",
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/checkout/sessions":
            return httpx.Response(200, json={"id": "cs_1", "url": "https://checkout.stripe.test/1"})
        if request.url.path == "/v1/billing_portal/sessions":
            return httpx.Response(200, json={"id": "bps_1", "url": "https://billing.stripe.test/1"})
        return httpx.Response(404, json={"error": "not found"})

    transport = httpx.MockTransport(handler)
    cs = create_checkout_session(
        "ws-1", "pro", customer_email="a@b.com", config=cfg, transport=transport
    )
    assert cs["url"] == "https://checkout.stripe.test/1"

    portal = create_portal_session("cus_1", config=cfg, transport=transport)
    assert portal["url"] == "https://billing.stripe.test/1"

    with pytest.raises(ConfigError):
        create_checkout_session("ws-1", "free", config=cfg, transport=transport)

    event = {
        "type": "customer.subscription.updated",
        "data": {
            "object": {
                "id": "sub_1",
                "customer": "cus_1",
                "status": "active",
                "items": {"data": [{"price": {"id": "price_ent"}}]},
            }
        },
    }
    parsed = parse_stripe_webhook_event(event, config=cfg)
    assert parsed is not None
    assert parsed["plan"] == "enterprise"
    assert parsed["stripe_customer_id"] == "cus_1"

    deleted = parse_stripe_webhook_event(
        json.loads(
            json.dumps(
                {
                    "type": "customer.subscription.deleted",
                    "data": {
                        "object": {
                            "id": "sub_1",
                            "customer": "cus_1",
                            "metadata": {"workspace_id": "ws-1"},
                        }
                    },
                }
            )
        ),
        config=cfg,
    )
    assert deleted is not None
    assert deleted["plan"] == "free"
    assert deleted["status"] == "canceled"
