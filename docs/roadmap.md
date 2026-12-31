# Public Roadmap

AgentGate Studio follows a clear principle: **test in CI, block in production.**

## Shipped (`v0.1.0` – `v0.4.0`)

- **Core Evaluation & Security Engine**: Scenario YAML v1 schema, 20 built-in assertions (+ entry-point plugins), SHA-256 deterministic tool replay cache, parallel runner, Wilson 95% confidence intervals, flaky-test detection, baseline regression gates.
- **Production Runtime Policy Gateway (`v0.4.0`)**: Sidecar HTTP policy gateway (`agentgate gateway`) compiling scenario YAML rules into live `allow` / `deny` / `require_approval` / `quarantine` enforcement with decision logs and injection scanning.
- **Remote Trace Connectors & Golden Datasets (`v0.4.0`)**: Direct trace import from **Langfuse**, **LangSmith**, and **Arize Phoenix** (`ImportModal` + CLI), plus auto-versioned eval datasets with side-by-side A/B comparison (`Datasets` tab).
- **Security Packs & Red-Teaming**: 4 versioned injection packs (`default_v1`, `jailbreaks_v1`, `exfiltration_v1`, `multilingual_v1`), adaptive indirect injection red-teamer, real-time `MCPSecurityProxy`, stdio MCP server (`agentgate mcp-serve`).
- **Build Studio & Control Plane**: FastAPI + Uvicorn backend (`/api/docs`), React monochrome `BUILD | TEST` workbench, Model Connector (7 providers), SVG Connection Map & DAG canvas, 4-mode orchestration, Trace-to-Test importer, multi-turn simulation editor, interactive Commit/PR trend charts, threshold alert rules.
- **GitHub App, Governance & Billing (`v0.4.0`)**: GitHub App Check Runs webhook + inline YAML annotations, append-only secret-redacted audit logs (JSON/CSV), data retention pruning, live OIDC SSO callback/exchange, RBAC (`owner`/`admin`/`editor`/`viewer`), fail-closed OTP (`AGENTGATE_DEV_OTP=1`), scoped `agk_*` CI keys, Neon PostgreSQL DDL, and optional hosted SaaS billing/Stripe integration (`AGENTGATE_BILLING_ENABLED=1`).
- **Integrations & Ecosystem**: Duck-typed Python adapters (LangChain, OpenAI Agents, CrewAI, AutoGen, LlamaIndex, A2A), zero-dependency TypeScript SDK (`@agentgate-studio/sdk`), OTLP presets, Slack/Teams/Discord alerts, OWASP compliance scorecard & PDF export.

## Next Up (`v0.5.0`)

1. **Interactive HITL Approval Callbacks** — Approve or deny `require_approval` gateway tool calls directly from Slack or Microsoft Teams buttons.
2. **Scheduled Regression & Canary Runs** — Cron-based dataset/scenario evaluations with automatic drift notifications.
3. **PostgreSQL Full Backing for Datasets, Audit & Billing** — Optional Neon Postgres read/write adapters mirroring local JSON stores for multi-replica SaaS deployments.
4. **Custom Judge Rubrics & Dataset Auto-Curation** — Automatically promote production blocked gateway decisions into new golden dataset regression rows.

Want to influence priorities? Open a [Feature Request](https://github.com/balareddyrct-netizen/agent-gate/issues/new/choose).