import { Download, FileCode2, Save } from "lucide-react";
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
          </>
        ) : null}
      </div>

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
