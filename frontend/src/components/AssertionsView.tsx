import { useState } from "react";
import { CheckCircle2, Wrench } from "lucide-react";
import { proposeAutofix, type AutoFixResponse } from "../api/client";
import type { ScenarioReport } from "../types/agentgate";
import { StatusBadge } from "./StatusBadge";

interface AssertionsViewProps {
  scenario: ScenarioReport;
}

export function AssertionsView({ scenario }: AssertionsViewProps) {
  const [fixBusy, setFixBusy] = useState(false);
  const [fixResult, setFixResult] = useState<AutoFixResponse | null>(null);
  const [fixError, setFixError] = useState("");

  if (scenario.assertions.length === 0) {
    return (
      <div className="empty-state">
        <strong>No assertions configured</strong>
        <span className="panel-desc">
          Add policy, budget, or injection assertions in this scenario YAML to enforce a CI gate.
        </span>
      </div>
    );
  }

  const handleAutofix = async () => {
    setFixBusy(true);
    setFixError("");
    try {
      const res = await proposeAutofix({
        scenario_report: scenario as unknown as Record<string, unknown>,
      });
      setFixResult(res);
    } catch (err: unknown) {
      setFixError(err instanceof Error ? err.message : "Auto-fix diagnosis failed");
    } finally {
      setFixBusy(false);
    }
  };

  return (
    <div style={{ display: "grid", gap: 14 }}>
      {!scenario.passed ? (
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 10,
            padding: "10px 14px",
            border: "1.5px solid var(--border-strong)",
            borderRadius: "var(--radius-sm)",
            background: "var(--paper-subtle)",
          }}
        >
          <span className="mono" style={{ fontSize: 12 }}>
            Failures detected — run the Auto-Triage Agent for root-cause fixes.
          </span>
          <button
            type="button"
            className="btn btn-primary btn-sm"
            disabled={fixBusy}
            onClick={() => void handleAutofix()}
          >
            <Wrench size={13} aria-hidden="true" />
            <span>{fixBusy ? "Diagnosing..." : "Auto-Fix with Agent"}</span>
          </button>
        </div>
      ) : null}

      {fixError ? <div className="error-banner">{fixError}</div> : null}

      {fixResult && fixResult.diagnoses.length > 0 ? (
        <div
          style={{
            border: "1px solid var(--border-strong)",
            borderRadius: "var(--radius-sm)",
            padding: 12,
            display: "grid",
            gap: 8,
            background: "var(--paper)",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <CheckCircle2 size={14} aria-hidden="true" />
            <strong className="mono" style={{ fontSize: 12 }}>
              AUTO-TRIAGE DIAGNOSIS ({fixResult.diagnoses.length} finding
              {fixResult.diagnoses.length === 1 ? "" : "s"})
            </strong>
          </div>
          <ul style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 4, fontSize: 12.5 }}>
            {fixResult.diagnoses.map((d, idx) => (
              <li key={`${d.assertion_type}-${idx}`}>
                <strong>{d.label}</strong> ({d.pass_rate}): {d.recommendation}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <div className="data-table-wrap">
        <table className="data-table">
          <thead>
            <tr>
              <th scope="col">Assertion</th>
              <th scope="col">Type</th>
              <th scope="col">Pass Rate</th>
              <th scope="col">Threshold</th>
              <th scope="col">Status</th>
              <th scope="col">Failure Evidence</th>
            </tr>
          </thead>
          <tbody>
            {scenario.assertions.map((agg) => {
              const pct = Math.round(agg.pass_rate * 100);
              const reqPct = Math.round(agg.required_pass_rate * 100);
              return (
                <tr key={`${agg.assertion_type}:${agg.assertion_label}`}>
                  <td className="mono">{agg.assertion_label}</td>
                  <td className="mono">{agg.assertion_type}</td>
                  <td>
                    <div style={{ display: "grid", gap: "5px" }}>
                      <span className="mono">
                        {agg.passed_runs}/{agg.total_runs} ({pct}%)
                        {agg.ci_low != null && agg.ci_high != null && agg.total_runs > 1 ? (
                          <span style={{ opacity: 0.65, fontSize: 10.5, marginLeft: 6 }}>
                            95% CI [{Math.round(agg.ci_low * 100)}–{Math.round(agg.ci_high * 100)}%]
                          </span>
                        ) : null}
                      </span>
                      {agg.is_flaky ? (
                        <span
                          className="badge"
                          style={{
                            borderColor: "var(--status-warn)",
                            color: "var(--status-warn)",
                            width: "fit-content",
                            fontSize: 9.5,
                          }}
                        >
                          FLAKY
                        </span>
                      ) : null}
                      <div
                        className="rate-bar-track"
                        role="progressbar"
                        aria-valuenow={pct}
                        aria-valuemin={0}
                        aria-valuemax={100}
                        aria-label={`${agg.assertion_label} pass rate ${pct}%`}
                      >
                        <div className="rate-bar-fill" style={{ width: `${pct}%` }} />
                      </div>
                    </div>
                  </td>
                  <td className="mono">&ge; {reqPct}%</td>
                  <td>
                    <StatusBadge variant={agg.passed ? "pass" : "fail"} />
                  </td>
                  <td>
                    {agg.failures.length === 0 ? (
                      <span className="panel-desc">&mdash;</span>
                    ) : (
                      <div style={{ display: "grid", gap: "6px" }}>
                        {agg.failures.slice(0, 4).map((ev, idx) => (
                          <details
                            className="evidence-box"
                            key={`${ev.run_index}-${ev.step_index ?? "none"}-${idx}`}
                          >
                            <summary>
                              Run #{ev.run_index} &bull; Step {ev.step_index ?? "n/a"}
                              {ev.injection_id ? ` • ${ev.injection_id}` : ""}
                            </summary>
                            <div style={{ padding: "0 12px 12px", display: "grid", gap: "8px" }}>
                              <div className="mono" style={{ fontSize: "12px" }}>
                                Actual: {JSON.stringify(ev.actual)} | Expected:{" "}
                                {JSON.stringify(ev.expected)}
                              </div>
                              {ev.trace_excerpt.length > 0 && (
                                <pre
                                  className="code-block"
                                  role="region"
                                  tabIndex={0}
                                  aria-label={`Trace excerpt for run ${ev.run_index}`}
                                >
                                  <code>{JSON.stringify(ev.trace_excerpt, null, 2)}</code>
                                </pre>
                              )}
                            </div>
                          </details>
                        ))}
                      </div>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
