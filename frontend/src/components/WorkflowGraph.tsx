import { useMemo, useState } from "react";
import type {
  AgentDefinition,
  ModelConnection,
  WorkflowDefinition,
  WorkflowEdge,
  WorkflowNode,
} from "../types/agentgate";

interface WorkflowGraphProps {
  workflow: WorkflowDefinition;
  agents?: AgentDefinition[];
  models?: ModelConnection[];
  activeNodeIds?: Set<string>;
  onSelectNode?: (node: WorkflowNode) => void;
}

interface PositionedNode {
  node: WorkflowNode;
  col: number;
  row: number;
  x: number;
  y: number;
}

const NODE_W = 178;
const NODE_H = 74;
const GAP_X = 76;
const GAP_Y = 36;
const PAD = 28;

function computeDagLayout(nodes: WorkflowNode[], edges: WorkflowEdge[], entryId: string) {
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const outgoing = new Map<string, WorkflowEdge[]>();
  for (const e of edges) {
    const arr = outgoing.get(e.source) ?? [];
    arr.push(e);
    outgoing.set(e.source, arr);
  }

  // BFS longest-layer assignment for clean left-to-right DAG hierarchy.
  const layer = new Map<string, number>();
  const queue: string[] = [];
  if (entryId && byId.has(entryId)) {
    layer.set(entryId, 0);
    queue.push(entryId);
  }
  for (const n of nodes) {
    if (!layer.has(n.id)) {
      layer.set(n.id, 0);
      queue.push(n.id);
    }
  }

  let safety = 0;
  while (queue.length > 0 && safety < 200) {
    safety += 1;
    const cur = queue.shift()!;
    const curLayer = layer.get(cur) ?? 0;
    for (const edge of outgoing.get(cur) ?? []) {
      if (!byId.has(edge.target)) continue;
      const nextLayer = curLayer + 1;
      if (nextLayer > (layer.get(edge.target) ?? -1) && nextLayer <= nodes.length) {
        layer.set(edge.target, nextLayer);
        queue.push(edge.target);
      }
    }
  }

  const columns = new Map<number, WorkflowNode[]>();
  for (const n of nodes) {
    const col = layer.get(n.id) ?? 0;
    const bucket = columns.get(col) ?? [];
    bucket.push(n);
    columns.set(col, bucket);
  }

  const maxCol = Math.max(0, ...Array.from(columns.keys()));
  const maxRows = Math.max(1, ...Array.from(columns.values()).map((b) => b.length));
  const width = PAD * 2 + (maxCol + 1) * NODE_W + maxCol * GAP_X;
  const height = PAD * 2 + maxRows * NODE_H + (maxRows - 1) * GAP_Y;

  const positioned = new Map<string, PositionedNode>();
  for (const [col, bucket] of columns.entries()) {
    const totalColH = bucket.length * NODE_H + (bucket.length - 1) * GAP_Y;
    const offsetY = (height - totalColH) / 2;
    bucket.forEach((node, row) => {
      positioned.set(node.id, {
        node,
        col,
        row,
        x: PAD + col * (NODE_W + GAP_X),
        y: offsetY + row * (NODE_H + GAP_Y),
      });
    });
  }

  return { positioned, width, height };
}

