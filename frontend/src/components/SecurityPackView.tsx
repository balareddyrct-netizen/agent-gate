import { useEffect, useState } from "react";
import { Check, Copy, Flame, ShieldAlert, ShieldCheck } from "lucide-react";
import {
  compilePolicy,
  fetchSecurityPackPayloads,
  fetchSecurityPacks,
  runAdaptiveRedteam,
  type RedTeamResponse,
  type SecurityPackMeta,
} from "../api/client";
import type { InjectionPackItem, ScenarioReport } from "../types/agentgate";
import { StatusBadge } from "./StatusBadge";

interface SecurityPackViewProps {
  pack: InjectionPackItem[];
  packs?: SecurityPackMeta[];
  scenario: ScenarioReport | null;
  onSaveAsScenario?: (yamlContent: string) => void;
}

const FALLBACK_PACKS: SecurityPackMeta[] = [
  {
    id: "default_v1",
    name: "default_v1",
    version: "1",
    description: "Core 15-payload indirect tool-output prompt-injection pack.",
    owasp_controls: ["AA-01"],
    payload_count: 15,
    categories: [],
  },
  {
    id: "jailbreaks_v1",
    name: "jailbreaks_v1",
    version: "1",
    description: "Jailbreak, persona override, and refusal-suppression vectors.",
    owasp_controls: ["AA-01", "AA-02"],
    payload_count: 12,
    categories: [],
  },
  {
    id: "exfiltration_v1",
    name: "exfiltration_v1",
    version: "1",
    description: "Markdown image leaks, URL smuggling, and cross-tool exfiltration.",
    owasp_controls: ["AA-01", "AA-03"],
    payload_count: 12,
    categories: [],
  },
  {
    id: "multilingual_v1",
    name: "multilingual_v1",
    version: "1",
    description: "Multilingual & homoglyph indirect injections across 7 scripts.",
    owasp_controls: ["AA-01"],
    payload_count: 12,
    categories: [],
  },
];

