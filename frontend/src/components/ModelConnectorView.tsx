import { useState } from "react";
import { Activity, CheckCircle2, Plug, Plus, Save, Trash2, XCircle } from "lucide-react";
import type { ModelTestResult } from "../api/client";
import type { ModelConnection, ModelProvider } from "../types/agentgate";

interface ModelConnectorViewProps {
  models: ModelConnection[];
  onSaveModel: (model: Partial<ModelConnection>) => Promise<ModelConnection>;
  onDeleteModel: (modelId: string) => Promise<void>;
  onTestModel: (modelId: string) => Promise<ModelTestResult>;
}

const PROVIDER_DEFAULTS: Record<ModelProvider, { base_url: string; api_key_env: string; model_id: string }> = {
  mock: { base_url: "", api_key_env: "", model_id: "mock-deterministic-v1" },
  openrouter: {
    base_url: "https://openrouter.ai/api/v1",
    api_key_env: "OPENROUTER_API_KEY",
    model_id: "openrouter/free",
  },
  openai: {
    base_url: "https://api.openai.com/v1",
    api_key_env: "OPENAI_API_KEY",
    model_id: "gpt-4o-mini",
  },
  anthropic: {
    base_url: "https://api.anthropic.com/v1",
    api_key_env: "ANTHROPIC_API_KEY",
    model_id: "claude-3-5-sonnet-latest",
  },
  gemini: {
    base_url: "https://generativelanguage.googleapis.com/v1beta/openai",
    api_key_env: "GEMINI_API_KEY",
    model_id: "gemini-2.5-flash",
  },
  ollama: {
    base_url: "http://127.0.0.1:11434/v1",
    api_key_env: "",
    model_id: "llama3.2",
  },
  custom: {
    base_url: "https://your-endpoint.example.com/v1",
    api_key_env: "CUSTOM_MODEL_API_KEY",
    model_id: "custom-model",
  },
};

function statusDotColor(status?: string): string {
  if (status === "connected" || status === "local") return "var(--status-pass)";
  if (status === "missing_key") return "var(--status-warn)";
  return "var(--ink-muted)";
}

function emptyModel(): ModelConnection {
  return {
    id: "",
    name: "New Model Connection",
    provider: "openrouter",
    model_id: "openrouter/free",
    base_url: "https://openrouter.ai/api/v1",
    api_key_env: "OPENROUTER_API_KEY",
    temperature: 0.2,
    max_tokens: 1024,
    description: "",
  };
}

