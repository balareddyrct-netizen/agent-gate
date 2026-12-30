import { useState } from "react";
import { Link2 } from "lucide-react";
import type { AgentDefinition, ModelConnection, WorkflowDefinition } from "../types/agentgate";

interface AgentModelMapProps {
  agents: AgentDefinition[];
  models: ModelConnection[];
  workflows: WorkflowDefinition[];
  onMapAgentToModel: (agent: AgentDefinition, model: ModelConnection) => Promise<void>;
}

const CARD_W = 240;
const CARD_H = 68;
const GAP_Y = 18;
const LEFT_X = 24;
const RIGHT_X = 436;
const TOP_PAD = 36;

function statusColor(status?: string): string {
  if (status === "connected" || status === "local") return "var(--status-pass)";
  if (status === "missing_key") return "var(--status-warn)";
  return "var(--ink-muted)";
}

export function AgentModelMap({
  agents,
  models,
  workflows,
  onMapAgentToModel,
}: AgentModelMapProps) {
  const [selectedAgentId, setSelectedAgentId] = useState<string | null>(agents[0]?.id ?? null);
  const [hoveredModelId, setHoveredModelId] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<"all" | "connected" | "missing_key" | "mock">("all");
  const [savingId, setSavingId] = useState<string | null>(null);

  const visibleModels = models.filter((m) => {
    if (statusFilter === "all") return true;
    if (statusFilter === "connected") return m.status === "connected" || m.status === "local";
    return m.status === statusFilter;
  });

  const resolveModelForAgent = (ag: AgentDefinition): ModelConnection | undefined => {
    if (ag.model_connection_id) {
      const direct = models.find((m) => m.id === ag.model_connection_id);
      if (direct) return direct;
    }
    return models.find((m) => m.provider === ag.provider);
  };

  const rows = Math.max(1, agents.length, visibleModels.length);
  const svgW = RIGHT_X + CARD_W + 24;
  const svgH = TOP_PAD + rows * (CARD_H + GAP_Y) + 18;

  const activeModels = models.filter(
    (m) => m.status === "connected" || m.status === "mock" || m.status === "local"
  ).length;
  const mappedCount = agents.filter((a) => resolveModelForAgent(a) !== undefined).length;

  const handleModelClick = async (model: ModelConnection) => {
    if (!selectedAgentId) return;
    const agent = agents.find((a) => a.id === selectedAgentId);
    if (!agent) return;
    setSavingId(model.id);
    try {
      await onMapAgentToModel(agent, model);
    } finally {
      setSavingId(null);
    }
  };

  return (
    <div style={{ display: "grid", gap: 14 }}>
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))",
          gap: 10,
        }}
      >
        <div className="kpi-card">
          <span className="kpi-label">Agents</span>
          <span className="kpi-value">{agents.length}</span>
          <span className="kpi-sub">{mappedCount} mapped to models</span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Models Ready</span>
          <span className="kpi-value">{activeModels}/{models.length}</span>
          <span className="kpi-sub">Connected, local, or mock</span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Orchestrations</span>
          <span className="kpi-value">{workflows.length}</span>
          <span className="kpi-sub">Multi-agent flows</span>
        </div>
      </div>

      <div
        className="mono"
        style={{
          fontSize: 12,
          padding: "8px 12px",
          border: "1px solid var(--border)",
          borderRadius: "var(--radius-sm)",
          background: "var(--paper-subtle)",
          display: "flex",
          alignItems: "center",
          gap: 8,
        }}
      >
        <Link2 size={13} aria-hidden="true" />
        <span>
          {selectedAgentId
            ? `Selected agent "${agents.find((a) => a.id === selectedAgentId)?.name ?? selectedAgentId}" — click any Model card on the right to re-wire instantly.`
            : "Click an Agent on the left, then click a Model on the right to connect them."}
        </span>
      </div>

      <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }} role="group" aria-label="Filter models by status">
        {(
          [
            ["all", "All"],
            ["connected", "Connected / Local"],
            ["missing_key", "Missing Key"],
            ["mock", "Mock"],
          ] as const
        ).map(([val, label]) => (
          <button
            key={val}
            type="button"
            className={`btn btn-sm ${statusFilter === val ? "btn-primary" : ""}`}
            onClick={() => setStatusFilter(val)}
          >
            {label}
          </button>
        ))}
      </div>

      <div
        className="dag-wrap"
        style={{ overflowX: "auto", padding: 12, border: "1px solid var(--border-strong)", borderRadius: "var(--radius-sm)" }}
      >
        <svg
          width={svgW}
          height={svgH}
          viewBox={`0 0 ${svgW} ${svgH}`}
          role="img"
          aria-label="Interactive Agent to Model connection map"
          style={{ display: "block", margin: "0 auto", maxWidth: "100%", height: "auto" }}
        >
          <defs>
            <filter id="map-node-elevation" x="-10%" y="-14%" width="120%" height="136%">
              <feDropShadow dx="0" dy="2" stdDeviation="3" floodColor="#000000" floodOpacity="0.16" />
            </filter>
          </defs>
          <text
            x={LEFT_X}
            y={20}
            fontSize={10.5}
            fontWeight={700}
            fontFamily="var(--font-mono)"
            fill="var(--ink)"
            opacity={0.65}
          >
            AGENTS ({agents.length})
          </text>
          <text
            x={RIGHT_X}
            y={20}
            fontSize={10.5}
            fontWeight={700}
            fontFamily="var(--font-mono)"
            fill="var(--ink)"
            opacity={0.65}
          >
            MODELS ({visibleModels.length})
          </text>

          {/* Hover preview curve before clicking to re-wire */}
          {(() => {
            if (!selectedAgentId || !hoveredModelId) return null;
            const aIdx = agents.findIndex((a) => a.id === selectedAgentId);
            const mIdx = visibleModels.findIndex((m) => m.id === hoveredModelId);
            if (aIdx < 0 || mIdx < 0) return null;
            const x1 = LEFT_X + CARD_W;
            const y1 = TOP_PAD + aIdx * (CARD_H + GAP_Y) + CARD_H / 2;
            const x2 = RIGHT_X;
            const y2 = TOP_PAD + mIdx * (CARD_H + GAP_Y) + CARD_H / 2;
            return (
              <path
                d={`M ${x1} ${y1} C ${x1 + 78} ${y1}, ${x2 - 78} ${y2}, ${x2} ${y2}`}
                fill="none"
                stroke="var(--ink)"
                strokeWidth={2}
                strokeDasharray="6 4"
                opacity={0.75}
                className="dag-edge-active"
              />
            );
          })()}

          {/* Curved connection lines */}
          {agents.map((ag, aIdx) => {
            const targetModel = resolveModelForAgent(ag);
            if (!targetModel) return null;
            const mIdx = visibleModels.findIndex((m) => m.id === targetModel.id);
            if (mIdx < 0) return null;
            const x1 = LEFT_X + CARD_W;
            const y1 = TOP_PAD + aIdx * (CARD_H + GAP_Y) + CARD_H / 2;
            const x2 = RIGHT_X;
            const y2 = TOP_PAD + mIdx * (CARD_H + GAP_Y) + CARD_H / 2;
            const isActive = ag.id === selectedAgentId;
            const stroke = isActive ? statusColor(targetModel.status) : "var(--ink)";
            return (
              <path
                key={`${ag.id}->${targetModel.id}`}
                d={`M ${x1} ${y1} C ${x1 + 78} ${y1}, ${x2 - 78} ${y2}, ${x2} ${y2}`}
                fill="none"
                stroke={stroke}
                strokeWidth={isActive ? 2.6 : 1.4}
                opacity={isActive ? 1 : 0.45}
              />
            );
          })}

          {/* Agent Nodes */}
          {agents.map((ag, idx) => {
            const y = TOP_PAD + idx * (CARD_H + GAP_Y);
            const isSel = ag.id === selectedAgentId;
            return (
              <g
                key={ag.id}
                transform={`translate(${LEFT_X}, ${y})`}
                role="button"
                tabIndex={0}
                aria-label={`Select agent ${ag.name}`}
                aria-pressed={isSel}
                style={{ cursor: "pointer", outline: "none" }}
                onClick={() => setSelectedAgentId(ag.id)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    setSelectedAgentId(ag.id);
                  }
                }}
              >
                <title>{ag.name}</title>
                <rect
                  width={CARD_W}
                  height={CARD_H}
                  rx={6}
                  fill={isSel ? "var(--ink)" : "var(--paper)"}
                  stroke={isSel ? "var(--ink)" : "var(--border-strong)"}
                  strokeWidth={isSel ? 2 : 1.25}
                  filter="url(#map-node-elevation)"
                />
                <circle cx={CARD_W} cy={CARD_H / 2} r={3.5} fill={isSel ? "var(--paper)" : "var(--ink)"} opacity={0.75} />
                <text
                  x={12}
                  y={21}
                  fontSize={9.5}
                  fontWeight={700}
                  fontFamily="var(--font-mono)"
                  fill={isSel ? "var(--paper)" : "var(--ink)"}
                  opacity={0.72}
                >
                  AGENT • {ag.tools.length} TOOLS
                </text>
                <text
                  x={12}
                  y={41}
                  fontSize={13}
                  fontWeight={700}
                  fill={isSel ? "var(--paper)" : "var(--ink)"}
                >
                  {ag.name.length > 24 ? `${ag.name.slice(0, 23)}…` : ag.name}
                </text>
                <text
                  x={12}
                  y={57}
                  fontSize={10}
                  fontFamily="var(--font-mono)"
                  fill={isSel ? "var(--paper)" : "var(--ink)"}
                  opacity={0.68}
                >
                  {ag.model_connection_id || `${ag.provider}/${ag.model}`}
                </text>
              </g>
            );
          })}

          {/* Model Nodes */}
          {visibleModels.map((m, idx) => {
            const y = TOP_PAD + idx * (CARD_H + GAP_Y);
            const selAgent = agents.find((a) => a.id === selectedAgentId);
            const isMappedToSel = selAgent && resolveModelForAgent(selAgent)?.id === m.id;
            const dot = statusColor(m.status);
            return (
              <g
                key={m.id}
                transform={`translate(${RIGHT_X}, ${y})`}
                role="button"
                tabIndex={0}
                aria-label={`Connect selected agent to ${m.name}`}
                style={{ cursor: selectedAgentId ? "pointer" : "default", outline: "none", opacity: savingId === m.id ? 0.6 : 1 }}
                onMouseEnter={() => setHoveredModelId(m.id)}
                onMouseLeave={() => setHoveredModelId((prev) => (prev === m.id ? null : prev))}
                onClick={() => void handleModelClick(m)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    void handleModelClick(m);
                  }
                }}
              >
                <title>{`${m.name} (${m.model_id})`}</title>
                <rect
                  width={CARD_W}
                  height={CARD_H}
                  rx={6}
                  fill={isMappedToSel ? "var(--paper-subtle)" : "var(--paper)"}
                  stroke={isMappedToSel ? dot : "var(--border-strong)"}
                  strokeWidth={isMappedToSel ? 2.4 : 1.25}
                  filter="url(#map-node-elevation)"
                />
                <circle cx={0} cy={CARD_H / 2} r={3.5} fill={dot} opacity={0.85} />
                <circle cx={CARD_W - 16} cy={18} r={4.5} fill={dot} />
                <text
                  x={12}
                  y={21}
                  fontSize={9.5}
                  fontWeight={700}
                  fontFamily="var(--font-mono)"
                  fill="var(--ink)"
                  opacity={0.72}
                >
                  {m.provider.toUpperCase()} • {(m.status ?? "ready").toUpperCase().replace("_", " ")}
                </text>
                <text x={12} y={41} fontSize={13} fontWeight={700} fill="var(--ink)">
                  {m.name.length > 23 ? `${m.name.slice(0, 22)}…` : m.name}
                </text>
                <text
                  x={12}
                  y={57}
                  fontSize={10}
                  fontFamily="var(--font-mono)"
                  fill="var(--ink)"
                  opacity={0.68}
                >
                  {m.model_id.length > 28 ? `${m.model_id.slice(0, 27)}…` : m.model_id}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}
