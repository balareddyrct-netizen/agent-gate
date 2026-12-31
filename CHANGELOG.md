# Changelog

All notable changes to **AgentGate Studio** (`agentgate-studio`) are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Planned (`v0.5.0`)
See [docs/roadmap.md](docs/roadmap.md) for upcoming cloud multi-region runners, Slack/Teams interactive approval buttons, and automated eval scheduling.

---

## [0.4.0] - 2026-12-31

### Added
- **Production Runtime Policy Gateway (`gateway/`, `agentgate gateway`)**: Compiles scenario YAML assertions (`never_call`, `allowed_tools_only`, `require_approval_before`, `no_pii_leak`, `max_steps`, `max_cost_usd`, `no_duplicate_calls`) into a live FastAPI enforcement sidecar (`GET /health`, `POST /v1/authorize`, `POST /v1/inspect-output`, `GET /v1/decisions`) returning `allow` / `deny` / `require_approval` / `quarantine` decisions with PII and indirect prompt-injection scanning.
- **Remote Trace Import Connectors (`replay/connectors.py`)**: Pull traces directly from **Langfuse**, **LangSmith**, and **Arize Phoenix** into redacted replayable scenario YAMLs via `POST /api/trace/import/remote`, `agentgate import-trace --provider`, and the provider picker inside `ImportModal.tsx`.
- **Versioned Eval Datasets & A/B Compare (`datasets/`, `ui/routers/datasets.py`, `DatasetsView.tsx`)**: Auto-versioned golden prompt datasets (`ag_datasets` DDL in Postgres + atomic JSON locally) with allowlisted side-by-side A/B comparison, Wilson 95% confidence intervals, cost/latency deltas, and `improved`/`regressed` row counts inside the new **`Datasets`** workbench tab.
- **GitHub App Inline PR Checks (`integrations/github_app.py`, `ui/routers/webhooks.py`, `docs/github_app.md`)**: HMAC-SHA256 webhook verification (`POST /api/webhooks/github`, failing closed `503` without `GITHUB_WEBHOOK_SECRET`), optional `PyJWT` installation JWT minting, and Check Runs API payloads with inline YAML line annotations.
- **Enterprise Governance (`accounts/audit.py`, `accounts/retention.py`, `ui/routers/governance.py`)**: Secret-redacted append-only JSONL audit logs (`ag_audit_logs` DDL) with JSON/CSV export (`GET /api/audit`), workspace data retention controls (`30/90/180/365` days + manual prune), and **`Audit & Retention`** tab in `AccountModal.tsx`.
- **Live OIDC SSO Flow (`accounts/oidc.py`, `ui/routers/auth.py`)**: CSRF state management, `GET /api/auth/oidc/start`, `GET /api/auth/oidc/callback`, `userinfo_endpoint` token exchange with allowed-domain enforcement, and `auth.oidc_login` audit events.
- **Threshold Alert Rules & Commit/PR Trends (`reports/alerts.py`, `HistoryView.tsx`)**: Cooldown-deduplicated alert rules (`GET/POST/DELETE /api/alerts/rules`) evaluated automatically on report persistence, plus branch-filterable interactive SVG Commit/PR trend charts with hover tooltips.
- **Hosted SaaS Billing & Metering (`billing/`, `ui/routers/billing.py`)**: `free`/`pro`/`enterprise` plans, atomic `UsageMeterStore` with HTTP `402` quota enforcement gated strictly behind `AGENTGATE_BILLING_ENABLED=1` (self-hosted OSS installs remain unlimited), zero-SDK `httpx` Stripe Checkout/Portal/Webhook verification (`POST /api/webhooks/stripe`, failing closed `503` without `STRIPE_WEBHOOK_SECRET`), `ag_subscriptions` / `ag_usage_events` DDL, and conditional **`Plan & Usage`** tab in `AccountModal.tsx`.
- **Docs**: Added `docs/github_app.md` and `docs/runtime_gateway.md` to the MkDocs Material navigation.

---

## [0.3.0] - 2026-12-31

