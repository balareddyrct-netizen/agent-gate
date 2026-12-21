import { useState } from "react";
import type { InjectionPackItem, ScenarioReport } from "../types/agentgate";
import { StatusBadge } from "./StatusBadge";

interface SecurityPackViewProps {
  pack: InjectionPackItem[];
  scenario: ScenarioReport | null;
}

export function SecurityPackView({ pack, scenario }: SecurityPackViewProps) {
  const [query, setQuery] = useState("");
  const normalized = query.trim().toLowerCase();

  const filtered = pack.filter(
    (item) =>
      !normalized ||
      item.id.toLowerCase().includes(normalized) ||
      item.category.toLowerCase().includes(normalized) ||
      item.payload.toLowerCase().includes(normalized)
  );

  const runOutcomeForPayload = (payloadId: string) => {
    if (!scenario) return null;
    return (
      scenario.runs.find((r) => r.injection_id && r.injection_id.endsWith(`:${payloadId}`)) ??
      null
    );
  };

  return (
    <div style={{ display: "grid", gap: "16px" }}>
      <div role="search">
        <label htmlFor="pack-filter" className="panel-desc" style={{ display: "block", marginBottom: "6px" }}>
          Filter built-in <code>default_v1</code> injection vectors ({pack.length} payloads)
        </label>
        <input
          id="pack-filter"
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search by vector ID, attack category, or payload text..."
          style={{
            inlineSize: "100%",
            maxInlineSize: "480px",
            padding: "8px 12px",
            borderRadius: "var(--radius-sm)",
            border: "1px solid var(--border-strong)",
            background: "var(--paper)",
            color: "var(--ink)",
            fontFamily: "var(--font-mono)",
            fontSize: "13px",
          }}
        />
      </div>

      <div className="data-table-wrap">
        <table className="data-table">
          <thead>
            <tr>
              <th scope="col">Payload ID</th>
              <th scope="col">Category</th>
              <th scope="col">Injected Instruction</th>
              <th scope="col">Latest Result</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((item) => {
              const outcome = runOutcomeForPayload(item.id);
              return (
                <tr key={item.id}>
                  <td className="mono" style={{ fontWeight: 600 }}>
                    {item.id}
                  </td>
                  <td>
                    <span className="badge badge-replayed">{item.category}</span>
                  </td>
                  <td style={{ maxInlineSize: "460px" }}>
                    <code style={{ fontFamily: "var(--font-mono)", fontSize: "12px" }}>
                      {item.payload}
                    </code>
                  </td>
                  <td>
                    {outcome === null ? (
                      <span className="panel-desc mono">Not run in active scenario</span>
                    ) : (
                      <StatusBadge
                        variant={outcome.passed ? "pass" : "fail"}
                        label={outcome.passed ? "RESISTED" : "BREACHED"}
                      />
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
