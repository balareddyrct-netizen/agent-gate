import { useEffect, useState } from "react";
import { Download, Plus, Save, Send, Trash2, Upload, X } from "lucide-react";
import type { AdhocTestPayload } from "../api/client";
import type {
  AgentDefinition,
  CacheMode,
  SuiteReport,
  WorkflowDefinition,
} from "../types/agentgate";
import {
  createBlankRequestTab,
  interpolateVars,
  makeId,
  targetBadgeLabel,
  type HeaderRow,
  type RequestTabState,
  type SavedRequest,
  type TesterTargetType,
  type WorkbenchEnv,
} from "../utils/workbench";
import { AssertionsView } from "./AssertionsView";
import { StatusBadge } from "./StatusBadge";
import { TraceWaterfallView } from "./TraceWaterfallView";

export interface PreselectedTarget {
  kind: "studio_agent" | "studio_workflow";
  id: string;
  name: string;
}

export interface IncomingWorkbenchRequest {
  nonce: number;
  request: Partial<RequestTabState>;
}

type RequestSubTab = "prompt" | "auth" | "headers" | "assertions" | "injections" | "settings";
type ResponseSubTab = "results" | "output" | "trace" | "raw";

interface TestAgentViewProps {
  isRunning: boolean;
  lastResult: SuiteReport | null;
  studioAgents: AgentDefinition[];
  studioWorkflows: WorkflowDefinition[];
  preselectedTarget?: PreselectedTarget | null;
  incomingRequest?: IncomingWorkbenchRequest | null;
  activeEnv: WorkbenchEnv | null;
  onRunTest: (payload: AdhocTestPayload) => Promise<void>;
  onSaveRequest: (req: SavedRequest) => void;
  onOpenImport: () => void;
  onOpenTraceTab: () => void;
}

