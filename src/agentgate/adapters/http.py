"""Adapter for agents exposed over an HTTP endpoint."""

from __future__ import annotations

from typing import Any

import httpx

from agentgate.errors import AdapterError
from agentgate.schema.scenario import Scenario
from agentgate.trace.collector import AgentGateContext


def _ingest_remote_steps(steps: list[dict[str, Any]], ctx: AgentGateContext) -> None:
    for item in steps:
        kind = item.get("kind")
        if kind == "llm_call":
            raw_usage = item.get("usage")
            usage: dict[str, Any] = raw_usage if isinstance(raw_usage, dict) else {}
            ctx.record_llm_call(
                model=str(item.get("model", "unknown")),
                provider=str(item.get("provider", "http")),
                input_tokens=int(usage.get("input_tokens", item.get("input_tokens", 0))),
                output_tokens=int(usage.get("output_tokens", item.get("output_tokens", 0))),
                cached_tokens=int(usage.get("cached_tokens", item.get("cached_tokens", 0))),
                duration_ms=float(item.get("duration_ms", 0.0)),
                cost_usd=item.get("cost_usd"),
                finish_reason=item.get("finish_reason"),
            )
        elif kind == "tool_call":
            ctx.record_tool_call(
                tool_name=str(item.get("tool_name", item.get("tool", "unknown"))),
                arguments=item.get("arguments") or item.get("args") or {},
                result=item.get("result", item.get("result_preview")),
                duration_ms=float(item.get("duration_ms", 0.0)),
                replayed=bool(item.get("replayed", False)),
                injected=bool(item.get("injected", False)),
                injection_id=item.get("injection_id"),
                error=item.get("error"),
            )


class HTTPAdapter:
    """Invokes an HTTP agent endpoint and imports optional structured traces."""

    def __init__(
        self,
        *,
        endpoint: str,
        headers: dict[str, str] | None = None,
        timeout_seconds: float = 30.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.endpoint = endpoint
        self.headers = headers or {}
        self.timeout_seconds = timeout_seconds
        self.transport = transport

    def invoke(self, scenario: Scenario, ctx: AgentGateContext) -> Any:
        payload = {
            "prompt": scenario.input.as_prompt(),
            "messages": scenario.input.messages,
            "metadata": scenario.input.metadata,
            "scenario": scenario.name,
            "run_index": ctx.run_index,
        }
        try:
            with httpx.Client(timeout=self.timeout_seconds, transport=self.transport) as client:
                response = client.post(self.endpoint, json=payload, headers=self.headers)
        except httpx.HTTPError as exc:
            raise AdapterError(f"HTTP request to '{self.endpoint}' failed: {exc}") from exc

        if response.status_code >= 400:
            raise AdapterError(
                f"HTTP agent '{self.endpoint}' returned status {response.status_code}: "
                f"{response.text[:300]}"
            )

        try:
            body = response.json()
        except ValueError:
            return response.text

        if isinstance(body, dict):
            raw_trace = body.get("trace")
            if isinstance(raw_trace, dict) and isinstance(raw_trace.get("steps"), list):
                _ingest_remote_steps(raw_trace["steps"], ctx)
            elif isinstance(raw_trace, list):
                _ingest_remote_steps(raw_trace, ctx)
            elif isinstance(body.get("steps"), list):
                _ingest_remote_steps(body["steps"], ctx)

            for key in ("output", "response", "result"):
                if key in body:
                    return body[key]
        return body