export function WorkflowGraph({
  workflow,
  agents = [],
  models = [],
  activeNodeIds,
  onSelectNode,
}: WorkflowGraphProps) {
  const [zoom, setZoom] = useState(1);
  const { positioned, width, height } = useMemo(
    () => computeDagLayout(workflow.nodes, workflow.edges, workflow.entry_node_id),
    [workflow.nodes, workflow.edges, workflow.entry_node_id]
  );

  const modelLabelForNode = (node: WorkflowNode): string | null => {
    if (node.kind !== "agent" || !node.agent_id) return null;
    const ag = agents.find((a) => a.id === node.agent_id);
    if (!ag) return null;
    const conn = ag.model_connection_id
      ? models.find((m) => m.id === ag.model_connection_id)
      : models.find((m) => m.provider === ag.provider);
    if (conn) return conn.model_id;
    return `${ag.provider}/${ag.model}`;
  };

  if (workflow.nodes.length === 0) {
    return (
      <div className="empty-state" style={{ padding: 20 }}>
        <span className="panel-desc">Add nodes below to visualize your workflow graph.</span>
      </div>
    );
  }

  return (
    <div className="dag-wrap" aria-label="Interactive workflow DAG graph" style={{ display: "grid", gap: 6 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", paddingInline: 4 }}>
        <span className="badge badge-replayed mono" style={{ fontSize: 10 }}>
          MODE: {(workflow.orchestration_mode ?? "graph").toUpperCase()}
        </span>
        {workflow.supervisor_agent_id && workflow.orchestration_mode === "supervisor" ? (
          <span className="mono" style={{ fontSize: 10.5, opacity: 0.72 }}>
            Supervisor: {agents.find((a) => a.id === workflow.supervisor_agent_id)?.name ?? workflow.supervisor_agent_id}
          </span>
        ) : null}
      </div>
      <svg
        width={Math.round(width * zoom)}
        height={Math.round(height * zoom)}
        viewBox={`0 0 ${width} ${height}`}
        className="dag-svg"
        role="img"
        aria-label={`Workflow graph for ${workflow.name}`}
      >
        <defs>
          <filter id="node-elevation" x="-12%" y="-16%" width="124%" height="140%">
            <feDropShadow dx="0" dy="2" stdDeviation="3" floodColor="#000000" floodOpacity="0.16" />
          </filter>
          <marker
            id="dag-arrow"
            viewBox="0 0 10 10"
            refX="9"
            refY="5"
            markerWidth="7"
            markerHeight="7"
            orient="auto-start-reverse"
          >
            <path d="M 0 0 L 10 5 L 0 10 z" fill="currentColor" />
          </marker>
        </defs>

        {workflow.edges.map((edge) => {
          const src = positioned.get(edge.source);
          const dst = positioned.get(edge.target);
          if (!src || !dst) return null;
          const x1 = src.x + NODE_W;
          const y1 = src.y + NODE_H / 2;
          const x2 = dst.x;
          const y2 = dst.y + NODE_H / 2;
          const dx = Math.max(40, Math.abs(x2 - x1) * 0.5);
          const isFallback = /fallback|false|no|else/i.test(edge.label);
          const isMatch = /match|true|yes/i.test(edge.label);
          const midX = (x1 + x2) / 2;
          const midY = (y1 + y2) / 2 - 6;

          const strokeColor = isMatch
            ? "var(--status-pass)"
            : isFallback
              ? "var(--status-warn)"
              : "currentColor";

          return (
            <g key={edge.id} style={{ color: strokeColor }}>
              <path
                d={`M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`}
                fill="none"
                stroke={strokeColor}
                strokeWidth={isMatch || isFallback ? 2 : 1.5}
                strokeDasharray={isFallback ? "5 4" : undefined}
                className={
                  activeNodeIds?.has(edge.source) && activeNodeIds?.has(edge.target)
                    ? "dag-edge-active"
                    : undefined
                }
                markerEnd="url(#dag-arrow)"
              />
              {edge.label ? (
                <g transform={`translate(${midX}, ${midY})`}>
                  <rect
                    x={-Math.max(22, edge.label.length * 4 + 8)}
                    y={-10}
                    width={Math.max(44, edge.label.length * 8 + 16)}
                    height={16}
                    rx={3}
                    fill="var(--paper)"
                    stroke={strokeColor}
                    strokeWidth={1}
                  />
                  <text
                    textAnchor="middle"
                    dominantBaseline="central"
                    fontSize={10}
                    fontWeight={700}
                    fontFamily="var(--font-mono)"
                    fill={strokeColor}
                  >
                    {edge.label}
                  </text>
                </g>
              ) : null}
            </g>
          );
        })}

        {Array.from(positioned.values()).map(({ node, x, y }) => {
          const isEntry = node.id === workflow.entry_node_id;
          const isActive = Boolean(activeNodeIds?.has(node.id));
          const bg = isEntry ? "var(--ink)" : "var(--paper)";
          const fg = isEntry ? "var(--paper)" : "var(--ink)";
          const stroke = isActive ? "var(--status-pass)" : "var(--border-strong)";

          return (
            <g
              key={node.id}
              transform={`translate(${x}, ${y})`}
              tabIndex={0}
              role={onSelectNode ? "button" : undefined}
              style={onSelectNode ? { cursor: "pointer" } : undefined}
              aria-label={`${node.kind}: ${node.label}`}
              onClick={() => onSelectNode?.(node)}
              onKeyDown={(e) => {
                if (onSelectNode && (e.key === "Enter" || e.key === " ")) {
                  e.preventDefault();
                  onSelectNode(node);
                }
              }}
            >
              <title>{node.label}</title>
              <rect
                width={NODE_W}
                height={NODE_H}
                rx={6}
                fill={bg}
                stroke={stroke}
                strokeWidth={isActive ? 2.5 : 1.5}
                filter="url(#node-elevation)"
              />
              <circle cx={0} cy={NODE_H / 2} r={3} fill={stroke} opacity={isEntry ? 0 : 0.7} />
              <circle cx={NODE_W} cy={NODE_H / 2} r={3} fill={stroke} opacity={0.7} />
              <text
                x={12}
                y={21}
                fontSize={9.5}
                fontWeight={700}
                fontFamily="var(--font-mono)"
                fill={fg}
                opacity={0.72}
              >
                {node.kind.toUpperCase()}
                {isEntry ? " • ENTRY" : ""}
              </text>
              <text x={12} y={40} fontSize={12.5} fontWeight={700} fill={fg}>
                {node.label.length > 20 ? `${node.label.slice(0, 19)}…` : node.label}
              </text>
              {(() => {
                const mod = modelLabelForNode(node);
                if (!mod) return null;
                return (
                  <text
                    x={12}
                    y={58}
                    fontSize={9.5}
                    fontFamily="var(--font-mono)"
                    fill={fg}
                    opacity={0.74}
                  >
                    {mod.length > 24 ? `${mod.slice(0, 23)}…` : mod}
                  </text>
                );
              })()}
            </g>
          );
        })}
      </svg>
      <div className="canvas-zoom-bar" role="group" aria-label="Canvas zoom controls">
        <button
          type="button"
          className="btn btn-sm"
          style={{ padding: "2px 7px" }}
          aria-label="Zoom out"
          onClick={() => setZoom((z) => Math.max(0.6, Number((z - 0.15).toFixed(2))))}
        >
          −
        </button>
        <span className="mono" style={{ fontSize: 10.5, minWidth: 36, textAlign: "center" }}>
          {Math.round(zoom * 100)}%
        </span>
        <button
          type="button"
          className="btn btn-sm"
          style={{ padding: "2px 7px" }}
          aria-label="Zoom in"
          onClick={() => setZoom((z) => Math.min(1.8, Number((z + 0.15).toFixed(2))))}
        >
          +
        </button>
        <button
          type="button"
          className="btn btn-sm"
          style={{ padding: "2px 7px" }}
          onClick={() => setZoom(1)}
        >
          Fit
        </button>
      </div>
    </div>
  );
}
