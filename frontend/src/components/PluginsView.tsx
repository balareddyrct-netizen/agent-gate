import { useState } from "react";
import { Check, Copy, Puzzle } from "lucide-react";
import type { PluginInfo } from "../types/agentgate";

interface PluginsViewProps {
  plugins: PluginInfo[];
}

export function PluginsView({ plugins }: PluginsViewProps) {
  const [category, setCategory] = useState<string>("all");
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const categories = ["all", ...Array.from(new Set(plugins.map((p) => p.category))).sort()];
  const filtered =
    category === "all" ? plugins : plugins.filter((p) => p.category === category);

  const copyText = (id: string, text: string) => {
    void navigator.clipboard?.writeText(text);
    setCopiedId(id);
    window.setTimeout(() => setCopiedId((prev) => (prev === id ? null : prev)), 1500);
  };

  return (
    <div style={{ display: "grid", gap: 16 }}>
      <div
        style={{
          border: "1px solid var(--border-strong)",
          borderRadius: "var(--radius-sm)",
          padding: 14,
          background: "var(--paper-subtle)",
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 12,
        }}
      >
        <div>
          <strong style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
            <Puzzle size={15} aria-hidden="true" /> Create Your Own Plugin
          </strong>
          <p className="panel-desc" style={{ margin: "4px 0 0" }}>
            Scaffold a pip-installable plugin registered under{" "}
            <code className="mono">agentgate.assertions</code>:
          </p>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <code
            className="mono"
            style={{
              padding: "6px 10px",
              border: "1px solid var(--border-strong)",
              borderRadius: "var(--radius-sm)",
              background: "var(--paper)",
              fontSize: 12,
            }}
          >
            agentgate plugin new my-check
          </code>
          <button
            type="button"
            className="btn"
            onClick={() => copyText("__cli__", "agentgate plugin new my-check")}
          >
            {copiedId === "__cli__" ? <Check size={13} /> : <Copy size={13} />}
            <span>{copiedId === "__cli__" ? "Copied" : "Copy"}</span>
          </button>
        </div>
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }} role="group" aria-label="Filter plugins by category">
        {categories.map((cat) => (
          <button
            key={cat}
            type="button"
            className={category === cat ? "btn btn-primary" : "btn"}
            style={{ padding: "5px 10px", fontSize: 11, textTransform: "uppercase" }}
            onClick={() => setCategory(cat)}
          >
            {cat}
          </button>
        ))}
      </div>

      {filtered.length === 0 ? (
        <div className="empty-state">
          <strong>No plugins in this category</strong>
        </div>
      ) : (
        <div className="data-table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Assertion Type</th>
                <th>Category</th>
                <th>Source</th>
                <th>Description</th>
                <th>YAML Snippet</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((p) => (
                <tr key={p.type}>
                  <td>
                    <code className="mono" style={{ fontWeight: 700 }}>
                      {p.type}
                    </code>
                  </td>
                  <td>
                    <span className="badge badge-replayed">{p.category.toUpperCase()}</span>
                  </td>
                  <td className="mono" style={{ fontSize: 11 }}>
                    {p.source}
                  </td>
                  <td style={{ fontSize: 12 }}>{p.description || "—"}</td>
                  <td>
                    <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                      <pre
                        className="mono"
                        style={{
                          margin: 0,
                          fontSize: 11,
                          padding: "4px 8px",
                          background: "var(--paper-subtle)",
                          border: "1px solid var(--border)",
                          borderRadius: 3,
                        }}
                      >
                        {p.example_yaml}
                      </pre>
                      <button
                        type="button"
                        className="btn"
                        style={{ padding: "4px 7px" }}
                        aria-label={`Copy YAML for ${p.type}`}
                        onClick={() => copyText(p.type, p.example_yaml)}
                      >
                        {copiedId === p.type ? <Check size={12} /> : <Copy size={12} />}
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
