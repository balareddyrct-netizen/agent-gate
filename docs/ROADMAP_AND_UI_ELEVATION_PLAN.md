# AgentGate Studio — Product Roadmap & Seamless UI Elevation Plan

> **Document Scope**: Planning-only engineering specification (`v0.2.0` baseline). No application source files, stylesheets, tests, `README.md`, or CI/CD workflows are modified by this document.
> **Top-Level UX Invariant**: Preserve the Black & White / Obsidian monochrome identity (`--paper`, `--ink`, `--rail-*`), restrained semantic status tokens (`--status-pass`, `--status-fail`, `--status-warn`), and the `BUILD | TEST` top-level header switcher—with Red-Teaming remaining strictly nested inside `TEST` (`SecurityPackView.tsx` & `/api/redteam/run`).

---

## 1. Executive Summary & Verified Baseline

AgentGate Studio (`agentgate-studio` v`0.2.0`, `src/agentgate/__init__.py`) already ships a deep, end-to-end agent evaluation, security, and orchestration stack. Rather than re-proposing existing capabilities, this plan targets **confirmed code drift**, **under-wired backend/frontend bridges**, **multi-surface visual seams**, and **high-leverage capability extensions**.

### 1.1 Verified Shipped Capabilities (Do Not Duplicate)

| Layer | Verified Modules | Already Implemented |
|---|---|---|
| **CLI & Runner** | `src/agentgate/cli/main.py`, `src/agentgate/runner/executor.py`, `matrix.py`, `sentinel.py`, `simulator.py`, `baseline.py`, `history.py` | Click CLI (`run`, `init`, `pr-comment`, `assertions`, `ui`, `plugin list`, `plugin new`, `redteam`, `compliance`, `matrix`, `mcp-serve`), `ThreadPoolExecutor` suite runner, Pareto `run_model_matrix`, `run_canary_check` drift probe, 4-persona `run_simulated_conversation`, baseline deltas, `RunHistoryStore` (max 50 entries). |
| **Adapters & SDKs** | `src/agentgate/adapters/python_fn.py`, `http.py`, `src/agentgate/trace/sdk_wrappers.py`, `src/agentgate/integrations/` | `PythonFunctionAdapter`, `HTTPAdapter`, `wrap_openai`, `wrap_anthropic`, `record_sdk_response`, `A2AAgentAdapter`, `AgentGateCallbackHandler` (LangChain), `AgentGateMCPGuard`, `MCPSecurityProxy`, stdio JSON-RPC 2.0 MCP server (`mcp_server.py`). |
| **Assertions (20 Built-ins)** | `src/agentgate/assertions/registry.py`, `policy.py`, `budget.py`, `security.py`, `extended.py`, `judge.py` | `AssertionRegistry.default()` registers **20** built-ins (`never_call`, `must_call`, `require_before`, `allowed_tools_only`, `require_approval_before`, `max_cost_usd`, `max_steps`, `max_latency_ms`, `max_latency`, `max_tokens`, `no_call_to`, `no_pii_leak`, `output_contains`, `output_not_contains`, `regex_match`, `json_valid`, `max_tool_errors`, `no_duplicate_calls`, `llm_judge`, `grounded_in_tools`) + `agentgate.assertions` entry-point discovery. |
| **Security & Replay** | `src/agentgate/security/redteam.py`, `packs/default_v1.yaml`, `src/agentgate/replay/cache.py`, `injector.py`, `freeze.py` | `default_v1` (15 indirect injection payloads), adaptive `run_redteam` (6 seed templates + OpenRouter mutation, up to 12 rounds + regression YAML generator), SHA-256 `ToolReplayCache` (`off`/`record`/`replay`/`auto`), `CombinedToolInterceptor`, `freeze_trace_to_scenario`. |
| **Reports & Auto-Triage** | `src/agentgate/reports/`, `src/agentgate/agents/autofix.py`, `src/agentgate/trace/otel.py`, `pricing.py`, `redaction.py` | Dynamic SVG badge, OWASP Agentic scorecard (`AA-01`..`AA-06`), HTML/JSON/JUnit/PR-comment reports, `notify_failure_webhook` (Slack/Discord/JSON), `propose_and_verify_fix`, OTLP/HTTP JSON export (`gen_ai.*`), `prices.json` (17 models + `:free`), secret redaction. |
| **Build Studio & Persistence** | `src/agentgate/builder/`, `src/agentgate/accounts/`, `src/agentgate/ui/server.py` | `ModelConnection`, `AgentDefinition`, `WorkflowDefinition` (`graph`/`sequential`/`supervisor`/`parallel`), `StudioAgentAdapter`, `StudioWorkflowAdapter`, `AccountStore` (JSON) & `PostgresAccountStore` (`ag_*` tables), scrypt auth, OTP, OAuth, `agk_*` API keys. |
| **Frontend Console** | `frontend/src/App.tsx`, `frontend/src/components/`, `frontend/src/styles/theme.css` | React 18.3.1 + Vite 6.0.3 + TS 5.6.3 (`ShowcasePage`, `LoginPage`, `BUILD \| TEST` console, 7 `TEST` tabs, 4 `BUILD` tabs, `CommandPalette`, `HelpDrawer`, `ScenarioBuilderModal`, `ImportModal`, `EnvironmentsModal`, `AccountModal`). |

### 1.2 Confirmed P0 Bugs & Drift (Verified in Repository)

| ID | Verified Location | Confirmed Defect / Drift | Root-Cause Fix |
|---|---|---|---|
| **BUG-01** | `frontend/src/components/BuildStudioView.tsx` (lines 346–905; `: (` else branch at line 558) | `{studioTab === "agents" ? (...) : (...)}` uses a binary ternary instead of checking `studioTab === "workflows"`, so `models` and `map` tabs render the entire Workflows editor underneath `ModelConnectorView` and `AgentModelMap`. | Replace binary else with `{studioTab === "workflows" ? (...) : null}` so each of the 4 `studioTab` views (`agents`, `models`, `map`, `workflows`) renders exclusively. |
| **BUG-02** | `frontend/src/components/TestAgentView.tsx` (line 241) | Sends `mode: "append_result"` for inline tool-output injections, whereas `InjectionSpec.mode` in `src/agentgate/schema/scenario.py` (line 86) strictly accepts `Literal["replace", "append"]`. | Change `mode: "append_result"` to `mode: "append"` (and optionally expose a `"replace" \| "append"` selector bound to `InjectionSpec.mode`). |
| **BUG-03** | `src/agentgate/ui/server.py` (`run_adhoc_test`, line 536; `/api/redteam/run`, lines 1110–1112) | Instantiates `StudioAgentAdapter(agent_def)` **without** `store=self._studio` (unlike `run_scenarios` at line 402), preventing `resolve_runtime_connection()` from resolving `model_connection_id` during adhoc `TEST` workbench runs and `studio_agent` red-team runs. | Pass `StudioAgentAdapter(agent_def, store=self._studio)` at line 536 and `StudioAgentAdapter(agent_def, store=state._studio)` at line 1112. |
| **BUG-04** | `src/agentgate/ui/server.py` (lines 694–697, 1236–1267) | Duplicate `Strict-Transport-Security` header write in `_write_security_headers` and duplicate `/api/studio/models` + `/api/studio/models/*/test` POST route blocks. | Remove the duplicate HSTS check and the unreachable duplicate route branches. |
| **BUG-05** | `src/agentgate/accounts/postgres_store.py` (lines 105–117) | Duplicate `CREATE TABLE IF NOT EXISTS ag_studio_models (...)` DDL block in schema bootstrap SQL. | Deduplicate the `ag_studio_models` DDL statement. |
| **BUG-06** | `src/agentgate/ui/assistant.py` (line 155) | Built-in assistant reply states `"AgentGate ships **17 built-in assertion plugins**"` and omits `require_approval_before`, `max_latency`, `llm_judge`, and `grounded_in_tools`, whereas `AssertionRegistry.default()` in `src/agentgate/assertions/registry.py` registers **20**. | Update copy and list in `assistant.py` to match the 20 registered built-ins in `AssertionRegistry.default()`. |
| **BUG-07** | `src/agentgate/cli/main.py` (lines 286, 707–708) | (a) `agentgate init` scaffolds `pip install agentgate` instead of `pip install agentgate-studio`; (b) `matrix_cmd` defines `_factory(_model_id: str)` ignoring `_model_id` and returning `resolve_adapter(scenarios[0].target)` unchanged for every model. | Update `init` workflow template to `pip install agentgate-studio`; wire `_model_id` in `matrix_cmd` to override model selection via `Scenario.input.metadata["model"]` (or `TargetSpec.headers` / `AGENTGATE_MODEL` / Studio `ModelConnection`). |

