import { useEffect, useState } from "react";
import { Check, Copy, Snowflake, X } from "lucide-react";
import { freezeTrace } from "../api/client";
import type { ModelCallStep, ScenarioReport, ToolCallStep } from "../types/agentgate";
import { StatusBadge } from "./StatusBadge";

type StepFilter = "all" | "llm" | "tool" | "injected" | "error";

interface TraceWaterfallViewProps {
  scenario: ScenarioReport;
  onSaveAsScenario?: (yamlContent: string) => void;
}

export function TraceWaterfallView({ scenario, onSaveAsScenario }: TraceWaterfallViewProps) {
  const [selectedRunIndex, setSelectedRunIndex] = useState<number>(
    scenario.runs[0]?.run_index ?? 0
  );
  const [stepFilter, setStepFilter] = useState<StepFilter>("all");
  const [selectedStepIdx, setSelectedStepIdx] = useState<number | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [frozenYaml, setFrozenYaml] = useState<string>("");
  const [freezing, setFreezing] = useState<boolean>(false);
  const [copiedFrozen, setCopiedFrozen] = useState<boolean>(false);

  useEffect(() => {
    const firstFailed = scenario.runs.find((r) => !r.passed);
    setSelectedRunIndex((firstFailed ?? scenario.runs[0])?.run_index ?? 0);
    setSelectedStepIdx(null);
  }, [scenario]);

  if (scenario.runs.length === 0) {
    return (
      <div className="empty-state">
        <strong>No run traces recorded</strong>
      </div>
    );
  }

  const activeRun =
    scenario.runs.find((r) => r.run_index === selectedRunIndex) ?? scenario.runs[0];
  const trace = activeRun.trace;
  const maxStepEnd = Math.max(
    1,
    trace.duration_ms,
    ...trace.steps.map((s) => s.timestamp_ms + Math.max(s.duration_ms, 0.1))
  );
  const filteredSteps = trace.steps.filter((s) => {
    if (stepFilter === "llm") return s.kind === "llm_call";
    if (stepFilter === "tool") return s.kind === "tool_call";
    if (stepFilter === "injected") return s.kind === "tool_call" && s.injected;
    if (stepFilter === "error") return s.kind === "tool_call" && Boolean(s.error);
    return true;
  });
  const inspectedStep =
    selectedStepIdx !== null
      ? trace.steps.find((s) => s.step_index === selectedStepIdx) ?? null
      : null;
  const inspectedSpan = inspectedStep
    ? trace.otel_spans.find((sp) => sp.span_id === inspectedStep.span_id) ?? null
    : null;
  const totalTokens = trace.steps.reduce(
    (acc, s) =>
      s.kind === "llm_call"
        ? acc + s.usage.input_tokens + s.usage.output_tokens
        : acc,
    0
  );
  const totalCost = trace.steps.reduce(
    (acc, s) => (s.kind === "llm_call" ? acc + s.cost_usd : acc),
    0
  );

  return (
    <div style={{ display: "grid", gap: "16px" }}>
      <div className="run-pills" role="group" aria-label="Select execution run">
        {scenario.runs.map((run) => (
          <button
            type="button"
            key={run.run_index}
            className="run-pill"
            aria-pressed={run.run_index === activeRun.run_index}
            onClick={() => setSelectedRunIndex(run.run_index)}
          >
            <span>{run.passed ? "●" : "✕"}</span>
            <span>Run #{run.run_index}</span>
            {run.injection_id ? <span>[{run.injection_id.split(":").pop()}]</span> : null}
          </button>
        ))}
      </div>

      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: "16px",
          alignItems: "center",
          justifyContent: "space-between",
          padding: "12px 14px",
          border: "1px solid var(--border)",
          borderRadius: "var(--radius-sm)",
          background: "var(--paper-subtle)",
        }}
      >
        <div style={{ display: "flex", flexWrap: "wrap", gap: "16px", fontSize: "12px", alignItems: "center" }}>
          <span className="mono">
            <strong>Trace ID:</strong> {trace.trace_id.slice(0, 16)}...
          </span>
          <span className="mono">
            <strong>Duration:</strong> {trace.duration_ms.toFixed(1)}ms
          </span>
          <span className="mono">
            <strong>Tokens:</strong> {totalTokens}
          </span>
          <span className="mono">
            <strong>Cost:</strong> ${totalCost.toFixed(5)}
          </span>
          <span className="mono">
            <strong>OTel Spans:</strong> {trace.otel_spans.length}
          </span>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <button
            type="button"
            className="btn btn-sm"
            disabled={freezing}
            onClick={async () => {
              setFreezing(true);
              try {
                const res = await freezeTrace(
                  trace as unknown as Record<string, unknown>,
                  `${scenario.scenario_name}-frozen`
                );
                setFrozenYaml(res.yaml_content);
              } finally {
                setFreezing(false);
              }
            }}
          >
            <Snowflake size={12} aria-hidden="true" />
            <span>{freezing ? "Freezing..." : "Freeze as CI Test"}</span>
          </button>
          <StatusBadge variant={activeRun.passed ? "pass" : "fail"} />
        </div>
      </div>

      {frozenYaml ? (
        <div
          style={{
            border: "1.5px solid var(--border-strong)",
            borderRadius: "var(--radius-sm)",
            padding: 12,
            background: "var(--paper-subtle)",
            display: "grid",
            gap: 8,
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <strong className="mono" style={{ fontSize: 11.5 }}>
              FROZEN DETERMINISTIC CI SCENARIO YAML (tool_cache: &quot;replay&quot;)
            </strong>
            <div style={{ display: "flex", gap: 6 }}>
              {onSaveAsScenario ? (
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => onSaveAsScenario(frozenYaml)}
                >
                  <span>Save as Scenario</span>
                </button>
              ) : null}
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => {
                  void navigator.clipboard?.writeText(frozenYaml);
                  setCopiedFrozen(true);
                  window.setTimeout(() => setCopiedFrozen(false), 1500);
                }}
              >
                {copiedFrozen ? <Check size={12} /> : <Copy size={12} />}
                <span>{copiedFrozen ? "Copied" : "Copy YAML"}</span>
              </button>
            </div>
          </div>
          <pre className="code-block" style={{ maxBlockSize: 260 }}>
            {frozenYaml}
          </pre>
        </div>
      ) : null}

      <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }} role="group" aria-label="Filter trace steps">
        {(["all", "llm", "tool", "injected", "error"] as StepFilter[]).map((f) => (
          <button
            key={f}
            type="button"
            className={`btn btn-sm ${stepFilter === f ? "btn-primary" : ""}`}
            onClick={() => setStepFilter(f)}
          >
            <span>{f.toUpperCase()}</span>
          </button>
        ))}
      </div>

      <div className="waterfall-list">
        <div className="gantt-ruler mono" aria-hidden="true">
          <span>STEP</span>
          <span>SPAN</span>
          <span style={{ display: "flex", justifyContent: "space-between" }}>
            <span>0ms</span>
            <span>{(maxStepEnd / 2).toFixed(1)}ms</span>
            <span>{maxStepEnd.toFixed(1)}ms</span>
          </span>
          <span style={{ textAlign: "end" }}>DUR</span>
        </div>
        {filteredSteps.map((step) => {
          const offsetPct = Math.min(95, Math.max(0, (step.timestamp_ms / maxStepEnd) * 100));
          const widthPct = Math.max(
            3,
            Math.min(100 - offsetPct, (Math.max(step.duration_ms, 0.1) / maxStepEnd) * 100)
          );
          const isTool = step.kind === "tool_call";
          const llmStep = step as ModelCallStep;
          const toolStep = step as ToolCallStep;
          const isSelected = selectedStepIdx === step.step_index;
          const barClass =
            isTool && toolStep.error
              ? "is-error"
              : isTool && toolStep.injected
                ? "is-injected"
                : isTool
                  ? "is-tool"
                  : "";

          return (
            <div
              key={step.step_index}
              role="button"
              tabIndex={0}
              aria-pressed={isSelected}
              className={`waterfall-row gantt-row ${isSelected ? "is-selected" : ""}`}
              onClick={() =>
                setSelectedStepIdx((prev) => (prev === step.step_index ? null : step.step_index))
              }
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  setSelectedStepIdx((prev) =>
                    prev === step.step_index ? null : step.step_index
                  );
                }
              }}
            >
              <div className="mono" style={{ fontSize: "12px", fontWeight: 700 }}>
                #{step.step_index}
              </div>
              <div style={{ minInlineSize: 0 }}>
                <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                  <strong className="mono" style={{ fontSize: "13px" }}>
                    {isTool ? toolStep.tool_name : `${llmStep.model} (${llmStep.provider})`}
                  </strong>
                  {isTool && toolStep.replayed ? <StatusBadge variant="replayed" /> : null}
                  {isTool && toolStep.injected ? (
                    <StatusBadge variant="injected" label="INJECTED" />
                  ) : null}
                </div>
                <div className="panel-desc mono" style={{ fontSize: "11px" }}>
                  {isTool
                    ? `args: ${JSON.stringify(toolStep.arguments)}`
                    : `in: ${llmStep.usage.input_tokens} | out: ${llmStep.usage.output_tokens} | $${llmStep.cost_usd.toFixed(5)}`}
                </div>
              </div>
              <div className="gantt-bar-track" aria-hidden="true">
                <div
                  className={`gantt-bar-fill ${barClass}`}
                  style={{ left: `${offsetPct}%`, width: `${widthPct}%` }}
                />
              </div>
              <div className="mono" style={{ fontSize: "12px", textAlign: "end" }}>
                {step.duration_ms.toFixed(1)}ms
              </div>
            </div>
          );
        })}
      </div>

      {inspectedStep ? (
        <div className="step-inspector" role="region" aria-label="Selected step inspector">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <strong className="mono" style={{ fontSize: 12.5 }}>
              STEP #{inspectedStep.step_index} —{" "}
              {inspectedStep.kind === "tool_call"
                ? `TOOL: ${inspectedStep.tool_name}`
                : `LLM: ${inspectedStep.model}`}
            </strong>
            <div style={{ display: "flex", gap: 6 }}>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => {
                  const text = JSON.stringify(inspectedStep, null, 2);
                  void navigator.clipboard?.writeText(text);
                  setCopiedKey("step");
                  window.setTimeout(() => setCopiedKey(null), 1500);
                }}
              >
                {copiedKey === "step" ? <Check size={12} /> : <Copy size={12} />}
                <span>{copiedKey === "step" ? "Copied" : "Copy JSON"}</span>
              </button>
              <button
                type="button"
                className="btn-ghost"
                aria-label="Close step inspector"
                onClick={() => setSelectedStepIdx(null)}
              >
                <X size={14} />
              </button>
            </div>
          </div>
          <pre className="code-block" style={{ maxBlockSize: 220 }}>
            {JSON.stringify(inspectedStep, null, 2)}
          </pre>
          {inspectedSpan ? (
            <>
              <span className="mono" style={{ fontSize: 11, fontWeight: 700, opacity: 0.72 }}>
                OTEL SPAN ATTRIBUTES ({inspectedSpan.name})
              </span>
              <pre className="code-block" style={{ maxBlockSize: 180 }}>
                {JSON.stringify(inspectedSpan.attributes, null, 2)}
              </pre>
            </>
          ) : null}
        </div>
      ) : null}

      {trace.final_output !== null && trace.final_output !== undefined ? (
        <details className="evidence-box" open>
          <summary>Final Agent Output</summary>
          <div style={{ padding: "0 12px 12px" }}>
            <pre
              className="code-block"
              role="region"
              tabIndex={0}
              aria-label="Final agent output"
            >
              <code>
                {typeof trace.final_output === "string"
                  ? trace.final_output
                  : JSON.stringify(trace.final_output, null, 2)}
              </code>
            </pre>
          </div>
        </details>
      ) : null}

      {trace.conversation_turns && trace.conversation_turns.length > 0 ? (
        <details className="evidence-box" open>
          <summary>Multi-Turn Conversation Transcript ({trace.conversation_turns.length} turns)</summary>
          <div style={{ padding: "0 12px 12px", display: "grid", gap: 8 }}>
            {trace.conversation_turns.map((turn) => (
              <div
                key={turn.turn_index}
                style={{
                  padding: "8px 12px",
                  borderRadius: "var(--radius-sm)",
                  border: "1px solid var(--border)",
                  background: turn.role === "user" ? "var(--ink)" : "var(--paper-subtle)",
                  color: turn.role === "user" ? "var(--paper)" : "var(--ink)",
                  justifySelf: turn.role === "user" ? "end" : "start",
                  maxWidth: "82%",
                  fontSize: 12.5,
                }}
              >
                <div className="mono" style={{ fontSize: 9.5, opacity: 0.7, marginBottom: 3 }}>
                  {turn.role.toUpperCase()} · TURN {turn.turn_index + 1}
                </div>
                <div>{turn.content}</div>
              </div>
            ))}
          </div>
        </details>
      ) : null}

      <details className="evidence-box">
        <summary>OpenTelemetry GenAI Spans ({trace.otel_spans.length})</summary>
        <div style={{ padding: "0 12px 12px" }}>
          <pre
            className="code-block"
            role="region"
            tabIndex={0}
            aria-label="OpenTelemetry GenAI span export"
          >
            <code>{JSON.stringify(trace.otel_spans, null, 2)}</code>
          </pre>
        </div>
      </details>
    </div>
  );
}
