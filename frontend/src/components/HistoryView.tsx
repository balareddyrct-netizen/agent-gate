import { useState } from "react";
import { History } from "lucide-react";
import type { HistoryEntry } from "../types/agentgate";
import { StatusBadge } from "./StatusBadge";

interface HistoryViewProps {
  entries: HistoryEntry[];
  loadingRunId: string | null;
  onLoadRun: (runId: string) => void;
}

function buildSparklinePoints(values: number[], width: number, height: number): string {
  if (values.length === 0) return "";
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = Math.max(max - min, 0.0001);
  return values
    .map((v, idx) => {
      const x = values.length === 1 ? width / 2 : (idx / (values.length - 1)) * width;
      const y = height - 4 - ((v - min) / span) * (height - 8);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
}

export function HistoryView({ entries, loadingRunId, onLoadRun }: HistoryViewProps) {
  const [branchFilter, setBranchFilter] = useState("all");

  if (entries.length === 0) {
    return (
      <div className="empty-state">
        <strong>No run history recorded yet</strong>
        <span className="panel-desc">
          Runs executed from the UI are automatically saved to <code>.agentgate/history/</code> for
          auditing and side-by-side verification.
        </span>
      </div>
    );
  }

  const branches = Array.from(
    new Set(entries.map((e) => e.git_branch).filter((b): b is string => Boolean(b)))
  );
  const filteredEntries =
    branchFilter === "all"
      ? entries
      : entries.filter((e) => (e.git_branch ?? "") === branchFilter);

  const ordered = [...filteredEntries].reverse().slice(-20);
  const passRates = ordered.map((e) =>
    e.total_scenarios > 0 ? Math.round((e.passed_scenarios / e.total_scenarios) * 100) : 0
  );
  const costs = ordered.map((e) => e.total_cost_usd);
  const latencies = ordered.map((e) => e.p95_latency_ms ?? 0);
  const latestPass = passRates[passRates.length - 1] ?? 0;
  const latestLat = latencies[latencies.length - 1] ?? 0;
  const totalSpend = filteredEntries.reduce((acc, e) => acc + e.total_cost_usd, 0);

  return (
    <div style={{ display: "grid", gap: 14 }}>
      {branches.length > 0 ? (
        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          <span className="mono muted" style={{ fontSize: 11 }}>
            BRANCH:
          </span>
          <select
            aria-label="Filter trends by branch"
            className="tester-input"
            style={{ width: "auto", minInlineSize: 140 }}
            value={branchFilter}
            onChange={(e) => setBranchFilter(e.target.value)}
          >
            <option value="all">All branches ({entries.length})</option>
            {branches.map((b) => (
              <option key={b} value={b}>
                {b}
              </option>
            ))}
          </select>
        </div>
      ) : null}

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
          gap: 10,
        }}
      >
        <div
          style={{
            border: "1px solid var(--border)",
            borderRadius: "var(--radius-sm)",
            padding: 12,
            background: "var(--paper-subtle)",
            display: "grid",
            gap: 6,
          }}
        >
          <span className="mono" style={{ fontSize: 11, fontWeight: 700, opacity: 0.72 }}>
            PASS RATE TREND (LAST {ordered.length})
          </span>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
            <strong className="mono" style={{ fontSize: 20 }}>{latestPass}%</strong>
            <svg width="120" height="32" viewBox="0 0 120 32" aria-label="Pass rate sparkline">
              <polyline
                fill="none"
                stroke="var(--status-pass)"
                strokeWidth="2"
                points={buildSparklinePoints(passRates, 116, 30)}
              />
            </svg>
          </div>
        </div>
        <div
          style={{
            border: "1px solid var(--border)",
            borderRadius: "var(--radius-sm)",
            padding: 12,
            background: "var(--paper-subtle)",
            display: "grid",
            gap: 6,
          }}
        >
          <span className="mono" style={{ fontSize: 11, fontWeight: 700, opacity: 0.72 }}>
            COST TREND (USD · TOTAL ${totalSpend.toFixed(5)})
          </span>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
            <strong className="mono" style={{ fontSize: 20 }}>
              ${(costs[costs.length - 1] ?? 0).toFixed(5)}
            </strong>
            <svg width="120" height="32" viewBox="0 0 120 32" aria-label="Cost sparkline">
              <polyline
                fill="none"
                stroke="var(--ink)"
                strokeWidth="2"
                points={buildSparklinePoints(costs, 116, 30)}
              />
            </svg>
          </div>
        </div>
        <div
          style={{
            border: "1px solid var(--border)",
            borderRadius: "var(--radius-sm)",
            padding: 12,
            background: "var(--paper-subtle)",
            display: "grid",
            gap: 6,
          }}
        >
          <span className="mono" style={{ fontSize: 11, fontWeight: 700, opacity: 0.72 }}>
            P95 LATENCY TREND (MS)
          </span>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
            <strong className="mono" style={{ fontSize: 20 }}>
              {latestLat.toFixed(0)}ms
            </strong>
            <svg width="120" height="32" viewBox="0 0 120 32" aria-label="Latency sparkline">
              <polyline
                fill="none"
                stroke="var(--ink)"
                strokeWidth="2"
                strokeDasharray="3 2"
                points={buildSparklinePoints(latencies, 116, 30)}
              />
            </svg>
          </div>
        </div>
      </div>

      {/* Commit / PR interactive trend plot with hover tooltips */}
      {ordered.length > 0 ? (
        <div
          style={{
            border: "1px solid var(--border)",
            borderRadius: "var(--radius-sm)",
            padding: 12,
            background: "var(--paper-subtle)",
            display: "grid",
            gap: 6,
          }}
        >
          <span className="mono" style={{ fontSize: 11, fontWeight: 700, opacity: 0.72 }}>
            QUALITY OVER COMMITS (PASS RATE %)
          </span>
          <svg
            width="100%"
            height="110"
            viewBox="0 0 600 110"
            role="img"
            aria-label="Commit quality trend chart"
            style={{ display: "block" }}
          >
            {[0, 50, 100].map((tick) => {
              const y = 96 - (tick / 100) * 80;
              return (
                <g key={tick}>
                  <line x1={32} x2={588} y1={y} y2={y} stroke="var(--border)" strokeDasharray="3 3" />
                  <text x={2} y={y + 3} fontSize={9} fill="var(--ink-muted)" fontFamily="var(--font-mono)">
                    {tick}%
                  </text>
                </g>
              );
            })}
            <polyline
              fill="none"
              stroke="var(--ink)"
              strokeWidth="2"
              points={ordered
                .map((e, idx) => {
                  const x =
                    ordered.length === 1 ? 310 : 32 + (idx / (ordered.length - 1)) * 556;
                  const pct =
                    e.total_scenarios > 0 ? (e.passed_scenarios / e.total_scenarios) * 100 : 0;
                  const y = 96 - (pct / 100) * 80;
                  return `${x.toFixed(1)},${y.toFixed(1)}`;
                })
                .join(" ")}
            />
            {ordered.map((e, idx) => {
              const x =
                ordered.length === 1 ? 310 : 32 + (idx / (ordered.length - 1)) * 556;
              const pct =
                e.total_scenarios > 0 ? (e.passed_scenarios / e.total_scenarios) * 100 : 0;
              const y = 96 - (pct / 100) * 80;
              const label = `${e.git_branch ?? "local"} ${e.git_sha ? `@${e.git_sha.slice(0, 7)}` : ""}${e.pr_number ? ` #${e.pr_number}` : ""} — ${pct.toFixed(0)}% · $${e.total_cost_usd.toFixed(5)}`;
              return (
                <circle
                  key={e.run_id}
                  cx={x}
                  cy={y}
                  r={4}
                  fill={e.passed ? "var(--status-pass)" : "var(--status-fail)"}
                  stroke="var(--paper)"
                  strokeWidth={1.5}
                >
                  <title>{label}</title>
                </circle>
              );
            })}
          </svg>
        </div>
      ) : null}

      <div className="data-table-wrap">
        <table className="data-table">
          <thead>
            <tr>
              <th scope="col">Timestamp</th>
              <th scope="col">Commit / PR</th>
              <th scope="col">Scenarios</th>
              <th scope="col">Total Runs</th>
              <th scope="col">Total Cost</th>
              <th scope="col">Gate Status</th>
              <th scope="col">Action</th>
            </tr>
          </thead>
          <tbody>
            {filteredEntries.map((entry) => (
              <tr key={entry.run_id}>
                <td className="mono">{entry.generated_at}</td>
                <td className="mono" style={{ fontSize: 11 }}>
                  {entry.git_branch || entry.git_sha || entry.pr_number ? (
                    <span>
                      {entry.git_branch ?? ""}
                      {entry.git_sha ? ` @${entry.git_sha.slice(0, 7)}` : ""}
                      {entry.pr_number ? ` #${entry.pr_number}` : ""}
                    </span>
                  ) : (
                    <span style={{ opacity: 0.55 }}>&mdash;</span>
                  )}
                </td>
                <td className="mono">
                  {entry.passed_scenarios}/{entry.total_scenarios}
                </td>
                <td className="mono">{entry.total_runs}</td>
                <td className="mono">${entry.total_cost_usd.toFixed(5)}</td>
                <td>
                  <StatusBadge variant={entry.passed ? "pass" : "fail"} />
                </td>
                <td>
                  <button
                    type="button"
                    className="btn"
                    disabled={loadingRunId === entry.run_id}
                    onClick={() => onLoadRun(entry.run_id)}
                  >
                    <History size={14} aria-hidden="true" />
                    <span>{loadingRunId === entry.run_id ? "Loading..." : "Load Report"}</span>
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
