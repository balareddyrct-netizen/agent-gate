"""Generic OIDC / SSO discovery, CSRF state, and authorization code exchange."""

from __future__ import annotations

import os
import secrets
import threading
import time
from typing import Any
from urllib.parse import urlencode

import httpx

from agentgate.errors import ConfigError

_OIDC_STATE_TTL = 600.0
_LOCK = threading.Lock()
_STATES: dict[str, float] = {}


def is_oidc_configured() -> bool:
    """Return True when generic OIDC environment variables are present."""
    return bool(
        os.environ.get("OAUTH_OIDC_ISSUER", "").strip()
        and os.environ.get("OAUTH_OIDC_CLIENT_ID", "").strip()
        and os.environ.get("OAUTH_OIDC_CLIENT_SECRET", "").strip()
    )


def issue_oidc_state() -> str:
    """Mint and store a CSRF state token valid for 10 minutes."""
    now = time.time()
    token = secrets.token_urlsafe(24)
    with _LOCK:
        for k in [key for key, exp in _STATES.items() if exp <= now]:
            del _STATES[k]
        _STATES[token] = now + _OIDC_STATE_TTL
    return token


def consume_oidc_state(state: str) -> bool:
    """Consume a stored CSRF state token once."""
    with _LOCK:
        exp = _STATES.pop(state, None)
    return exp is not None and exp > time.time()


def discover_oidc_metadata(
    issuer: str | None = None,
    *,
    timeout_seconds: float = 8.0,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """Fetch /.well-known/openid-configuration from the configured OIDC issuer."""
    base = (issuer or os.environ.get("OAUTH_OIDC_ISSUER", "")).strip().rstrip("/")
    if not base:
        raise ConfigError("OAUTH_OIDC_ISSUER is not configured.")
    url = f"{base}/.well-known/openid-configuration"
    try:
        with httpx.Client(timeout=timeout_seconds, transport=transport) as client:
            resp = client.get(url)
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPError as exc:
        raise ConfigError(f"Failed to fetch OIDC discovery document from {url}: {exc}") from exc
    if not isinstance(data, dict) or not data.get("authorization_endpoint"):
        raise ConfigError(f"Invalid OIDC discovery metadata returned from {url}")
    return data


def build_oidc_authorize_url(
    *,
    discovery: dict[str, Any],
    redirect_uri: str,
    state: str,
    client_id: str | None = None,
) -> str:
    """Construct the OIDC authorization redirect URL."""
    cid = (client_id or os.environ.get("OAUTH_OIDC_CLIENT_ID", "")).strip()
    if not cid:
        raise ConfigError("OAUTH_OIDC_CLIENT_ID is not configured.")
    params = {
        "response_type": "code",
        "client_id": cid,
        "redirect_uri": redirect_uri,
        "scope": "openid email profile",
        "state": state,
    }
    return f"{discovery['authorization_endpoint']}?{urlencode(params)}"


def exchange_oidc_code(
    *,
    discovery: dict[str, Any],
    code: str,
    redirect_uri: str,
    client_id: str | None = None,
    client_secret: str | None = None,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, str]:
    """Exchange authorization code for tokens and return verified email/name."""
    cid = (client_id or os.environ.get("OAUTH_OIDC_CLIENT_ID", "")).strip()
    sec = (client_secret or os.environ.get("OAUTH_OIDC_CLIENT_SECRET", "")).strip()
    token_url = str(discovery.get("token_endpoint") or "")
    userinfo_url = str(discovery.get("userinfo_endpoint") or "")
    if not cid or not sec or not token_url:
        raise ConfigError("OIDC client credentials or token_endpoint missing.")
    try:
        with httpx.Client(timeout=10.0, transport=transport) as client:
            tok_resp = client.post(
                token_url,
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": redirect_uri,
                    "client_id": cid,
                    "client_secret": sec,
                },
            )
            tok_resp.raise_for_status()
            tokens = tok_resp.json()
            access_token = str(tokens.get("access_token") or "")
            if not userinfo_url or not access_token:
                raise ConfigError("OIDC userinfo_endpoint or access_token missing.")
            ui_resp = client.get(
                userinfo_url,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            ui_resp.raise_for_status()
            profile = ui_resp.json()
    except httpx.HTTPError as exc:
        raise ConfigError(f"OIDC token/userinfo exchange failed: {exc}") from exc

    email = str(profile.get("email") or "").strip().lower()
    if not email:
        raise ConfigError("OIDC userinfo response did not include an email address.")
    if not is_email_domain_allowed(email):
        raise ConfigError(f"Email domain for '{email}' is not allowed by OIDC policy.")
    name = str(profile.get("name") or email.split("@")[0])
    return {"email": email, "name": name}


def is_email_domain_allowed(email: str, allowed_csv: str | None = None) -> bool:
    """Check optional OAUTH_OIDC_ALLOWED_DOMAINS restriction."""
    raw = (
        allowed_csv if allowed_csv is not None else os.environ.get("OAUTH_OIDC_ALLOWED_DOMAINS", "")
    )
    allowed = [d.strip().lower().lstrip("@") for d in raw.split(",") if d.strip()]
    if not allowed:
        return True
    parts = email.strip().lower().split("@", 1)
    return len(parts) == 2 and parts[1] in allowed
