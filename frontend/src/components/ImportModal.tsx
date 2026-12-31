import { useRef, useState } from "react";
import { FileJson, Upload, X } from "lucide-react";
import {
  importRemoteTraceToScenario,
  importTraceToScenario,
  type RemoteTraceProvider,
  type TraceImportResponse,
} from "../api/client";
import { parseCurlOrJson, type RequestTabState } from "../utils/workbench";

interface ImportModalProps {
  open: boolean;
  onClose: () => void;
  onImportRequest: (partial: Partial<RequestTabState>, label: string) => void;
  onTriggerJsonFile: () => void;
  onImportTraceYaml?: (yamlContent: string, label: string) => void;
}

type ImportTab = "request" | "trace";

export function ImportModal({
  open,
  onClose,
  onImportRequest,
  onTriggerJsonFile,
  onImportTraceYaml,
}: ImportModalProps) {
  const [tab, setTab] = useState<ImportTab>("request");
  const [raw, setRaw] = useState("");
  const [error, setError] = useState("");

  const [traceRaw, setTraceRaw] = useState("");
  const [traceSource, setTraceSource] = useState<"local" | RemoteTraceProvider>("local");
  const [remoteTraceId, setRemoteTraceId] = useState("");
  const [remoteProject, setRemoteProject] = useState("");
  const [traceName, setTraceName] = useState("");
  const [tracePrompt, setTracePrompt] = useState("Replay imported production trace");
  const [traceBusy, setTraceBusy] = useState(false);
  const [traceResult, setTraceResult] = useState<TraceImportResponse | null>(null);
  const traceFileRef = useRef<HTMLInputElement | null>(null);

  if (!open) return null;

  let previewSummary = "";
  if (raw.trim()) {
    try {
      const parsed = parseCurlOrJson(raw);
      previewSummary = `Detected ${parsed.kind.toUpperCase()} → ${parsed.summary}`;
    } catch {
      previewSummary = "";
    }
  }

  const handleImport = () => {
    try {
      const parsed = parseCurlOrJson(raw);
      setError("");
      setRaw("");
      onImportRequest(parsed.request, parsed.summary);
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to parse input");
    }
  };

  const handleConvertTrace = async () => {
    setError("");
    setTraceResult(null);
    if (traceSource !== "local") {
      if (traceSource === "langfuse" && !remoteTraceId.trim()) {
        setError("Enter a Langfuse trace ID.");
        return;
      }
      if (traceSource !== "langfuse" && !remoteProject.trim()) {
        setError(`Enter a ${traceSource === "langsmith" ? "LangSmith" : "Phoenix"} project name.`);
        return;
      }
      setTraceBusy(true);
      try {
        const res = await importRemoteTraceToScenario({
          provider: traceSource,
          trace_id: remoteTraceId.trim() || undefined,
          project: remoteProject.trim() || undefined,
          name: traceName.trim() || undefined,
          prompt: tracePrompt.trim() || "Replay imported production trace",
        });
        setTraceResult(res);
      } catch (err: unknown) {
        setError(err instanceof Error ? err.message : "Remote trace import failed");
      } finally {
        setTraceBusy(false);
      }
      return;
    }

    let parsed: unknown;
    try {
      parsed = JSON.parse(traceRaw);
    } catch {
      setError("Trace input must be valid JSON (OTLP resourceSpans, AgentGate trace, or array).");
      return;
    }
    setTraceBusy(true);
    try {
      const res = await importTraceToScenario({
        trace: parsed,
        name: traceName.trim() || undefined,
        prompt: tracePrompt.trim() || "Replay imported production trace",
      });
      setTraceResult(res);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Trace import failed");
    } finally {
      setTraceBusy(false);
    }
  };

  const handleTraceFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const text = await file.text();
    setTraceRaw(text);
    setTraceResult(null);
    setError("");
    e.target.value = "";
  };

  return (
    <div
      className="wb-modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Import agent or API"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="wb-modal">
        <div className="wb-modal-head">
          <div>
            <h2>Bring in the agent, API, or production trace</h2>
            <p className="muted" style={{ margin: "4px 0 0", fontSize: 12 }}>
              Import a cURL/request into a workbench tab, or convert an OTLP/JSON trace into a replay YAML.
            </p>
          </div>
          <button
            type="button"
            className="btn-ghost"
            onClick={onClose}
            aria-label="Close import modal"
          >
            <X size={16} />
          </button>
        </div>

        <div className="wb-modal-body" style={{ display: "grid", gap: 12 }}>
          <div role="tablist" aria-label="Import mode" style={{ display: "flex", gap: 6 }}>
            <button
              type="button"
              role="tab"
              aria-selected={tab === "request"}
              className={`btn btn-sm ${tab === "request" ? "btn-primary" : ""}`}
              onClick={() => {
                setTab("request");
                setError("");
              }}
            >
              cURL / Request JSON
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === "trace"}
              className={`btn btn-sm ${tab === "trace" ? "btn-primary" : ""}`}
              onClick={() => {
                setTab("trace");
                setError("");
              }}
            >
              <FileJson size={12} /> Import Trace (OTLP / JSON)
            </button>
          </div>

          {tab === "request" ? (
            <>
              <textarea
                className="wb-import-textarea"
                rows={7}
                value={raw}
                onChange={(e) => {
                  setRaw(e.target.value);
                  if (error) setError("");
                }}
                placeholder={
                  'Paste a cURL command or AgentGate test JSON...\n\nExample:\ncurl -X POST https://your-agent.example.com/invoke \\\n  -H "Authorization: Bearer sk-..." \\\n  -d \'{"prompt": "Order ORD-1042 arrived damaged."}\''
                }
              />

              {previewSummary && (
                <div className="wb-import-preview">
                  <span className="mono">{previewSummary}</span>
                </div>
              )}
              {error && <div className="error-banner">{error}</div>}

              <div className="wb-drop-zone">
                <Upload size={18} />
                <div>
                  <strong>Import a saved AgentGate report JSON</strong>
                  <p className="muted" style={{ margin: "2px 0 0", fontSize: 11 }}>
                    Loads assertions, OTel spans, and evidence directly into the viewer.
                  </p>
                </div>
                <button
                  type="button"
                  className="btn-ghost"
                  onClick={() => {
                    onClose();
                    onTriggerJsonFile();
                  }}
                >
                  Select JSON File
                </button>
              </div>
            </>
          ) : (
            <div style={{ display: "grid", gap: 10 }}>
              <div style={{ display: "grid", gridTemplateColumns: "0.9fr 1fr 1.3fr", gap: 8 }}>
                <select
                  className="tester-input"
                  aria-label="Trace source provider"
                  value={traceSource}
                  onChange={(e) => {
                    setTraceSource(e.target.value as "local" | RemoteTraceProvider);
                    setTraceResult(null);
                    setError("");
                  }}
                >
                  <option value="local">Local JSON / OTLP</option>
                  <option value="langfuse">Langfuse</option>
                  <option value="langsmith">LangSmith</option>
                  <option value="phoenix">Arize Phoenix</option>
                </select>
                <input
                  className="tester-input"
                  placeholder="Scenario name (optional)"
                  value={traceName}
                  onChange={(e) => setTraceName(e.target.value)}
                />
                <input
                  className="tester-input"
                  placeholder="Replay prompt"
                  value={tracePrompt}
                  onChange={(e) => setTracePrompt(e.target.value)}
                />
              </div>

              {traceSource === "local" ? (
                <>
                  <textarea
                    className="wb-import-textarea mono"
                    rows={6}
                    aria-label="Trace JSON input"
                    value={traceRaw}
                    onChange={(e) => {
                      setTraceRaw(e.target.value);
                      setTraceResult(null);
                      if (error) setError("");
                    }}
                    placeholder='Paste OTLP JSON (resourceSpans), an AgentGate Trace/SuiteReport, or an array of tool/llm observations...'
                  />
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                    <input
                      ref={traceFileRef}
                      type="file"
                      accept=".json,application/json"
                      style={{ display: "none" }}
                      onChange={(e) => void handleTraceFile(e)}
                    />
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => traceFileRef.current?.click()}
                    >
                      <Upload size={12} /> Load .json File
                    </button>
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      disabled={!traceRaw.trim() || traceBusy}
                      onClick={() => void handleConvertTrace()}
                    >
                      {traceBusy ? "Converting..." : "Convert Trace → Scenario"}
                    </button>
                  </div>
                </>
              ) : (
                <div style={{ display: "grid", gap: 8 }}>
                  {traceSource === "langfuse" ? (
                    <input
                      className="tester-input mono"
                      aria-label="Langfuse trace ID"
                      placeholder="Langfuse Trace ID (e.g. tr_12345)"
                      value={remoteTraceId}
                      onChange={(e) => {
                        setRemoteTraceId(e.target.value);
                        setTraceResult(null);
                      }}
                    />
                  ) : (
                    <input
                      className="tester-input mono"
                      aria-label="Remote project name"
                      placeholder={
                        traceSource === "langsmith"
                          ? "LangSmith project name"
                          : "Arize Phoenix project name"
                      }
                      value={remoteProject}
                      onChange={(e) => {
                        setRemoteProject(e.target.value);
                        setTraceResult(null);
                      }}
                    />
                  )}
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                    <span className="mono muted" style={{ fontSize: 11 }}>
                      {traceSource === "langfuse"
                        ? "Uses LANGFUSE_HOST / PUBLIC_KEY / SECRET_KEY on server"
                        : traceSource === "langsmith"
                          ? "Uses LANGSMITH_API_KEY on server"
                          : "Uses PHOENIX_ENDPOINT (optional PHOENIX_API_KEY) on server"}
                    </span>
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      disabled={
                        traceBusy ||
                        (traceSource === "langfuse" ? !remoteTraceId.trim() : !remoteProject.trim())
                      }
                      onClick={() => void handleConvertTrace()}
                    >
                      {traceBusy ? "Fetching..." : "Fetch & Convert Trace"}
                    </button>
                  </div>
                </div>
              )}
              {error && <div className="error-banner">{error}</div>}
              {traceResult && (
                <div style={{ display: "grid", gap: 8 }}>
                  <div style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
                    <span className="badge badge-pass-accent mono">
                      {traceResult.format.toUpperCase()}
                    </span>
                    <span className="mono muted" style={{ fontSize: 11.5 }}>
                      {traceResult.tool_calls_imported} tool · {traceResult.llm_calls_imported} LLM ·{" "}
                      {traceResult.assertions_count} assertions inferred
                    </span>
                  </div>
                  <pre className="code-block" style={{ maxBlockSize: 180, overflow: "auto" }}>
                    <code>{traceResult.yaml_content}</code>
                  </pre>
                </div>
              )}
            </div>
          )}
        </div>

        <div className="wb-modal-foot">
          <button type="button" className="btn-ghost" onClick={onClose}>
            Cancel
          </button>
          {tab === "request" ? (
            <button
              type="button"
              className="btn-primary"
              onClick={handleImport}
              disabled={!raw.trim()}
            >
              Import into New Tab
            </button>
          ) : (
            <button
              type="button"
              className="btn-primary"
              disabled={!traceResult || !onImportTraceYaml}
              onClick={() => {
                if (!traceResult || !onImportTraceYaml) return;
                onImportTraceYaml(traceResult.yaml_content, traceResult.name);
                setTraceRaw("");
                setTraceResult(null);
                onClose();
              }}
            >
              Open in Scenario Builder
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