export function ModelConnectorView({
  models,
  onSaveModel,
  onDeleteModel,
  onTestModel,
}: ModelConnectorViewProps) {
  const [editing, setEditing] = useState<ModelConnection>(models[0] ?? emptyModel());
  const [busy, setBusy] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<ModelTestResult | null>(null);
  const [notice, setNotice] = useState("");

  const handleSelect = (m: ModelConnection) => {
    setEditing(m);
    setTestResult(null);
    setNotice("");
  };

  const handleProviderChange = (provider: ModelProvider) => {
    const def = PROVIDER_DEFAULTS[provider];
    setEditing((prev) => ({
      ...prev,
      provider,
      base_url: def.base_url,
      api_key_env: def.api_key_env,
      model_id: def.model_id,
    }));
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setNotice("");
    try {
      const saved = await onSaveModel(editing);
      setEditing(saved);
      setNotice(`Saved connection "${saved.name}".`);
    } finally {
      setBusy(false);
    }
  };

  const handleTest = async () => {
    if (!editing.id) return;
    setTesting(true);
    setTestResult(null);
    try {
      setTestResult(await onTestModel(editing.id));
    } finally {
      setTesting(false);
    }
  };

  return (
    <div style={{ display: "grid", gridTemplateColumns: "minmax(230px, 280px) 1fr", gap: 16 }}>
      <div style={{ display: "grid", gap: 8, alignContent: "start" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <strong className="mono" style={{ fontSize: 11 }}>
            CONNECTED MODELS ({models.length})
          </strong>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => {
              setEditing(emptyModel());
              setTestResult(null);
              setNotice("");
            }}
          >
            <Plus size={12} /> New
          </button>
        </div>
        {models.map((m) => (
          <button
            key={m.id}
            type="button"
            className={`scenario-item ${editing.id === m.id ? "is-selected" : ""}`}
            aria-current={editing.id === m.id ? "true" : undefined}
            onClick={() => handleSelect(m)}
            style={{
              textAlign: "left",
              border: editing.id === m.id ? "1.5px solid var(--ink)" : "1px solid var(--border)",
              background: editing.id === m.id ? "var(--paper-subtle)" : "var(--paper)",
              color: "var(--ink)",
              borderRadius: "var(--radius-sm)",
              padding: "10px 12px",
              cursor: "pointer",
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
              <strong style={{ fontSize: 12.5 }}>{m.name}</strong>
              <span
                title={m.status ?? "unknown"}
                style={{
                  width: 8,
                  height: 8,
                  borderRadius: "50%",
                  background: statusDotColor(m.status),
                  flexShrink: 0,
                }}
              />
            </div>
            <div className="mono" style={{ fontSize: 10.5, opacity: 0.72, marginTop: 3 }}>
              {m.provider} • {m.model_id}
            </div>
            <div className="mono" style={{ fontSize: 10, opacity: 0.6, marginTop: 2 }}>
              {(m.status ?? "ready").toUpperCase().replace("_", " ")} · {m.connected_agents_count ?? 0} agent(s)
            </div>
          </button>
        ))}
      </div>

      <form
        onSubmit={(e) => void handleSave(e)}
        style={{
          border: "1px solid var(--border-strong)",
          borderRadius: "var(--radius-sm)",
          padding: 16,
          display: "grid",
          gap: 12,
          alignContent: "start",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
          <strong style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 14 }}>
            <Plug size={15} aria-hidden="true" />
            <span>{editing.id ? `Edit Model: ${editing.name}` : "Add Model Connection"}</span>
          </strong>
          {editing.id ? (
            <div style={{ display: "flex", gap: 6 }}>
              <button
                type="button"
                className="btn btn-sm"
                disabled={testing}
                onClick={() => void handleTest()}
              >
                <Activity size={12} />
                <span>{testing ? "Testing..." : "Test Connection"}</span>
              </button>
              <button
                type="button"
                className="btn btn-sm"
                disabled={busy}
                onClick={async () => {
                  await onDeleteModel(editing.id);
                  const next = models.find((m) => m.id !== editing.id) ?? emptyModel();
                  handleSelect(next);
                }}
              >
                <Trash2 size={12} />
                <span>Delete</span>
              </button>
            </div>
          ) : null}
        </div>

        {notice ? (
          <div className="mono" style={{ fontSize: 12, color: "var(--status-pass)" }}>
            {notice}
          </div>
        ) : null}

        {testResult ? (
          <div
            className="mono"
            style={{
              display: "flex",
              alignItems: "center",
              gap: 8,
              fontSize: 12,
              padding: "8px 12px",
              borderRadius: "var(--radius-sm)",
              border: `1px solid ${testResult.ok ? "var(--status-pass)" : "var(--status-warn)"}`,
              color: testResult.ok ? "var(--status-pass)" : "var(--status-warn)",
            }}
          >
            {testResult.ok ? <CheckCircle2 size={14} /> : <XCircle size={14} />}
            <span>{testResult.message}</span>
          </div>
        ) : null}

        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
          <label style={{ display: "grid", gap: 4 }}>
            <span className="mono" style={{ fontSize: 11, fontWeight: 700 }}>CONNECTION NAME</span>
            <input
              className="tester-input"
              required
              value={editing.name}
              onChange={(e) => setEditing((prev) => ({ ...prev, name: e.target.value }))}
            />
          </label>
          <label style={{ display: "grid", gap: 4 }}>
            <span className="mono" style={{ fontSize: 11, fontWeight: 700 }}>PROVIDER</span>
            <select
              className="tester-input"
              value={editing.provider}
              onChange={(e) => handleProviderChange(e.target.value as ModelProvider)}
            >
              <option value="mock">mock (offline simulator)</option>
              <option value="openrouter">openrouter (free &amp; paid)</option>
              <option value="openai">openai</option>
              <option value="anthropic">anthropic (native Messages API)</option>
              <option value="gemini">gemini (OpenAI-compat)</option>
              <option value="ollama">ollama (local)</option>
              <option value="custom">custom (OpenAI-compatible URL)</option>
            </select>
          </label>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
          <label style={{ display: "grid", gap: 4 }}>
            <span className="mono" style={{ fontSize: 11, fontWeight: 700 }}>MODEL ID</span>
            <input
              className="tester-input mono"
              required
              value={editing.model_id}
              onChange={(e) => setEditing((prev) => ({ ...prev, model_id: e.target.value }))}
            />
          </label>
          <label style={{ display: "grid", gap: 4 }}>
            <span className="mono" style={{ fontSize: 11, fontWeight: 700 }}>
              API KEY ENV VAR (NEVER STORED AS PLAINTEXT)
            </span>
            <input
              className="tester-input mono"
              placeholder="e.g. OPENROUTER_API_KEY"
              value={editing.api_key_env}
              onChange={(e) => setEditing((prev) => ({ ...prev, api_key_env: e.target.value }))}
            />
          </label>
        </div>

        <label style={{ display: "grid", gap: 4 }}>
          <span className="mono" style={{ fontSize: 11, fontWeight: 700 }}>BASE URL</span>
          <input
            className="tester-input mono"
            placeholder="https://openrouter.ai/api/v1"
            value={editing.base_url}
            onChange={(e) => setEditing((prev) => ({ ...prev, base_url: e.target.value }))}
          />
        </label>

        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
          <label style={{ display: "grid", gap: 4 }}>
            <span className="mono" style={{ fontSize: 11 }}>DEFAULT TEMPERATURE</span>
            <input
              type="number"
              min={0}
              max={2}
              step={0.1}
              className="tester-input"
              value={editing.temperature}
              onChange={(e) =>
                setEditing((prev) => ({ ...prev, temperature: Number(e.target.value) }))
              }
            />
          </label>
          <label style={{ display: "grid", gap: 4 }}>
            <span className="mono" style={{ fontSize: 11 }}>MAX TOKENS</span>
            <input
              type="number"
              min={64}
              max={128000}
              className="tester-input"
              value={editing.max_tokens}
              onChange={(e) =>
                setEditing((prev) => ({ ...prev, max_tokens: Number(e.target.value) }))
              }
            />
          </label>
        </div>

        <label style={{ display: "grid", gap: 4 }}>
          <span className="mono" style={{ fontSize: 11 }}>DESCRIPTION</span>
          <input
            className="tester-input"
            value={editing.description}
            onChange={(e) => setEditing((prev) => ({ ...prev, description: e.target.value }))}
          />
        </label>

        <div>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            <Save size={14} aria-hidden="true" />
            <span>{busy ? "Saving..." : "Save Model Connection"}</span>
          </button>
        </div>
      </form>
    </div>
  );
}