### Security
- **Fail-Closed OTP Guard (`accounts/security.py`)**: `OtpManager.issue()` now fails closed (`400 Bad Request`, challenge discarded, no `dev_code`) whenever no SMTP/Twilio provider is configured, unless **`AGENTGATE_DEV_OTP=1`** is explicitly set **outside** production (`AGENTGATE_ENV=production` always overrides and blocks `dev_code`).

### Added
- **FastAPI + Uvicorn Modular Backend**: Migrated monolithic stdlib HTTP server into `ui/state.py`, `ui/middleware.py`, `ui/app.py`, and 8 focused routers (`health`, `auth`, `workspaces`, `studio`, `scenarios`, `runs`, `security_ai`, `reports`) with OpenAPI docs at `/api/docs`. Kept Uvicorn-backed compatibility shim in `ui/server.py`.
- **Modular Persistence & CLI**: Split `accounts/postgres_store.py` into `accounts/pg/` (`schema`, `base`, `users_mixin`, `workspaces_mixin`, `studio_mixin`, `scenarios_history_mixin`) and `cli/main.py` into `cli/commands/` (`init_run`, `ui_cmd`, `plugins_cmd`, `security_cmd`, `trace_cmd`).
- **Trace-to-Test Importer**: Normalized OTLP (`resourceSpans`), AgentGate `Trace`/`SuiteReport`, and generic JSON arrays into redacted replayable scenario YAMLs (`replay/trace_importer.py`, `agentgate import-trace`, `POST /api/trace/import`) + **`Import Trace (OTLP / JSON)`** tab in `ImportModal.tsx`.
- **Multi-Turn Transcripts & Simulation Editor**: Persisted `conversation_turns` on `Trace` with chat-bubble viewer in `TraceWaterfallView.tsx` and full `SimulationSpec` authoring UI in `ScenarioBuilderModal.tsx`.
- **Statistical Rigor**: Pure-Python Wilson 95% confidence intervals and flaky-test detection (`runner/stats.py`) surfaced in `AssertionAggregate`, `ScenarioReport`, and `AssertionsView.tsx` (`95% CI [...]` + `FLAKY` pill).
- **Commit / PR Trends**: Added `git_sha`, `git_branch`, `pr_number`, and `p95_latency_ms` trend builder (`runner/history.py`, `GET /api/history/trends`) plus p95 latency sparkline and Commit/PR column in `HistoryView.tsx`.
- **Versioned Security Packs & Selector UI**: Added `list_injection_packs()`, `name@v1` loader, `jailbreaks_v1.yaml`, `exfiltration_v1.yaml`, and `multilingual_v1.yaml` (12 payloads each), `GET /api/security/packs`, and dropdown + OWASP chips in `SecurityPackView.tsx`.
- **Adapters & TypeScript SDK**: Added zero-dependency duck-typed **CrewAI**, **AutoGen**, and **LlamaIndex** integrations plus universal Web-Crypto **`@agentgate-studio/sdk`** in `sdk/typescript/`.
- **Enterprise Alerts, PDF Export & OTLP Presets**: Added MS Teams Adaptive Cards, Slack Block Kit, `AGENTGATE_ALERT_ON`, optional `fpdf2` monochrome OWASP PDF export (`agentgate compliance --pdf`, `POST /api/report/compliance.pdf`), and OTLP presets for Langfuse, Arize Phoenix, and Datadog (`trace/otlp_presets.py`, `--otlp-preset`).
- **Team RBAC & OIDC Discovery**: Added role/permission matrix (`accounts/rbac.py`), `ag_workspace_members` table, `GET/POST/DELETE /api/workspaces/{ws_id}/members`, **`Team & Roles`** tab in `AccountModal.tsx`, and OIDC discovery helpers (`accounts/oidc.py`, `GET /api/auth/oidc/status`).
- **Docs, Community, Examples & Strict CI**:
  - Added MkDocs Material site (`mkdocs.yml`, `docs/{index,quickstart,assertions,scenarios,plugins,architecture,roadmap}.md`).
  - Added `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `.github/ISSUE_TEMPLATE/`, `.github/pull_request_template.md`, `.pre-commit-config.yaml`, `dependabot.yml`, and `codeql.yml`.
  - Added offline runnable integration examples (`examples/integrations/`, `examples/scenarios/04..08*.yaml`).
  - Expanded frontend tests to 5 Vitest suites (**29 tests**) + Playwright E2E smoke test (`frontend/e2e/main_flow.spec.ts`).
  - Hardened CI matrix to Python `3.11`/`3.12`/`3.13`, `--cov-fail-under=70`, `pip-audit`, `npm audit`, `mkdocs build --strict`, Docker `/api/health` smoke test, and ephemeral Playwright E2E.

### Removed
- Removed outdated `docs/ROADMAP_AND_UI_ELEVATION_PLAN.md` (replaced by concise `docs/roadmap.md`).

---

## [0.2.0] - 2026-12-30

### Added
- **Accounts, Workspaces & Synced Environments**:
  - Account registration/login (`scrypt` password hashing, hashed sessions), workspaces, and synced `{{variable}}` environments.
  - OAuth2 social login (Google, GitHub) and hashed email/phone OTP verification (`accounts/security.py`) with sliding-window rate limiting.
  - Scoped, revocable `agk_*` CI API keys (`accounts/api_keys.py`, `GET/POST /api/keys`, `DELETE /api/keys/<id>`, `POST /api/reports/upload`).
- **Neon PostgreSQL Persistence (`agentgate-studio[postgres]`)**:
  - `PostgresAccountStore` storing users, sessions, workspaces, environments, API keys, Studio agents, workflows, model connections, custom scenarios, and run history.
- **Build Studio, Model Connector & 4-Mode Orchestration**:
  - Visual `BUILD | TEST` workbench separating agent/workflow authoring from testing.
  - `ModelConnection` registry supporting `mock`, `openrouter`, `openai`, `anthropic` (native Messages API), `gemini`, `ollama`, and `custom` endpoints with live connection probes (`POST /api/studio/models/<id>/test`).
  - Interactive bipartite SVG **Connection Map** (`AgentModelMap.tsx`) and layered DAG canvas (`WorkflowGraph.tsx`) with model badges and dot-grid zoom/fit controls.
  - 4 orchestration modes (`graph`, `sequential`, `supervisor`, `parallel`) plus multi-turn tool-calling loop inside `AgentGateContext`.
- **AI & Manual Scenario Builder**:
  - Plain-English → validated Scenario YAML generator (`POST /api/scenarios/generate`) backed by OpenRouter with deterministic rule-engine fallback (`ui/policy_compiler.py`).
  - Visual Form / Raw YAML / AI tabs in `ScenarioBuilderModal.tsx`, `custom:<id>` storage in Postgres/local JSON, and **Save as Scenario** buttons from Red-Teamer and Freeze Trace.
- **Agentic AI Assertions (11 → 20 Built-in Plugins)**:
  - Added `llm_judge`, `grounded_in_tools` (numeric currency normalization), `require_approval_before`, `no_pii_leak`, `regex_match`, `json_valid`, `max_tool_errors`, `no_duplicate_calls`, and `max_latency`.
- **Security, Red-Teaming & MCP Ecosystem**:
  - Adaptive indirect prompt-injection Red-Teamer (`security/redteam.py`, `agentgate redteam`, `POST /api/redteam/run`).
  - 1-click **Freeze Trace → Deterministic CI Scenario YAML** (`replay/freeze.py`, `POST /api/trace/freeze`).
  - Real-time `MCPSecurityProxy` (`integrations/mcp_proxy.py`) with injection quarantine and duplicate-call circuit breaking, plus `AgentGateMCPGuard`.
  - Zero-dependency stdio JSON-RPC 2.0 MCP server (`integrations/mcp_server.py`, `agentgate mcp-serve`).
  - Duck-typed integrations for **LangChain/LangGraph**, **OpenAI Agents SDK**, and **A2A Protocol** (`fetch_agent_card`, `A2AAgentAdapter`).
- **Governance, Multi-Model Evaluation & Growth**:
  - **OWASP Agentic Top 10 Scorecard** (`reports/compliance.py`, `agentgate compliance`, `POST /api/report/compliance`).
  - **Multi-Model Pareto Matrix** (`runner/matrix.py`, `agentgate matrix`).
  - **Multi-Turn AI User Simulator** (`SimulationSpec`, `runner/simulator.py`).
  - **Autonomous Verified Auto-Fix Agent** (`agents/autofix.py`, `POST /api/autofix/propose`).
  - **Canary Drift Sentinel** (`runner/sentinel.py`), outbound Slack/Discord/JSON failure webhooks (`reports/webhook.py`), dynamic SVG trust badges (`GET /api/badge/latest.svg`), and shareable redacted trace links (`GET /api/runs/<id>/public`).
  - Zero-auth public **Live 15-Payload Attack Demo** showcase landing page (`POST /api/demo/run`).
- **UI/UX Elevation & Craft Pass**:
  - Multi-layered Paper/Obsidian shadow & surface token system (`--surface-0`..`--surface-3`, `--shadow-xs`..`--shadow-xl`, dark-mode specular edges).
  - Frosted glass top bar with `⋯` utilities menu, `Ctrl/Cmd+B` collapsible & drag-resizable sidebar, `ShortcutsModal` (`?`), shimmer skeletons, actionable empty states.
  - True time-offset Gantt waterfall with filter pills and click-to-inspect Step/OTel drawer (`TraceWaterfallView.tsx`).
  - Built-in **Ask AgentGate AI** help drawer (`ui/assistant.py`) with OpenRouter `:free` LLM + offline fallback.

### Fixed
- Fixed `action.yml` default `agentgate-version` from `agentgate` to `agentgate-studio`.
- Fixed corrupted mojibake browser `<title>` in `frontend/index.html` and added inline SVG shield favicon.
- Fixed `BuildStudioView` tab rendering, `TestAgentView` injection mode, `StudioAgentAdapter` model store binding, duplicate HSTS/DDL/route blocks, assistant plugin count (`17` → `20`), and circular `__version__` import.
- Upgraded OpenTelemetry spans (`trace/otel.py`) with `gen_ai.operation.name`, `gen_ai.agent.name`, `gen_ai.provider.name`, `error.type`, and live package version.

---

## [0.1.0] - 2026-12-20

### Added
- **Scenario & Config Schemas**: Pydantic v2 validation for `agentgate.yaml` and scenario YAMLs with execution timeouts, statistical `min_pass_rate`, and cache modes.
- **Trace & OpenTelemetry GenAI Instrumentation**: `AgentGateContext`, `@tool()`, `wrap_tools()`, duck-typed `wrap_openai()` / `wrap_anthropic()` / `record_sdk_response()`, automatic secret redaction, updatable model pricing table, and OTLP/HTTP trace export (`export_otlp_spans`).
- **Assertions & Plugin Registry**: Built-in `never_call`, `must_call`, `require_before`, `allowed_tools_only`, `max_cost_usd`, `max_steps`, `max_latency_ms`, `max_tokens`, `no_call_to`, `output_contains`, and `output_not_contains`, plus `agentgate.assertions` entry-point discovery.
- **Record/Replay & Prompt-Injection Security**: SHA-256 deterministic tool cache and 15-payload `default_v1` tool-output injection pack.
- **CI/CD & Reporting**: Parallel runner, baseline regression detection, Rich terminal output, JSON, JUnit XML, monochrome HTML report, sticky GitHub PR comment bot, and composite GitHub Action (`action.yml`).
- **React Monochrome UI & Production Deployment**: Black & White React + TypeScript dashboard (`agentgate ui`) with polarity toggle, trace/OTel waterfall, injection matrix, persistent run history, bearer token protection, `/api/health`, `/api/readyz`, `/api/metrics`, `Dockerfile`, `docker-compose.yml`, and Kubernetes manifests.
