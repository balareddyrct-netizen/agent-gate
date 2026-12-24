"""Live model connectivity probes and runtime target resolution."""

from __future__ import annotations

import os
import time
from typing import Any

import httpx

from agentgate.builder.models import AgentDefinition, ModelConnection
from agentgate.builder.store import StudioStore


def test_model_connection(
    conn: ModelConnection,
    *,
    timeout_seconds: float = 8.0,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """Run a safe, non-destructive connectivity check for a ModelConnection."""
    t0 = time.perf_counter()
    if conn.provider == "mock":
        return {
            "ok": True,
            "status": "mock",
            "model_id": conn.model_id,
            "latency_ms": 0.5,
            "message": "Offline mock simulator ready (no API key required).",
        }

    api_key = os.environ.get(conn.api_key_env, "").strip() if conn.api_key_env else ""
    if conn.provider != "ollama" and conn.api_key_env and not api_key:
        return {
            "ok": False,
            "status": "missing_key",
            "model_id": conn.model_id,
            "latency_ms": 0.0,
            "message": f"Environment variable '{conn.api_key_env}' is not set on server.",
        }

    base = conn.base_url.rstrip("/")
    if not base:
        return {
            "ok": False,
            "status": "invalid_url",
            "model_id": conn.model_id,
            "latency_ms": 0.0,
            "message": "Base URL is required for non-mock connections.",
        }

    probe_url = f"{base}/models"
    headers: dict[str, str] = {}
    if conn.provider == "anthropic":
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        }
    elif api_key:
        headers = {"Authorization": f"Bearer {api_key}"}

    try:
        with httpx.Client(timeout=timeout_seconds, transport=transport) as client:
            resp = client.get(probe_url, headers=headers)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        if resp.status_code < 400:
            return {
                "ok": True,
                "status": "connected",
                "model_id": conn.model_id,
                "latency_ms": elapsed_ms,
                "message": f"Reachable ({resp.status_code}) in {elapsed_ms}ms.",
            }
        return {
            "ok": False,
            "status": "error",
            "model_id": conn.model_id,
            "latency_ms": elapsed_ms,
            "message": f"Provider returned HTTP {resp.status_code} from {probe_url}.",
        }
    except httpx.HTTPError as exc:
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return {
            "ok": False,
            "status": "unreachable",
            "model_id": conn.model_id,
            "latency_ms": elapsed_ms,
            "message": f"Could not reach {probe_url}: {type(exc).__name__}",
        }


def resolve_runtime_connection(
    agent: AgentDefinition,
    store: StudioStore | None = None,
) -> ModelConnection | None:
    """Resolve the ModelConnection bound to an AgentDefinition, if any."""
    if store is None or not agent.model_connection_id:
        return None
    try:
        return store.get_model(agent.model_connection_id)
    except Exception:
        return None
