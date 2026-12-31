# Public Roadmap

AgentGate Studio follows a clear principle: **test in CI, block in production.**

## Shipped (`v0.1.0` – `v0.3.0`)

- **Core Evaluation & Security Engine**: Scenario YAML v1 schema, 20 built-in assertions (+ entry-point plugins), SHA-256 deterministic tool replay cache, parallel runner, Wilson 95% confidence intervals, flaky-test detection, baseline regression gates.
- **Security Packs & Red-Teaming**: 4 versioned injection packs (`default_v1`, `jailbreaks_v1`, `exfiltration_v1`, `multilingual_v1`), adaptive indirect injection red-teamer, real-time `MCPSecurityProxy`, stdio MCP server (`agentgate mcp-serve`).
- **Build Studio & Control Plane**: FastAPI + Uvicorn backend with OpenAPI (`/api/docs`), React monochrome `BUILD | TEST` workbench, Model Connector (7 providers), SVG Connection Map & DAG canvas, 4-mode orchestration, Trace-to-Test importer, multi-turn simulation editor, commit/PR trends.
- **Integrations & Ecosystem**: Duck-typed Python adapters (LangChain, OpenAI Agents, CrewAI, AutoGen, LlamaIndex, A2A), zero-dependency TypeScript SDK (`@agentgate-studio/sdk`), OTLP presets (Langfuse, Arize Phoenix, Datadog), Slack/Teams/Discord alerts, OWASP compliance scorecard & PDF export.
- **Accounts & Governance**: Accounts, workspaces, synced environments, OAuth2 (Google/GitHub), fail-closed OTP (`AGENTGATE_DEV_OTP=1` local opt-in only), scoped `agk_*` CI API keys, RBAC (`owner`/`admin`/`editor`/`viewer`), OIDC discovery, Neon PostgreSQL persistence.

## Next Up (`v0.4.0` — Production Guard & Investor Readiness)

1. **Production Runtime Policy Gateway** — Sidecar HTTP/MCP policy gateway compiling scenario YAML rules into live `allow` / `deny` / `require_approval` / `quarantine` enforcement with decision logs.
2. **Remote Trace Import Connectors** — Pull real traces directly from **Langfuse**, **LangSmith**, and **Arize Phoenix** into replayable CI scenarios.
3. **Versioned Eval Datasets & Prompt Comparison** — Immutable golden datasets with side-by-side Prompt/Model A vs. B diffing and CI regression tracking.
4. **GitHub App (Inline PR Checks & Annotations)** — Check Runs API annotations pinned directly to failing scenario YAML lines.
5. **Enterprise Trust & Governance** — Append-only audit logs (`ag_audit_logs`), workspace data retention controls, and full live OIDC SSO callback exchange.
6. **Commit/PR Trend Charts & Alert Rules** — Interactive multi-series SVG trend charts with CI bands and threshold-based Slack/Teams alert rules with cooldowns.
7. **Hosted SaaS Tier** — Free / Pro / Enterprise plans, atomic usage metering, and Stripe checkout/portal/webhook integration (disabled/unlimited in self-hosted OSS mode).

Want to influence priorities? Open a [Feature Request](https://github.com/balareddyrct-netizen/agent-gate/issues/new/choose).