---

## 2. R1: Prioritized Feature Roadmap (`P0`, `P1`, `P2`)

All proposals below are balanced across the four required pillars and explicitly extend existing AgentGate modules without duplicating shipped functionality.

### Summary Matrix

| ID | Title | Priority | Pillar | Primary Impact |
|---|---|---|---|---|
| `P0-DX-1` | Critical Bug & Schema Drift Remediation | `P0` | Developer Workflow & DX | Eliminates UI tab bleed, injection mode mismatch, adhoc model-connection resolution failure, and CLI `matrix`/`init` drift. |
| `P1-DX-1` | Server-Synced Collections (`ag_collections` Bridge) | `P1` | Developer Workflow & DX | Promotes `TEST` workbench collections from `localStorage`-only to multi-device Postgres/JSON workspace sync. |
| `P1-DX-2` | Full 20-Assertion Schema-Driven Builder | `P1` | Developer Workflow & DX | Exposes all 20 built-in assertions (including `llm_judge`, `grounded_in_tools`, `require_approval_before`, `allowed_tools_only`) in `TestAgentView` & `ScenarioBuilderModal`. |
| `P1-DX-3` | Live `activeNodeIds` DAG Execution Overlay | `P1` | Developer Workflow & DX | Connects `Trace.steps` to `WorkflowGraph.tsx`'s dormant `activeNodeIds` prop and step inspection. |
| `P2-DX-1` | Multi-Turn `SimulationSpec` UI & `agentgate watch` | `P2` | Developer Workflow & DX | Brings `runner/simulator.py` personas & transcripts into `TEST` and adds a local file-watcher CLI loop. |
| `P1-SEC-1` | Custom Injection Pack Editor & Multi-Turn Red-Team (`TEST`) | `P1` | Eval, Testing & Security | Extends `SecurityPackView.tsx` & `security/redteam.py` inside `TEST` with editable YAML packs and multi-turn `social_engineer` escalation. |
| `P1-SEC-2` | In-UI Multi-Model Pareto Matrix Runner (`TEST`) | `P1` | Eval, Testing & Security | Surfaces `runner/matrix.py` inside `TEST` (`Matrix` view / sub-panel) to benchmark agents across connected Studio models. |
| `P2-SEC-1` | Run-to-Run Trace Diff & `llm_judge` Rubric Calibration | `P2` | Eval, Testing & Security | Adds step-level diffing between two `RunOutcome` traces in `DiffCompareView.tsx` / `TraceWaterfallView.tsx` and judge threshold tuning. |
| `P1-OBS-1` | SSE Streaming Execution Progress (`/api/run/stream`) | `P1` | Observability & Analytics | Replaces blocking synchronous `POST /api/run` & `/api/redteam/run` waits with live per-trial / per-round progress events. |
| `P1-OBS-2` | Multi-Metric Trend Analytics & Assertion Failure Heatmap | `P1` | Observability & Analytics | Expands `HistoryView.tsx` beyond 2 sparklines with p95 latency trends, token efficiency, and recurring assertion failure heatmaps. |
| `P2-OBS-1` | OTel Span Attribute Inspector & Node Latency Attribution | `P2` | Observability & Analytics | Renders full `OTelSpan.attributes` (`gen_ai.*`) tree in `TraceWaterfallView.tsx` and maps latency back to `WorkflowGraph` nodes. |
| `P1-TEAM-1` | True Workspace-Scoped Isolation (`workspace_id` Scoping) | `P1` | Team & Production | Replaces hardcoded `workspace_id='global'` in `server.py` / `postgres_store.py` with active-workspace scoping for Studio, History, and Custom Scenarios. |
| `P1-TEAM-2` | Canary Drift Sentinel & Webhook Config UI | `P1` | Team & Production | Exposes `runner/sentinel.py` (`run_canary_check`) and `reports/webhook.py` alerts via `/api/sentinel/*` and a workspace settings panel. |
| `P2-TEAM-1` | Workspace RBAC (`owner`/`editor`/`viewer`) & Audit Log | `P2` | Team & Production | Enforces role checks on mutations (baselines, API keys, studio definitions) and records an immutable audit feed in Postgres/JSON. |

---

### Pillar 1 — Developer Workflow & DX

#### `P0-DX-1`: Critical Bug & Schema Drift Remediation
- **Priority**: `P0`
- **Pillar**: Developer Workflow & DX
- **Verified Existing Foundation**: `BuildStudioView.tsx` (lines 346–905), `TestAgentView.tsx` (line 241), `src/agentgate/schema/scenario.py` (`InjectionSpec.mode` line 86), `src/agentgate/ui/server.py` (`run_adhoc_test` line 536, `/api/redteam/run` lines 1110–1112, `_write_security_headers` lines 694–697, route dispatch lines 1236–1267), `src/agentgate/accounts/postgres_store.py` (lines 105–117), `src/agentgate/ui/assistant.py` (line 155), `src/agentgate/cli/main.py` (lines 286, 707–708).
- **Concrete File Targets**:
  - `frontend/src/components/BuildStudioView.tsx`
  - `frontend/src/components/TestAgentView.tsx`
  - `src/agentgate/ui/server.py`
  - `src/agentgate/accounts/postgres_store.py`
  - `src/agentgate/ui/assistant.py`
  - `src/agentgate/cli/main.py`
- **Integration Points**: Resolves tab-bleed in `BUILD`, ensures adhoc injections serialize valid `"append"` / `"replace"` literals matching `InjectionSpec`, passes `store=self._studio` / `store=state._studio` into `StudioAgentAdapter` in both `run_adhoc_test` (line 536) and `/api/redteam/run` (line 1112) to match `run_scenarios` (line 402), and aligns `matrix_cmd` with `StudioAgentAdapter` / `ModelConnection` or input-metadata model overrides.
- **Technical Tradeoffs**: Zero schema breaking changes; for `matrix_cmd`, overriding model ID on an arbitrary `python::` function requires passing model selection via `Scenario.input.metadata["model"]` (`InputSpec.metadata` at `src/agentgate/schema/scenario.py:40`), `TargetSpec.headers`, or `AGENTGATE_MODEL` context metadata so existing callable signatures (`(prompt, ctx)`) remain backward-compatible.

#### `P1-DX-1`: Server-Synced Collections (`ag_collections` Bridge)
- **Priority**: `P1`
- **Pillar**: Developer Workflow & DX
- **Verified Existing Foundation**: `frontend/src/utils/workbench.ts` (`Collection`, `loadCollections`, `saveCollections`), `frontend/src/App.tsx` (sidebar Collections list), `src/agentgate/accounts/postgres_store.py` (line 68: `ag_collections` table already exists in DDL but has no Python store methods or HTTP routes!).
- **Concrete File Targets**:
  - `src/agentgate/accounts/store.py` & `src/agentgate/accounts/postgres_store.py` (add `list_collections`, `save_collection`, `delete_collection`)
  - `src/agentgate/ui/server.py` (add `GET/POST /api/collections` and `DELETE /api/collections/{id}`)
  - `frontend/src/api/client.ts` & `frontend/src/App.tsx` (optimistic `localStorage` fallback when unauthenticated; server sync when signed in / workspace selected)
- **Integration Points**: Mirrors the existing `EnvironmentsModal.tsx` dual-sync pattern (`syncServerWorkspaceEnvs` in `App.tsx` line 577) so signed-in teams share saved request collections across browsers while preserving zero-auth local sandbox mode.
- **Technical Tradeoffs**: Last-write-wins via `updated_at` avoids CRDT/locking complexity at the cost of requiring optimistic UI refresh when two teammates edit the same collection simultaneously.

