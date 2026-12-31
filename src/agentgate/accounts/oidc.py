"""Generic OIDC / SSO discovery helper for enterprise identity providers."""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import urlencode

import httpx

from agentgate.errors import ConfigError


def is_oidc_configured() -> bool:
    """Return True when generic OIDC environment variables are present."""
    return bool(
        os.environ.get("OAUTH_OIDC_ISSUER", "").strip()
        and os.environ.get("OAUTH_OIDC_CLIENT_ID", "").strip()
        and os.environ.get("OAUTH_OIDC_CLIENT_SECRET", "").strip()
    )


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
