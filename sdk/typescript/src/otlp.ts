import type { AgentGateTrace } from "./context.js";

export function buildOtlpPayload(trace: AgentGateTrace, serviceName = "agentgate-ts") {
  const baseNs = BigInt(Date.parse(trace.started_at)) * 1_000_000n;
  const spans = trace.steps.map((step) => {
    const startNs = baseNs + BigInt(Math.round(step.timestamp_ms * 1_000_000));
    const endNs = startNs + BigInt(Math.round(step.duration_ms * 1_000_000));
    const attributes =
      step.kind === "tool_call"
        ? [
            { key: "gen_ai.operation.name", value: { stringValue: "execute_tool" } },
            { key: "gen_ai.tool.name", value: { stringValue: step.tool_name ?? "tool" } },
          ]
        : [
            { key: "gen_ai.operation.name", value: { stringValue: "chat" } },
            { key: "gen_ai.request.model", value: { stringValue: step.model ?? "unknown" } },
            {
              key: "gen_ai.usage.input_tokens",
              value: { intValue: String(step.usage?.input_tokens ?? 0) },
            },
            {
              key: "gen_ai.usage.output_tokens",
              value: { intValue: String(step.usage?.output_tokens ?? 0) },
            },
          ];
    return {
      traceId: trace.trace_id,
      spanId: step.span_id,
      name: step.kind === "tool_call" ? `execute_tool ${step.tool_name}` : `chat ${step.model}`,
      kind: 1,
      startTimeUnixNano: startNs.toString(),
      endTimeUnixNano: endNs.toString(),
      attributes,
      status: { code: step.error ? 2 : 1 },
    };
  });

  return {
    resourceSpans: [
      {
        resource: {
          attributes: [{ key: "service.name", value: { stringValue: serviceName } }],
        },
        scopeSpans: [
          {
            scope: { name: "@agentgate-studio/sdk", version: "0.3.0" },
            spans,
          },
        ],
      },
    ],
  };
}

export async function exportOtlp(
  trace: AgentGateTrace,
  endpoint: string,
  headers: Record<string, string> = {}
): Promise<boolean> {
  const target = endpoint.replace(/\/$/, "").endsWith("/v1/traces")
    ? endpoint
    : `${endpoint.replace(/\/$/, "")}/v1/traces`;
  const resp = await fetch(target, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...headers },
    body: JSON.stringify(buildOtlpPayload(trace)),
  });
  return resp.ok;
}