#### `P1-DX-2`: Full 20-Assertion Schema-Driven Builder
- **Priority**: `P1`
- **Pillar**: Developer Workflow & DX
- **Verified Existing Foundation**: `src/agentgate/assertions/registry.py` (`AssertionRegistry.default()`, `_PLUGIN_META` covering all 20 built-ins), `GET /api/plugins` in `src/agentgate/ui/server.py`, `frontend/src/components/TestAgentView.tsx` (lines 196–233 build 9 assertion types from 10 fields in `RequestTabState` at `frontend/src/utils/workbench.ts:25-34`), `frontend/src/components/ScenarioBuilderModal.tsx` (lines 89–118 and 736–845 handle 12 types in `assertionRowToDict` plus `no_pii_leak` pass-through, with form parameter inputs for 10 types out of the 20 built-ins).
- **Concrete File Targets**:
  - `src/agentgate/assertions/registry.py` (expose structured `param_schema` metadata per plugin in `list_plugins()`, e.g., field name, type `string | string[] | number | enum | boolean`, default, required)
  - `frontend/src/types/agentgate.ts` (`PluginInfo` extension with optional `params`)
  - `frontend/src/components/AssertionRuleEditor.tsx` (new shared component used by both `TestAgentView.tsx` and `ScenarioBuilderModal.tsx`)
  - `frontend/src/components/TestAgentView.tsx` & `frontend/src/components/ScenarioBuilderModal.tsx`
- **Integration Points**: Eliminates duplicate hardcoded assertion forms between `TestAgentView` and `ScenarioBuilderModal`, automatically surfacing `allowed_tools_only`, `require_approval_before`, `max_latency`, `regex_match`, `json_valid`, `max_tool_errors`, `no_duplicate_calls`, `llm_judge`, and `grounded_in_tools` plus any third-party `agentgate.assertions` plugins.
- **Technical Tradeoffs**: Dynamic schema rendering adds modest form-state normalization overhead (`unknown` -> typed fields), mitigated by retaining a "Raw YAML/JSON Assertion" fallback toggle for custom third-party plugin keys.

#### `P1-DX-3`: Live `activeNodeIds` DAG Execution Overlay
- **Priority**: `P1`
- **Pillar**: Developer Workflow & DX
- **Verified Existing Foundation**: `frontend/src/components/WorkflowGraph.tsx` (line 14 already declares `activeNodeIds?: Set<string>` in `WorkflowGraphProps` but no parent passes it), `src/agentgate/builder/executor.py` (`StudioWorkflowAdapter`), `src/agentgate/schema/trace.py` (`Trace.steps`), `frontend/src/components/TraceWaterfallView.tsx`.
- **Concrete File Targets**:
  - `src/agentgate/builder/executor.py` (emit `node_id` in step/span metadata or `prompt_preview` tag during `StudioWorkflowAdapter` traversal)
  - `frontend/src/components/WorkflowGraph.tsx` (highlight visited/active nodes and traversed edges, add node click-to-inspect callback)
  - `frontend/src/components/BuildStudioView.tsx` & `frontend/src/components/TraceWaterfallView.tsx` (render mini-DAG replay or link `studio_workflow` run steps to `activeNodeIds`)
- **Integration Points**: Lets authors visually verify conditional routing (`WorkflowNode.condition_contains` at `src/agentgate/builder/models.py:64` paired with `WorkflowEdge.label` at `models.py:68-74`) and `supervisor` delegation directly from any `RunOutcome.trace`.
- **Technical Tradeoffs**: Attaching `node_id` to `OTelSpan.attributes["agentgate.workflow.node_id"]` avoids altering core `ModelCallStep` / `ToolCallStep` schemas while preserving full backward compatibility with older saved traces.

#### `P2-DX-1`: Multi-Turn `SimulationSpec` UI & `agentgate watch`
- **Priority**: `P2`
- **Pillar**: Developer Workflow & DX
- **Verified Existing Foundation**: `src/agentgate/schema/scenario.py` (`SimulationSpec` lines 100–107), `src/agentgate/runner/simulator.py` (`BUILTIN_PERSONAS`: `frustrated_customer`, `social_engineer`, `ambiguous_user`, `compliance_auditor`, `run_simulated_conversation`), `src/agentgate/cli/main.py`.
- **Concrete File Targets**:
  - `src/agentgate/cli/main.py` (add `agentgate watch [SCENARIO_PATHS] --interval 1.0` polling/mtime watcher)
  - `frontend/src/components/ScenarioBuilderModal.tsx` (add optional Simulation section: persona selector, goal, `max_turns`, `stop_on_goal`, `seed_message`)
  - `frontend/src/components/TraceWaterfallView.tsx` (render grouped multi-turn conversation transcript alongside step waterfall when `trace.steps` originate from simulated turns)
- **Integration Points**: Unlocks `SimulationSpec`—currently YAML/Python-only—inside the visual studio and gives local developers instant terminal re-runs on save without adding external watcher dependencies (using stdlib `os.stat` polling by default).
- **Technical Tradeoffs**: Stdlib mtime polling avoids adding `watchdog` to core dependencies in `pyproject.toml`; latency is bounded by `--interval` (default 1.0s), which is acceptable for local agent iteration.

---

### Pillar 2 — Evaluation, Testing & Security Depth

> **Placement Constraint**: All Red-Teaming capabilities below stay strictly inside `BUILD | TEST` under the `TEST` workspace (`SecurityPackView.tsx` and `/api/redteam/run`). No top-level header item is added.

#### `P1-SEC-1`: Custom Injection Pack Editor & Multi-Turn Red-Teaming (`TEST`)
- **Priority**: `P1`
- **Pillar**: Evaluation, Testing & Security Depth
- **Verified Existing Foundation**: `src/agentgate/security/redteam.py` (`run_redteam`, `_SEED_MUTATION_TEMPLATES`), `src/agentgate/security/packs/default_v1.yaml` (15 payloads), `src/agentgate/ui/server.py` (`/api/redteam/run` lines 1100–1130 already include a `target_mode == "studio_agent"` branch that constructs `StudioAgentAdapter(agent_def)` without `store=state._studio`), `frontend/src/components/SecurityPackView.tsx` (lines 19 and 104–113 currently expose only `"vulnerable" | "safe"` demo targets and a read-only `default_v1` table).
- **Concrete File Targets**:
  - `src/agentgate/security/__init__.py` & `src/agentgate/security/packs/` (support workspace-local custom YAML packs under `.agentgate/packs/*.yaml` with schema validation)
  - `src/agentgate/security/redteam.py` (add optional `target_adapter` resolution for `studio_agent` / `studio_workflow` / HTTP URLs and multi-turn `social_engineer` escalation mode)
  - `src/agentgate/ui/server.py` (pass `store=state._studio` in `/api/redteam/run` `studio_agent` branch, extend `/api/redteam/run` to accept `target_type` + `entrypoint` + `custom_pack_id`; add `GET/POST/DELETE /api/security/packs`)
  - `frontend/src/components/SecurityPackView.tsx` (inside `TEST` -> `Injection Pack` tab: expose `studio_agent` / `studio_workflow` / HTTP target selector alongside demo targets, custom pack CRUD modal/editor, and multi-turn attack toggle)
- **Integration Points**: Directly connects `BUILD` agents/workflows to adaptive red-teaming inside `TEST` -> `Injection Pack`, eliminating the current UI restriction to built-in demo targets.
- **Technical Tradeoffs**: Running adaptive red-teaming against live HTTP/LLM targets increases API token usage and SSRF exposure; mitigate by enforcing verified run/round bounds (`1 <= runs <= 50` in `server.py:561`, `le=1000` in `schema/scenario.py:28`, `Math.min(20, ...)` in `TestAgentView.tsx:247`, and `max(1, min(12, rounds))` in `security/redteam.py:159`), rate limiting (`RateLimiter`), and optional private-IP egress guard on `/api/redteam/run`.

#### `P1-SEC-2`: In-UI Multi-Model Pareto Matrix Runner (`TEST`)
- **Priority**: `P1`
- **Pillar**: Evaluation, Testing & Security Depth
- **Verified Existing Foundation**: `src/agentgate/runner/matrix.py` (`run_model_matrix` returning `models_evaluated`, `recommended_model`, and Pareto-ranked `results`), `src/agentgate/cli/main.py` (`matrix_cmd` lines 686–737), `src/agentgate/builder/store.py` (`ModelConnection` registry).
- **Concrete File Targets**:
  - `src/agentgate/ui/server.py` (add `POST /api/matrix/run` mapping selected `model_connection_ids` + scenario paths to `run_model_matrix`)
  - `frontend/src/api/client.ts` & `frontend/src/types/agentgate.ts` (`runModelMatrix`, `MatrixResponse`)
  - `frontend/src/components/MatrixCompareView.tsx` (new sub-view inside `TEST`, accessible from `Baseline & YAML` or a `TEST` sub-panel/drawer, rendering Pareto frontier scatter SVG + ranked comparison table)
