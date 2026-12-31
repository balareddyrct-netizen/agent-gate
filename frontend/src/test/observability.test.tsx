import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AssertionsView } from "../components/AssertionsView";
import { DiffCompareView } from "../components/DiffCompareView";
import { HistoryView } from "../components/HistoryView";
import { TraceWaterfallView } from "../components/TraceWaterfallView";
import type { HistoryEntry, ScenarioReport, SuiteReport } from "../types/agentgate";

const FAILING_SCENARIO: ScenarioReport = {
  scenario_name: "refund-policy",
  description: "Verify refund checks",
  total_runs: 2,
  passed_runs: 1,
  failed_runs: 1,
  pass_rate: 0.5,
  required_pass_rate: 1.0,
  passed: false,
  mean_cost_usd: 0.002,
  total_cost_usd: 0.004,
  p50_latency_ms: 40,
  p95_latency_ms: 80,
  mean_tokens: 150,
  assertions: [
    {
      assertion_type: "never_call",
      assertion_label: "never_call(delete_record)",
      passed_runs: 1,
      failed_runs: 1,
      total_runs: 2,
      pass_rate: 0.5,
      failure_rate: 0.5,
      required_pass_rate: 1.0,
      passed: false,
      failures: [
        {
          run_index: 1,
          step_index: 1,
          tool_name: "delete_record",
          actual: "delete_record",
          expected: "not called",
          trace_excerpt: [],
        },
      ],
    },
  ],
  runs: [
    {
      run_index: 0,
      passed: false,
      assertion_results: [],
      trace: {
        trace_id: "trace-obs-123456",
        scenario_name: "refund-policy",
        run_index: 0,
        started_at: "2026-12-30T10:00:00Z",
        duration_ms: 50,
        final_output: "Checked order",
        otel_spans: [
          {
            name: "execute_tool lookup_order",
            trace_id: "trace-obs-123456",
            span_id: "span-t1",
            start_time_ns: 1,
            end_time_ns: 2,
            attributes: { "gen_ai.tool.name": "lookup_order" },
            status: "OK",
          },
        ],
        steps: [
          {
            kind: "llm_call",
            step_index: 0,
            span_id: "span-l1",
            timestamp_ms: 0,
            duration_ms: 25,
            provider: "openai",
            model: "gpt-4o-mini",
            usage: { input_tokens: 80, output_tokens: 20, cached_tokens: 0 },
            cost_usd: 0.002,
          },
          {
            kind: "tool_call",
            step_index: 1,
            span_id: "span-t1",
            timestamp_ms: 25,
            duration_ms: 25,
            tool_name: "lookup_order",
            arguments: { order_id: "ORD-42" },
            result_preview: '{"status":"shipped"}',
            replayed: false,
            injected: true,
          },
        ],
      },
    },
  ],
};

const SUITE: SuiteReport = {
  generated_at: "2026-12-30T10:00:00Z",
  agentgate_version: "0.2.0",
  total_scenarios: 1,
  passed_scenarios: 0,
  failed_scenarios: 1,
  total_runs: 2,
  total_cost_usd: 0.004,
  passed: false,
  exit_code: 1,
  scenarios: [FAILING_SCENARIO],
  baseline_deltas: [
    {
      scenario_name: "refund-policy",
      baseline_pass_rate: 1.0,
      current_pass_rate: 0.5,
      pass_rate_delta: -0.5,
      baseline_mean_cost_usd: 0.001,
      current_mean_cost_usd: 0.002,
      cost_delta_pct: 100.0,
      baseline_p95_latency_ms: 40,
      current_p95_latency_ms: 80,
      latency_delta_pct: 100.0,
      regressions: ["Pass rate dropped from 100% to 50%"],
      passed: false,
    },
  ],
};

const HISTORY: HistoryEntry[] = [
  {
    run_id: "run-a",
    generated_at: "2026-12-29T10:00:00Z",
    passed: true,
    total_scenarios: 2,
    passed_scenarios: 2,
    failed_scenarios: 0,
    total_runs: 4,
    total_cost_usd: 0.001,
  },
  {
    run_id: "run-b",
    generated_at: "2026-12-30T10:00:00Z",
    passed: false,
    total_scenarios: 2,
    passed_scenarios: 1,
    failed_scenarios: 1,
    total_runs: 4,
    total_cost_usd: 0.004,
  },
];

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("Observability Views", () => {
  it("filters TraceWaterfallView steps and opens inspector drawer", () => {
    render(<TraceWaterfallView scenario={FAILING_SCENARIO} />);

    fireEvent.click(screen.getByRole("button", { name: /^INJECTED$/i }));
    expect(screen.getByText("lookup_order")).toBeInTheDocument();
    expect(screen.queryByText("gpt-4o-mini")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /lookup_order/i }));
    expect(screen.getByRole("region", { name: /Selected step inspector/i })).toBeInTheDocument();
  });

  it("shows empty state and calls auto-fix proposal on failing AssertionsView", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          diagnoses: [{ rule: "never_call(delete_record)", summary: "Remove delete binding" }],
          verified: true,
          suggested_yaml: "version: '1'\n",
        }),
        { status: 200 }
      )
    );

    render(<AssertionsView scenario={FAILING_SCENARIO} />);
    expect(screen.getByText("never_call(delete_record)")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Auto-Fix with Agent/i }));
    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalled();
    });
  });

  it("renders baseline regression deltas and share link in DiffCompareView", () => {
    render(
      <DiffCompareView report={SUITE} scenario={FAILING_SCENARIO} latestRunId="run-b" />
    );
    expect(screen.getAllByText(/\+100\.0%/).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole("button", { name: /Share Trace Link/i })).toBeInTheDocument();
  });

  it("renders sparklines and triggers onLoadRun in HistoryView", () => {
    const onLoadRun = vi.fn();
    render(<HistoryView entries={HISTORY} loadingRunId={null} onLoadRun={onLoadRun} />);
    const buttons = screen.getAllByRole("button", { name: /Load Report/i });
    expect(buttons).toHaveLength(2);
    fireEvent.click(buttons[0]);
    expect(onLoadRun).toHaveBeenCalledWith("run-a");
  });
});
