"""Import real OTLP/JSON, AgentGate, or generic JSON traces into replayable scenario YAMLs."""

from __future__ import annotations

from typing import Any

from agentgate.errors import ConfigError
from agentgate.replay.freeze import freeze_trace_to_scenario
from agentgate.schema.trace import ModelCallStep, TokenUsage, ToolCallStep, Trace, TraceStep
from agentgate.trace.redaction import redact_text


def _attr_map(raw_attrs: list[dict[str, Any]] | dict[str, Any] | None) -> dict[str, Any]:
    if isinstance(raw_attrs, dict):
        return raw_attrs
    out: dict[str, Any] = {}
    for item in raw_attrs or []:
        key = str(item.get("key") or "")
        val_obj = item.get("value") or {}
        if not key or not isinstance(val_obj, dict):
            continue
        if "stringValue" in val_obj:
            out[key] = val_obj["stringValue"]
        elif "intValue" in val_obj:
            out[key] = int(val_obj["intValue"])
        elif "doubleValue" in val_obj:
            out[key] = float(val_obj["doubleValue"])
        elif "boolValue" in val_obj:
            out[key] = bool(val_obj["boolValue"])
        else:
            out[key] = val_obj
    return out


def _parse_otlp(payload: dict[str, Any]) -> Trace:
    spans: list[dict[str, Any]] = []
    for rs in payload.get("resourceSpans") or []:
        for ss in rs.get("scopeSpans") or []:
            for sp in ss.get("spans") or []:
                if isinstance(sp, dict):
                    spans.append(sp)
    if not spans:
        raise ConfigError("OTLP JSON payload contains no spans under resourceSpans.")

    steps: list[TraceStep] = []
    total_ms = 0.0
    trace_id = str(spans[0].get("traceId") or "otlp-imported")
    for idx, sp in enumerate(spans):
        attrs = _attr_map(sp.get("attributes"))
        op = str(attrs.get("gen_ai.operation.name") or "").lower()
        name = str(sp.get("name") or "")
        start_ns = int(sp.get("startTimeUnixNano") or 0)
        end_ns = int(sp.get("endTimeUnixNano") or start_ns)
        dur_ms = max(0.0, (end_ns - start_ns) / 1_000_000.0)
        if dur_ms == 0.0 and "agentgate.duration_ms" in attrs:
            dur_ms = float(attrs["agentgate.duration_ms"])
        total_ms = max(total_ms, dur_ms)

        if op == "execute_tool" or "gen_ai.tool.name" in attrs or name.startswith("execute_tool"):
            tool_name = str(
                attrs.get("gen_ai.tool.name")
                or name.removeprefix("execute_tool ").strip()
                or "tool"
            )
            steps.append(
                ToolCallStep(
                    step_index=len(steps),
                    span_id=str(sp.get("spanId") or f"sp-{idx}"),
                    timestamp_ms=round(start_ns / 1_000_000.0, 3) if start_ns else float(idx),
                    duration_ms=round(dur_ms, 3),
                    tool_name=tool_name,
                    arguments={},
                    result_preview=redact_text(str(attrs.get("gen_ai.tool.output", ""))) or None,
                    replayed=bool(attrs.get("agentgate.tool.replayed", False)),
                    injected=bool(attrs.get("agentgate.tool.injected", False)),
                    error=str(attrs["error.type"]) if attrs.get("error.type") else None,
                )
            )
        elif op in ("chat", "completion") or "gen_ai.request.model" in attrs:
            in_tok = int(attrs.get("gen_ai.usage.input_tokens", 0) or 0)
            out_tok = int(attrs.get("gen_ai.usage.output_tokens", 0) or 0)
            steps.append(
                ModelCallStep(
                    step_index=len(steps),
                    span_id=str(sp.get("spanId") or f"sp-{idx}"),
                    timestamp_ms=round(start_ns / 1_000_000.0, 3) if start_ns else float(idx),
                    duration_ms=round(dur_ms, 3),
                    provider=str(
                        attrs.get("gen_ai.provider.name") or attrs.get("gen_ai.system") or "otlp"
                    ),
                    model=str(attrs.get("gen_ai.request.model") or "unknown"),
                    usage=TokenUsage(input_tokens=in_tok, output_tokens=out_tok, cached_tokens=0),
                    cost_usd=float(attrs.get("agentgate.cost_usd", 0.0) or 0.0),
                )
            )

    return Trace(
        trace_id=trace_id,
        scenario_name=str(
            _attr_map(spans[0].get("attributes")).get("agentgate.scenario.name") or "otlp-imported"
        ),
        run_index=0,
        started_at="2026-01-01T00:00:00Z",
        duration_ms=round(total_ms, 3),
        steps=steps,
        final_output="",
        otel_spans=spans,
    )