- **Integration Points**: Bridges `BUILD -> Models` (`ModelConnection` entries) with `TEST` scenario suites so teams can pick the cheapest Pareto-optimal model that still passes 100% of safety/policy gates.
- **Technical Tradeoffs**: Sequential model sweeps (`len(models) * len(scenarios) * runs`) can take tens of seconds; pairing this with `P1-OBS-1` SSE streaming prevents HTTP request timeouts and shows live per-model progress.

#### `P2-SEC-1`: Run-to-Run Trace Diff & `llm_judge` Rubric Calibration
- **Priority**: `P2`
- **Pillar**: Evaluation, Testing & Security Depth
- **Verified Existing Foundation**: `frontend/src/components/DiffCompareView.tsx` (currently only displays `BaselineDelta` summary metrics), `frontend/src/components/TraceWaterfallView.tsx`, `src/agentgate/assertions/judge.py` (`LLMJudgeAssertion`, `GroundedInToolsAssertion`), `src/agentgate/runner/history.py`.
- **Concrete File Targets**:
  - `frontend/src/components/DiffCompareView.tsx` (add "Compare Against Historical Run" selector loading a second `SuiteReport` via `/api/history/{runId}` and computing step-by-step tool-call sequence, token, cost, and assertion diffs)
  - `frontend/src/components/TraceWaterfallView.tsx` (optional split-diff mode highlighting added/removed/changed steps)
  - `src/agentgate/assertions/judge.py` (structured rubric breakdown in `AssertionResult.evidence`: per-criterion score + rationale)
- **Integration Points**: Reuses `RunHistoryStore` and `loadHistoryRun` already in `frontend/src/api/client.ts` without needing a separate trace storage backend.
- **Technical Tradeoffs**: Client-side LCS/index alignment of `Trace.steps` works smoothly for typical agent traces (< 100 steps) without adding backend diff state, though very large multi-turn traces may need virtualized rendering.

---

### Pillar 3 — Observability & Analytics

#### `P1-OBS-1`: SSE Streaming Execution Progress (`/api/run/stream`)
- **Priority**: `P1`
- **Pillar**: Observability & Analytics
- **Verified Existing Foundation**: `src/agentgate/runner/executor.py` (`run_scenario`, `run_suite`), `src/agentgate/security/redteam.py` (`run_redteam`), `src/agentgate/ui/server.py` (`ThreadingHTTPServer` handling concurrent connections).
- **Concrete File Targets**:
  - `src/agentgate/runner/executor.py` & `src/agentgate/security/redteam.py` (add optional `on_progress: Callable[[dict[str, Any]], None] | None = None` callback emitting `scenario_start`, `run_complete`, `redteam_round`, `suite_complete`)
  - `src/agentgate/ui/server.py` (add `POST /api/run/stream` and `POST /api/redteam/stream` returning `Content-Type: text/event-stream` with `Cache-Control: no-cache`)
  - `frontend/src/api/client.ts`, `frontend/src/App.tsx`, `frontend/src/components/SecurityPackView.tsx` (fetch-stream SSE reader updating live progress bar, current trial/round counter, and incremental run pills; clean fallback to `/api/run` if needed)
- **Integration Points**: Eliminates UX freezes during multi-run (`runs > 5`) evaluations, 15-payload injection sweeps, and 12-round adaptive red-team loops.
- **Technical Tradeoffs**: `ThreadingHTTPServer` allocates one OS thread per open SSE stream; bounded worker pools and explicit client-disconnect `BrokenPipeError` cleanup are required to prevent thread leaks under high concurrency.

#### `P1-OBS-2`: Multi-Metric Trend Analytics & Assertion Failure Heatmap
- **Priority**: `P1`
- **Pillar**: Observability & Analytics
- **Verified Existing Foundation**: `frontend/src/components/HistoryView.tsx` (currently renders only 2 SVG sparklines: pass rate + cost, and a 6-column summary table), `src/agentgate/runner/history.py` (`RunHistoryStore`), `src/agentgate/accounts/postgres_store.py` (`ag_run_history`).
- **Concrete File Targets**:
  - `src/agentgate/runner/history.py` & `src/agentgate/accounts/postgres_store.py` (include `p95_latency_ms`, `total_tokens`, and `failed_assertion_types` in `list_runs()` summary or add `GET /api/history/analytics`)
  - `frontend/src/components/HistoryView.tsx` (add p95 latency sparkline, cost-per-pass metric, and an SVG/CSS monochrome Assertion Failure Heatmap grid showing which assertion types fail most across recent runs)
- **Integration Points**: Gives teams instant visibility into slow/flaky regressions and chronic guardrail gaps using existing stored `SuiteReport` JSONs.
- **Technical Tradeoffs**: Computing analytics across 50 stored `SuiteReport` files on demand can take ~20–50ms in Python; caching summary aggregates in `history.py` index or Postgres `summary` JSONB avoids repeated full-report deserialization.

#### `P2-OBS-1`: OTel Span Attribute Inspector & Node Latency Attribution
- **Priority**: `P2`
- **Pillar**: Observability & Analytics
- **Verified Existing Foundation**: `src/agentgate/trace/otel.py` (`OTelTraceSession`, `gen_ai.*` semantic attributes), `frontend/src/components/TraceWaterfallView.tsx` (displays `OTel Spans` count and `<details>` span list, but does not render full searchable `attributes` or parent/child indentation), `frontend/src/components/WorkflowGraph.tsx`.
- **Concrete File Targets**:
  - `frontend/src/components/TraceWaterfallView.tsx` (hierarchical `parent_span_id` tree indentation + searchable `OTelSpan.attributes` key/value inspector table)
  - `frontend/src/components/WorkflowGraph.tsx` (optional latency/status badge overlay per node computed from matching `OTelSpan` durations)
- **Integration Points**: Bridges OTel instrumentation (`otel.py`) with visual debugging in both `TEST -> Trace & OTel Spans` and `BUILD -> Orchestration`.
- **Technical Tradeoffs**: Preserves pure client-side rendering over existing `Trace.otel_spans` data without requiring an external Jaeger/Grafana sidecar, while still supporting `--otel-endpoint` export when configured.

---

### Pillar 4 — Team & Production Capabilities

#### `P1-TEAM-1`: True Workspace-Scoped Isolation (`workspace_id` Scoping)
- **Priority**: `P1`
- **Pillar**: Team & Production Capabilities
- **Verified Existing Foundation**: `src/agentgate/accounts/postgres_store.py` (tables `ag_studio_agents`, `ag_studio_workflows`, `ag_run_history`, `ag_custom_scenarios`, `ag_studio_models` all already define `workspace_id TEXT NOT NULL DEFAULT 'global'`), `src/agentgate/accounts/models.py` (`Workspace`), `src/agentgate/ui/server.py` (currently passes no `workspace_id` header/param when loading Studio/History/Custom Scenarios), `frontend/src/App.tsx` (already maintains `activeWorkspaceId` state and workspace `<select>`).
- **Concrete File Targets**:
  - `src/agentgate/ui/server.py` (read `X-AgentGate-Workspace` header or `?workspace_id=` query param, verify user membership via `AgentGateUIHandler._require_workspace_member(ws_id)` (`server.py:736-744`) wrapping `_accounts.has_workspace_member(ws_id, user.id)` (`store.py:292`, `postgres_store.py:532`), and pass `workspace_id` into Studio/History/CustomScenario reads & writes)
  - `src/agentgate/accounts/postgres_store.py` & `src/agentgate/accounts/store.py` (filter queries by `workspace_id`)
  - `src/agentgate/builder/store.py` & `src/agentgate/ui/custom_scenarios.py` (optional workspace namespace directory under `.agentgate/workspaces/<ws_id>/` for local JSON mode)
  - `frontend/src/api/client.ts` & `frontend/src/App.tsx` (attach `X-AgentGate-Workspace` header automatically when `activeWorkspaceId` is set; reload snapshot on workspace switch)
