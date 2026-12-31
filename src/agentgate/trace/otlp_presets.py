"""One-env-var OTLP forwarding presets for Langfuse, Arize Phoenix, and Datadog."""

from __future__ import annotations

import base64
import logging
import os
from typing import Any

import httpx

from agentgate.trace.otel import build_otlp_payload

logger = logging.getLogger("agentgate.otel.presets")


def resolve_otlp_preset(
    preset: str,
    env: dict[str, str] | None = None,
) -> tuple[str, dict[str, str]]:
    """Return (endpoint_url, headers) for a named observability provider."""
    source = env if env is not None else dict(os.environ)
    key = preset.strip().lower()

    if key == "langfuse":
        host = source.get("LANGFUSE_HOST", "https://cloud.langfuse.com").rstrip("/")
        pub = source.get("LANGFUSE_PUBLIC_KEY", "").strip()
        sec = source.get("LANGFUSE_SECRET_KEY", "").strip()
        headers = {"Content-Type": "application/json"}
        if pub and sec:
            token = base64.b64encode(f"{pub}:{sec}".encode()).decode("ascii")
            headers["Authorization"] = f"Basic {token}"
        return (f"{host}/api/public/otel/v1/traces", headers)

    if key == "phoenix":
        host = source.get("PHOENIX_COLLECTOR_ENDPOINT", "http://127.0.0.1:6006").rstrip("/")
        api_key = source.get("PHOENIX_API_KEY", "").strip()
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        target = host if host.endswith("/v1/traces") else f"{host}/v1/traces"
        return (target, headers)

    if key == "datadog":
        site = source.get("DD_SITE", "datadoghq.com").strip()
        api_key = source.get("DD_API_KEY", "").strip()
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["DD-API-KEY"] = api_key
        return (f"https://trace.agent.{site}/api/v0.2/traces", headers)

    raise ValueError(f"Unknown OTLP preset '{preset}'. Expected langfuse, phoenix, or datadog.")


def export_spans_with_preset(
    spans: list[dict[str, Any]],
    preset: str,
    *,
    service_name: str = "agentgate",
    timeout_seconds: float = 4.0,
    transport: httpx.BaseTransport | None = None,
    env: dict[str, str] | None = None,
) -> bool:
    """Best-effort export of AgentGate OTel spans using a provider preset."""
    if not spans:
        return False
    endpoint, headers = resolve_otlp_preset(preset, env=env)
    payload = build_otlp_payload(spans, service_name=service_name)
    try:
        with httpx.Client(timeout=timeout_seconds, transport=transport) as client:
            resp = client.post(endpoint, json=payload, headers=headers)
        if resp.status_code >= 400:
            logger.warning("OTLP preset %s (%s) returned %s", preset, endpoint, resp.status_code)
            return False
        return True
    except httpx.HTTPError as exc:
        logger.warning("OTLP preset %s export failed: %s", preset, exc)
        return False
