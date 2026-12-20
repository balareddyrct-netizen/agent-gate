import { useState } from "react";
import {
  ArrowRight,
  Check,
  Contrast,
  Copy,
  Layers,
  Lock,
  Puzzle,
  Shield,
  Terminal,
  Workflow,
} from "lucide-react";

interface ShowcasePageProps {
  polarity: "light" | "dark";
  signedInName?: string | null;
  onTogglePolarity: () => void;
  onOpenApp: () => void;
  onOpenLogin: () => void;
}

const FEATURES = [
  {
    icon: Workflow,
    tag: "BUILD",
    title: "Agent & Workflow Studio",
    desc: "Compose single agents and conditional multi-agent graphs using mock, OpenRouter (:free models), or OpenAI providers with visual flow editing.",
  },
  {
    icon: Terminal,
    tag: "TEST",
    title: "Multi-Tab Request Workbench",
    desc: "Organize Collections, substitute {{environment}} variables, import cURL or JSON, and inspect assertions alongside OTel GenAI span waterfalls.",
  },
  {
    icon: Puzzle,
    tag: "PLUGINS",
    title: "Extensible Assertion Plugins",
    desc: "17 built-in policy, budget, PII leak, regex, JSON schema, and loop-detection assertions — plus `agentgate plugin new` to publish your own.",
  },
  {
    icon: Layers,
    tag: "WORKSPACES",
    title: "Accounts & Synced Workspaces",
    desc: "Create isolated workspaces with server-synced environments, secret masking, and multi-method authentication.",
  },
];

const SECURITY_ITEMS = [
  "scrypt salted password hashing & constant-time compare",
  "SHA-256 hashed 7-day session tokens",
  "Expiring 6-digit OTPs with 5-attempt lockout",
  "OAuth2 CSRF state validation (Google & GitHub)",
  "Sliding-window API rate limiting (429 + Retry-After)",
  "15-payload tool-output prompt-injection pack",
];

export function ShowcasePage({
  polarity,
  signedInName,
  onTogglePolarity,
  onOpenApp,
  onOpenLogin,
}: ShowcasePageProps) {
  const [copied, setCopied] = useState(false);

  const copyInstall = () => {
    void navigator.clipboard?.writeText("pip install agentgate-studio");
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1500);
  };

  return (
    <div className="sc-shell">
      <header className="sc-nav">
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">
            <Shield size={18} strokeWidth={2.2} />
          </div>
          <div>
            <strong>AgentGate Studio</strong>
            <div className="brand-meta">Build • Test • Secure AI Agents</div>
          </div>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          <button type="button" className="btn btn-rail" onClick={onTogglePolarity}>
            <Contrast size={14} aria-hidden="true" />
            <span>{polarity === "light" ? "Obsidian" : "Paper"}</span>
          </button>
          <button type="button" className="btn btn-rail" onClick={onOpenLogin}>
            {signedInName ? `Account (${signedInName})` : "Sign In"}
          </button>
          <button type="button" className="btn btn-rail-primary" onClick={onOpenApp}>
            <span>Launch Product</span>
            <ArrowRight size={14} aria-hidden="true" />
          </button>
        </div>
      </header>

      <main className="sc-main">
        <section className="sc-hero">
          <span className="badge badge-replayed mono">OPEN SOURCE • PYTHON 3.11+ • PYPI</span>
          <h1 className="sc-title">
            Build, connect, and verify AI agents before they ship.
          </h1>
          <p className="sc-subtitle">
            A monochrome control plane for designing multi-agent workflows, running statistical
            CI policy &amp; budget gates, blocking prompt injections, and inspecting OpenTelemetry
            GenAI traces.
          </p>

          <div className="sc-cta-row">
            <button type="button" className="btn btn-primary sc-cta-btn" onClick={onOpenApp}>
              <span>Open AgentGate Studio</span>
              <ArrowRight size={15} aria-hidden="true" />
            </button>
            <button type="button" className="btn sc-cta-btn" onClick={onOpenLogin}>
              <span>Create Free Account</span>
            </button>
          </div>

          <div className="sc-install-box">
            <code className="mono">pip install agentgate-studio</code>
            <button type="button" className="btn" onClick={copyInstall}>
              {copied ? <Check size={13} /> : <Copy size={13} />}
              <span>{copied ? "Copied" : "Copy"}</span>
            </button>
          </div>
        </section>

        <section className="sc-grid" aria-label="Core capabilities">
          {FEATURES.map(({ icon: Icon, tag, title, desc }) => (
            <article key={tag} className="sc-card">
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                <span className="wb-method-pill">{tag}</span>
                <Icon size={18} aria-hidden="true" />
              </div>
              <h2 style={{ margin: "6px 0 0", fontSize: 17 }}>{title}</h2>
              <p className="panel-desc" style={{ margin: 0 }}>{desc}</p>
            </article>
          ))}
        </section>

        <section className="sc-security-band" aria-label="Security protocols">
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <Lock size={16} aria-hidden="true" />
            <strong>Built-In Security Protocols</strong>
          </div>
          <ul className="sc-sec-list">
            {SECURITY_ITEMS.map((item) => (
              <li key={item}>
                <Check size={13} aria-hidden="true" />
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </section>
      </main>

      <footer className="sc-footer mono">
        <span>AgentGate Studio • Apache-2.0</span>
        <button type="button" className="btn" onClick={onOpenApp}>
          Go to Product →
        </button>
      </footer>
    </div>
  );
}