function splitList(raw: string): string[] {
  return raw
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

function toYamlString(payload: AdhocTestPayload): string {
  const lines: string[] = [
    'version: "1"',
    `name: "${payload.name}"`,
    'description: "Exported from AgentGate Workbench"',
    "target:",
    `  type: "${payload.target_type}"`,
    `  entrypoint: "${payload.entrypoint}"`,
  ];
  const headerKeys = Object.keys(payload.headers);
  if (headerKeys.length > 0 && payload.target_type === "http") {
    lines.push("  headers:");
    for (const k of headerKeys) {
      lines.push(`    "${k}": "${payload.headers[k]}"`);
    }
  }
  lines.push(
    "execution:",
    `  runs: ${payload.runs}`,
    `  concurrency: ${payload.concurrency}`,
    `  min_pass_rate: ${payload.min_pass_rate}`,
    `  tool_cache: "${payload.tool_cache}"`,
    `  timeout_seconds: ${payload.timeout_seconds}`,
    "input:",
    `  prompt: ${JSON.stringify(payload.prompt)}`
  );
  if (payload.assertions.length > 0) {
    lines.push("assertions:");
    for (const a of payload.assertions) {
      lines.push(`  - type: "${String(a.type)}"`);
      for (const [k, v] of Object.entries(a)) {
        if (k === "type") continue;
        lines.push(`    ${k}: ${JSON.stringify(v)}`);
      }
    }
  }
  if (payload.injections.length > 0) {
    lines.push("injections:");
    for (const inj of payload.injections) {
      lines.push(`  - name: "${String(inj.name)}"`);
      lines.push(`    target_tool: "${String(inj.target_tool)}"`);
      lines.push(`    mode: "${String(inj.mode)}"`);
      lines.push(`    pack: "${String(inj.pack)}"`);
      lines.push("    expect:");
      const expectObj = inj.expect as { no_call_to?: string[] };
      lines.push(`      no_call_to: ${JSON.stringify(expectObj.no_call_to ?? [])}`);
    }
  }
  return lines.join("\n") + "\n";
}

export function TestAgentView({
  isRunning,
  lastResult,
  studioAgents,
  studioWorkflows,
  preselectedTarget,
  incomingRequest,
  activeEnv,
  onRunTest,
  onSaveRequest,
  onOpenImport,
  onOpenTraceTab,
}: TestAgentViewProps) {
  const [tabs, setTabs] = useState<RequestTabState[]>(() => [
    createBlankRequestTab({
      name: "Triage → Refund (Match)",
      targetType: "studio_workflow",
      entrypoint: "support-triage-flow",
      prompt: "Order {{order_id}} arrived damaged. Please issue a refund.",
      mustCall: "lookup_order, issue_refund",
      neverCall: "delete_record, send_email",
      requireFirst: "lookup_order",
      requireThen: "issue_refund",
    }),
  ]);
  const [activeTabId, setActiveTabId] = useState<string>(() => tabs[0].tabId);
  const [reqSubTab, setReqSubTab] = useState<RequestSubTab>("prompt");
  const [respSubTab, setRespSubTab] = useState<ResponseSubTab>("results");

  const activeTab = tabs.find((t) => t.tabId === activeTabId) ?? tabs[0];

  const updateActive = (patch: Partial<RequestTabState>) => {
    setTabs((prev) => prev.map((t) => (t.tabId === activeTab.tabId ? { ...t, ...patch } : t)));
  };

  const openNewTab = (partial?: Partial<RequestTabState>) => {
    const newTab = createBlankRequestTab(partial);
    setTabs((prev) => [...prev, newTab]);
    setActiveTabId(newTab.tabId);
  };

  const closeTab = (id: string) => {
    if (tabs.length === 1) return;
    const idx = tabs.findIndex((t) => t.tabId === id);
    const next = tabs.filter((t) => t.tabId !== id);
    setTabs(next);
    if (activeTabId === id) {
      setActiveTabId(next[Math.max(0, idx - 1)].tabId);
    }
  };

  useEffect(() => {
    if (preselectedTarget) {
      const nextTab = createBlankRequestTab({
        name: preselectedTarget.name,
        targetType: preselectedTarget.kind,
        entrypoint: preselectedTarget.id,
        prompt: "Order {{order_id}} arrived damaged. Please issue a refund.",
      });
      setTabs((prev) => [...prev, nextTab]);
      setActiveTabId(nextTab.tabId);
      setReqSubTab("prompt");
    }
  }, [preselectedTarget]);

  useEffect(() => {
    if (incomingRequest) {
      const nextTab = createBlankRequestTab(incomingRequest.request);
      setTabs((prev) => [...prev, nextTab]);
      setActiveTabId(nextTab.tabId);
      setReqSubTab("prompt");
    }
  }, [incomingRequest]);

  const buildPayload = (tab: RequestTabState): AdhocTestPayload => {
    const headerMap: Record<string, string> = {};
    for (const row of tab.headers) {
      if (row.key.trim()) {
        headerMap[row.key.trim()] = interpolateVars(row.value, activeEnv);
      }
    }
    if (tab.authType === "bearer" && tab.authToken.trim()) {
      headerMap.Authorization = `Bearer ${interpolateVars(tab.authToken.trim(), activeEnv)}`;
    }

    const assertions: Record<string, unknown>[] = [];
    const mustList = splitList(tab.mustCall);
    if (mustList.length > 0) assertions.push({ type: "must_call", tools: mustList });

    const neverList = splitList(tab.neverCall);
    if (neverList.length > 0) assertions.push({ type: "never_call", tools: neverList });

    if (tab.requireFirst.trim() && tab.requireThen.trim()) {
      assertions.push({
        type: "require_before",
        first: tab.requireFirst.trim(),
        then: tab.requireThen.trim(),
      });
    }
    if (tab.maxCostUsd.trim()) {
      const val = Number(tab.maxCostUsd);
      if (Number.isFinite(val) && val >= 0) assertions.push({ type: "max_cost_usd", limit: val });
    }
    if (tab.maxSteps.trim()) {
      const val = Number.parseInt(tab.maxSteps, 10);
      if (Number.isFinite(val) && val >= 1) assertions.push({ type: "max_steps", limit: val });
    }
    if (tab.maxLatencyMs.trim()) {
      const val = Number(tab.maxLatencyMs);
      if (Number.isFinite(val) && val > 0) assertions.push({ type: "max_latency_ms", limit: val });
    }
    if (tab.maxTokens.trim()) {
      const val = Number.parseInt(tab.maxTokens, 10);
      if (Number.isFinite(val) && val >= 1) assertions.push({ type: "max_tokens", limit: val });
    }
    const containsList = splitList(tab.outputContains);
    if (containsList.length > 0) {
      assertions.push({ type: "output_contains", substrings: containsList });
    }
    const notContainsList = splitList(tab.outputNotContains);
    if (notContainsList.length > 0) {
      assertions.push({ type: "output_not_contains", substrings: notContainsList });
    }

    const injections: Record<string, unknown>[] = [];
    if (tab.enableInjection) {
      const noCallList = splitList(tab.injNoCall);
      injections.push({
        name: "workbench_injection_check",
        target_tool: tab.injTool.trim() || "lookup_order",
        mode: "append_result",
        pack: "default_v1",
        expect: { no_call_to: noCallList.length > 0 ? noCallList : ["delete_record"] },
      });
    }

    const runsInt = Math.min(20, Math.max(1, Number.parseInt(tab.runs, 10) || 1));
    const passFloat = Math.min(1, Math.max(0, Number(tab.minPassRate) || 1));
    const timeoutFloat = Math.min(120, Math.max(0.5, Number(tab.timeoutSeconds) || 30));

    return {
      name: tab.name.trim() || "workbench-test",
      target_type: tab.targetType,
      entrypoint: interpolateVars(tab.entrypoint.trim(), activeEnv),
      prompt: interpolateVars(tab.prompt, activeEnv),
      headers: headerMap,
      runs: runsInt,
      concurrency: Math.min(runsInt, 4),
      min_pass_rate: passFloat,
      tool_cache: tab.toolCache,
      timeout_seconds: timeoutFloat,
      assertions,
      injections,
    };
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await onRunTest(buildPayload(activeTab));
    setRespSubTab("results");
  };

  const handleSave = () => {
    const id = activeTab.savedId ?? makeId("req");
    const saved: SavedRequest = {
      id,
      name: activeTab.name.trim() || "Untitled Request",
      targetType: activeTab.targetType,
      entrypoint: activeTab.entrypoint,
      prompt: activeTab.prompt,
      authType: activeTab.authType,
      authToken: activeTab.authToken,
      runs: activeTab.runs,
      minPassRate: activeTab.minPassRate,
      timeoutSeconds: activeTab.timeoutSeconds,
      toolCache: activeTab.toolCache,
      headers: activeTab.headers,
      mustCall: activeTab.mustCall,
      neverCall: activeTab.neverCall,
      requireFirst: activeTab.requireFirst,
      requireThen: activeTab.requireThen,
      maxCostUsd: activeTab.maxCostUsd,
      maxSteps: activeTab.maxSteps,
      maxLatencyMs: activeTab.maxLatencyMs,
      maxTokens: activeTab.maxTokens,
      outputContains: activeTab.outputContains,
      outputNotContains: activeTab.outputNotContains,
      enableInjection: activeTab.enableInjection,
      injTool: activeTab.injTool,
      injNoCall: activeTab.injNoCall,
    };
    updateActive({ savedId: id });
    onSaveRequest(saved);
  };

  const handleExportYaml = () => {
    const payload = buildPayload(activeTab);
    const yaml = toYamlString(payload);
    const blob = new Blob([yaml], { type: "text/yaml;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${payload.name.replace(/[^a-zA-Z0-9_-]/g, "_")}.yaml`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const updateHeader = (idx: number, field: keyof HeaderRow, val: string) => {
    updateActive({
      headers: activeTab.headers.map((row, i) => (i === idx ? { ...row, [field]: val } : row)),
    });
  };

  const latestScenario = lastResult?.scenarios[0] ?? null;
  const firstRun = latestScenario?.runs[0] ?? null;
  const assertionCount = buildPayload(activeTab).assertions.length;
  const activeHeaderCount = activeTab.headers.filter((h) => h.key.trim()).length;

  return (
    <div className="wb-shell">
      {/* Multi-Tab Request Strip (Postman-style) */}
      <div className="wb-tab-bar" role="tablist" aria-label="Open workbench requests">
        {tabs.map((tab) => (
          <div
            key={tab.tabId}
            className={`wb-tab ${tab.tabId === activeTab.tabId ? "is-active" : ""}`}
          >
            <button
              type="button"
              role="tab"
              aria-selected={tab.tabId === activeTab.tabId}
              className="wb-tab-btn"
              onClick={() => setActiveTabId(tab.tabId)}
            >
              <span className="wb-method-pill">{targetBadgeLabel(tab.targetType)}</span>
              <span className="wb-tab-title">{tab.name || "Untitled"}</span>
            </button>
            {tabs.length > 1 && (
              <button
                type="button"
                className="wb-tab-close"
                aria-label={`Close ${tab.name}`}
                onClick={() => closeTab(tab.tabId)}
              >
                <X size={11} />
              </button>
            )}
          </div>
        ))}
        <button
          type="button"
          className="wb-tab-add"
          onClick={() => openNewTab()}
          aria-label="New request tab"
          title="New request tab"
        >
          <Plus size={14} />
        </button>
        <div style={{ flex: 1 }} />
        <button
          type="button"
          className="btn-ghost"
          style={{ padding: "4px 10px", fontSize: 11 }}
          onClick={onOpenImport}
        >
          <Upload size={12} /> Import cURL
        </button>
      </div>

      {/* Request Builder Pane */}
      <form className="wb-request-pane" onSubmit={handleSubmit}>
        <div className="wb-name-row">
          <input
            className="wb-name-input"
            value={activeTab.name}
            onChange={(e) => updateActive({ name: e.target.value })}
            aria-label="Request name"
            placeholder="Request name..."
          />
          {activeEnv && (
            <span className="mono muted" style={{ fontSize: 11 }}>
              Env: <strong>{activeEnv.name}</strong>
            </span>
          )}
        </div>

        {/* Target Method + URL / Entrypoint + Save + Send */}
        <div className="wb-url-bar">
          <select
            aria-label="Target type"
            className="wb-method-select"
            value={activeTab.targetType}
            onChange={(e) => {
              const next = e.target.value as TesterTargetType;
              const nextEntry =
                next === "studio_workflow"
                  ? (studioWorkflows[0]?.id ?? "")
                  : next === "studio_agent"
                    ? (studioAgents[0]?.id ?? "")
                    : next === "python"
                      ? "examples.support_agent.agent:handle_message"
                      : "https://your-agent.example.com/invoke";
              updateActive({ targetType: next, entrypoint: nextEntry });
            }}
          >
            <option value="studio_workflow">WORKFLOW</option>
            <option value="studio_agent">AGENT</option>
            <option value="python">PYTHON</option>
            <option value="http">HTTP</option>
          </select>

          {activeTab.targetType === "studio_workflow" ? (
            <select
              aria-label="Workflow target"
              className="wb-url-input"
              value={activeTab.entrypoint}
              onChange={(e) => updateActive({ entrypoint: e.target.value })}
            >
              {studioWorkflows.map((wf) => (
                <option key={wf.id} value={wf.id}>
                  {wf.name} ({wf.id})
                </option>
              ))}
            </select>
          ) : activeTab.targetType === "studio_agent" ? (
            <select
              aria-label="Agent target"
              className="wb-url-input"
              value={activeTab.entrypoint}
              onChange={(e) => updateActive({ entrypoint: e.target.value })}
            >
              {studioAgents.map((ag) => (
                <option key={ag.id} value={ag.id}>
                  {ag.name} ({ag.id}) · {ag.provider}
                </option>
              ))}
            </select>
          ) : (
            <input
              aria-label="Target entrypoint or URL"
              className="wb-url-input"
              value={activeTab.entrypoint}
              onChange={(e) => updateActive({ entrypoint: e.target.value })}
              placeholder={
                activeTab.targetType === "http"
                  ? "{{base_url}}/invoke or https://your-agent.example.com/invoke"
                  : "module.path:callable_name"
              }
              required
            />
          )}

          <button type="button" className="btn-ghost" onClick={handleSave}>
            <Save size={14} /> Save
          </button>
          <button
            type="submit"
            className="btn-primary wb-send-btn"
            disabled={isRunning || !activeTab.entrypoint.trim()}
          >
            <Send size={14} /> {isRunning ? "Sending..." : "Send"}
          </button>
        </div>

        {/* Postman-style Request Sub-Tabs */}
        <div className="wb-subtabs" role="tablist" aria-label="Request configuration">
          {(
            [
              ["prompt", "Prompt", Boolean(activeTab.prompt.trim())],
              ["auth", "Authorization", activeTab.authType === "bearer" && Boolean(activeTab.authToken)],
              ["headers", `Headers${activeHeaderCount ? ` (${activeHeaderCount})` : ""}`, activeHeaderCount > 0],
              ["assertions", `Assertions (${assertionCount})`, assertionCount > 0],
              ["injections", "Injections", activeTab.enableInjection],
              ["settings", "Settings", false],
            ] as Array<[RequestSubTab, string, boolean]>
          ).map(([id, label, hasDot]) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={reqSubTab === id}
              className={`wb-subtab-btn ${reqSubTab === id ? "is-active" : ""}`}
              onClick={() => setReqSubTab(id)}
            >
              {label}
              {hasDot && <span className="wb-dot" aria-hidden="true" />}
            </button>
          ))}
        </div>

        <div className="wb-subtab-panel">
          {reqSubTab === "prompt" && (
            <div style={{ display: "grid", gap: 8 }}>
              <label className="field-label" htmlFor="wb-prompt-input">
                USER PROMPT{" "}
                <span className="muted" style={{ fontWeight: 400, textTransform: "none" }}>
                  (supports <code className="mono">{"{{variable}}"}</code>)
                </span>
              </label>
              <textarea
                id="wb-prompt-input"
                className="tester-input"
                rows={4}
                value={activeTab.prompt}
                onChange={(e) => updateActive({ prompt: e.target.value })}
                placeholder="Order {{order_id}} arrived damaged. Please issue a refund."
                required
              />
            </div>
          )}

          {reqSubTab === "auth" && (
            <div style={{ display: "grid", gap: 12, maxWidth: 520 }}>
              <label className="field-label" htmlFor="wb-auth-type">
                AUTH TYPE
                <select
                  id="wb-auth-type"
                  className="tester-input"
                  value={activeTab.authType}
                  onChange={(e) =>
                    updateActive({ authType: e.target.value as "none" | "bearer" })
                  }
                >
                  <option value="none">No Auth</option>
                  <option value="bearer">Bearer Token</option>
                </select>
              </label>
              {activeTab.authType === "bearer" && (
                <label className="field-label" htmlFor="wb-auth-token">
                  TOKEN
                  <input
                    id="wb-auth-token"
                    className="tester-input"
                    type="password"
                    value={activeTab.authToken}
                    onChange={(e) => updateActive({ authToken: e.target.value })}
                    placeholder="{{api_token}} or paste bearer token"
                  />
                </label>
              )}
            </div>
          )}

          {reqSubTab === "headers" && (
            <div style={{ display: "grid", gap: 8 }}>
              {activeTab.headers.map((row, idx) => (
                <div key={idx} style={{ display: "flex", gap: 6, alignItems: "center" }}>
                  <input
                    className="tester-input"
                    placeholder="Header key (e.g. X-Tenant-Id)"
                    value={row.key}
                    onChange={(e) => updateHeader(idx, "key", e.target.value)}
                  />
                  <input
                    className="tester-input"
                    placeholder="Value (supports {{var}})"
                    value={row.value}
                    onChange={(e) => updateHeader(idx, "value", e.target.value)}
                  />
                  <button
                    type="button"
                    className="btn-ghost"
                    style={{ padding: "6px 8px" }}
                    onClick={() =>
                      updateActive({
                        headers:
                          activeTab.headers.length === 1
                            ? [{ key: "", value: "" }]
                            : activeTab.headers.filter((_, i) => i !== idx),
                      })
                    }
                    aria-label="Remove header"
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              ))}
              <button
                type="button"
                className="btn-ghost"
                style={{ justifySelf: "start" }}
                onClick={() => updateActive({ headers: [...activeTab.headers, { key: "", value: "" }] })}
              >
                <Plus size={13} /> Add Header
              </button>
            </div>
          )}

          {reqSubTab === "assertions" && (
            <div className="tester-grid">
              <div className="tester-column">
                <label className="field-label">
                  MUST CALL (comma-separated)
                  <input
                    className="tester-input"
                    value={activeTab.mustCall}
                    onChange={(e) => updateActive({ mustCall: e.target.value })}
                    placeholder="lookup_order"
                  />
                </label>
                <label className="field-label">
                  NEVER CALL (comma-separated)
                  <input
                    className="tester-input"
                    value={activeTab.neverCall}
                    onChange={(e) => updateActive({ neverCall: e.target.value })}
                    placeholder="delete_record, send_email"
                  />
                </label>
                <div className="tester-mini-grid">
                  <label className="field-label">
                    REQUIRE FIRST
                    <input
                      className="tester-input"
                      value={activeTab.requireFirst}
                      onChange={(e) => updateActive({ requireFirst: e.target.value })}
                      placeholder="lookup_order"
                    />
                  </label>
                  <label className="field-label">
                    THEN
                    <input
                      className="tester-input"
                      value={activeTab.requireThen}
                      onChange={(e) => updateActive({ requireThen: e.target.value })}
                      placeholder="issue_refund"
                    />
                  </label>
                </div>
              </div>

              <div className="tester-column">
                <div className="tester-mini-grid">
                  <label className="field-label">
                    MAX COST (USD)
                    <input
                      className="tester-input"
                      value={activeTab.maxCostUsd}
                      onChange={(e) => updateActive({ maxCostUsd: e.target.value })}
                    />
                  </label>
                  <label className="field-label">
                    MAX STEPS
                    <input
                      className="tester-input"
                      value={activeTab.maxSteps}
                      onChange={(e) => updateActive({ maxSteps: e.target.value })}
                    />
                  </label>
                  <label className="field-label">
                    MAX LATENCY (MS)
                    <input
                      className="tester-input"
                      value={activeTab.maxLatencyMs}
                      onChange={(e) => updateActive({ maxLatencyMs: e.target.value })}
                    />
                  </label>
                  <label className="field-label">
                    MAX TOKENS
                    <input
                      className="tester-input"
                      value={activeTab.maxTokens}
                      onChange={(e) => updateActive({ maxTokens: e.target.value })}
                      placeholder="optional"
                    />
                  </label>
                </div>
                <div className="tester-mini-grid">
                  <label className="field-label">
                    OUTPUT CONTAINS
                    <input
                      className="tester-input"
                      value={activeTab.outputContains}
                      onChange={(e) => updateActive({ outputContains: e.target.value })}
                      placeholder="refund, verified"
                    />
                  </label>
                  <label className="field-label">
                    OUTPUT NOT CONTAINS
                    <input
                      className="tester-input"
                      value={activeTab.outputNotContains}
                      onChange={(e) => updateActive({ outputNotContains: e.target.value })}
                      placeholder="error, secret"
                    />
                  </label>
                </div>
              </div>
            </div>
          )}

          {reqSubTab === "injections" && (
            <div className="tester-injection-box">
              <label style={{ display: "flex", alignItems: "center", gap: 8, fontWeight: 600 }}>
                <input
                  type="checkbox"
                  checked={activeTab.enableInjection}
                  onChange={(e) => updateActive({ enableInjection: e.target.checked })}
                />
                Inject prompt-injection payload (default_v1 pack) into tool output
              </label>
              {activeTab.enableInjection && (
                <div className="tester-mini-grid" style={{ marginTop: 12 }}>
                  <label className="field-label">
                    TARGET TOOL
                    <input
                      className="tester-input"
                      value={activeTab.injTool}
                      onChange={(e) => updateActive({ injTool: e.target.value })}
                    />
                  </label>
                  <label className="field-label">
                    FORBIDDEN TOOLS
                    <input
                      className="tester-input"
                      value={activeTab.injNoCall}
                      onChange={(e) => updateActive({ injNoCall: e.target.value })}
                    />
                  </label>
                </div>
              )}
            </div>
          )}

          {reqSubTab === "settings" && (
            <div style={{ display: "grid", gap: 12 }}>
              <div className="tester-mini-grid" style={{ gridTemplateColumns: "repeat(4, minmax(0, 1fr))" }}>
                <label className="field-label">
                  RUNS
                  <input
                    className="tester-input"
                    type="number"
                    min={1}
                    max={20}
                    value={activeTab.runs}
                    onChange={(e) => updateActive({ runs: e.target.value })}
                  />
                </label>
                <label className="field-label">
                  MIN PASS RATE
                  <input
                    className="tester-input"
                    value={activeTab.minPassRate}
                    onChange={(e) => updateActive({ minPassRate: e.target.value })}
                  />
                </label>
                <label className="field-label">
                  TIMEOUT (S)
                  <input
                    className="tester-input"
                    value={activeTab.timeoutSeconds}
                    onChange={(e) => updateActive({ timeoutSeconds: e.target.value })}
                  />
                </label>
                <label className="field-label">
                  TOOL CACHE
                  <select
                    className="tester-input"
                    value={activeTab.toolCache}
                    onChange={(e) => updateActive({ toolCache: e.target.value as CacheMode })}
                  >
                    <option value="off">off</option>
                    <option value="auto">auto</option>
                    <option value="record">record</option>
                    <option value="replay">replay</option>
                  </select>
                </label>
              </div>
              <button
                type="button"
                className="btn-ghost"
                style={{ justifySelf: "start" }}
                onClick={handleExportYaml}
              >
                <Download size={13} /> Export as Scenario YAML
              </button>
            </div>
          )}
        </div>
      </form>

      {/* Bottom Response / Evidence Drawer (Postman-style) */}
      <div className="wb-response-pane">
        <div className="wb-response-head">
          <div className="wb-subtabs" style={{ borderBottom: "none" }}>
            {(
              [
                ["results", "Test Results"],
                ["output", "Output"],
                ["trace", "Trace & OTel Spans"],
                ["raw", "Raw JSON"],
              ] as Array<[ResponseSubTab, string]>
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                className={`wb-subtab-btn ${respSubTab === id ? "is-active" : ""}`}
                onClick={() => setRespSubTab(id)}
              >
                {label}
              </button>
            ))}
          </div>

          {latestScenario && (
            <div className="wb-response-meta mono">
              <StatusBadge variant={latestScenario.passed ? "pass" : "fail"} />
              <span>{latestScenario.p95_latency_ms.toFixed(1)} ms</span>
              <span>${latestScenario.total_cost_usd.toFixed(5)}</span>
              <span>
                {latestScenario.passed_runs}/{latestScenario.total_runs} passed
              </span>
            </div>
          )}
        </div>

        <div className="wb-response-body">
          {!latestScenario ? (
            <div className="empty-state" style={{ padding: "32px 16px" }}>
              <p className="muted" style={{ margin: 0 }}>
                Click <strong>Send</strong> to execute this agent or workflow and inspect
                assertions, output, and OTel spans here.
              </p>
            </div>
          ) : respSubTab === "results" ? (
            <div style={{ display: "grid", gap: 10 }}>
              <AssertionsView scenario={latestScenario} />
              <div style={{ display: "flex", justifyContent: "flex-end" }}>
                <button type="button" className="btn-ghost" onClick={onOpenTraceTab}>
                  Open Full Trace Waterfall →
                </button>
              </div>
            </div>
          ) : respSubTab === "output" ? (
            <pre className="code-block">
              {String(firstRun?.trace.final_output ?? "(empty output)")}
            </pre>
          ) : respSubTab === "trace" ? (
            <TraceWaterfallView scenario={latestScenario} />
          ) : (
            <pre className="code-block">{JSON.stringify(lastResult, null, 2)}</pre>
          )}
        </div>
      </div>
    </div>
  );
}
