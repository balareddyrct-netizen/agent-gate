import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AgentModelMap } from "../components/AgentModelMap";
import { BuildStudioView } from "../components/BuildStudioView";
import { ModelConnectorView } from "../components/ModelConnectorView";
import { WorkflowGraph } from "../components/WorkflowGraph";
import type { AgentDefinition, ModelConnection, WorkflowDefinition } from "../types/agentgate";

const MODELS: ModelConnection[] = [
  {
    id: "mock-local",
    name: "Local Mock",
    provider: "mock",
    model_id: "mock-v1",
    base_url: "",
    api_key_env: "",
    temperature: 0.2,
    max_tokens: 512,
    description: "Deterministic offline mock.",
    status: "mock",
  },
  {
    id: "openrouter-free",
    name: "OpenRouter Free",
    provider: "openrouter",
    model_id: "openrouter/free",
    base_url: "https://openrouter.ai/api/v1",
    api_key_env: "OPENROUTER_API_KEY",
    temperature: 0.2,
    max_tokens: 1024,
    description: "Free OpenRouter router.",
    status: "connected",
  },
  {
    id: "openai-mini",
    name: "OpenAI Mini",
    provider: "openai",
    model_id: "gpt-4o-mini",
    base_url: "https://api.openai.com/v1",
    api_key_env: "OPENAI_API_KEY",
    temperature: 0.2,
    max_tokens: 1024,
    description: "OpenAI GPT-4o mini.",
    status: "missing_key",
  },
];

const AGENTS: AgentDefinition[] = [
  {
    id: "triage",
    name: "Triage Agent",
    role: "Classify requests",
    provider: "mock",
    model: "mock-v1",
    model_connection_id: "mock-local",
    system_prompt: "Route politely.",
    tools: ["lookup_order"],
    guardrails: ["no_pii_leak"],
    temperature: 0.2,
  },
];

const WORKFLOWS: WorkflowDefinition[] = [
  {
    id: "wf-main",
    name: "Support Flow",
    description: "Route orders safely",
    orchestration_mode: "graph",
    entry_node_id: "n1",
    nodes: [
      { id: "n1", kind: "agent", label: "Triage", agent_id: "triage" },
      { id: "n2", kind: "tool", label: "Lookup Order", tool_name: "lookup_order" },
    ],
    edges: [{ id: "e1", source: "n1", target: "n2", label: "next" }],
  },
];

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("Build Studio, Model Connector, Map & DAG Graph", () => {
  it("filters models and maps an agent to a model on AgentModelMap", async () => {
    const onMap = vi.fn().mockResolvedValue(undefined);
    render(
      <AgentModelMap
        agents={AGENTS}
        models={MODELS}
        workflows={WORKFLOWS}
        onMapAgentToModel={onMap}
      />
    );

    expect(screen.getAllByText("Triage Agent").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("OpenRouter Free").length).toBeGreaterThanOrEqual(1);

    fireEvent.click(screen.getByRole("button", { name: /Missing Key/i }));
    expect(screen.getAllByText("OpenAI Mini").length).toBeGreaterThanOrEqual(1);
    expect(screen.queryByText("Local Mock")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^All$/i }));
    const targetNode = screen.getAllByText("OpenRouter Free").find((el) => el.tagName === "text")?.closest("g");
    expect(targetNode).toBeTruthy();
    if (targetNode) {
      fireEvent.click(targetNode);
    }
    await waitFor(() => {
      expect(onMap).toHaveBeenCalledWith(AGENTS[0], MODELS[1]);
    });
  });

  it("supports WorkflowGraph zoom controls and node selection callback", () => {
    const onSelect = vi.fn();
    render(
      <WorkflowGraph
        workflow={WORKFLOWS[0]}
        agents={AGENTS}
        models={MODELS}
        onSelectNode={onSelect}
      />
    );

    expect(screen.getByText("100%")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Zoom in/i }));
    expect(screen.getByText("115%")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Fit/i }));
    expect(screen.getByText("100%")).toBeInTheDocument();

    const nodeGroup = screen.getAllByText("Triage").find((el) => el.tagName === "text")?.closest("g");
    if (nodeGroup) {
      fireEvent.click(nodeGroup);
    }
    expect(onSelect).toHaveBeenCalledWith(WORKFLOWS[0].nodes[0]);
  });

  it("renders ModelConnectorView and runs live probe button", async () => {
    const onTest = vi.fn().mockResolvedValue({
      ok: true,
      connection_id: "openrouter-free",
      status: "connected",
      latency_ms: 42,
      message: "Connected OK",
    });
    render(
      <ModelConnectorView
        models={MODELS}
        onSaveModel={vi.fn()}
        onDeleteModel={vi.fn()}
        onTestModel={onTest}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: /OpenRouter Free/i }));
    fireEvent.click(screen.getByRole("button", { name: /Test Connection/i }));
    await waitFor(() => {
      expect(onTest).toHaveBeenCalledWith("openrouter-free");
    });
  });

  it("switches BuildStudioView sub-tabs cleanly without leaking Workflows editor", () => {
    render(
      <BuildStudioView
        tools={["lookup_order"]}
        models={MODELS}
        agents={AGENTS}
        workflows={WORKFLOWS}
        onSaveModel={vi.fn()}
        onDeleteModel={vi.fn()}
        onTestModel={vi.fn()}
        onSaveAgent={vi.fn()}
        onDeleteAgent={vi.fn()}
        onSaveWorkflow={vi.fn()}
        onDeleteWorkflow={vi.fn()}
        onSendToTest={vi.fn()}
      />
    );

    fireEvent.click(screen.getByRole("tab", { name: /Models/i }));
    expect(screen.getByText(/CONNECTED MODELS/i)).toBeInTheDocument();
    expect(screen.queryByText(/Orchestration Mode/i)).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Connection Map/i }));
    expect(screen.getAllByText("Triage Agent").length).toBeGreaterThanOrEqual(1);
  });
});
