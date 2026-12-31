"""Authentication, OTP, OAuth2, OIDC discovery, and CI API key routes."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response

from agentgate.accounts.oidc import (
    build_oidc_authorize_url,
    consume_oidc_state,
    discover_oidc_metadata,
    exchange_oidc_code,
    is_oidc_configured,
    issue_oidc_state,
)
from agentgate.ui.middleware import client_ip, read_json_object, require_auth
from agentgate.ui.state import UIState


def build_auth_router(state: UIState) -> APIRouter:
    router = APIRouter()

    @router.get("/api/auth/providers")
    def auth_providers() -> dict[str, object]:
        data = dict(state._oauth.provider_status())
        data["oidc"] = is_oidc_configured()
        return data

    @router.get("/api/auth/oidc/status")
    def oidc_status() -> dict[str, object]:
        return {"configured": is_oidc_configured()}

    @router.get("/api/auth/oidc/start")
    def oidc_start(request: Request) -> dict[str, object]:
        discovery = discover_oidc_metadata()
        proto = request.headers.get("x-forwarded-proto", "http")
        host_hdr = request.headers.get("host", "127.0.0.1:8420")
        redirect_uri = f"{proto}://{host_hdr}/api/auth/oidc/callback"
        csrf_state = issue_oidc_state()
        url = build_oidc_authorize_url(
            discovery=discovery, redirect_uri=redirect_uri, state=csrf_state
        )
        return {"url": url, "state": csrf_state}

    @router.get("/api/auth/oidc/callback")
    def oidc_callback(request: Request, code: str = "", state_tok: str = "") -> Response:
        csrf_state = state_tok or request.query_params.get("state", "")
        if not consume_oidc_state(csrf_state):
            return JSONResponse(status_code=400, content={"error": "Invalid or expired OIDC state"})
        discovery = discover_oidc_metadata()
        proto = request.headers.get("x-forwarded-proto", "http")
        host_hdr = request.headers.get("host", "127.0.0.1:8420")
        redirect_uri = f"{proto}://{host_hdr}/api/auth/oidc/callback"
        profile = exchange_oidc_code(discovery=discovery, code=code, redirect_uri=redirect_uri)
        session = state._accounts.login_or_create_external(
            provider="oidc_sso",
            email=profile["email"],
            name=profile["name"],
        )
        state._audit.record(
            action="auth.oidc_login",
            actor_id=str(session["user"]["id"]),
            target=profile["email"],
        )
        return RedirectResponse(url=f"/#/app?session={session['token']}", status_code=302)

    @router.get("/api/auth/oauth/{provider}/start")
    def oauth_start(provider: str, request: Request) -> dict[str, object]:
        proto = request.headers.get("x-forwarded-proto", "http")
        host_hdr = request.headers.get("host", "127.0.0.1:8420")
        redirect_uri = f"{proto}://{host_hdr}/api/auth/oauth/{provider}/callback"
        return dict(state._oauth.create_auth_url(provider, redirect_uri))

    @router.get("/api/auth/oauth/{provider}/callback")
    def oauth_callback(
        provider: str, request: Request, code: str = "", state_tok: str = ""
    ) -> Response:
        oauth_state = state_tok or request.query_params.get("state", "")
        proto = request.headers.get("x-forwarded-proto", "http")
        host_hdr = request.headers.get("host", "127.0.0.1:8420")
        redirect_uri = f"{proto}://{host_hdr}/api/auth/oauth/{provider}/callback"
        profile = state._oauth.exchange_code(provider, code, oauth_state, redirect_uri)
        session = state._accounts.login_or_create_external(
            provider=provider,
            email=profile["email"],
            name=profile["name"],
        )
        tok = str(session["token"])
        return RedirectResponse(url=f"/#/app?session={tok}", status_code=302)

    @router.post("/api/auth/register")
    async def register(request: Request) -> dict[str, object]:
        payload = await read_json_object(request)
        state._rate_limiter.check(
            f"register:{client_ip(request)}", max_requests=10, window_seconds=60.0
        )
        return dict(
            state._accounts.register(
                email=str(payload.get("email") or ""),
                name=str(payload.get("name") or ""),
                password=str(payload.get("password") or ""),
            )
        )

    @router.post("/api/auth/login")
    async def login(request: Request) -> dict[str, object]:
        payload = await read_json_object(request)
        state._rate_limiter.check(
            f"login:{client_ip(request)}", max_requests=15, window_seconds=60.0
        )
        return dict(
            state._accounts.login(
                email=str(payload.get("email") or ""),
                password=str(payload.get("password") or ""),
            )
        )

    @router.post("/api/auth/otp/send")
    async def otp_send(request: Request) -> dict[str, object]:
        payload = await read_json_object(request)
        channel = str(payload.get("channel") or "email")
        target = str(payload.get("target") or "")
        state._rate_limiter.check(
            f"otp_send:{client_ip(request)}:{target.lower()}",
            max_requests=5,
            window_seconds=60.0,
        )
        return dict(state._otp.issue(channel, target))

    @router.post("/api/auth/otp/verify")
    async def otp_verify(request: Request) -> dict[str, object]:
        payload = await read_json_object(request)
        channel = str(payload.get("channel") or "email")
        target = str(payload.get("target") or "")
        code = str(payload.get("code") or "")
        state._rate_limiter.check(
            f"otp_verify:{client_ip(request)}:{target.lower()}",
            max_requests=10,
            window_seconds=60.0,
        )
        state._otp.verify(channel, target, code)
        return dict(
            state._accounts.login_or_create_external(
                provider=f"{channel}_otp",
                email=target if channel == "email" else None,
                phone=target if channel == "phone" else None,
                name=str(payload.get("name") or "") or None,
            )
        )

    @router.post("/api/auth/logout")
    async def logout(request: Request) -> dict[str, object]:
        raw_tok = state.extract_bearer(request.headers.get("authorization"))
        return {"logged_out": state._accounts.logout(raw_tok)}

    @router.get("/api/auth/me", response_model=None)
    def auth_me(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        user = state.resolve_user(request.headers.get("authorization"))
        if user is None:
            return {"user": None, "workspaces": []}
        wss = [w.model_dump(mode="json") for w in state._accounts.list_workspaces(user.id)]
        return {"user": user.model_dump(mode="json"), "workspaces": wss}

    @router.get("/api/keys", response_model=None)
    def list_keys(
        request: Request, workspace_id: str | None = None
    ) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        return {"keys": state._api_keys.list_keys(workspace_id)}

    @router.post("/api/keys", response_model=None)
    async def create_key(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        return dict(
            state._api_keys.create_key(
                str(payload.get("label") or ""),
                workspace_id=str(payload.get("workspace_id") or "global"),
            )
        )

    @router.delete("/api/keys/{key_id}", response_model=None)
    def delete_key(key_id: str, request: Request) -> JSONResponse:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        revoked = state._api_keys.revoke_key(key_id)
        return JSONResponse(status_code=200 if revoked else 404, content={"deleted": revoked})

    return router
