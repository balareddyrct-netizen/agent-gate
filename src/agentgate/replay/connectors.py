"""Remote trace connectors for Langfuse, LangSmith, and Arize Phoenix."""

from __future__ import annotations

import base64
import os
from typing import Any

import httpx

from agentgate.errors import ConfigError
from agentgate.replay.trace_importer import import_trace_to_scenario
from agentgate.trace.redaction import redact_text


def _normalize_langfuse_observations(data: dict[str, Any]) -> list[dict[str, Any]]:
    raw_obs = data.get("observations") or []
    items: list[dict[str, Any]] = []
    for idx, obs in enumerate(raw_obs):
        if not isinstance(obs, dict):
            continue
        otype = str(obs.get("type") or "").upper()
        kind = "llm_call" if otype == "GENERATION" else "tool_call"
        raw_usage = obs.get("usage")
        usage: dict[str, Any] = raw_usage if isinstance(raw_usage, dict) else {}
        items.append(
            {
                "kind": kind,
                "span_id": str(obs.get("id") or f"lf-{idx}"),
                "tool_name": str(obs.get("name") or "tool"),
                "model": str(obs.get("model") or "unknown"),
                "provider": "langfuse",
                "arguments": obs.get("input") if isinstance(obs.get("input"), dict) else {},
                "result_preview": (
                    redact_text(str(obs.get("output"))) if obs.get("output") is not None else None
                ),
                "duration_ms": float(obs.get("latency") or 0.0) * 1000.0,
                "input_tokens": int(usage.get("input", usage.get("promptTokens", 0)) or 0),
                "output_tokens": int(usage.get("output", usage.get("completionTokens", 0)) or 0),
                "cost_usd": float(obs.get("calculatedTotalCost") or 0.0),
            }
        )
    return items


