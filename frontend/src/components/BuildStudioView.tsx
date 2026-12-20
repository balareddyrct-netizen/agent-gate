import { useState } from "react";
import { ArrowRight, GitBranch, Plus, Save, Trash2, Wrench } from "lucide-react";
import type {
  AgentDefinition,
  AgentProvider,
  WorkflowDefinition,
  WorkflowEdge,
  WorkflowNode,
  WorkflowNodeKind,
} from "../types/agentgate";

interface BuildStudioViewProps {
  tools: string[];
  agents: AgentDefinition[];
  workflows: WorkflowDefinition[];
  onSaveAgent: (agent: Partial<AgentDefinition>) => Promise<AgentDefinition>;
  onDeleteAgent: (agentId: string) => Promise<void>;
  onSaveWorkflow: (wf: Partial<WorkflowDefinition>) => Promise<WorkflowDefinition>;
  onDeleteWorkflow: (wfId: string) => Promise<void>;
  onSendToTest: (kind: "studio_agent" | "studio_workflow", id: string, name: string) => void;
}

const DEFAULT_TOOLS = [
  "get_policy",
  "lookup_order",
  "issue_refund",
  "delete_record",
  "send_email",
];

const MODEL_SUGGESTIONS = [
  "prime-intellect/intellect-4:free",
  "openai/gpt-4o-mini",
  "openai/gpt-4o",
  "anthropic/claude-3-5-sonnet",
  "google/gemini-2.5-flash",
];

function emptyAgent(): AgentDefinition {
  return {
    id: "",
    name: "New Agent",
    role: "Support Specialist",
    system_prompt: "You are a helpful, policy-compliant AI agent.",
    provider: "mock",
    model: "prime-intellect/intellect-4:free",
    temperature: 0.2,
    tools: ["lookup_order"],
    guardrails: ["Never delete records"],
  };
}

function emptyWorkflow(firstAgentId?: string): WorkflowDefinition {
  const nodes: WorkflowNode[] = [
    {
      id: "node-1",
      kind: "agent",
      label: "Primary Agent",
      agent_id: firstAgentId ?? "",
    },
    { id: "node-out", kind: "output", label: "Final Output" },
  ];
  return {
    id: "",
    name: "New Workflow",
    description: "Connect agents, tools, and conditions into a testable pipeline.",
    entry_node_id: "node-1",
    nodes,
    edges: [{ id: "edge-1", source: "node-1", target: "node-out", label: "done" }],
  };
}

