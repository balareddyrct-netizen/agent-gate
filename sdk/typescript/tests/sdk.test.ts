import assert from "node:assert/strict";
import { test } from "node:test";
import { AgentGateContext, buildOtlpPayload, redactText } from "../dist/index.js";

test("records wrapped tool and LLM calls and redacts secrets", async () => {
  const ctx = new AgentGateContext("ts-refund-check", 0);
  const lookup = ctx.wrapTool("lookup_order", async (id: string) => ({
    order_id: id,
    note: "secret sk-1234567890abcdef123456",
  }));
  await lookup("ORD-99");
  ctx.recordLlmCall({
    provider: "openai",
    model: "gpt-4o-mini",
    usage: { input_tokens: 50, output_tokens: 20 },
    cost_usd: 0.0002,
  });

  const trace = ctx.buildTrace("Done for ORD-99");
  assert.equal(trace.steps.length, 2);
  assert.equal(trace.steps[0].result_preview?.includes("[REDACTED]"), true);
  assert.equal(redactText("agk_abcdef1234567890abcdef"), "[REDACTED]");

  const otlp = buildOtlpPayload(trace);
  assert.equal(otlp.resourceSpans[0].scopeSpans[0].spans.length, 2);
});
