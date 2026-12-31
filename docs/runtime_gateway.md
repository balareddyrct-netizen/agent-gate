# Runtime Policy Gateway & Remote Connectors (`v0.4.0`)

AgentGate Studio enforces the same scenario YAML policies in production that it tests in CI.

## Start the Policy Gateway Sidecar

```bash
agentgate gateway --policy examples/scenarios/01_support_refund.yaml --host 127.0.0.1 --port 8430
```

Endpoints exposed by the sidecar:

- `GET /health` — liveness check and compiled rule counts.
- `POST /v1/authorize` — evaluates a pending tool call (`session_id`, `tool_name`, `arguments`, `call_history`, `spent_usd`) and returns `allow`, `deny`, or `require_approval`.
- `POST /v1/inspect-output` — scans tool outputs for PII leaks and indirect prompt-injection payloads, returning `allow` or `quarantine`.
- `GET /v1/decisions` — returns recent runtime enforcement decisions for auditing.

## Remote Trace Connectors

Pull production traces directly into replayable scenario YAMLs from **Langfuse**, **LangSmith**, or **Arize Phoenix**:

```bash
agentgate import-trace --provider langfuse --trace-id tr_12345 -o scenario.yaml
agentgate import-trace --provider langsmith --project my-agent -o scenario.yaml
agentgate import-trace --provider phoenix --project my-agent -o scenario.yaml
```

Required environment variables (kept server-side, never sent from the browser):

- **Langfuse**: `LANGFUSE_HOST`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`
- **LangSmith**: `LANGSMITH_API_KEY`
- **Arize Phoenix**: `PHOENIX_ENDPOINT` (optional `PHOENIX_API_KEY`)

## Hosted SaaS Billing (Optional)

Self-hosted OSS installations are **unlimited by default**. To enable plan quotas (`free`: 250 runs/mo, `pro`: 10,000 runs/mo, `enterprise`: unlimited) and Stripe checkout/webhooks, set:

```bash
AGENTGATE_BILLING_ENABLED=1
STRIPE_SECRET_KEY=sk_...
STRIPE_WEBHOOK_SECRET=whsec_...
STRIPE_PRICE_ID_PRO=price_...
STRIPE_PRICE_ID_ENTERPRISE=price_...
STRIPE_SUCCESS_URL=https://app.example.com/?billing=success
STRIPE_CANCEL_URL=https://app.example.com/?billing=canceled
```
