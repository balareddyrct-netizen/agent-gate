# Changelog

All notable changes to **AgentGate Studio** (`agentgate-studio`) are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Planned (`v0.3.0`)
- Trace-to-Test importer (OTLP / JSON traces → replayable scenario YAMLs).
- Complete multi-turn conversation transcripts & Scenario Builder authoring UI.
- Wilson 95% confidence intervals & flaky-test detection across repeated runs.
- Commit/PR-indexed trend charts, versioned security packs (`jailbreaks_v1`, `exfiltration_v1`, `multilingual_v1`), CrewAI/AutoGen/LlamaIndex adapters, TypeScript SDK, Teams alerts, OWASP PDF export, OTLP presets, RBAC & OIDC SSO.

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
