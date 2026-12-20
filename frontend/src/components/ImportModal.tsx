import { useState } from "react";
import { Upload, X } from "lucide-react";
import { parseCurlOrJson, type RequestTabState } from "../utils/workbench";

interface ImportModalProps {
  open: boolean;
  onClose: () => void;
  onImportRequest: (partial: Partial<RequestTabState>, label: string) => void;
  onTriggerJsonFile: () => void;
}

export function ImportModal({
  open,
  onClose,
  onImportRequest,
  onTriggerJsonFile,
}: ImportModalProps) {
  const [raw, setRaw] = useState("");
  const [error, setError] = useState("");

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
            <h2>Bring in the agent or API you want to test or debug</h2>
            <p className="muted" style={{ margin: "4px 0 0", fontSize: 12 }}>
              Every request opens ready to send in a new workbench tab.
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

        <div className="wb-modal-body">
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
        </div>

        <div className="wb-modal-foot">
          <button type="button" className="btn-ghost" onClick={onClose}>
            Cancel
          </button>
          <button type="button" className="btn-primary" onClick={handleImport} disabled={!raw.trim()}>
            Import into New Tab
          </button>
        </div>
      </div>
    </div>
  );
}
