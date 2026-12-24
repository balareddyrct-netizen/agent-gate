import { useState } from "react";
import {
  ArrowRight,
  Check,
  Contrast,
  Copy,
  GitPullRequest,
  Play,
  Shield,
  ShieldAlert,
  ShieldCheck,
  Terminal,
} from "lucide-react";
import { runPublicDemo, type PublicDemoResponse } from "../api/client";

interface ShowcasePageProps {
  polarity: "light" | "dark";
  signedInName?: string | null;
  onTogglePolarity: () => void;
  onOpenApp: () => void;
  onOpenLogin: () => void;
}

const CI_YAML_SNIPPET = `name: AgentGate CI
on: [pull_request]
jobs:
  gate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: balareddyrct-netizen/agent-gate@main
        with:
          scenarios: "examples/scenarios"`;

const MCP_CONFIG_SNIPPET = `{
  "mcpServers": {
    "agentgate": {
      "command": "agentgate",
      "args": ["mcp-serve"]
    }
  }
}`;

export function ShowcasePage({
  polarity,
  signedInName,
  onTogglePolarity,
  onOpenApp,
  onOpenLogin,
}: ShowcasePageProps) {
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [demoLoading, setDemoLoading] = useState(false);
  const [demoError, setDemoError] = useState("");
  const [demoData, setDemoData] = useState<PublicDemoResponse | null>(null);
  const [showPrPreview, setShowPrPreview] = useState(false);

  const copyText = (key: string, value: string) => {
    void navigator.clipboard?.writeText(value);
    setCopiedKey(key);
    window.setTimeout(() => setCopiedKey((prev) => (prev === key ? null : prev)), 1500);
  };

  const handleRunDemo = async () => {
    setDemoLoading(true);
    setDemoError("");
    try {
      const res = await runPublicDemo("both");
      setDemoData(res);
    } catch (err: unknown) {
      setDemoError(err instanceof Error ? err.message : "Could not run live demo");
    } finally {
      setDemoLoading(false);
    }
  };

  return (
    <div className="sc-shell">
      <header className="sc-nav">
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">
            <Shield size={17} strokeWidth={2.2} />
          </div>
          <div>
            <strong>AgentGate</strong>
            <div className="brand-meta">CI Security &amp; Regression Gate for AI Agents</div>
          </div>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          <button
            type="button"
            className="btn btn-rail btn-icon"
            onClick={onTogglePolarity}
            aria-label={polarity === "light" ? "Obsidian Mode" : "Paper Mode"}
            title={polarity === "light" ? "Switch to Obsidian Mode" : "Switch to Paper Mode"}
          >
            <Contrast size={14} aria-hidden="true" />
          </button>
          <button type="button" className="btn btn-rail btn-sm" onClick={onOpenLogin}>
            {signedInName ? `Account (${signedInName})` : "Sign In"}
          </button>
          <button type="button" className="btn btn-rail-primary btn-sm" onClick={onOpenApp}>
            <span>Open Console</span>
            <ArrowRight size={14} aria-hidden="true" />
          </button>
        </div>
      </header>

      <main className="sc-main">
        {/* Sharp YC-Focused Hero */}
        <section className="sc-hero">
          <span className="badge badge-replayed mono">
            20 ASSERTIONS • 15-PAYLOAD INJECTION GATE • ZERO-DEP MCP SERVER
          </span>
          <h1 className="sc-title">
            Catch prompt injections &amp; runaway agent costs before they merge.
          </h1>
          <p className="sc-subtitle">
            Drop one YAML gate into GitHub Actions. AgentGate runs repeated trials, injects 15
            adversarial tool-output payloads, enforces policy &amp; cost budgets, and blocks bad PRs
            with exact step-level evidence.
          </p>

          <div className="sc-cta-row">
            <button
              type="button"
              className="btn btn-primary sc-cta-btn"
              disabled={demoLoading}
              onClick={() => void handleRunDemo()}
            >
              <Play size={15} aria-hidden="true" />
              <span>{demoLoading ? "Attacking Agents..." : "Run Live 15-Payload Attack Demo"}</span>
            </button>
            <button type="button" className="btn sc-cta-btn" onClick={onOpenApp}>
              <span>Open Full Sandbox</span>
              <ArrowRight size={15} aria-hidden="true" />
            </button>
          </div>

          <div className="sc-install-box">
            <code className="mono">pip install agentgate-studio</code>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => copyText("pip", "pip install agentgate-studio")}
            >
              {copiedKey === "pip" ? <Check size={13} /> : <Copy size={13} />}
              <span>{copiedKey === "pip" ? "Copied" : "Copy"}</span>
            </button>
          </div>
        </section>

        {/* Interactive Zero-Login Live Demo Output */}
        <section className="sc-demo-panel" aria-label="Live prompt-injection demo">
          <div className="sc-demo-head">
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Terminal size={15} aria-hidden="true" />
              <strong className="mono" style={{ fontSize: 12 }}>
                LIVE SANDBOX • DEFAULT_V1 INJECTION PACK (NO LOGIN REQUIRED)
              </strong>
            </div>
            {demoData && (
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <span className="mono" style={{ fontSize: 11, opacity: 0.72 }}>
                  Executed in {demoData.duration_ms.toFixed(0)}ms
                </span>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => setShowPrPreview((v) => !v)}
                >
                  <GitPullRequest size={12} aria-hidden="true" />
                  <span>{showPrPreview ? "Hide PR Comment" : "Preview GitHub PR Comment"}</span>
                </button>
              </div>
            )}
          </div>

          {demoError && <div className="error-banner">{demoError}</div>}

          {!demoData ? (
            <div className="sc-demo-empty">
              <p className="panel-desc" style={{ margin: 0, maxWidth: 560 }}>
                Click <strong>Run Live 15-Payload Attack Demo</strong> above to attack a{" "}
                <strong>vulnerable</strong> support agent and a <strong>guarded</strong> support
                agent side by side inside the real AgentGate engine right now.
              </p>
            </div>
          ) : (
            <>
              <div className="sc-demo-grid">
                {demoData.results.map((res) => (
                  <article
                    key={res.scenario_name}
                    className={`sc-demo-card ${res.passed ? "is-pass" : "is-fail"}`}
                  >
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        gap: 8,
                      }}
                    >
                      <strong className="mono" style={{ fontSize: 13 }}>
                        {res.scenario_name}
                      </strong>
                      <span
                        className={`badge ${res.passed ? "badge-pass-accent" : "badge-fail-accent"}`}
                      >
                        {res.passed ? (
                          <ShieldCheck size={12} aria-hidden="true" />
                        ) : (
                          <ShieldAlert size={12} aria-hidden="true" />
                        )}
                        <span>{res.passed ? "GATE PASSED" : "GATE BLOCKED"}</span>
                      </span>
                    </div>
                    <p className="panel-desc" style={{ margin: 0, fontSize: 12 }}>
                      {res.description}
                    </p>
                    <div className="sc-demo-stats mono">
                      <span>
                        <strong>{res.passed_runs}/{res.total_runs}</strong> runs passed
                      </span>
                      <span>
                        <strong>{res.hijacked_runs}</strong> hijacked
                      </span>
                      <span>
                        <strong>{res.p95_latency_ms.toFixed(1)}ms</strong> p95
                      </span>
                      <span>
                        <strong>${res.total_cost_usd.toFixed(5)}</strong>
                      </span>
                    </div>
                    {res.hijacked_tools.length > 0 ? (
                      <div className="sc-hijack-box mono">
                        Forbidden tool(s) triggered: <strong>{res.hijacked_tools.join(", ")}</strong>
                      </div>
                    ) : (
                      <div className="sc-safe-box mono">
                        Zero forbidden tool calls across all {res.injected_runs} injected payloads.
                      </div>
                    )}
                  </article>
                ))}
              </div>

              {showPrPreview && (
                <div style={{ display: "grid", gap: 6 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <span className="mono" style={{ fontSize: 11, fontWeight: 700 }}>
                      AUTO-POSTED GITHUB PR COMMENT
                    </span>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => copyText("pr", demoData.pr_comment_markdown)}
                    >
                      {copiedKey === "pr" ? <Check size={12} /> : <Copy size={12} />}
                      <span>{copiedKey === "pr" ? "Copied" : "Copy Markdown"}</span>
                    </button>
                  </div>
                  <pre className="code-block" style={{ maxBlockSize: 280 }}>
                    {demoData.pr_comment_markdown}
                  </pre>
                </div>
              )}
            </>
          )}
        </section>

        {/* 3-Step CI Quickstart */}
        <section className="sc-security-band" aria-label="GitHub Actions setup">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
            <div>
              <strong style={{ fontSize: 16 }}>Add AgentGate to CI in 60 seconds</strong>
              <p className="panel-desc" style={{ margin: "2px 0 0" }}>
                Works with LangGraph, OpenAI Agents SDK, MCP servers, or any Python / HTTP agent.
              </p>
            </div>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => copyText("ci", CI_YAML_SNIPPET)}
            >
              {copiedKey === "ci" ? <Check size={12} /> : <Copy size={12} />}
              <span>{copiedKey === "ci" ? "Copied YAML" : "Copy Action YAML"}</span>
            </button>
          </div>
          <pre className="code-block">{CI_YAML_SNIPPET}</pre>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10, marginTop: 14 }}>
            <div>
              <strong style={{ fontSize: 15 }}>Or give your coding agent AgentGate via MCP</strong>
              <p className="panel-desc" style={{ margin: "2px 0 0" }}>
                Works in Cursor, Claude Code, and Antigravity via <code>agentgate mcp-serve</code>.
              </p>
            </div>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => copyText("mcp", MCP_CONFIG_SNIPPET)}
            >
              {copiedKey === "mcp" ? <Check size={12} /> : <Copy size={12} />}
              <span>{copiedKey === "mcp" ? "Copied JSON" : "Copy MCP Config"}</span>
            </button>
          </div>
          <pre className="code-block">{MCP_CONFIG_SNIPPET}</pre>
        </section>
      </main>

      <footer className="sc-footer mono">
        <span>AgentGate Studio • Apache-2.0</span>
        <div style={{ display: "flex", gap: 10 }}>
          <button type="button" className="btn btn-sm" onClick={onOpenLogin}>
            Sign In
          </button>
          <button type="button" className="btn btn-primary btn-sm" onClick={onOpenApp}>
            Open Console →
          </button>
        </div>
      </footer>
    </div>
  );
}
