"""Hosted SaaS billing status, Stripe Checkout/Portal, and webhook routes."""

from __future__ import annotations

import json
from typing import Literal, cast

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from agentgate.billing import (
    PLANS,
    create_checkout_session,
    create_portal_session,
    is_billing_enabled,
    load_stripe_config,
    parse_stripe_webhook_event,
    verify_stripe_signature,
)
from agentgate.ui.middleware import read_json_object, require_auth, require_workspace_access
from agentgate.ui.state import UIState


def build_billing_router(state: UIState) -> APIRouter:
    router = APIRouter()

    @router.get("/api/billing/status", response_model=None)
    def billing_status(
        request: Request, workspace_id: str | None = None
    ) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        ws_id = (workspace_id or "global").strip() or "global"
        if workspace_id:
            access = require_workspace_access(request, state, ws_id)
            if access is not None:
                return access
        cfg = load_stripe_config()
        return {
            "billing_enabled": is_billing_enabled(),
            "stripe_configured": cfg.configured,
            "workspace_id": ws_id,
            "subscription": state._billing.get_subscription(ws_id),
            "usage": state._billing.get_usage(ws_id),
            "plans": [spec.model_dump(mode="json") for spec in PLANS.values()],
        }

    @router.post("/api/billing/checkout", response_model=None)
    async def billing_checkout(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        ws_id = str(payload.get("workspace_id") or "global").strip() or "global"
        if payload.get("workspace_id"):
            access = require_workspace_access(request, state, ws_id, permission="members:manage")
            if access is not None:
                return access
        raw_plan = str(payload.get("plan") or "pro").strip().lower()
        if raw_plan not in ("pro", "enterprise"):
            return JSONResponse(
                status_code=400,
                content={"error": "Plan must be 'pro' or 'enterprise'."},
            )
        plan = cast(Literal["pro", "enterprise"], raw_plan)
        user = state.resolve_user(request.headers.get("authorization"))
        email = str(payload.get("customer_email") or (user.email if user else "")).strip() or None
        session = create_checkout_session(ws_id, plan, customer_email=email)
        state._audit.record(
            action="billing.checkout_created",
            workspace_id=ws_id,
            actor_id=user.id if user else "local",
            target=plan,
            metadata={"session_id": session.get("id", "")},
        )
        return session

    @router.post("/api/billing/portal", response_model=None)
    async def billing_portal(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        ws_id = str(payload.get("workspace_id") or "global").strip() or "global"
        if payload.get("workspace_id"):
            access = require_workspace_access(request, state, ws_id, permission="members:manage")
            if access is not None:
                return access
        sub = state._billing.get_subscription(ws_id)
        customer_id = str(sub.get("stripe_customer_id") or "").strip()
        return_url = str(payload.get("return_url") or "").strip() or None
        return create_portal_session(customer_id, return_url=return_url)

    @router.post("/api/webhooks/stripe", response_model=None)
    async def stripe_webhook(request: Request) -> JSONResponse:
        cfg = load_stripe_config()
        if not cfg.webhook_secret:
            return JSONResponse(
                status_code=503,
                content={"error": "STRIPE_WEBHOOK_SECRET is not configured on this server."},
            )
        raw_body = await request.body()
        sig = request.headers.get("stripe-signature", "")
        if not verify_stripe_signature(raw_body, sig, cfg.webhook_secret):
            return JSONResponse(
                status_code=401,
                content={"error": "Invalid Stripe-Signature header."},
            )
        try:
            event = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return JSONResponse(status_code=400, content={"error": "Invalid JSON webhook payload."})
        if not isinstance(event, dict):
            return JSONResponse(
                status_code=400, content={"error": "Webhook payload must be object."}
            )

        parsed = parse_stripe_webhook_event(event, config=cfg)
        if parsed is None:
            return JSONResponse(status_code=200, content={"handled": False})

        ws_id = parsed.get("workspace_id")
        if not ws_id and parsed.get("stripe_customer_id"):
            ws_id = state._billing.find_workspace_by_customer(str(parsed["stripe_customer_id"]))
        if not ws_id:
            return JSONResponse(
                status_code=200,
                content={"handled": False, "reason": "workspace_not_found"},
            )

        updated = state._billing.set_plan(
            str(ws_id),
            str(parsed["plan"]),
            status=str(parsed["status"]),
            stripe_customer_id=(
                str(parsed["stripe_customer_id"]) if parsed.get("stripe_customer_id") else None
            ),
            stripe_subscription_id=(
                str(parsed["stripe_subscription_id"])
                if parsed.get("stripe_subscription_id")
                else None
            ),
        )
        state._audit.record(
            action="billing.webhook_processed",
            workspace_id=str(ws_id),
            actor_id="stripe",
            target=str(parsed["event_type"]),
            metadata={"plan": updated["plan"], "status": updated["status"]},
        )
        return JSONResponse(status_code=200, content={"handled": True, "subscription": updated})

    return router