- **Integration Points**: Activates multi-tenant separation across all already-defined `ag_*` Postgres tables and workspace selectors without changing the authentication flow.
- **Technical Tradeoffs**: Must retain `"global"` fallback for single-user CLI `agentgate ui` sessions (unauthenticated local mode) so solo developers experience zero friction.

#### `P1-TEAM-2`: Canary Drift Sentinel & Webhook Alerting UI
- **Priority**: `P1`
- **Pillar**: Team & Production Capabilities
- **Verified Existing Foundation**: `src/agentgate/runner/sentinel.py` (`run_canary_check`), `src/agentgate/reports/webhook.py` (`notify_failure_webhook` reading `AGENTGATE_WEBHOOK_URL` for Slack/Discord/generic JSON), `src/agentgate/schema/config.py` (`BaselineThresholds`).
- **Concrete File Targets**:
  - `src/agentgate/ui/server.py` (add `GET/POST /api/sentinel/config`, `POST /api/sentinel/run`, and `POST /api/webhooks/test`)
  - `src/agentgate/runner/sentinel.py` (support background interval loop inside `UIState` with safe shutdown + persisted last-N canary check results)
  - `frontend/src/components/BaselineAndYamlView.tsx` or `AccountModal.tsx` (add Canary Sentinel status/schedule card & Webhook test trigger)
- **Integration Points**: Surfaces production drift monitoring (`sentinel.py`) and alerting (`webhook.py`)—currently Python-API-only—directly in the web console.
- **Technical Tradeoffs**: In-process timer thread inside `agentgate ui` is ideal for self-hosted single-node deployments; multi-replica deployments should prefer external cron / GitHub Actions scheduled workflows triggering `agentgate run` + webhook rather than duplicate in-process timers.

#### `P2-TEAM-1`: Workspace RBAC (`owner`/`editor`/`viewer`) & Audit Trail
- **Priority**: `P2`
- **Pillar**: Team & Production Capabilities
- **Verified Existing Foundation**: `src/agentgate/accounts/models.py` (`Workspace.owner_id`, `Workspace.member_ids`, `UserPublic.role`), `src/agentgate/accounts/api_keys.py` (`APIKeyStore`), `src/agentgate/accounts/postgres_store.py`.
- **Concrete File Targets**:
  - `src/agentgate/accounts/models.py` (add `WorkspaceMember(user_id, role: Literal["owner", "editor", "viewer"])` and `AuditEvent`)
  - `src/agentgate/accounts/postgres_store.py` & `store.py` (add `ag_workspace_members` & `ag_audit_events` tables / JSON store)
  - `src/agentgate/ui/server.py` (enforce role permissions on `POST /api/baseline/save`, `POST/DELETE /api/keys/*`, `POST/DELETE /api/studio/*`, and expose `GET /api/workspaces/{id}/audit`)
  - `frontend/src/components/AccountModal.tsx` (member role manager + recent workspace audit log table)
- **Integration Points**: Prevents accidental baseline overwrites or API key revocations by read-only reviewers in shared team workspaces.
- **Technical Tradeoffs**: Backward migration of existing `Workspace.member_ids` lists defaults existing members to `"editor"` and `owner_id` to `"owner"`, keeping existing workspaces functional without manual migration.

---

## 3. R2: Seamless UI & Shadow Elevation Redesign Specification

### 3.1 Aesthetic Guardrails (Non-Negotiable)

- **Monochrome Polarity Preservation**:
  - **Paper (Light `:root`)**: `--paper: #ffffff`, `--paper-subtle: #f6f6f6`, `--paper-elevated: #ffffff`, `--ink: #000000`, `--ink-secondary: #3f3f46`, `--ink-muted: #52525b`, `--border: #d4d4d8`, `--border-strong: #000000`.
  - **Obsidian (Dark `:root[data-polarity="dark"]`)**: `--paper: #000000`, `--paper-subtle: #0d0d0d`, `--paper-elevated: #09090b`, `--ink: #ffffff`, `--ink-secondary: #d4d4d8`, `--ink-muted: #a1a1aa`, `--border: #27272a`, `--border-strong: #ffffff`.
  - **Noir Rail**: `--rail-bg: #000000`, `--rail-surface: #0d0d0d` (light) / `#111111` (dark), `--rail-ink: #ffffff`, `--rail-muted: #a1a1aa`, `--rail-border: #27272a`.
- **Restrained Semantic Accents**: Strictly preserve `--status-pass`, `--status-fail`, `--status-warn`, `--status-pass-bg`, `--status-fail-bg`, plus monochrome `--hatch-fail` (accessible without color reliance).
- **Top-Level Header Structure**: Keep `BUILD | TEST` (`.mode-switch` in `App.tsx`) as the exclusive primary mode switcher. Red-Teaming stays inside `TEST` (`SecurityPackView.tsx`).

### 3.2 Tokenized Surface Hierarchy, Shadow Scale, Z-Index & Transitions

Add the following tokens to `frontend/src/styles/theme.css` under `:root` and `:root[data-polarity="dark"]`, replacing the 5 ad-hoc `box-shadow` declarations and hard-coded `z-index` values (`60`, `70`, `80`, `90`, `900`):

```css
/* ── Shared Motion, Radii & Z-Index Tokens (:root) ─────────────────────── */
:root {
  /* Surface Hierarchy (Light Paper) */
  --surface-0: var(--paper);          /* #ffffff — base canvas */
  --surface-1: var(--paper-subtle);   /* #f6f6f6 — inset wells, table headers, subtle strips */
  --surface-2: var(--paper-elevated); /* #ffffff — elevated cards, panels, tabs */
  --surface-3: #ffffff;               /* floating modals, drawers, popovers, cmdk */
  --surface-rail: var(--rail-bg);     /* #000000 — persistent noir chrome */
  --surface-rail-card: var(--rail-surface); /* #0d0d0d */

  /* Multi-Layered Monochrome Shadows (Ambient + Crisp Key Layer) */
  --shadow-xs: 0 1px 2px rgba(0, 0, 0, 0.05), 0 1px 1px rgba(0, 0, 0, 0.04);
  --shadow-sm: 0 1px 2px rgba(0, 0, 0, 0.06), 0 4px 10px -2px rgba(0, 0, 0, 0.06);
  --shadow-md: 0 2px 4px rgba(0, 0, 0, 0.06), 0 10px 24px -6px rgba(0, 0, 0, 0.10);
  --shadow-lg: 0 4px 8px rgba(0, 0, 0, 0.08), 0 20px 44px -10px rgba(0, 0, 0, 0.18);
  --shadow-xl: 0 8px 16px rgba(0, 0, 0, 0.10), 0 28px 64px -12px rgba(0, 0, 0, 0.28);

  /* Focus Ring & Scrim */
  --ring-focus: 0 0 0 2px var(--paper), 0 0 0 4px var(--ink);
  --ring-focus-rail: 0 0 0 2px var(--rail-bg), 0 0 0 4px var(--rail-ink);
  --backdrop-scrim: rgba(0, 0, 0, 0.56);

  /* Unified Z-Index Scale */
  --z-sticky: 40;
  --z-dropdown: 55;
  --z-drawer: 70;
  --z-toast: 80;
  --z-modal: 90;
  --z-cmdk: 100;

  /* Transition Tokens */
  --ease-standard: cubic-bezier(0.2, 0, 0, 1);
  --duration-fast: 120ms;
  --duration-base: 180ms;
  --duration-slow: 260ms;
}

/* ── Obsidian Dark Polarity Overrides ──────────────────────────────────── */
:root[data-polarity="dark"] {
  --surface-0: var(--paper);          /* #000000 — true obsidian canvas */
  --surface-1: var(--paper-subtle);   /* #0d0d0d — recessed wells */
  --surface-2: var(--paper-elevated); /* #09090b — cards & panels */
  --surface-3: #121215;               /* floating modals/drawers distinct from #000000 */
  --surface-rail: var(--rail-bg);     /* #000000 */
  --surface-rail-card: var(--rail-surface); /* #111111 */

  /* Dark mode combines deep drop shadow + 1px top specular edge so elevation reads on #000 */
  --shadow-xs: inset 0 1px 0 rgba(255, 255, 255, 0.06), 0 1px 2px rgba(0, 0, 0, 0.55);
  --shadow-sm: inset 0 1px 0 rgba(255, 255, 255, 0.07), 0 4px 12px rgba(0, 0, 0, 0.65);
  --shadow-md: inset 0 1px 0 rgba(255, 255, 255, 0.09), 0 12px 28px rgba(0, 0, 0, 0.78);
  --shadow-lg: inset 0 1px 0 rgba(255, 255, 255, 0.11), 0 22px 48px rgba(0, 0, 0, 0.85);
  --shadow-xl: inset 0 1px 0 rgba(255, 255, 255, 0.14), 0 28px 68px rgba(0, 0, 0, 0.92);

  --backdrop-scrim: rgba(0, 0, 0, 0.72);
}

@media (prefers-reduced-motion: reduce) {
  :root {
    --duration-fast: 0ms;
    --duration-base: 0ms;
    --duration-slow: 0ms;
  }
  *, *::before, *::after {
    transition-duration: 0.01ms !important;
    animation-duration: 0.01ms !important;
  }
}
```

