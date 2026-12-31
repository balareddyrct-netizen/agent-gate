"""Inbound GitHub App webhook endpoint with HMAC-SHA256 verification."""

from __future__ import annotations

import json
import os

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from agentgate.integrations.github_app import verify_github_webhook_signature
from agentgate.ui.state import UIState


def build_webhooks_router(state: UIState) -> APIRouter:
    router = APIRouter()

    @router.post("/api/webhooks/github")
    async def github_webhook(request: Request) -> JSONResponse:
        secret = os.environ.get("GITHUB_WEBHOOK_SECRET", "").strip()
        if not secret:
            return JSONResponse(
                status_code=503,
                content={"error": "GITHUB_WEBHOOK_SECRET is not configured."},
            )
        raw_body = await request.body()
        sig = request.headers.get("x-hub-signature-256")
        if not verify_github_webhook_signature(raw_body, sig, secret):
            return JSONResponse(status_code=401, content={"error": "Invalid webhook signature."})

        event = request.headers.get("x-github-event", "ping")
        try:
            body = json.loads(raw_body.decode("utf-8")) if raw_body else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            body = {}

        repo_name = ""
        if isinstance(body, dict):
            repo_obj = body.get("repository")
            if isinstance(repo_obj, dict):
                repo_name = str(repo_obj.get("full_name") or "")

        state._audit.record(
            action=f"github.webhook.{event}",
            target=repo_name,
            actor_id="github_app",
            role="system",
            request_id=request.headers.get("x-github-delivery", ""),
        )
        return JSONResponse(
            status_code=200,
            content={"accepted": True, "event": event, "repository": repo_name},
        )

    return router
