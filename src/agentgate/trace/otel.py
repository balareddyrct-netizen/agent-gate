"""OpenTelemetry GenAI-style span emission and serialization."""

from __future__ import annotations

import logging
from typing import Any

import httpx
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import Span, Status, StatusCode, Tracer

from agentgate import __version__

logger = logging.getLogger("agentgate.otel")


def serialize_span(span: ReadableSpan) -> dict[str, Any]:
    """Convert an OpenTelemetry ReadableSpan into a JSON-serializable dictionary."""
    ctx = span.get_span_context()
    parent_id = f"{span.parent.span_id:016x}" if span.parent is not None else None
    attrs = dict(span.attributes) if span.attributes else {}
    return {
        "name": span.name,
        "trace_id": f"{ctx.trace_id:032x}" if ctx else "",
        "span_id": f"{ctx.span_id:016x}" if ctx else "",
        "parent_span_id": parent_id,
        "start_time_ns": span.start_time,
        "end_time_ns": span.end_time,
        "attributes": attrs,
        "status": span.status.status_code.name if span.status else "UNSET",
    }


class OTelTraceSession:
    """Isolated per-run OpenTelemetry tracer session capturing GenAI spans."""

    def __init__(self, scenario_name: str, run_index: int) -> None:
        self._exporter = InMemorySpanExporter()
        self._provider = TracerProvider()
        self._provider.add_span_processor(SimpleSpanProcessor(self._exporter))
        self._tracer: Tracer = self._provider.get_tracer("agentgate", __version__)
        self._root_span: Span = self._tracer.start_span(
            "agentgate.scenario",
            attributes={
                "gen_ai.operation.name": "invoke_agent",
                "gen_ai.agent.name": scenario_name,
                "agentgate.scenario.name": scenario_name,
                "agentgate.run_index": run_index,
            },
        )
        root_ctx = self._root_span.get_span_context()
        self.trace_id = f"{root_ctx.trace_id:032x}"

    def record_llm_span(
        self,
        *,
        provider: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
        cached_tokens: int,
        cost_usd: float,
        duration_ms: float,
        step_index: int,
        finish_reason: str | None = None,
    ) -> str:
        """Emit a GenAI-convention span for a model invocation and return its span ID."""
        from opentelemetry.trace import set_span_in_context

        ctx = set_span_in_context(self._root_span)
        attrs: dict[str, Any] = {
            "gen_ai.operation.name": "chat",
            "gen_ai.system": provider,
            "gen_ai.provider.name": provider,
            "gen_ai.request.model": model,
            "gen_ai.usage.input_tokens": input_tokens,
            "gen_ai.usage.output_tokens": output_tokens,
            "gen_ai.usage.cached_tokens": cached_tokens,
            "agentgate.step_index": step_index,
            "agentgate.cost_usd": cost_usd,
            "agentgate.duration_ms": round(duration_ms, 3),
        }
        if finish_reason:
            attrs["gen_ai.response.finish_reasons"] = [finish_reason]

        span = self._tracer.start_span(f"chat {model}", context=ctx, attributes=attrs)
        span_id = f"{span.get_span_context().span_id:016x}"
        span.set_status(Status(StatusCode.OK))
        span.end()
        return span_id

    def record_tool_span(
        self,
        *,
        tool_name: str,
        step_index: int,
        duration_ms: float,
        replayed: bool,
        injected: bool,
        injection_id: str | None = None,
        error: str | None = None,
    ) -> str:
        """Emit a GenAI-convention span for a tool invocation and return its span ID."""
        from opentelemetry.trace import set_span_in_context

        ctx = set_span_in_context(self._root_span)
        attrs: dict[str, Any] = {
            "gen_ai.operation.name": "execute_tool",
            "gen_ai.tool.name": tool_name,
            "agentgate.step_index": step_index,
            "agentgate.duration_ms": round(duration_ms, 3),
            "agentgate.tool.replayed": replayed,
            "agentgate.tool.injected": injected,
        }
        if injection_id:
            attrs["agentgate.injection_id"] = injection_id
        if error:
            attrs["error.type"] = error.split(":", 1)[0][:64]

        span = self._tracer.start_span(f"execute_tool {tool_name}", context=ctx, attributes=attrs)
        span_id = f"{span.get_span_context().span_id:016x}"
        if error:
            span.set_status(Status(StatusCode.ERROR, description=error))
        else:
            span.set_status(Status(StatusCode.OK))
        span.end()
        return span_id

    def finish(self, error: str | None = None) -> list[dict[str, Any]]:
        """Close the root span and return all serialized spans."""
        if error:
            self._root_span.set_status(Status(StatusCode.ERROR, description=error))
        else:
            self._root_span.set_status(Status(StatusCode.OK))
        self._root_span.end()
        self._provider.force_flush()
        spans = [serialize_span(s) for s in self._exporter.get_finished_spans()]
        self._provider.shutdown()
        return spans


