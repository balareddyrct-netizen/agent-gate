"""Zero-dependency Agent-to-Agent (A2A) protocol discovery and test adapter."""

from __future__ import annotations

import uuid
from typing import Any

import httpx

from agentgate.errors import AdapterError
from agentgate.schema.scenario import Scenario
from agentgate.trace.collector import AgentGateContext


def fetch_agent_card(
    base_url: str,
    *,
    timeout_seconds: float = 10.0,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """Fetch /.well-known/agent.json Agent Card from an A2A-compliant remote agent."""
    url = base_url.rstrip("/") + "/.well-known/agent.json"
    try:
        with httpx.Client(timeout=timeout_seconds, transport=transport) as client:
            resp = client.get(url)
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPError as exc:
        raise AdapterError(f"Failed to fetch A2A Agent Card from {url}: {exc}") from exc
    if not isinstance(data, dict) or not data.get("name"):
        raise AdapterError(f"Invalid A2A Agent Card returned from {url}")
    return data


class A2AAgentAdapter:
    """AgentGate adapter invoking remote A2A agents via JSON-RPC tasks/send."""

    def __init__(
        self,
        base_url: str,
        *,
        headers: dict[str, str] | None = None,
        timeout_seconds: float = 30.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.headers = dict(headers or {})
        self.timeout_seconds = timeout_seconds
        self.transport = transport

    def invoke(self, scenario: Scenario, ctx: AgentGateContext) -> Any:
        task_id = f"ag-{uuid.uuid4().hex[:12]}"
        payload = {
            "jsonrpc": "2.0",
            "id": task_id,
            "method": "tasks/send",
            "params": {
                "id": task_id,
                "message": {
                    "role": "user",
                    "parts": [{"type": "text", "text": scenario.input.as_prompt()}],
                },
            },
        }
        try:
            with httpx.Client(timeout=self.timeout_seconds, transport=self.transport) as client:
                resp = client.post(
                    self.base_url,
                    json=payload,
                    headers={"Content-Type": "application/json", **self.headers},
                )
                resp.raise_for_status()
                body = resp.json()
        except httpx.HTTPError as exc:
            raise AdapterError(f"A2A invocation failed for {self.base_url}: {exc}") from exc

        result = body.get("result") if isinstance(body, dict) else None
        if not isinstance(result, dict):
            return body

        # Replay any tool calls reported in A2A artifacts/metadata into AgentGate trace.
        tool_events = result.get("tool_calls") or []
        if isinstance(tool_events, list):
            for ev in tool_events:
                if isinstance(ev, dict) and ev.get("name"):
                    args = ev.get("arguments") if isinstance(ev.get("arguments"), dict) else {}
                    ctx.record_tool_call(
                        tool_name=str(ev["name"]),
                        arguments=args,
                        result=ev.get("result"),
                        error=str(ev["error"]) if ev.get("error") else None,
                    )

        # Extract final assistant text from A2A status/artifacts if present.
        artifacts = result.get("artifacts") or []
        if isinstance(artifacts, list) and artifacts:
            parts = artifacts[0].get("parts") or []
            if isinstance(parts, list) and parts and isinstance(parts[0], dict):
                return parts[0].get("text")
        status_msg = (result.get("status") or {}).get("message") or {}
        if isinstance(status_msg, dict) and status_msg.get("parts"):
            first = status_msg["parts"][0]
            if isinstance(first, dict) and "text" in first:
                return first["text"]
        return result
