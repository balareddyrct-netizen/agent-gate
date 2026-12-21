import { useState } from "react";
import { Check, Copy, Link2 } from "lucide-react";
import type { ScenarioReport, SuiteReport } from "../types/agentgate";
import { StatusBadge } from "./StatusBadge";

interface DiffCompareViewProps {
  report: SuiteReport;
  scenario: ScenarioReport;
  latestRunId?: string | null;
}

function fmtPct(delta: number | null | undefined): string {
  if (delta == null || Number.isNaN(delta)) return "n/a";
  const sign = delta > 0 ? "+" : "";
  return `${sign}${delta.toFixed(1)}%`;
}

export function DiffCompareView({ report, scenario, latestRunId }: DiffCompareViewProps) {
  const [copiedLink, setCopiedLink] = useState(false);
  const delta = report.baseline_deltas.find((d) => d.scenario_name === scenario.scenario_name);

  const shareUrl =
    latestRunId && typeof window !== "undefined"
      ? `${window.location.origin}/#/trace/${encodeURIComponent(latestRunId)}`
      : null;

  const copyShare = () => {
    if (!shareUrl) return;
    void navigator.clipboard?.writeText(shareUrl);
    setCopiedLink(true);
    window.setTimeout(() => setCopiedLink(false), 1600);
  };

  return (
    <div style={{ display: "grid", gap: 14 }}>
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 10,
          padding: "10px 14px",
          border: "1px solid var(--border)",
          borderRadius: "var(--radius-sm)",
          background: "var(--paper-subtle)",
        }}
      >
        <div style={{ display: "flex", flexWrap: "wrap", gap: 14, alignItems: "center" }}>
          <strong className="mono" style={{ fontSize: 12 }}>
            REGRESSION DIFF
          </strong>
          {delta ? (
            <>
              <StatusBadge variant={delta.passed ? "pass" : "regression"} />
              <span
                className="mono"
                style={{
                  fontSize: 12,
                  color:
                    (delta.cost_delta_pct ?? 0) > 15 ? "var(--status-fail)" : "var(--ink)",
                }}
              >
                Cost vs main: <strong>{fmtPct(delta.cost_delta_pct)}</strong>
              </span>
              <span
                className="mono"
                style={{
                  fontSize: 12,
                  color:
                    (delta.latency_delta_pct ?? 0) > 25 ? "var(--status-warn)" : "var(--ink)",
                }}
              >
                p95 vs main: <strong>{fmtPct(delta.latency_delta_pct)}</strong>
              </span>
            </>
          ) : (
            <span className="mono" style={{ fontSize: 11, opacity: 0.72 }}>
              Save a baseline to unlock cost &amp; latency regression deltas.
            </span>
          )}
        </div>

        {shareUrl ? (
          <button type="button" className="btn btn-sm" onClick={copyShare}>
            {copiedLink ? <Check size={12} /> : <Link2 size={12} />}
            <span>{copiedLink ? "Trace Link Copied" : "Share Trace Link"}</span>
            {!copiedLink && <Copy size={11} aria-hidden="true" />}
          </button>
        ) : null}
      </div>

      {delta && !delta.passed && delta.regressions.length > 0 ? (
        <div className="error-banner" role="alert">
          <ul style={{ margin: 0, paddingInlineStart: 18, fontSize: 12 }}>
            {delta.regressions.map((msg, i) => (
              <li key={i}>{msg}</li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