def fetch_langfuse_trace(
    trace_id: str,
    *,
    host: str | None = None,
    public_key: str | None = None,
    secret_key: str | None = None,
    transport: httpx.BaseTransport | None = None,
) -> list[dict[str, Any]]:
    """Fetch a Langfuse trace by ID and normalize observations into AgentGate dicts."""
    base = (host or os.environ.get("LANGFUSE_HOST") or "https://cloud.langfuse.com").rstrip("/")
    pub = (public_key or os.environ.get("LANGFUSE_PUBLIC_KEY") or "").strip()
    sec = (secret_key or os.environ.get("LANGFUSE_SECRET_KEY") or "").strip()
    if not pub or not sec:
        raise ConfigError("Langfuse import requires LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY.")
    token = base64.b64encode(f"{pub}:{sec}".encode()).decode("ascii")
    try:
        with httpx.Client(timeout=15.0, transport=transport) as client:
            resp = client.get(
                f"{base}/api/public/traces/{trace_id}",
                headers={"Authorization": f"Basic {token}"},
            )
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPError as exc:
        raise ConfigError(f"Failed to fetch Langfuse trace '{trace_id}': {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError("Unexpected response from Langfuse traces API.")
    items = _normalize_langfuse_observations(data)
    if not items:
        raise ConfigError(f"Langfuse trace '{trace_id}' contained no observations.")
    return items


def fetch_langsmith_runs(
    project_name: str,
    *,
    api_key: str | None = None,
    endpoint: str | None = None,
    limit: int = 10,
    transport: httpx.BaseTransport | None = None,
) -> list[dict[str, Any]]:
    """Query recent LangSmith runs for a project and normalize into AgentGate dicts."""
    base = (
        endpoint or os.environ.get("LANGSMITH_ENDPOINT") or "https://api.smith.langchain.com"
    ).rstrip("/")
    key = (api_key or os.environ.get("LANGSMITH_API_KEY") or "").strip()
    if not key:
        raise ConfigError("LangSmith import requires LANGSMITH_API_KEY.")
    try:
        with httpx.Client(timeout=15.0, transport=transport) as client:
            resp = client.post(
                f"{base}/api/v1/runs/query",
                headers={"x-api-key": key, "Content-Type": "application/json"},
                json={"project_name": project_name, "limit": max(1, min(50, limit))},
            )
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPError as exc:
        raise ConfigError(f"Failed to fetch LangSmith runs for '{project_name}': {exc}") from exc
    runs = data.get("runs") if isinstance(data, dict) else []
    items: list[dict[str, Any]] = []
    for idx, run in enumerate(runs or []):
        if not isinstance(run, dict):
            continue
        rtype = str(run.get("run_type") or "").lower()
        kind = "llm_call" if rtype == "llm" else "tool_call"
        items.append(
            {
                "kind": kind,
                "span_id": str(run.get("id") or f"ls-{idx}"),
                "tool_name": str(run.get("name") or "tool"),
                "model": str(
                    (run.get("extra") or {}).get("invocation_params", {}).get("model") or "unknown"
                ),
                "provider": "langsmith",
                "arguments": run.get("inputs") if isinstance(run.get("inputs"), dict) else {},
                "result_preview": (
                    redact_text(str(run.get("outputs"))) if run.get("outputs") is not None else None
                ),
                "duration_ms": float(run.get("latency_ms") or 0.0),
                "input_tokens": int(run.get("prompt_tokens") or 0),
                "output_tokens": int(run.get("completion_tokens") or 0),
                "cost_usd": float(run.get("total_cost") or 0.0),
                "error": str(run["error"]) if run.get("error") else None,
            }
        )
    if not items:
        raise ConfigError(f"LangSmith project '{project_name}' returned zero runs.")
    return items


def fetch_phoenix_spans(
    project_name: str,
    *,
    endpoint: str | None = None,
    api_key: str | None = None,
    transport: httpx.BaseTransport | None = None,
) -> list[dict[str, Any]]:
    """Fetch spans from Arize Phoenix and normalize into AgentGate dicts."""
    base = (
        endpoint or os.environ.get("PHOENIX_COLLECTOR_ENDPOINT") or "http://127.0.0.1:6006"
    ).rstrip("/")
    token = (api_key or os.environ.get("PHOENIX_API_KEY") or "").strip()
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        with httpx.Client(timeout=15.0, transport=transport) as client:
            resp = client.get(f"{base}/v1/projects/{project_name}/spans", headers=headers)
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPError as exc:
        raise ConfigError(f"Failed to fetch Phoenix spans for '{project_name}': {exc}") from exc
    spans = data.get("data") if isinstance(data, dict) else []
    items: list[dict[str, Any]] = []
    for idx, sp in enumerate(spans or []):
        if not isinstance(sp, dict):
            continue
        raw_attrs = sp.get("attributes")
        attrs: dict[str, Any] = raw_attrs if isinstance(raw_attrs, dict) else {}
        skind = str(sp.get("span_kind") or "").upper()
        kind = "llm_call" if skind == "LLM" else "tool_call"
        items.append(
            {
                "kind": kind,
                "span_id": str((sp.get("context") or {}).get("span_id") or f"px-{idx}"),
                "tool_name": str(attrs.get("tool.name") or sp.get("name") or "tool"),
                "model": str(attrs.get("llm.model_name") or "unknown"),
                "provider": "phoenix",
                "arguments": {},
                "duration_ms": float(attrs.get("latency_ms") or 0.0),
                "input_tokens": int(attrs.get("llm.token_count.prompt") or 0),
                "output_tokens": int(attrs.get("llm.token_count.completion") or 0),
            }
        )
    if not items:
        raise ConfigError(f"Phoenix project '{project_name}' returned zero spans.")
    return items


def import_remote_trace(
    provider: str,
    *,
    trace_id: str | None = None,
    project: str | None = None,
    scenario_name: str | None = None,
    prompt: str = "Replay imported production trace",
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """Pull a trace from Langfuse, LangSmith, or Phoenix and compile scenario YAML."""
    prov = provider.strip().lower()
    if prov == "langfuse":
        if not trace_id:
            raise ConfigError("Langfuse import requires 'trace_id'.")
        items = fetch_langfuse_trace(trace_id, transport=transport)
    elif prov == "langsmith":
        if not project:
            raise ConfigError("LangSmith import requires 'project'.")
        items = fetch_langsmith_runs(project, transport=transport)
    elif prov == "phoenix":
        if not project:
            raise ConfigError("Phoenix import requires 'project'.")
        items = fetch_phoenix_spans(project, transport=transport)
    else:
        raise ConfigError(
            f"Unknown trace provider '{provider}'. Expected langfuse, langsmith, or phoenix."
        )
    result = import_trace_to_scenario(
        items,
        scenario_name=scenario_name or f"{prov}-{trace_id or project}",
        prompt=prompt,
    )
    result["provider"] = prov
    return result