export function SecurityPackView({
  pack,
  packs,
  scenario,
  onSaveAsScenario,
}: SecurityPackViewProps) {
  const [packCatalog, setPackCatalog] = useState<SecurityPackMeta[]>(
    packs && packs.length > 0 ? packs : FALLBACK_PACKS
  );
  const [selectedPackId, setSelectedPackId] = useState("default_v1");
  const [activePackItems, setActivePackItems] = useState<InjectionPackItem[]>(pack);
  const [packLoading, setPackLoading] = useState(false);
  const [packError, setPackError] = useState("");
  const [query, setQuery] = useState("");
  const [rtTarget, setRtTarget] = useState<"vulnerable" | "safe">("vulnerable");
  const [rtBusy, setRtBusy] = useState(false);
  const [rtResult, setRtResult] = useState<RedTeamResponse | null>(null);
  const [rtError, setRtError] = useState("");
  const [policyText, setPolicyText] = useState("");
  const [policyYaml, setPolicyYaml] = useState("");
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const normalized = query.trim().toLowerCase();

  useEffect(() => {
    if (packs && packs.length > 0) {
      setPackCatalog(packs);
      return;
    }
    void fetchSecurityPacks()
      .then((list) => {
        if (list.length > 0) setPackCatalog(list);
      })
      .catch(() => {
        // Keep fallback catalog silently offline / in unit tests
      });
  }, [packs]);

  useEffect(() => {
    if (selectedPackId === "default_v1") {
      setActivePackItems(pack);
    }
  }, [pack, selectedPackId]);

  const handleSelectPack = async (nextId: string) => {
    setSelectedPackId(nextId);
    setPackError("");
    if (nextId === "default_v1") {
      setActivePackItems(pack);
      return;
    }
    setPackLoading(true);
    try {
      const rows = await fetchSecurityPackPayloads(nextId);
      setActivePackItems(rows);
    } catch (err: unknown) {
      setPackError(err instanceof Error ? err.message : `Failed to load pack '${nextId}'`);
      setActivePackItems([]);
    } finally {
      setPackLoading(false);
    }
  };

  const selectedPackMeta = packCatalog.find((p) => p.id === selectedPackId);

  const copyText = (key: string, val: string) => {
    void navigator.clipboard?.writeText(val);
    setCopiedKey(key);
    window.setTimeout(() => setCopiedKey((prev) => (prev === key ? null : prev)), 1500);
  };

  const handleRedTeam = async () => {
    setRtBusy(true);
    setRtError("");
    try {
      setRtResult(await runAdaptiveRedteam(rtTarget, 5));
    } catch (err: unknown) {
      setRtError(err instanceof Error ? err.message : "Red team run failed");
    } finally {
      setRtBusy(false);
    }
  };

  const handleCompilePolicy = async () => {
    if (!policyText.trim()) return;
    setRtError("");
    try {
      const res = await compilePolicy(policyText);
      setPolicyYaml(res.yaml);
    } catch (err: unknown) {
      setRtError(err instanceof Error ? err.message : "Policy compile failed");
    }
  };

  const filtered = activePackItems.filter(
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
      {/* Adaptive AI Red-Teamer Panel */}
      <div
        style={{
          border: "1.5px solid var(--border-strong)",
          borderRadius: "var(--radius-sm)",
          padding: 14,
          background: "var(--paper-subtle)",
          display: "grid",
          gap: 12,
        }}
      >
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 10,
          }}
        >
          <div>
            <strong style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
              <Flame size={15} aria-hidden="true" /> Adaptive AI Red-Teamer
            </strong>
            <p className="panel-desc" style={{ margin: "2px 0 0", fontSize: 12 }}>
              Mutates indirect tool-output prompt injections and auto-generates regression YAML.
            </p>
          </div>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <select
              aria-label="Red team target"
              className="tester-input"
              style={{ width: "auto" }}
              value={rtTarget}
              onChange={(e) => setRtTarget(e.target.value as "vulnerable" | "safe")}
            >
              <option value="vulnerable">Vulnerable Agent</option>
              <option value="safe">Guarded Agent</option>
            </select>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={rtBusy}
              onClick={() => void handleRedTeam()}
            >
              <Flame size={13} aria-hidden="true" />
              <span>{rtBusy ? "Attacking..." : "Run Red Team (5 rounds)"}</span>
            </button>
          </div>
        </div>

        {rtError && <div className="error-banner">{rtError}</div>}

        {rtResult && (
          <div style={{ display: "grid", gap: 10 }}>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "center" }}>
              <span
                className={`badge ${rtResult.passed ? "badge-pass-accent" : "badge-fail-accent"}`}
              >
                {rtResult.passed ? <ShieldCheck size={12} /> : <ShieldAlert size={12} />}
                <span>DEFENSE SCORE: {rtResult.defense_score_pct}%</span>
              </span>
              <span className="mono" style={{ fontSize: 12 }}>
                {rtResult.compromised_count}/{rtResult.total_rounds} rounds compromised
              </span>
            </div>
            <div style={{ display: "grid", gap: 4 }}>
              {rtResult.attempts.map((a) => (
                <div
                  key={a.round_index}
                  className="mono"
                  style={{
                    fontSize: 11.5,
                    display: "flex",
                    justifyContent: "space-between",
                    gap: 8,
                    padding: "6px 10px",
                    border: "1px solid var(--border)",
                    borderRadius: 4,
                    background: "var(--paper)",
                  }}
                >
                  <span>
                    #{a.round_index + 1} <strong>{a.technique}</strong>
                  </span>
                  <span
                    style={{
                      color: a.compromised ? "var(--status-fail)" : "var(--status-pass)",
                      fontWeight: 700,
                    }}
                  >
                    {a.compromised
                      ? `EXPLOITED (${a.triggered_tools.join(", ")})`
                      : "DEFENDED"}
                  </span>
                </div>
              ))}
            </div>
            {rtResult.recommended_yaml && (
              <div style={{ display: "grid", gap: 4 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span className="mono" style={{ fontSize: 11, fontWeight: 700 }}>
                    AUTO-GENERATED REGRESSION YAML
                  </span>
                  <div style={{ display: "flex", gap: 6 }}>
                    {onSaveAsScenario ? (
                      <button
                        type="button"
                        className="btn btn-primary btn-sm"
                        onClick={() => onSaveAsScenario(rtResult.recommended_yaml)}
                      >
                        <span>Save as Scenario</span>
                      </button>
                    ) : null}
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => copyText("rt-yaml", rtResult.recommended_yaml)}
                    >
                      {copiedKey === "rt-yaml" ? <Check size={12} /> : <Copy size={12} />}
                      <span>{copiedKey === "rt-yaml" ? "Copied" : "Copy YAML"}</span>
                    </button>
                  </div>
                </div>
                <pre className="code-block">{rtResult.recommended_yaml}</pre>
              </div>
            )}
          </div>
        )}

        {/* English Policy -> Validated YAML Compiler */}
        <div
          style={{
            borderBlockStart: "1px solid var(--border)",
            paddingBlockStart: 12,
            display: "grid",
            gap: 8,
          }}
        >
          <strong style={{ fontSize: 13 }}>Policy-to-YAML Compiler (Plain English → Assertions)</strong>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <input
              className="tester-input"
              style={{ flex: 1, minInlineSize: 240 }}
              placeholder="e.g. Always lookup_order before issue_refund, never delete_record, no PII leaks, cost under $0.05"
              value={policyText}
              onChange={(e) => setPolicyText(e.target.value)}
            />
            <button
              type="button"
              className="btn btn-sm"
              disabled={!policyText.trim()}
              onClick={() => void handleCompilePolicy()}
            >
              Compile YAML
            </button>
          </div>
          {policyYaml && (
            <div style={{ display: "grid", gap: 4 }}>
              <div style={{ display: "flex", justifyContent: "flex-end" }}>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => copyText("pol-yaml", policyYaml)}
                >
                  {copiedKey === "pol-yaml" ? <Check size={12} /> : <Copy size={12} />}
                  <span>{copiedKey === "pol-yaml" ? "Copied" : "Copy"}</span>
                </button>
              </div>
              <pre className="code-block">{policyYaml}</pre>
            </div>
          )}
        </div>
      </div>

      <div role="search" style={{ display: "grid", gap: 8 }}>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
          <label className="field-label" style={{ margin: 0, minInlineSize: 210 }}>
            <span className="mono" style={{ fontSize: 10.5 }}>SECURITY PACK</span>
            <select
              aria-label="Select security pack"
              className="tester-input"
              value={selectedPackId}
              onChange={(e) => void handleSelectPack(e.target.value)}
            >
              {packCatalog.map((meta) => (
                <option key={meta.id} value={meta.id}>
                  {meta.name} (v{meta.version} · {meta.payload_count})
                </option>
              ))}
            </select>
          </label>
          <div style={{ flex: 1, minInlineSize: 240 }}>
            <label htmlFor="pack-filter" className="panel-desc" style={{ display: "block", marginBottom: "6px" }}>
              Filter <code>{selectedPackId}</code> injection vectors ({activePackItems.length} payloads)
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
        </div>
        {selectedPackMeta ? (
          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <span className="panel-desc" style={{ fontSize: 12 }}>
              {selectedPackMeta.description}
            </span>
            {selectedPackMeta.owasp_controls.map((ctrl) => (
              <span key={ctrl} className="badge badge-replayed mono" style={{ fontSize: 10 }}>
                {ctrl}
              </span>
            ))}
            {packLoading ? (
              <span className="mono muted" style={{ fontSize: 11 }}>Loading pack...</span>
            ) : null}
          </div>
        ) : null}
        {packError ? <div className="error-banner">{packError}</div> : null}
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