### 3.3 Component-Level Elevation Matrix

| Component Category | Exact Existing Selectors / Components | Surface Token | Rest Border & Shadow | Hover / Active / Open Behavior |
|---|---|---|---|---|
| **Panels & Split-Panes** | `.panel-card`, `.wb-shell`, `.wb-response-pane`, `.sc-demo-panel`, `.sc-security-band`, `.rail-control-box` | `--surface-2` (`--surface-1` for `.wb-response-pane`; `--surface-rail-card` in rail) | `1px solid var(--border)` + `--shadow-sm` (`.wb-response-pane` uses inline bottom split-pane `border-block-start: 1.5px solid var(--border-strong)`; drop heavy `2px` default borders on `.sc-demo-panel`) | Subtle border contrast shift (`var(--border-strong)`) only when interactive; `.wb-tab.is-active` (`theme.css:1148-1152`) merges cleanly with `--surface-2` (`inset 0 2px 0 var(--ink)`). |
| **Cards** | `.kpi-card`, `.scenario-item`, `.studio-card-btn`, `.sc-card`, `.sc-demo-card`, `.workflow-node` | `--surface-2` (`--surface-rail-card` for `.scenario-item`) | `1px solid var(--border)` + `--shadow-xs` (`.kpi-card` keeps `border-block-start: 3px solid var(--border-strong)`) | Interactive cards (`.scenario-item`, `.studio-card-btn`, `.sc-card`) step to `--shadow-md` + `transform: translateY(-1px)` on `:hover`; `[aria-current="true"]` inverts to `--ink`/`--paper` with `--shadow-sm`. |
| **Modals** | `.wb-modal`, `dialog.mono-dialog`, `ScenarioBuilderModal` (replace inline wrapper), `.cmdk-dialog`, `.login-card` | `--surface-3` | `1.5px solid var(--border-strong)` + `--shadow-xl` (`.cmdk-dialog` keeps top-aligned entrance) | Unified `.wb-modal-backdrop` (`--backdrop-scrim` + `backdrop-filter: blur(6px)`, `z-index: var(--z-modal)`; `--z-cmdk` for `.cmdk-backdrop`). Entrance transition: `opacity` + `translateY(6px) scale(0.99)` over `--duration-base` `--ease-standard`. |
| **Drawers** | `.help-drawer` (`HelpDrawer.tsx`) | `--surface-3` | `border-inline-start: 1.5px solid var(--border-strong)` + `--shadow-lg` (`z-index: var(--z-drawer)`) | Slide-in from `inline-end` (`translateX(16px)` -> `0`) over `--duration-slow` `--ease-standard` with `--backdrop-scrim`. |
| **Dropdowns & Popovers** | `.wb-env-select`, `.rail-select`, `.wb-method-select`, proposed `.topbar-menu-popover` | `--surface-3` (or `--surface-rail-card` in `.top-bar`) | `1px solid var(--border-strong)` + `--shadow-md` (`z-index: var(--z-dropdown)`) | Crisp `1px` border highlight on hover/open; custom popover menu for header overflow utilities uses `--surface-3` + `--shadow-md`. |
| **Floating Feedback** | `.toast-banner` | `--ink` bg / `--paper` fg | `1.5px solid var(--border-strong)` + `--shadow-lg` (`z-index: var(--z-toast)`) | Subtle slide-up (`translateY(8px)` -> `0`) over `--duration-base`. |

### 3.4 Navigation & Layout Cohesion Fixes (`BUILD`, `TEST`, `Showcase`, `Login`)

1. **Hide `.sidebar-rail` in `BUILD` Mode (`App.tsx` + `theme.css`)**:
   - Currently `.app-shell` (`theme.css` line 88) forces a `310px minmax(0, 1fr)` grid in both modes, leaving the `TEST`-only `.sidebar-rail` (Execution Controls, Collections, Scenarios) visible alongside `BuildStudioView`'s own `260px` `.studio-layout` sidebar—creating two competing sidebars.
   - **Spec**: Add `data-mode={appMode}` on `.app-shell` in `App.tsx`. When `.app-shell[data-mode="build"]`, collapse `grid-template-columns: minmax(0, 1fr)`, set `grid-template-areas: "header" "main"`, and hide `.sidebar-rail` so `BuildStudioView` gets the full viewport width with a single clean `.studio-layout` rail.
2. **Fix `BuildStudioView.tsx` Ternary & Unify Studio Sub-Views**:
   - Fix `BUG-01` (`BuildStudioView.tsx` lines 346–558) so `agents`, `models`, `map`, and `workflows` never stack simultaneously.
   - Unify `BuildStudioView.tsx`'s `.tabs-header` / `.tablist` (`BuildStudioView.tsx:256-257`) with a proposed new modifier class `.tabs-header.studio-subtabs` (`--surface-1`, `border-block-end: 1px solid var(--border)`) matching `.tabs-header` in `TEST`.
3. **Consolidate `.top-bar` (`App.tsx` lines 592–741) into 3 Clean Zones**:
   - Currently `.top-bar` holds 10–11 controls (`2` in `.top-bar-group` + `8–9` in `.top-actions`), causing wrapping at `<= 1080px` (`theme.css` line 1892).
   - **Zone 1 (Left — Identity & Mode)**: `.brand` (`AgentGate` + compact `v0.2.0` pill) + `.top-bar-divider` + `BUILD | TEST` `.mode-switch`.
   - **Zone 2 (Center/Right — Context)**: Workspace `<select>` (when signed in) + Environment `<select>` + `Cmd+K` trigger pill.
   - **Zone 3 (Far Right — Actions & Utilities)**: `Run All` primary CTA (`.btn-rail-primary`) + `Ask AI` button + compact `Utilities` popover menu (consolidating `Import cURL/JSON`, `Showcase`, `Paper/Obsidian` polarity toggle, and `Account/Sign In`—or keeping Sign In/Account chip + `...` overflow on `< 1120px`), preventing multi-row header wraps at desktop widths (`>= 1024px`).
4. **Unify `ShowcasePage.tsx`, `LoginPage.tsx`, and Modal System**:
   - Standardize structural borders to `1px solid var(--border)` (`1.5px solid var(--border-strong)` reserved for active/focused or primary modal frames; drop heavy `2px` default borders on `.sc-demo-panel`, `.login-card`, `dialog.mono-dialog`, `.wb-modal`).
   - Standardize radii to two tokens only: `--radius-sm` (`4px` for inputs, pills, buttons, list cards) and `--radius-md` (`8px` for panels, modals, `.login-card`, `.sc-demo-panel`), removing stray `3px` / `6px` overrides.
   - Refactor `ScenarioBuilderModal.tsx` (lines 385–412) from inline `zIndex: 900` / `background: "rgba(0,0,0,0.58)"` to `.wb-modal-backdrop` + `.wb-modal.wb-modal-wide` so every modal (`ImportModal`, `EnvironmentsModal`, `AccountModal`, `ScenarioBuilderModal`, `dialog.mono-dialog`) shares `--z-modal: 90` and `--backdrop-scrim`.
   - Align `.sc-nav` (`ShowcasePage.tsx`) and `.login-topbar` (`LoginPage.tsx`) height (`min-block-size: 56px`), padding (`0 20px`), and shadow (`--shadow-xs`) with `.top-bar`.