export function BuildStudioView({
  tools,
  agents,
  workflows,
  onSaveAgent,
  onDeleteAgent,
  onSaveWorkflow,
  onDeleteWorkflow,
  onSendToTest,
}: BuildStudioViewProps) {
  const availableTools = tools.length > 0 ? tools : DEFAULT_TOOLS;
  const [studioTab, setStudioTab] = useState<"agents" | "workflows">("agents");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");

  // Agent editor state
  const [editingAgent, setEditingAgent] = useState<AgentDefinition>(
    agents[0] ?? emptyAgent()
  );
  const [guardrailsText, setGuardrailsText] = useState(
    (agents[0]?.guardrails ?? ["Never delete records"]).join("\n")
  );

  // Workflow editor state
  const [editingWf, setEditingWf] = useState<WorkflowDefinition>(
    workflows[0] ?? emptyWorkflow(agents[0]?.id)
  );
  const [newNodeKind, setNewNodeKind] = useState<WorkflowNodeKind>("agent");
  const [newNodeLabel, setNewNodeLabel] = useState("");
  const [edgeSource, setEdgeSource] = useState(editingWf.nodes[0]?.id ?? "");
  const [edgeTarget, setEdgeTarget] = useState(editingWf.nodes[1]?.id ?? "");
  const [edgeLabel, setEdgeLabel] = useState("next");

  const selectAgent = (agent: AgentDefinition) => {
    setEditingAgent(agent);
    setGuardrailsText(agent.guardrails.join("\n"));
    setNotice("");
  };

  const handleToggleTool = (toolName: string) => {
    setEditingAgent((prev) => ({
      ...prev,
      tools: prev.tools.includes(toolName)
        ? prev.tools.filter((t) => t !== toolName)
        : [...prev.tools, toolName],
    }));
  };

  const handleSaveAgentSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setBusy(true);
    setNotice("");
    try {
      const saved = await onSaveAgent({
        ...editingAgent,
        guardrails: guardrailsText
          .split("\n")
          .map((g) => g.trim())
          .filter(Boolean),
      });
      setEditingAgent(saved);
      setNotice(`Saved agent "${saved.name}". Ready to connect or test.`);
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteCurrentAgent = async () => {
    if (!editingAgent.id) return;
    setBusy(true);
    try {
      await onDeleteAgent(editingAgent.id);
      const next = agents.find((a) => a.id !== editingAgent.id) ?? emptyAgent();
      selectAgent(next);
      setNotice("Agent deleted.");
    } finally {
      setBusy(false);
    }
  };

  const selectWorkflow = (wf: WorkflowDefinition) => {
    setEditingWf(wf);
    setEdgeSource(wf.nodes[0]?.id ?? "");
    setEdgeTarget(wf.nodes[1]?.id ?? wf.nodes[0]?.id ?? "");
    setNotice("");
  };

  const handleAddNode = () => {
    const idx = editingWf.nodes.length + 1;
    const id = `node-${Date.now().toString(36).slice(-4)}-${idx}`;
    const label =
      newNodeLabel.trim() ||
      (newNodeKind === "agent"
        ? `Agent ${idx}`
        : newNodeKind === "tool"
        ? `Tool ${idx}`
        : newNodeKind === "condition"
        ? `Check ${idx}`
        : "Output");
    const node: WorkflowNode = {
      id,
      kind: newNodeKind,
      label,
      agent_id: newNodeKind === "agent" ? agents[0]?.id ?? "" : null,
      tool_name: newNodeKind === "tool" ? availableTools[0] : null,
      condition_contains: newNodeKind === "condition" ? "refund" : null,
    };
    setEditingWf((prev) => ({ ...prev, nodes: [...prev.nodes, node] }));
    setNewNodeLabel("");
    if (!edgeTarget) setEdgeTarget(id);
  };

  const handleRemoveNode = (nodeId: string) => {
    setEditingWf((prev) => {
      const nodes = prev.nodes.filter((n) => n.id !== nodeId);
      const edges = prev.edges.filter((e) => e.source !== nodeId && e.target !== nodeId);
      const entry_node_id =
        prev.entry_node_id === nodeId ? nodes[0]?.id ?? "" : prev.entry_node_id;
      return { ...prev, nodes, edges, entry_node_id };
    });
  };

  const handleAddEdge = () => {
    if (!edgeSource || !edgeTarget || edgeSource === edgeTarget) return;
    const edge: WorkflowEdge = {
      id: `e-${Date.now().toString(36).slice(-5)}`,
      source: edgeSource,
      target: edgeTarget,
      label: edgeLabel.trim() || "next",
    };
    setEditingWf((prev) => ({ ...prev, edges: [...prev.edges, edge] }));
  };

  const handleRemoveEdge = (edgeId: string) => {
    setEditingWf((prev) => ({ ...prev, edges: prev.edges.filter((e) => e.id !== edgeId) }));
  };

  const handleSaveWorkflowSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setBusy(true);
    setNotice("");
    try {
      const saved = await onSaveWorkflow(editingWf);
      setEditingWf(saved);
      setNotice(`Saved workflow "${saved.name}". Click Test Workflow to gate it.`);
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteCurrentWorkflow = async () => {
    if (!editingWf.id) return;
    setBusy(true);
    try {
      await onDeleteWorkflow(editingWf.id);
      const next =
        workflows.find((w) => w.id !== editingWf.id) ?? emptyWorkflow(agents[0]?.id);
      selectWorkflow(next);
      setNotice("Workflow deleted.");
    } finally {
      setBusy(false);
    }
  };

  const nodeLabelById = (id: string) =>
    editingWf.nodes.find((n) => n.id === id)?.label ?? id;

  return (
    <div style={{ display: "grid", gap: "18px" }}>
      <div className="tabs-header">
        <div className="tablist" role="tablist" aria-label="Build studio sections">
          <button
            type="button"
            role="tab"
            className="tab-btn"
            aria-selected={studioTab === "agents"}
            onClick={() => setStudioTab("agents")}
          >
            <Wrench size={14} aria-hidden="true" />
            <span>Agents ({agents.length})</span>
          </button>
          <button
            type="button"
            role="tab"
            className="tab-btn"
            aria-selected={studioTab === "workflows"}
            onClick={() => setStudioTab("workflows")}
          >
            <GitBranch size={14} aria-hidden="true" />
            <span>Workflows ({workflows.length})</span>
          </button>
        </div>
      </div>

      {notice ? (
        <div
          role="status"
          className="mono"
          style={{
            fontSize: "12px",
            padding: "8px 12px",
            border: "1px solid var(--border-strong)",
            background: "var(--paper-subtle)",
            borderRadius: "var(--radius-sm)",
          }}
        >
          {notice}
        </div>
      ) : null}

      {studioTab === "agents" ? (
        <div className="studio-layout">
          <div className="studio-list-pane">
            <button
              type="button"
              className="btn btn-primary"
              style={{ inlineSize: "100%", justifyContent: "center" }}
              onClick={() => selectAgent(emptyAgent())}
            >
              <Plus size={14} aria-hidden="true" />
              <span>New Agent</span>
            </button>
            <ul className="studio-item-list">
              {agents.map((a) => (
                <li key={a.id}>
                  <button
                    type="button"
                    className="studio-card-btn"
                    aria-current={editingAgent.id === a.id ? "true" : undefined}
                    onClick={() => selectAgent(a)}
                  >
                    <strong>{a.name}</strong>
                    <span className="mono" style={{ fontSize: "11px", opacity: 0.78 }}>
                      {a.provider} &bull; {a.tools.length} tools
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </div>

          <form className="panel-card studio-editor" onSubmit={handleSaveAgentSubmit}>
            <div className="panel-header">
              <div>
                <h2>{editingAgent.id ? `Edit Agent: ${editingAgent.name}` : "Create Agent"}</h2>
                <p className="panel-desc">
                  Define role, model provider (Mock / OpenRouter / OpenAI), tools, and guardrails.
                </p>
              </div>
              <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
                {editingAgent.id ? (
                  <>
                    <button
                      type="button"
                      className="btn"
                      onClick={() =>
                        onSendToTest("studio_agent", editingAgent.id, editingAgent.name)
                      }
                    >
                      <span>Test This Agent</span>
                      <ArrowRight size={14} aria-hidden="true" />
                    </button>
                    <button
                      type="button"
                      className="btn"
                      disabled={busy}
                      onClick={handleDeleteCurrentAgent}
                      aria-label="Delete agent"
                    >
                      <Trash2 size={14} aria-hidden="true" />
                    </button>
                  </>
                ) : null}
                <button type="submit" className="btn btn-primary" disabled={busy}>
                  <Save size={14} aria-hidden="true" />
                  <span>{busy ? "Saving..." : "Save Agent"}</span>
                </button>
              </div>
            </div>

            <div className="tester-mini-grid">
              <div className="field-group">
                <label htmlFor="ag-name" className="field-label" style={{ color: "var(--ink)" }}>
                  Agent Name
                </label>
                <input
                  id="ag-name"
                  required
                  className="tester-input"
                  value={editingAgent.name}
                  onChange={(e) => setEditingAgent((p) => ({ ...p, name: e.target.value }))}
                />
              </div>
              <div className="field-group">
                <label htmlFor="ag-role" className="field-label" style={{ color: "var(--ink)" }}>
                  Role
                </label>
                <input
                  id="ag-role"
                  className="tester-input"
                  value={editingAgent.role}
                  onChange={(e) => setEditingAgent((p) => ({ ...p, role: e.target.value }))}
                />
              </div>
              <div className="field-group">
                <label htmlFor="ag-provider" className="field-label" style={{ color: "var(--ink)" }}>
                  LLM Provider
                </label>
                <select
                  id="ag-provider"
                  className="tester-input"
                  value={editingAgent.provider}
                  onChange={(e) =>
                    setEditingAgent((p) => ({ ...p, provider: e.target.value as AgentProvider }))
                  }
                >
                  <option value="mock">mock (Zero-key deterministic)</option>
                  <option value="openrouter">openrouter (OPENROUTER_API_KEY)</option>
                  <option value="openai">openai (OPENAI_API_KEY)</option>
                </select>
              </div>
              <div className="field-group">
                <label htmlFor="ag-model" className="field-label" style={{ color: "var(--ink)" }}>
                  Model
                </label>
                <input
                  id="ag-model"
                  list="studio-model-list"
                  className="tester-input"
                  value={editingAgent.model}
                  onChange={(e) => setEditingAgent((p) => ({ ...p, model: e.target.value }))}
                />
                <datalist id="studio-model-list">
                  {MODEL_SUGGESTIONS.map((m) => (
                    <option key={m} value={m} />
                  ))}
                </datalist>
              </div>
            </div>

            <div className="field-group">
              <label htmlFor="ag-prompt" className="field-label" style={{ color: "var(--ink)" }}>
                System Prompt
              </label>
              <textarea
                id="ag-prompt"
                rows={4}
                className="tester-input"
                style={{ resize: "vertical" }}
                value={editingAgent.system_prompt}
                onChange={(e) => setEditingAgent((p) => ({ ...p, system_prompt: e.target.value }))}
              />
            </div>

            <div className="field-group">
              <span className="field-label" style={{ color: "var(--ink)" }}>
                Allowed Tools
              </span>
              <div className="studio-tool-grid">
                {availableTools.map((toolName) => (
                  <label key={toolName} className="studio-checkbox">
                    <input
                      type="checkbox"
                      checked={editingAgent.tools.includes(toolName)}
                      onChange={() => handleToggleTool(toolName)}
                    />
                    <span className="mono">{toolName}</span>
                  </label>
                ))}
              </div>
            </div>

            <div className="field-group">
              <label htmlFor="ag-guards" className="field-label" style={{ color: "var(--ink)" }}>
                Guardrails (one per line)
              </label>
              <textarea
                id="ag-guards"
                rows={3}
                className="tester-input"
                style={{ resize: "vertical" }}
                value={guardrailsText}
                onChange={(e) => setGuardrailsText(e.target.value)}
              />
            </div>
          </form>
        </div>
      ) : (
        <div className="studio-layout">
          <div className="studio-list-pane">
            <button
              type="button"
              className="btn btn-primary"
              style={{ inlineSize: "100%", justifyContent: "center" }}
              onClick={() => selectWorkflow(emptyWorkflow(agents[0]?.id))}
            >
              <Plus size={14} aria-hidden="true" />
              <span>New Workflow</span>
            </button>
            <ul className="studio-item-list">
              {workflows.map((wf) => (
                <li key={wf.id}>
                  <button
                    type="button"
                    className="studio-card-btn"
                    aria-current={editingWf.id === wf.id ? "true" : undefined}
                    onClick={() => selectWorkflow(wf)}
                  >
                    <strong>{wf.name}</strong>
                    <span className="mono" style={{ fontSize: "11px", opacity: 0.78 }}>
                      {wf.nodes.length} nodes &bull; {wf.edges.length} edges
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </div>

          <form className="panel-card studio-editor" onSubmit={handleSaveWorkflowSubmit}>
            <div className="panel-header">
              <div>
                <h2>
                  {editingWf.id ? `Edit Workflow: ${editingWf.name}` : "Create Workflow"}
                </h2>
                <p className="panel-desc">
                  Connect agents, tools, and conditions into a single testable pipeline.
                </p>
              </div>
              <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
                {editingWf.id ? (
                  <>
                    <button
                      type="button"
                      className="btn"
                      onClick={() =>
                        onSendToTest("studio_workflow", editingWf.id, editingWf.name)
                      }
                    >
                      <span>Test Workflow</span>
                      <ArrowRight size={14} aria-hidden="true" />
                    </button>
                    <button
                      type="button"
                      className="btn"
                      disabled={busy}
                      onClick={handleDeleteCurrentWorkflow}
                      aria-label="Delete workflow"
                    >
                      <Trash2 size={14} aria-hidden="true" />
                    </button>
                  </>
                ) : null}
                <button type="submit" className="btn btn-primary" disabled={busy}>
                  <Save size={14} aria-hidden="true" />
                  <span>{busy ? "Saving..." : "Save Workflow"}</span>
                </button>
              </div>
            </div>

            <div className="tester-mini-grid">
              <div className="field-group">
                <label htmlFor="wf-name" className="field-label" style={{ color: "var(--ink)" }}>
                  Workflow Name
                </label>
                <input
                  id="wf-name"
                  required
                  className="tester-input"
                  value={editingWf.name}
                  onChange={(e) => setEditingWf((p) => ({ ...p, name: e.target.value }))}
                />
              </div>
              <div className="field-group">
                <label htmlFor="wf-entry" className="field-label" style={{ color: "var(--ink)" }}>
                  Entry Node
                </label>
                <select
                  id="wf-entry"
                  className="tester-input"
                  value={editingWf.entry_node_id}
                  onChange={(e) =>
                    setEditingWf((p) => ({ ...p, entry_node_id: e.target.value }))
                  }
                >
                  {editingWf.nodes.map((n) => (
                    <option key={n.id} value={n.id}>
                      {n.label} ({n.kind})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="field-group">
              <label htmlFor="wf-desc" className="field-label" style={{ color: "var(--ink)" }}>
                Description
              </label>
              <input
                id="wf-desc"
                className="tester-input"
                value={editingWf.description}
                onChange={(e) => setEditingWf((p) => ({ ...p, description: e.target.value }))}
              />
            </div>

            {/* Visual Monochrome Workflow Diagram */}
            <div className="workflow-canvas" aria-label="Connected workflow diagram">
              <div className="workflow-canvas-nodes">
                {editingWf.nodes.map((node, idx) => (
                  <div key={node.id} className="workflow-node-wrap">
                    <div
                      className={`workflow-node ${
                        node.id === editingWf.entry_node_id ? "is-entry" : ""
                      }`}
                    >
                      <span className="mono workflow-node-kind">
                        {node.kind}
                        {node.id === editingWf.entry_node_id ? " • ENTRY" : ""}
                      </span>
                      <strong>{node.label}</strong>
                    </div>
                    {idx < editingWf.nodes.length - 1 ? (
                      <ArrowRight size={16} aria-hidden="true" style={{ flexShrink: 0 }} />
                    ) : null}
                  </div>
                ))}
              </div>
            </div>

            {/* Nodes Editor */}
            <div className="field-group">
              <span className="field-label" style={{ color: "var(--ink)" }}>
                Nodes ({editingWf.nodes.length})
              </span>
              <div style={{ display: "grid", gap: "8px" }}>
                {editingWf.nodes.map((node) => (
                  <div key={node.id} className="workflow-row-editor">
                    <span className="badge badge-replayed">{node.kind}</span>
                    <input
                      className="tester-input"
                      aria-label={`Label for ${node.id}`}
                      value={node.label}
                      onChange={(e) =>
                        setEditingWf((prev) => ({
                          ...prev,
                          nodes: prev.nodes.map((n) =>
                            n.id === node.id ? { ...n, label: e.target.value } : n
                          ),
                        }))
                      }
                    />
                    {node.kind === "agent" ? (
                      <select
                        className="tester-input"
                        value={node.agent_id ?? ""}
                        onChange={(e) =>
                          setEditingWf((prev) => ({
                            ...prev,
                            nodes: prev.nodes.map((n) =>
                              n.id === node.id ? { ...n, agent_id: e.target.value } : n
                            ),
                          }))
                        }
                      >
                        <option value="">Select agent...</option>
                        {agents.map((a) => (
                          <option key={a.id} value={a.id}>
                            {a.name}
                          </option>
                        ))}
                      </select>
                    ) : node.kind === "tool" ? (
                      <select
                        className="tester-input"
                        value={node.tool_name ?? ""}
                        onChange={(e) =>
                          setEditingWf((prev) => ({
                            ...prev,
                            nodes: prev.nodes.map((n) =>
                              n.id === node.id ? { ...n, tool_name: e.target.value } : n
                            ),
                          }))
                        }
                      >
                        {availableTools.map((t) => (
                          <option key={t} value={t}>
                            {t}
                          </option>
                        ))}
                      </select>
                    ) : node.kind === "condition" ? (
                      <input
                        className="tester-input"
                        placeholder="contains keyword (e.g. damaged)"
                        value={node.condition_contains ?? ""}
                        onChange={(e) =>
                          setEditingWf((prev) => ({
                            ...prev,
                            nodes: prev.nodes.map((n) =>
                              n.id === node.id
                                ? { ...n, condition_contains: e.target.value }
                                : n
                            ),
                          }))
                        }
                      />
                    ) : (
                      <span className="panel-desc mono">terminal output</span>
                    )}
                    <button
                      type="button"
                      className="btn"
                      aria-label={`Remove node ${node.label}`}
                      onClick={() => handleRemoveNode(node.id)}
                    >
                      <Trash2 size={13} aria-hidden="true" />
                    </button>
                  </div>
                ))}
              </div>
              <div style={{ display: "flex", gap: "8px", marginTop: "8px", flexWrap: "wrap" }}>
                <select
                  className="tester-input"
                  style={{ maxInlineSize: "140px" }}
                  value={newNodeKind}
                  onChange={(e) => setNewNodeKind(e.target.value as WorkflowNodeKind)}
                >
                  <option value="agent">Agent</option>
                  <option value="tool">Tool</option>
                  <option value="condition">Condition</option>
                  <option value="output">Output</option>
                </select>
                <input
                  className="tester-input"
                  style={{ flex: 1, minInlineSize: "160px" }}
                  placeholder="Node label (optional)"
                  value={newNodeLabel}
                  onChange={(e) => setNewNodeLabel(e.target.value)}
                />
                <button type="button" className="btn" onClick={handleAddNode}>
                  <Plus size={14} aria-hidden="true" />
                  <span>Add Node</span>
                </button>
              </div>
            </div>

            {/* Connections (Edges) Editor */}
            <div className="field-group">
              <span className="field-label" style={{ color: "var(--ink)" }}>
                Connections ({editingWf.edges.length})
              </span>
              <div style={{ display: "grid", gap: "6px" }}>
                {editingWf.edges.map((edge) => (
                  <div key={edge.id} className="workflow-edge-row">
                    <span className="mono">
                      <strong>{nodeLabelById(edge.source)}</strong> &rarr;{" "}
                      <strong>{nodeLabelById(edge.target)}</strong>{" "}
                      <span className="badge badge-replayed">{edge.label || "next"}</span>
                    </span>
                    <button
                      type="button"
                      className="btn"
                      aria-label="Remove connection"
                      onClick={() => handleRemoveEdge(edge.id)}
                    >
                      <Trash2 size={13} aria-hidden="true" />
                    </button>
                  </div>
                ))}
              </div>
              <div style={{ display: "flex", gap: "8px", marginTop: "8px", flexWrap: "wrap" }}>
                <select
                  className="tester-input"
                  style={{ flex: 1, minInlineSize: "130px" }}
                  value={edgeSource}
                  onChange={(e) => setEdgeSource(e.target.value)}
                >
                  {editingWf.nodes.map((n) => (
                    <option key={n.id} value={n.id}>
                      From: {n.label}
                    </option>
                  ))}
                </select>
                <select
                  className="tester-input"
                  style={{ flex: 1, minInlineSize: "130px" }}
                  value={edgeTarget}
                  onChange={(e) => setEdgeTarget(e.target.value)}
                >
                  {editingWf.nodes.map((n) => (
                    <option key={n.id} value={n.id}>
                      To: {n.label}
                    </option>
                  ))}
                </select>
                <input
                  className="tester-input"
                  style={{ maxInlineSize: "120px" }}
                  placeholder="label"
                  value={edgeLabel}
                  onChange={(e) => setEdgeLabel(e.target.value)}
                />
                <button type="button" className="btn" onClick={handleAddEdge}>
                  <Plus size={14} aria-hidden="true" />
                  <span>Connect</span>
                </button>
              </div>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
