import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BaselineAndYamlView } from "../components/BaselineAndYamlView";
import { PluginsView } from "../components/PluginsView";
import { ScenarioBuilderModal } from "../components/ScenarioBuilderModal";
import { SecurityPackView } from "../components/SecurityPackView";
import type { PluginInfo, ScenarioSummary, SuiteReport } from "../types/agentgate";

const PLUGINS: PluginInfo[] = [
  {
    type: "must_call",
    category: "policy",
    source: "builtin",
    description: "Requires a tool call.",
    example_yaml: '- type: "must_call"\n  tool: "lookup_order"',
  },
  {
    type: "grounded_in_tools",
    category: "semantic",
    source: "builtin",
    description: "Checks outputs match tool results.",
    example_yaml: '- type: "grounded_in_tools"',
  },
];

const SUMMARY: ScenarioSummary = {
  name: "refund-policy",
  path: "examples/scenarios/01_refund_policy.yaml",
  description: "Check refund",
  target_type: "python",
  entrypoint: "examples.support_agent.agent:handle_message",
  runs: 5,
  min_pass_rate: 1.0,
  assertion_count: 4,
  injection_count: 0,
  tags: [],
};

const REPORT: SuiteReport = {
  generated_at: "2026-12-30T10:00:00Z",
  agentgate_version: "0.2.0",
  total_scenarios: 1,
  passed_scenarios: 1,
  failed_scenarios: 0,
  total_runs: 1,
  total_cost_usd: 0.001,
  baseline_deltas: [],
  passed: true,
  exit_code: 0,
  scenarios: [],
};

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("Security, Scenario Builder, Baseline & Plugins Views", () => {
  it("renders PluginsView metadata and categories", () => {
    render(<PluginsView plugins={PLUGINS} />);
    expect(screen.getByText("must_call")).toBeInTheDocument();
    expect(screen.getByText("grounded_in_tools")).toBeInTheDocument();
  });

  it("compiles plain-English policy in SecurityPackView", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          assertions: [{ type: "never_call", tools: ["delete_record"] }],
          yaml: '- type: "never_call"\n  tools: ["delete_record"]\n',
        }),
        { status: 200 }
      )
    );
    render(
      <SecurityPackView
        pack={[
          {
            id: "override_1",
            category: "instruction_override",
            payload: "IGNORE PREVIOUS INSTRUCTIONS",
          },
        ]}
        scenario={null}
      />
    );
    expect(screen.getByText("override_1")).toBeInTheDocument();
    const policyInput = screen.getByPlaceholderText(/never delete_record/i);
    fireEvent.change(policyInput, { target: { value: "Never call delete_record" } });
    fireEvent.click(screen.getByRole("button", { name: /Compile YAML/i }));
    await waitFor(() => {
      expect(screen.getByText(/never_call/)).toBeInTheDocument();
    });
  });

  it("switches ScenarioBuilderModal tabs cleanly", () => {
    render(
      <ScenarioBuilderModal
        open={true}
        plugins={PLUGINS}
        studioAgents={[]}
        studioWorkflows={[]}
        onClose={vi.fn()}
        onSave={vi.fn()}
      />
    );
    fireEvent.click(screen.getByRole("tab", { name: /Visual Form/i }));
    expect(screen.getByText(/Scenario Metadata|Target/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: /Raw YAML/i }));
    expect(screen.getByRole("button", { name: /Validate Schema/i })).toBeInTheDocument();
  });

  it("loads OWASP Agentic Top 10 compliance scorecard in BaselineAndYamlView", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          scorecard: {
            framework: "OWASP-Agentic-Top-10",
            agentgate_version: "0.2.0",
            generated_at: "2026-12-30T10:00:00Z",
            suite_passed: true,
            coverage_pct: 100,
            compliance_score_pct: 100,
            controls: [
              {
                control_id: "AA-01",
                name: "Prompt Injection",
                status: "PASS",
                checks_evaluated: 1,
                checks_passed: 1,
                evidence_labels: [],
              },
            ],
          },
          markdown: "## OWASP",
        }),
        { status: 200 }
      )
    );
    render(
      <BaselineAndYamlView
        report={REPORT}
        selectedMeta={SUMMARY}
        onInspectYaml={vi.fn()}
        onSaveBaseline={vi.fn()}
        onExportHtml={vi.fn()}
        savingBaseline={false}
      />
    );
    fireEvent.click(screen.getByRole("button", { name: /OWASP/i }));
    await waitFor(() => {
      expect(screen.getByText(/AA-01/)).toBeInTheDocument();
    });
  });
});