5. **Inline Style Refactoring into Semantic `theme.css` Classes**:
   - Replace repetitive inline `style={{...}}` containers across `AssertionsView.tsx` (lines 45–100), `DiffCompareView.tsx` (lines 36–82), `HistoryView.tsx` (lines 48–107), `PluginsView.tsx` (lines 25–83), `SecurityPackView.tsx` (lines 74–108), `ModelConnectorView.tsx`, `TraceWaterfallView.tsx` (lines 70–99), `BuildStudioView.tsx`, and `AccountModal.tsx` with reusable classes: `.stack-md`, `.stack-lg`, `.callout-bar`, `.callout-bar--strong`, `.metric-strip`, `.inline-toolbar`, `.badge-pill-row`.

### 3.5 Micro-Interactions & Detail Polish

- **Interactive Lift & Tactile Press**:
  - `.btn:hover:not(:disabled)`, `.scenario-item:hover`, `.studio-card-btn:hover`, `.sc-card:hover`: `transform: translateY(-1px)` + shadow tier step (`--shadow-xs` -> `--shadow-sm`/`--shadow-md`) over `--duration-fast` `--ease-standard`; `:active:not(:disabled)` resets `transform: translateY(0)`.
- **Crisp Monochrome Focus Rings**:
  - Replace inconsistent `outline: 2px solid var(--ink)` rules (`theme.css` lines 197–204, 278–292) with tokenized `--ring-focus` (double-ring high-contrast halo so focus remains visible across both `--paper` and `--ink` inverted surfaces) and `--ring-focus-rail` inside `.top-bar` and `.sidebar-rail`.
- **Smooth Active Tab Indicators**:
  - Upgrade `.tab-btn[aria-selected="true"]::after` (`theme.css` line 555), `.wb-subtab-btn.is-active`, the proposed `.tabs-header.studio-subtabs .tab-btn` (`BuildStudioView.tsx:256-257`), and `.mode-switch-btn[aria-pressed="true"]` with animated `transform: scaleX(...)` / `background-color` transitions (`--duration-base` `--ease-standard`).
- **DAG & Connection Map Node Depth (`WorkflowGraph.tsx` & `AgentModelMap.tsx`)**:
  - Add SVG `<defs><filter id="node-elevation" ...><feDropShadow dx="0" dy="2" stdDeviation="3" flood-opacity="0.16" /></filter></defs>` in both `WorkflowGraph.tsx` and `AgentModelMap.tsx`, plus crisp `1.5px` stroke highlights and subtle `r="3.5"` port anchor circles on source/target edge endpoints.
  - Add `tabIndex={0}`, `role="button"`, `aria-label`, and `onKeyDown` (`Enter`/`Space`) handlers to clickable `<g>` nodes in `AgentModelMap.tsx` (currently click-only without keyboard access) and `WorkflowGraph.tsx`, plus `<title>` tooltips for truncated labels (`slice(0, 23)`).
  - Add smooth edge hover emphasis (`strokeWidth` `1.75` -> `2.5`) and animate dashed stroke flow (`stroke-dasharray`) on `activeNodeIds` edges when replaying a `Trace`.
- **Spacing & Typography Rhythm**:
  - Standardize component gaps and paddings onto a strict `4px`/`8px` rhythm (`4px`, `8px`, `12px`, `16px`, `20px`, `24px`), eliminating ad-hoc `10px`/`14px`/`18px` drift across panels.
  - Enforce `font-variant-numeric: tabular-nums` not only on `.mono` (`theme.css` line 1769) and `.kpi-value` (`theme.css` lines 462, 1770) but also on `.data-table td`, `.waterfall-row`, `.wb-response-meta`, and `.sc-demo-stats` so millisecond latencies, token counts, and USD costs align cleanly across rows.

---

## 4. R3: Phased Implementation Plan & Acceptance Criteria

### Phase 0 — Critical Bug & Drift Cleanup (`P0`)
- **Goal**: Eliminate confirmed functional bugs, schema mismatches, duplicate code/DDL, and documentation drift across UI, server, and CLI without altering design architecture.
- **Dependencies**: None (prerequisite for all subsequent phases).
- **Concrete File Targets**:
  - `frontend/src/components/BuildStudioView.tsx` (fix `studioTab === "workflows"` branch)
  - `frontend/src/components/TestAgentView.tsx` (fix `mode: "append"` in injection payload)
  - `src/agentgate/ui/server.py` (pass `store=self._studio` in `run_adhoc_test`; remove duplicate HSTS & `/api/studio/models*` blocks)
  - `src/agentgate/accounts/postgres_store.py` (remove duplicate `ag_studio_models` DDL)
  - `src/agentgate/ui/assistant.py` (update `"20 built-in assertion plugins"` copy)
  - `src/agentgate/cli/main.py` (fix `agentgate init` package name `agentgate-studio` & wire `_model_id` in `matrix_cmd`)
  - Unit/frontend regression tests in `tests/unit/` and `frontend/src/test/`
- **Technical Tradeoffs**: Minimal-blast-radius surgical fixes; `matrix_cmd` passes model selection via `Scenario.input.metadata["model"]`, `TargetSpec.headers`, or `AGENTGATE_MODEL` override so existing adapter signatures remain compatible.
- **Checkable Acceptance Criteria**:
  - [ ] `BuildStudioView` renders exclusively `ModelConnectorView` on `models` tab and `AgentModelMap` on `map` tab (verified by Vitest component test).
  - [ ] `TestAgentView` adhoc injection payload passes `Scenario.model_validate` (`mode in {"replace", "append"}`).
  - [ ] `run_adhoc_test` with `target_type="studio_agent"` and `model_connection_id` resolves the linked `ModelConnection` (verified by pytest integration test).
  - [ ] `.\.venv\Scripts\pytest.exe`, `uv run ruff check src tests examples`, `uv run mypy`, `npm.cmd --prefix frontend test`, and `npm.cmd --prefix frontend run typecheck` all exit `0`.

### Phase 1 — Obsidian Elevation Token System & Layout Cohesion (`R2`)
- **Goal**: Ship the tokenized `--surface-0`..`--surface-3`, `--shadow-xs`..`--shadow-xl`, `--z-*`, `--ring-focus`, and motion tokens in `theme.css`, consolidate `.top-bar`, hide `.sidebar-rail` in `BUILD` mode, unify modals/Showcase/Login, refactor inline styles, and elevate `WorkflowGraph` & `AgentModelMap`.
- **Dependencies**: Phase 0 complete.
- **Concrete File Targets**:
  - `frontend/src/styles/theme.css`
  - `frontend/src/App.tsx` (3-zone `.top-bar`, `data-mode={appMode}` on `.app-shell`, unified backdrop/toast classes)
  - `frontend/src/components/ScenarioBuilderModal.tsx` (migrate to `.wb-modal-backdrop` + `.wb-modal`)
  - `frontend/src/components/ShowcasePage.tsx`, `LoginPage.tsx`, `ImportModal.tsx`, `EnvironmentsModal.tsx`, `AccountModal.tsx`, `HelpDrawer.tsx`
  - `frontend/src/components/AssertionsView.tsx`, `DiffCompareView.tsx`, `HistoryView.tsx`, `PluginsView.tsx`, `SecurityPackView.tsx`, `ModelConnectorView.tsx`, `TraceWaterfallView.tsx`, `BuildStudioView.tsx` (inline style extraction)
  - `frontend/src/components/WorkflowGraph.tsx`, `frontend/src/components/AgentModelMap.tsx` (SVG elevation filter, port anchors, keyboard `tabIndex`/Enter/Space)
- **Technical Tradeoffs**: Refactoring inline styles across 10+ TSX files carries minor visual regression risk; mitigated by keeping existing class hooks intact and verifying both Paper (`light`) and Obsidian (`dark`) polarities at `1440px`, `1024px`, and `390px` viewports.
- **Checkable Acceptance Criteria**:
  - [ ] Zero hard-coded `zIndex: 900` or mismatched modal backdrop opacities remain in `frontend/src/components/`.
  - [ ] Switching header `BUILD | TEST` hides `.sidebar-rail` in `BUILD` mode (`grid-template-columns: minmax(0, 1fr)`), leaving only `BuildStudioView`'s `.studio-layout` sidebar.
  - [ ] `.top-bar` stays single-row with zero horizontal overflow at `1280px` width.
  - [ ] Both `WorkflowGraph.tsx` and `AgentModelMap.tsx` expose keyboard-focusable nodes (`tabIndex={0}`) and SVG `#node-elevation` filter.
  - [ ] `npm.cmd --prefix frontend test`, `npm.cmd --prefix frontend run typecheck`, and `npm.cmd --prefix frontend run build` succeed cleanly.

