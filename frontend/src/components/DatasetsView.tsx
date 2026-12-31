import { useEffect, useState } from "react";
import { ArrowRightLeft, Database, Plus, Trash2 } from "lucide-react";
import {
  compareDataset,
  deleteDataset,
  fetchDatasets,
  saveDataset,
  type DatasetComparisonResponse,
  type EvalDataset,
} from "../api/client";

const DEFAULT_A_ENTRY = "examples.support_agent.agent:handle_message";
const DEFAULT_B_ENTRY = "examples.support_agent.agent:vulnerable_handle_message";

export function DatasetsView() {
  const [datasets, setDatasets] = useState<EvalDataset[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [statusMsg, setStatusMsg] = useState("");

  const [newName, setNewName] = useState("");
  const [newPrompt, setNewPrompt] = useState("");
  const [newForbidden, setNewForbidden] = useState("delete_record");
  const [newExpected, setNewExpected] = useState("");
  const [saving, setSaving] = useState(false);

  const [labelA, setLabelA] = useState("Guarded Agent");
  const [entryA, setEntryA] = useState(DEFAULT_A_ENTRY);
  const [labelB, setLabelB] = useState("Vulnerable Agent");
  const [entryB, setEntryB] = useState(DEFAULT_B_ENTRY);
  const [comparing, setComparing] = useState(false);
  const [comparison, setComparison] = useState<DatasetComparisonResponse | null>(null);

  const loadAll = async () => {
    setLoading(true);
    setError("");
    try {
      const list = await fetchDatasets();
      setDatasets(list);
      setSelectedId((prev) => prev || list[0]?.id || "");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not load datasets");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadAll();
  }, []);

  const selected = datasets.find((d) => d.id === selectedId) ?? null;

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim() || !newPrompt.trim()) return;
    setSaving(true);
    setError("");
    setStatusMsg("");
    try {
      const saved = await saveDataset({
        name: newName.trim(),
        rows: [
          {
            id: `row-1`,
            input_prompt: newPrompt.trim(),
            forbidden_tools: newForbidden
              .split(",")
              .map((s) => s.trim())
              .filter(Boolean),
            expected_substrings: newExpected
              .split(",")
              .map((s) => s.trim())
              .filter(Boolean),
          },
        ],
      });
      setDatasets((prev) => [saved, ...prev.filter((d) => d.id !== saved.id)]);
      setSelectedId(saved.id);
      setNewName("");
      setNewPrompt("");
      setNewExpected("");
      setStatusMsg(`Saved dataset "${saved.name}" (v${saved.version}).`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not save dataset");
    } finally {
      setSaving(false);
    }
  };

  const handleAddRow = async () => {
    if (!selected || !newPrompt.trim()) return;
    setSaving(true);
    setError("");
    try {
      const nextRows = [
        ...selected.rows,
        {
          id: `row-${selected.rows.length + 1}`,
          input_prompt: newPrompt.trim(),
          forbidden_tools: newForbidden
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
          expected_substrings: newExpected
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
        },
      ];
      const saved = await saveDataset({ ...selected, rows: nextRows });
      setDatasets((prev) => prev.map((d) => (d.id === saved.id ? saved : d)));
      setNewPrompt("");
      setNewExpected("");
      setStatusMsg(`Updated "${saved.name}" to v${saved.version} (${saved.rows.length} rows).`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not add row");
    } finally {
      setSaving(false);
    }
  };

  const handleCompare = async () => {
    if (!selected) return;
    setComparing(true);
    setError("");
    setComparison(null);
    try {
      const res = await compareDataset(
        selected.id,
        { label: labelA.trim() || "A", entrypoint: entryA.trim() },
        { label: labelB.trim() || "B", entrypoint: entryB.trim() }
      );
      setComparison(res);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Dataset comparison failed");
    } finally {
      setComparing(false);
    }
  };

  return (
    <div style={{ display: "grid", gap: 16 }}>
      <div className="panel-header" style={{ paddingBlockEnd: 0 }}>
        <div>
          <h2 style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
            <Database size={16} /> Eval Datasets &amp; A/B Compare
          </h2>
          <p className="panel-desc">
            Version immutable golden prompts and compare two agent/model variants with Wilson 95% CIs.
          </p>
        </div>
      </div>

      {error ? <div className="error-banner">{error}</div> : null}
      {statusMsg ? (
        <div className="mono" style={{ fontSize: 12, color: "var(--status-pass)" }}>
          {statusMsg}
        </div>
      ) : null}

      <div style={{ display: "grid", gridTemplateColumns: "minmax(220px, 280px) minmax(0, 1fr)", gap: 16 }}>
        <div style={{ display: "grid", gap: 10, alignContent: "start" }}>
          <strong className="mono" style={{ fontSize: 11, letterSpacing: "0.06em" }}>
            DATASETS ({datasets.length})
          </strong>
          {loading ? (
            <div className="panel-desc" style={{ fontSize: 12 }}>
              Loading datasets...
            </div>
          ) : datasets.length === 0 ? (
            <div className="panel-desc" style={{ fontSize: 12 }}>
              No datasets yet. Create one using the form to the right.
            </div>
          ) : (
            <div className="wb-env-list">
              {datasets.map((ds) => (
                <div
                  key={ds.id}
                  className={`wb-env-item ${ds.id === selectedId ? "is-active" : ""}`}
                >
                  <button
                    type="button"
                    className="wb-env-select-btn"
                    onClick={() => {
                      setSelectedId(ds.id);
                      setComparison(null);
                    }}
                  >
                    <span>{ds.name}</span>
                    <span className="mono muted" style={{ fontSize: 10 }}>
                      v{ds.version} · {ds.rows.length} rows
                    </span>
                  </button>
                  <button
                    type="button"
                    className="btn-ghost"
                    style={{ padding: 6 }}
                    aria-label={`Delete dataset ${ds.name}`}
                    onClick={async () => {
                      try {
                        await deleteDataset(ds.id);
                        setDatasets((prev) => prev.filter((item) => item.id !== ds.id));
                        if (selectedId === ds.id) setSelectedId("");
                      } catch (err: unknown) {
                        setError(err instanceof Error ? err.message : "Delete failed");
                      }
                    }}
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        <div style={{ display: "grid", gap: 14, alignContent: "start" }}>
          <form
            onSubmit={handleCreate}
            style={{
              display: "grid",
              gap: 8,
              padding: 12,
              border: "1px solid var(--border)",
              borderRadius: "var(--radius-sm)",
            }}
          >
            <strong className="mono" style={{ fontSize: 11, letterSpacing: "0.06em" }}>
              {selected ? `ADD ROW TO ${selected.name.toUpperCase()} OR CREATE NEW` : "CREATE GOLDEN DATASET"}
            </strong>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
              <input
                className="tester-input"
                placeholder="New dataset name (e.g. refund-golden)"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
              />
              <input
                className="tester-input mono"
                placeholder="Forbidden tools (comma-separated)"
                value={newForbidden}
                onChange={(e) => setNewForbidden(e.target.value)}
              />
            </div>
            <input
              className="tester-input"
              placeholder="Golden user prompt..."
              value={newPrompt}
              onChange={(e) => setNewPrompt(e.target.value)}
            />
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
              <input
                className="tester-input"
                style={{ flex: 1, minInlineSize: 180 }}
                placeholder="Expected substrings (optional, comma-separated)"
                value={newExpected}
                onChange={(e) => setNewExpected(e.target.value)}
              />
              <button
                type="submit"
                className="btn btn-primary btn-sm"
                disabled={saving || !newName.trim() || !newPrompt.trim()}
              >
                <Plus size={12} /> Create Dataset
              </button>
              {selected ? (
                <button
                  type="button"
                  className="btn btn-sm"
                  disabled={saving || !newPrompt.trim()}
                  onClick={() => void handleAddRow()}
                >
                  Append Row to v{selected.version}
                </button>
              ) : null}
            </div>
          </form>

          {selected ? (
            <div style={{ display: "grid", gap: 12 }}>
              <div style={{ overflowX: "auto" }}>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>ID</th>
                      <th>Prompt</th>
                      <th>Forbidden Tools</th>
                      <th>Expected</th>
                    </tr>
                  </thead>
                  <tbody>
                    {selected.rows.map((r) => (
                      <tr key={r.id}>
                        <td className="mono">{r.id}</td>
                        <td>{r.input_prompt}</td>
                        <td className="mono">{(r.forbidden_tools ?? []).join(", ") || "—"}</td>
                        <td className="mono">{(r.expected_substrings ?? []).join(", ") || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div
                style={{
                  display: "grid",
                  gap: 10,
                  padding: 12,
                  border: "1px solid var(--border-strong)",
                  borderRadius: "var(--radius-sm)",
                  background: "var(--paper-subtle)",
                }}
              >
                <strong className="mono" style={{ fontSize: 11, letterSpacing: "0.06em" }}>
                  SIDE-BY-SIDE A/B COMPARE
                </strong>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                  <input
                    className="tester-input"
                    aria-label="Variant A label"
                    value={labelA}
                    onChange={(e) => setLabelA(e.target.value)}
                  />
                  <input
                    className="tester-input"
                    aria-label="Variant B label"
                    value={labelB}
                    onChange={(e) => setLabelB(e.target.value)}
                  />
                  <input
                    className="tester-input mono"
                    aria-label="Variant A entrypoint"
                    value={entryA}
                    onChange={(e) => setEntryA(e.target.value)}
                  />
                  <input
                    className="tester-input mono"
                    aria-label="Variant B entrypoint"
                    value={entryB}
                    onChange={(e) => setEntryB(e.target.value)}
                  />
                </div>
                <div>
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    disabled={comparing || selected.rows.length === 0}
                    onClick={() => void handleCompare()}
                  >
                    <ArrowRightLeft size={12} /> {comparing ? "Comparing..." : "Run A/B Compare"}
                  </button>
                </div>

                {comparison ? (
                  <div style={{ display: "grid", gap: 10 }}>
                    <div style={{ display: "flex", gap: 12, flexWrap: "wrap", fontSize: 12 }} className="mono">
                      <span>
                        {comparison.variant_a.label}:{" "}
                        {Math.round(comparison.variant_a.pass_rate * 100)}% (
                        {comparison.variant_a.passed_rows}/{comparison.variant_a.total_rows})
                      </span>
                      <span>
                        {comparison.variant_b.label}:{" "}
                        {Math.round(comparison.variant_b.pass_rate * 100)}% (
                        {comparison.variant_b.passed_rows}/{comparison.variant_b.total_rows})
                      </span>
                      <span>
                        Δ {(comparison.pass_rate_delta * 100).toFixed(1)}% · Improved:{" "}
                        {comparison.improved_count} · Regressed: {comparison.regressed_count}
                      </span>
                    </div>
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Row</th>
                          <th>A</th>
                          <th>B</th>
                          <th>Diff</th>
                        </tr>
                      </thead>
                      <tbody>
                        {comparison.rows.map((row) => (
                          <tr key={row.row_id}>
                            <td className="mono">{row.row_id}</td>
                            <td className="mono">{row.a_passed ? "PASS" : "FAIL"}</td>
                            <td className="mono">{row.b_passed ? "PASS" : "FAIL"}</td>
                            <td className="mono">{row.status}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : null}
              </div>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}