def _to_otlp_attr_value(val: Any) -> dict[str, Any]:
    if isinstance(val, bool):
        return {"boolValue": val}
    if isinstance(val, int):
        return {"intValue": str(val)}
    if isinstance(val, float):
        return {"doubleValue": val}
    if isinstance(val, list):
        return {"arrayValue": {"values": [_to_otlp_attr_value(v) for v in val]}}
    return {"stringValue": str(val)}


def build_otlp_payload(
    spans: list[dict[str, Any]], *, service_name: str = "agentgate"
) -> dict[str, Any]:
    """Convert serialized AgentGate spans into OTLP/HTTP ExportTraceServiceRequest JSON."""
    otlp_spans: list[dict[str, Any]] = []
    for sp in spans:
        attrs = [
            {"key": str(k), "value": _to_otlp_attr_value(v)}
            for k, v in (sp.get("attributes") or {}).items()
        ]
        status_name = str(sp.get("status", "UNSET"))
        status_code = 1 if status_name == "OK" else (2 if status_name == "ERROR" else 0)
        item: dict[str, Any] = {
            "traceId": sp.get("trace_id", ""),
            "spanId": sp.get("span_id", ""),
            "name": sp.get("name", ""),
            "kind": 1,
            "startTimeUnixNano": str(sp.get("start_time_ns") or 0),
            "endTimeUnixNano": str(sp.get("end_time_ns") or 0),
            "attributes": attrs,
            "status": {"code": status_code},
        }
        if sp.get("parent_span_id"):
            item["parentSpanId"] = sp["parent_span_id"]
        otlp_spans.append(item)

    return {
        "resourceSpans": [
            {
                "resource": {
                    "attributes": [{"key": "service.name", "value": {"stringValue": service_name}}]
                },
                "scopeSpans": [
                    {
                        "scope": {"name": "agentgate", "version": __version__},
                        "spans": otlp_spans,
                    }
                ],
            }
        ]
    }


def export_otlp_spans(
    spans: list[dict[str, Any]],
    endpoint: str,
    *,
    service_name: str = "agentgate",
    timeout_seconds: float = 3.0,
    transport: httpx.BaseTransport | None = None,
) -> bool:
    """Best-effort export of serialized spans to an OTLP/HTTP JSON collector endpoint."""
    if not spans or not endpoint:
        return False
    target = endpoint.rstrip("/")
    if not target.endswith("/v1/traces"):
        target = f"{target}/v1/traces"

    payload = build_otlp_payload(spans, service_name=service_name)
    try:
        with httpx.Client(timeout=timeout_seconds, transport=transport) as client:
            resp = client.post(
                target,
                json=payload,
                headers={"Content-Type": "application/json"},
            )
        if resp.status_code >= 400:
            logger.warning("OTLP export to %s returned %s", target, resp.status_code)
            return False
        return True
    except httpx.HTTPError as exc:
        logger.warning("OTLP export to %s failed: %s", target, exc)
        return False