def _parse_generic_observations(items: list[dict[str, Any]]) -> Trace:
    steps: list[TraceStep] = []
    total_ms = 0.0
    for idx, obs in enumerate(items):
        kind = str(obs.get("kind") or obs.get("type") or "").lower()
        dur_ms = float(obs.get("duration_ms") or obs.get("latency_ms") or 0.0)
        total_ms += dur_ms
        if kind in ("tool", "tool_call", "span"):
            args = obs.get("arguments") or obs.get("input") or {}
            out_preview = obs.get("result_preview") or obs.get("output")
            steps.append(
                ToolCallStep(
                    step_index=len(steps),
                    span_id=str(obs.get("span_id") or obs.get("id") or f"obs-{idx}"),
                    timestamp_ms=float(obs.get("timestamp_ms") or idx * 10.0),
                    duration_ms=dur_ms,
                    tool_name=str(obs.get("tool_name") or obs.get("name") or "tool"),
                    arguments=args if isinstance(args, dict) else {"value": args},
                    result_preview=(
                        redact_text(str(out_preview)) if out_preview is not None else None
                    ),
                    error=str(obs["error"]) if obs.get("error") else None,
                )
            )
        else:
            raw_usage = obs.get("usage")
            usage: dict[str, Any] = raw_usage if isinstance(raw_usage, dict) else {}
            steps.append(
                ModelCallStep(
                    step_index=len(steps),
                    span_id=str(obs.get("span_id") or obs.get("id") or f"obs-{idx}"),
                    timestamp_ms=float(obs.get("timestamp_ms") or idx * 10.0),
                    duration_ms=dur_ms,
                    provider=str(obs.get("provider") or "imported"),
                    model=str(obs.get("model") or "unknown"),
                    usage=TokenUsage(
                        input_tokens=int(usage.get("input_tokens", obs.get("input_tokens", 0))),
                        output_tokens=int(usage.get("output_tokens", obs.get("output_tokens", 0))),
                        cached_tokens=int(usage.get("cached_tokens", 0)),
                    ),
                    cost_usd=float(obs.get("cost_usd", 0.0) or 0.0),
                )
            )
    return Trace(
        trace_id="generic-imported",
        scenario_name="imported-trace",
        run_index=0,
        started_at="2026-01-01T00:00:00Z",
        duration_ms=round(total_ms, 3),
        steps=steps,
        final_output="",
    )


def parse_imported_trace(raw: dict[str, Any] | list[Any]) -> tuple[Trace, str]:
    """Detect format (otlp | agentgate | generic) and normalize into a Trace."""
    if isinstance(raw, list):
        dict_items = [x for x in raw if isinstance(x, dict)]
        if not dict_items:
            raise ConfigError("Imported trace array is empty.")
        return _parse_generic_observations(dict_items), "generic"

    if not isinstance(raw, dict):
        raise ConfigError("Imported trace payload must be a JSON object or array.")

    if "resourceSpans" in raw:
        return _parse_otlp(raw), "otlp"

    # Full SuiteReport export: take first scenario's first run trace.
    if isinstance(raw.get("scenarios"), list) and raw["scenarios"]:
        first_sc = raw["scenarios"][0]
        if isinstance(first_sc, dict) and first_sc.get("runs"):
            first_run = first_sc["runs"][0]
            if isinstance(first_run, dict) and isinstance(first_run.get("trace"), dict):
                return Trace.model_validate(first_run["trace"]), "agentgate"

    # Native AgentGate Trace export.
    if "trace_id" in raw and "steps" in raw:
        return Trace.model_validate(raw), "agentgate"

    # Generic object wrapping observations/events/spans.
    for key in ("observations", "events", "spans"):
        if isinstance(raw.get(key), list):
            dict_items = [x for x in raw[key] if isinstance(x, dict)]
            if dict_items:
                return _parse_generic_observations(dict_items), "generic"

    raise ConfigError(
        "Unrecognized trace JSON format. Provide OTLP (resourceSpans), "
        "an AgentGate Trace/SuiteReport, or an observations/spans array."
    )


def import_trace_to_scenario(
    raw: dict[str, Any] | list[Any],
    *,
    scenario_name: str | None = None,
    prompt: str = "Replay imported production trace",
    target_type: str = "python",
    entrypoint: str = "examples.support_agent.agent:handle_message",
) -> dict[str, Any]:
    """Parse an external trace JSON and compile a deterministic replay scenario YAML."""
    trace, fmt = parse_imported_trace(raw)
    frozen = freeze_trace_to_scenario(
        trace,
        scenario_name=scenario_name or trace.scenario_name,
        prompt=redact_text(prompt),
        target_type=target_type,
        entrypoint=entrypoint,
    )
    frozen["format"] = fmt
    frozen["steps_imported"] = len(trace.steps)
    frozen["tool_calls_imported"] = len(trace.tool_calls)
    frozen["llm_calls_imported"] = len(trace.llm_calls)
    return frozen
