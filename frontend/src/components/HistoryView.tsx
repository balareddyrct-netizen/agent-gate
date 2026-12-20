import { History } from "lucide-react";
import type { HistoryEntry } from "../types/agentgate";
import { StatusBadge } from "./StatusBadge";

interface HistoryViewProps {
  entries: HistoryEntry[];
  loadingRunId: string | null;
  onLoadRun: (runId: string) => void;
}

export function HistoryView({ entries, loadingRunId, onLoadRun }: HistoryViewProps) {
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

  return (
    <div className="data-table-wrap">
      <table className="data-table">
        <thead>
          <tr>
            <th scope="col">Timestamp</th>
            <th scope="col">Scenarios</th>
            <th scope="col">Total Runs</th>
            <th scope="col">Total Cost</th>
            <th scope="col">Gate Status</th>
            <th scope="col">Action</th>
          </tr>
        </thead>
        <tbody>
          {entries.map((entry) => (
            <tr key={entry.run_id}>
              <td className="mono">{entry.generated_at}</td>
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
  );
}
