# `@agentgate-studio/sdk`

Zero-dependency TypeScript/JavaScript SDK for tracing AI agents, exporting OTLP/HTTP GenAI spans, and uploading CI reports to AgentGate Studio.

```ts
import { AgentGateContext, exportOtlp, uploadReport } from "@agentgate-studio/sdk";

const ctx = new AgentGateContext("refund-policy");
const lookupOrder = ctx.wrapTool("lookup_order", async (id: string) => ({ id, status: "damaged" }));
await lookupOrder("ORD-1042");
ctx.recordLlmCall({ provider: "openai", model: "gpt-4o-mini", usage: { input_tokens: 80, output_tokens: 24 } });

const trace = ctx.buildTrace("Checked order ORD-1042.");
await exportOtlp(trace, "http://127.0.0.1:4318");
```

## Build & Test

```bash
npm run build
npm test
```
