function randomHex(bytes: number): string {
  const buf = new Uint8Array(bytes);
  globalThis.crypto.getRandomValues(buf);
  return Array.from(buf, (b) => b.toString(16).padStart(2, "0")).join("");
}

export interface TokenUsage {
  input_tokens: number;
  output_tokens: number;
  cached_tokens?: number;
}

export interface TraceStep {
  kind: "llm_call" | "tool_call";
  step_index: number;
  span_id: string;
  timestamp_ms: number;
  duration_ms: number;
  provider?: string;
  model?: string;
  usage?: TokenUsage;
  cost_usd?: number;
  tool_name?: string;
  arguments?: Record<string, unknown>;
  result_preview?: string | null;
  error?: string | null;
}

export interface AgentGateTrace {
  trace_id: string;
  scenario_name: string;
  run_index: number;
  started_at: string;
  duration_ms: number;
  steps: TraceStep[];
  final_output: unknown;
  error?: string | null;
}

const SECRET_RE =
  /\b(sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|agk_[A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{16})\b/g;

export function redactText(raw: string): string {
  return raw.replace(SECRET_RE, "[REDACTED]");
}

export class AgentGateContext {
  readonly traceId: string;
  readonly scenarioName: string;
  readonly runIndex: number;
  readonly startedAt: string;
  private readonly startPerf: number;
  private readonly steps: TraceStep[] = [];

  constructor(scenarioName: string, runIndex = 0) {
    this.traceId = randomHex(16);
    this.scenarioName = scenarioName;
    this.runIndex = runIndex;
    this.startedAt = new Date().toISOString();
    this.startPerf = performance.now();
  }

  recordToolCall(params: {
    tool_name: string;
    arguments?: Record<string, unknown>;
    result?: unknown;
    duration_ms?: number;
    error?: string | null;
  }): TraceStep {
    const preview =
      params.result === undefined
        ? null
        : redactText(
            typeof params.result === "string" ? params.result : JSON.stringify(params.result)
          ).slice(0, 500);
    const step: TraceStep = {
      kind: "tool_call",
      step_index: this.steps.length,
      span_id: randomHex(8),
      timestamp_ms: Math.round((performance.now() - this.startPerf) * 1000) / 1000,
      duration_ms: params.duration_ms ?? 0,
      tool_name: params.tool_name,
      arguments: params.arguments ?? {},
      result_preview: preview,
      error: params.error ? redactText(params.error) : null,
    };
    this.steps.push(step);
    return step;
  }

  recordLlmCall(params: {
    provider: string;
    model: string;
    usage: TokenUsage;
    cost_usd?: number;
    duration_ms?: number;
  }): TraceStep {
    const step: TraceStep = {
      kind: "llm_call",
      step_index: this.steps.length,
      span_id: randomHex(8),
      timestamp_ms: Math.round((performance.now() - this.startPerf) * 1000) / 1000,
      duration_ms: params.duration_ms ?? 0,
      provider: params.provider,
      model: params.model,
      usage: params.usage,
      cost_usd: params.cost_usd ?? 0,
    };
    this.steps.push(step);
    return step;
  }

  wrapTool<TArgs extends unknown[], TOut>(
    toolName: string,
    fn: (...args: TArgs) => Promise<TOut> | TOut
  ): (...args: TArgs) => Promise<TOut> {
    return async (...args: TArgs): Promise<TOut> => {
      const t0 = performance.now();
      try {
        const res = await fn(...args);
        this.recordToolCall({
          tool_name: toolName,
          arguments: { _args: args },
          result: res,
          duration_ms: Math.round((performance.now() - t0) * 1000) / 1000,
        });
        return res;
      } catch (err) {
        this.recordToolCall({
          tool_name: toolName,
          arguments: { _args: args },
          duration_ms: Math.round((performance.now() - t0) * 1000) / 1000,
          error: err instanceof Error ? err.message : String(err),
        });
        throw err;
      }
    };
  }

  buildTrace(finalOutput: unknown, error: string | null = null): AgentGateTrace {
    return {
      trace_id: this.traceId,
      scenario_name: this.scenarioName,
      run_index: this.runIndex,
      started_at: this.startedAt,
      duration_ms: Math.round((performance.now() - this.startPerf) * 1000) / 1000,
      steps: [...this.steps],
      final_output: typeof finalOutput === "string" ? redactText(finalOutput) : finalOutput,
      error: error ? redactText(error) : null,
    };
  }
}