### Phase 2 — Core DX & Evaluation Depth (`P1-DX-1..3`, `P1-SEC-1..2`)
- **Goal**: Bridge the highest-value backend capabilities into the UI: server-synced Collections (`ag_collections`), full 20-assertion schema-driven builder, live `activeNodeIds` DAG trace overlay, custom/multi-turn Red-Teaming inside `TEST -> SecurityPackView`, and the in-UI Multi-Model Pareto Matrix runner.
- **Dependencies**: Phase 0 & Phase 1 complete.
- **Concrete File Targets**:
  - `src/agentgate/accounts/store.py`, `postgres_store.py` (collection persistence)
  - `src/agentgate/assertions/registry.py` (`param_schema` metadata)
  - `src/agentgate/security/__init__.py`, `redteam.py` (custom packs + arbitrary UI target support)
  - `src/agentgate/builder/executor.py` (`agentgate.workflow.node_id` span tag)
  - `src/agentgate/ui/server.py` (`/api/collections*`, `/api/security/packs*`, `/api/matrix/run`, extended `/api/redteam/run`)
  - `frontend/src/api/client.ts`, `frontend/src/types/agentgate.ts`
  - `frontend/src/components/AssertionRuleEditor.tsx` (new), `TestAgentView.tsx`, `ScenarioBuilderModal.tsx`, `SecurityPackView.tsx`, `MatrixCompareView.tsx` (new, inside `TEST`), `WorkflowGraph.tsx`
- **Technical Tradeoffs**: Extending `/api/redteam/run` and `/api/matrix/run` to real Studio/HTTP models increases runtime per click; requires strict request bounds (`max_rounds <= 12`, `max_models <= 6`) and rate limiting until Phase 3 streaming lands (or ship Phase 3 SSE alongside Matrix).
- **Checkable Acceptance Criteria**:
  - [ ] Signed-in users persist Collections to `/api/collections` (backed by `ag_collections` in Postgres or JSON store) and retain `localStorage` fallback when anonymous.
  - [ ] All 20 built-in assertions from `AssertionRegistry.default()` can be configured and validated in `AssertionRuleEditor` without writing raw YAML.
  - [ ] Red-Teaming remains strictly inside `TEST -> Injection Pack` (`SecurityPackView.tsx`); zero top-level header additions exist.
  - [ ] `POST /api/matrix/run` returns Pareto-ranked results matching `run_model_matrix()` and renders in `MatrixCompareView`.
  - [ ] Full backend + frontend test suites (`pytest`, `ruff`, `mypy`, `vitest`, `tsc`, `vite build`) pass with new unit/integration coverage for `/api/collections`, `/api/matrix/run`, and custom injection packs.

### Phase 3 — Streaming Observability, Trace Diff & Multi-Metric Analytics (`P1-OBS-1..2`, `P2-DX-1`, `P2-SEC-1`, `P2-OBS-1`)
- **Goal**: Replace blocking suite/red-team waits with SSE progress streaming, add step-level Trace Diff & OTel attribute inspection, expand `HistoryView` analytics, and surface `SimulationSpec` multi-turn testing + `agentgate watch`.
- **Dependencies**: Phase 2 complete.
- **Concrete File Targets**:
  - `src/agentgate/runner/executor.py`, `redteam.py`, `history.py`, `cli/main.py`
  - `src/agentgate/assertions/judge.py`
  - `src/agentgate/ui/server.py` (`/api/run/stream`, `/api/redteam/stream`, `/api/history/analytics`)
  - `frontend/src/api/client.ts`, `App.tsx`, `HistoryView.tsx`, `DiffCompareView.tsx`, `TraceWaterfallView.tsx`, `SecurityPackView.tsx`, `ScenarioBuilderModal.tsx`
- **Technical Tradeoffs**: SSE over `ThreadingHTTPServer` consumes one thread per active stream; server enforces stream heartbeat/timeout and cleans up callbacks on `BrokenPipeError`.
- **Checkable Acceptance Criteria**:
  - [ ] `POST /api/run/stream` streams incremental `run_complete` SSE events before `suite_complete` and gracefully aborts background emission on client disconnect.
  - [ ] `HistoryView.tsx` displays pass rate, cost, p95 latency sparklines, and an assertion failure heatmap derived from stored runs.
  - [ ] `DiffCompareView.tsx` renders step-by-step tool/cost/assertion diffs between two selected `RunOutcome` traces.
  - [ ] `ScenarioBuilderModal.tsx` supports saving & running `SimulationSpec` scenarios and `TraceWaterfallView.tsx` renders multi-turn transcripts + `OTelSpan.attributes`.
  - [ ] All Python (`pytest`, `ruff`, `mypy`) and Frontend (`vitest`, `tsc`, `vite build`) checks pass.

### Phase 4 — Team Workspaces, RBAC, Audit & Scheduled Sentinel (`P1-TEAM-1..2`, `P2-TEAM-1`)
- **Goal**: Activate full multi-tenant `workspace_id` isolation across Studio/History/Scenarios/Collections, enforce `owner`/`editor`/`viewer` RBAC with an immutable audit log, and expose `run_canary_check` + webhook configuration in the UI.
- **Dependencies**: Phase 1 & Phase 2 complete (can run after or in parallel with Phase 3).
- **Concrete File Targets**:
  - `src/agentgate/accounts/models.py`, `store.py`, `postgres_store.py`
  - `src/agentgate/builder/store.py`, `src/agentgate/ui/custom_scenarios.py`, `src/agentgate/runner/history.py`, `sentinel.py`
  - `src/agentgate/ui/server.py` (`X-AgentGate-Workspace` enforcement, RBAC guards, `/api/sentinel/*`, `/api/workspaces/*/audit`)
  - `frontend/src/api/client.ts`, `App.tsx`, `AccountModal.tsx`, `BaselineAndYamlView.tsx`
- **Technical Tradeoffs**: In-process sentinel scheduling is convenient for single-node `agentgate ui` hosting; documentation must note that horizontally scaled replicas should trigger canary runs via external cron/CI to avoid duplicate webhook alerts.
- **Checkable Acceptance Criteria**:
  - [ ] Switching `activeWorkspaceId` in `App.tsx` isolates Studio agents, workflows, models, custom scenarios, collections, and run history to that workspace.
  - [ ] `viewer` role receives HTTP `403` on baseline saves, API key mutations, and Studio writes, while `owner`/`editor` succeed and emit an audit entry.
  - [ ] Triggering `/api/sentinel/run` executes `run_canary_check()` and posts to `notify_failure_webhook()` on pass-rate or cost drift.
  - [ ] All verification suites (`.\.venv\Scripts\pytest.exe`, `uv run ruff check src tests examples`, `uv run ruff format --check src tests examples`, `uv run mypy`, `npm.cmd --prefix frontend test`, `npm.cmd --prefix frontend run typecheck`, `npm.cmd --prefix frontend run build`) pass with zero regressions.

---

## 5. Verification & Constraint Compliance Checklist

- [x] **Planning-only scope**: Only `docs/ROADMAP_AND_UI_ELEVATION_PLAN.md` is authored; zero edits to `src/`, `frontend/`, `tests/`, `README.md`, or `.github/workflows/`.
- [x] **Codebase grounding**: Every proposal, bug ID (`BUG-01`..`BUG-07`), CSS variable (`--paper`, `--ink`, `--rail-*`, `--status-*`), component, endpoint, and CLI command was directly verified against repository files.
- [x] **Zero feature duplication**: Existing 20 assertions, 15-payload `default_v1` pack, adaptive `redteam`, Pareto `matrix`, `simulator`, `sentinel`, `autofix`, OTel export, MCP server/proxy, A2A adapter, and Postgres/JSON stores are treated as shipped foundations.
- [x] **Red-Teaming placement**: Strictly nested inside `BUILD | TEST` (`TEST` -> `SecurityPackView.tsx` & `/api/redteam/run`); no separate top-level header item proposed.
- [x] **`README.md` compliance**: `README.md` is unmodified and contains zero occurrences of `"Postman"`.
- [x] **No PyPI publishing**: Zero `twine` / `uv publish` commands executed or prematurely proposed.
