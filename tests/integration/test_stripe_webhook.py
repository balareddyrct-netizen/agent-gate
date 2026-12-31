"""Integration tests for billing status, 402 quota enforcement, and Stripe webhooks."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agentgate.schema.config import AgentGateConfig
from agentgate.ui.app import create_app
from agentgate.ui.state import UIState


def _stripe_sig(body: bytes, secret: str) -> str:
    ts = int(time.time())
    mac = hmac.new(secret.encode("utf-8"), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={ts},v1={mac}"


def _make_client(tmp_path: Path, token: str = "test-secret") -> tuple[TestClient, UIState]:
    cfg = AgentGateConfig(history_dir=str(tmp_path / "history"))
    state = UIState(workspace_root=tmp_path, config=cfg, auth_token=token, persist_history=False)
    app = create_app(state)
    return TestClient(app), state


def test_stripe_webhook_fails_closed_and_updates_plan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, state = _make_client(tmp_path)
    monkeypatch.delenv("STRIPE_WEBHOOK_SECRET", raising=False)
    resp = client.post("/api/webhooks/stripe", content=b"{}")
    assert resp.status_code == 503

    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_live_test")
    payload = json.dumps(
        {
            "type": "checkout.session.completed",
            "data": {
                "object": {
                    "id": "cs_test",
                    "customer": "cus_test_1",
                    "subscription": "sub_test_1",
                    "metadata": {"workspace_id": "ws-alpha", "plan": "pro"},
                }
            },
        }
    ).encode("utf-8")

    bad = client.post(
        "/api/webhooks/stripe",
        content=payload,
        headers={"Stripe-Signature": "t=1,v1=deadbeef"},
    )
    assert bad.status_code == 401

    good = client.post(
        "/api/webhooks/stripe",
        content=payload,
        headers={"Stripe-Signature": _stripe_sig(payload, "whsec_live_test")},
    )
    assert good.status_code == 200
    body = good.json()
    assert body["handled"] is True
    assert body["subscription"]["plan"] == "pro"
    assert state._billing.get_subscription("ws-alpha")["stripe_customer_id"] == "cus_test_1"


def test_billing_status_and_402_quota_enforcement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, state = _make_client(tmp_path)
    headers = {"Authorization": "Bearer test-secret"}

    monkeypatch.delenv("AGENTGATE_BILLING_ENABLED", raising=False)
    status_off = client.get("/api/billing/status?workspace_id=ws-q", headers=headers)
    assert status_off.status_code == 200
    assert status_off.json()["billing_enabled"] is False
    assert len(status_off.json()["plans"]) == 3

    monkeypatch.setenv("AGENTGATE_BILLING_ENABLED", "1")
    state._billing.consume_runs("ws-q", 250, enforce=False)
    blocked = client.post(
        "/api/run",
        json={"workspace_id": "ws-q", "runs": 1},
        headers=headers,
    )
    assert blocked.status_code == 402
    assert blocked.json()["limit"] == 250

    blocked_adhoc = client.post(
        "/api/test",
        json={"workspace_id": "ws-q", "runs": 1},
        headers=headers,
    )
    assert blocked_adhoc.status_code == 402

    # Upgrade to Pro and confirm billing status reflects higher limit.
    state._billing.set_plan("ws-q", "pro")
    status_on = client.get("/api/billing/status?workspace_id=ws-q", headers=headers)
    assert status_on.status_code == 200
    assert status_on.json()["billing_enabled"] is True
    assert status_on.json()["usage"]["runs_limit"] == 10_000
    assert status_on.json()["usage"]["runs_used"] == 250
