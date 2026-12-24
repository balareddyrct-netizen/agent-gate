import { useState } from "react";
import { Check, Copy, Download, FileCode2, Save, ShieldCheck } from "lucide-react";
import { fetchComplianceScorecard, type ComplianceResponse } from "../api/client";
import type { ScenarioSummary, SuiteReport } from "../types/agentgate";
import { StatusBadge } from "./StatusBadge";

interface BaselineAndYamlViewProps {
  report: SuiteReport | null;
  selectedMeta: ScenarioSummary | null;
  onInspectYaml: (path: string) => void;
  onSaveBaseline: () => void;
  onExportHtml: () => void;
  savingBaseline: boolean;
}

export function BaselineAndYamlView({
  report,
  selectedMeta,
  onInspectYaml,
  onSaveBaseline,
  onExportHtml,
  savingBaseline,
}: BaselineAndYamlViewProps) {
  const [compliance, setCompliance] = useState<ComplianceResponse | null>(null);
  const [loadingComp, setLoadingComp] = useState(false);
  const [copiedMd, setCopiedMd] = useState(false);

  const handleLoadCompliance = async () => {
    if (!report) return;
    setLoadingComp(true);
    try {
      setCompliance(await fetchComplianceScorecard(report));
    } finally {
      setLoadingComp(false);
    }
  };

  return (
    <div style={{ display: "grid", gap: "20px" }}>
      <div style={{ display: "flex", flexWrap: "wrap", gap: "10px" }}>
        {selectedMeta ? (
          <button
            type="button"
            className="btn"
            onClick={() => onInspectYaml(selectedMeta.path)}
          >
            <FileCode2 size={15} aria-hidden="true" />
            <span>View Scenario YAML ({selectedMeta.name})</span>
          </button>
        ) : null}
        {report ? (
          <>
            <button
              type="button"
              className="btn"
              disabled={savingBaseline}
              onClick={onSaveBaseline}
            >
              <Save size={15} aria-hidden="true" />
              <span>{savingBaseline ? "Saving Baseline..." : "Save Report as Baseline"}</span>
            </button>
            <button type="button" className="btn btn-primary" onClick={onExportHtml}>
              <Download size={15} aria-hidden="true" />
              <span>Download Monochrome HTML Report</span>
            </button>
            <button
              type="button"
              className="btn"
              disabled={loadingComp}
              onClick={() => void handleLoadCompliance()}
            >
              <ShieldCheck size={15} aria-hidden="true" />
              <span>{loadingComp ? "Scoring..." : "OWASP Agentic Scorecard"}</span>
            </button>
          </>
        ) : null}
      </div>

      {compliance ? (
        <div
          style={{
            border: "1.5px solid var(--border-strong)",
            borderRadius: "var(--radius-sm)",
            padding: 14,
            display: "grid",
            gap: 10,
            background: "var(--paper-subtle)",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
            <strong className="mono" style={{ fontSize: 12 }}>
              {compliance.scorecard.framework} — Score:{" "}
              {compliance.scorecard.compliance_score_pct}% (Coverage:{" "}
              {compliance.scorecard.coverage_pct}%)
            </strong>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => {
                void navigator.clipboard?.writeText(compliance.markdown);
                setCopiedMd(true);
                window.setTimeout(() => setCopiedMd(false), 1500);
              }}
            >
              {copiedMd ? <Check size={12} /> : <Copy size={12} />}
              <span>{copiedMd ? "Copied" : "Copy Markdown"}</span>
            </button>
          </div>
          <div className="data-table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">ID</th>
                  <th scope="col">Control</th>
                  <th scope="col">Checks</th>
                  <th scope="col">Status</th>
                </tr>
              </thead>
              <tbody>
                {compliance.scorecard.controls.map((c) => (
                  <tr key={c.control_id}>
                    <td className="mono" style={{ fontWeight: 700 }}>{c.control_id}</td>
                    <td>{c.name}</td>
                    <td className="mono">{c.checks_passed}/{c.checks_evaluated}</td>
                    <td>
                      {c.status === "NOT_TESTED" ? (
                        <span className="badge badge-replayed">NOT TESTED</span>
                      ) : (
                        <StatusBadge variant={c.status === "PASS" ? "pass" : "fail"} />
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}

      {report && report.baseline_deltas.length > 0 ? (
        <div className="data-table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Scenario</th>
                <th scope="col">Pass Rate Delta</th>
                <th scope="col">Cost Delta</th>
                <th scope="col">p95 Latency Delta</th>
                <th scope="col">Status</th>
                <th scope="col">Notes</th>
              </tr>
            </thead>
            <tbody>
              {report.baseline_deltas.map((d) => (
                <tr key={d.scenario_name}>
                  <td className="mono">{d.scenario_name}</td>
                  <td className="mono">{(d.pass_rate_delta * 100).toFixed(1)}%</td>
                  <td className="mono">
                    {d.cost_delta_pct === null || d.cost_delta_pct === undefined
                      ? "n/a"
                      : `${d.cost_delta_pct > 0 ? "+" : ""}${d.cost_delta_pct.toFixed(1)}%`}
                  </td>
                  <td className="mono">
                    {d.latency_delta_pct === null || d.latency_delta_pct === undefined
                      ? "n/a"
                      : `${d.latency_delta_pct > 0 ? "+" : ""}${d.latency_delta_pct.toFixed(1)}%`}
                  </td>
                  <td>
                    <StatusBadge variant={d.passed ? "pass" : "regression"} />
                  </td>
                  <td>{d.regressions.join("; ") || "Within baseline tolerance"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="empty-state">
          <strong>No baseline comparison data yet</strong>
          <span className="panel-desc">
            Save a passing suite run as your baseline, then re-run scenarios to inspect pass-rate,
            cost, and latency deltas here.
          </span>
        </div>
      )}
    </div>
  );
}
