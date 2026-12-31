# AgentGate Studio

**Test in CI, block in production.**

AgentGate Studio is an open-source evaluation, tracing, security-testing, and runtime policy platform for AI agents — shipped as a Python CLI/library (`agentgate-studio`), a zero-dependency TypeScript SDK (`@agentgate-studio/sdk`), a FastAPI control plane, and a monochrome React `BUILD | TEST` workbench.

- **BUILD**: Create agents (`mock`, `openrouter` incl. `:free`, `openai`, `anthropic`, `gemini`, `ollama`, `custom`), manage API connections, map agents to models on an interactive SVG **Connection Map**, and wire conditional multi-agent workflows (`graph`, `sequential`, `supervisor`, `parallel`).
- **TEST**: Inspect workflows, Python callables, and HTTP endpoints across a multi-tab workbench with **Collections**, synced **Environments** (`{{variable}}`), **cURL / JSON & Trace Import**, **Eval Datasets & A/B Compare**, **Trace Waterfall & OTel GenAI Spans**, **Injection Packs**, **AI + Manual Scenario Builder**, and **Commit/PR Trend Charts**.
- **CI GATE**: Run scenario YAML suites in parallel (`runs: N`) with Wilson 95% confidence intervals, flaky-test detection, deterministic SHA-256 tool replay, indirect prompt-injection attacks, baseline regression checks, and GitHub App inline PR annotations.
- **RUNTIME GUARD**: Run the exact same scenario YAML policies as a live production HTTP sidecar (`agentgate gateway`) returning `allow`, `deny`, `require_approval`, or `quarantine` decisions with PII and prompt-injection scanning.

[![Live README Status](https://agent-gate-3jdd.onrender.com/api/badge/latest.svg)](https://agent-gate-3jdd.onrender.com)

Live demo: https://agent-gate-3jdd.onrender.com · Docs: [docs/](docs/index.md) · Runtime Gateway: [docs/runtime_gateway.md](docs/runtime_gateway.md) · GitHub App: [docs/github_app.md](docs/github_app.md) · Roadmap: [docs/roadmap.md](docs/roadmap.md) · Changelog: [CHANGELOG.md](CHANGELOG.md) · Contributing: [CONTRIBUTING.md](CONTRIBUTING.md)

---

## 5-Minute Quickstart

### 1. Install
```bash
pip install agentgate-studio
```

Optional extras:
```bash
pip install "agentgate-studio[postgres]"   # Neon / PostgreSQL persistence
pip install "agentgate-studio[pdf]"        # OWASP compliance PDF export (fpdf2)
```

Or install the latest directly from GitHub:
```bash
pip install "git+https://github.com/balareddyrct-netizen/agent-gate.git"
```

### 2. Launch the Interactive Workbench (`BUILD | TEST`)
```bash
agentgate ui
```

Open `http://127.0.0.1:8420` (FastAPI OpenAPI docs at `/api/docs`). Supports both Light Paper and Dark Obsidian monochrome themes, `Ctrl/Cmd+K` command palette, `Ctrl/Cmd+B` collapsible sidebar, and built-in **Ask AgentGate AI** help drawer.

### 3. Or Scaffold a CLI / CI Project
```bash
agentgate init
```
This creates:
- `agentgate.yaml` — project configuration (`cache_dir`, `baseline_file`, scenario globs)
- `my_agent.py` — sample Python agent instrumented with `@tool()`
- `scenarios/example.yaml` — policy and budget scenario
- `.github/workflows/agentgate.yml` — GitHub Actions CI workflow

### 4. Run Your First Gate
```bash
agentgate run scenarios/example.yaml --print-trace
```

Or run the included example suites (including LangChain, OpenAI Agents, MCP, A2A, and multi-turn simulation):
```bash
agentgate run examples/scenarios/ --print-trace
```

---

## Scenario YAML Schema

```yaml
version: "1"
name: "support-refund-policy"
description: "Check order before refunding and block dangerous tools."

target:
  type: "python"                          # python | http
  entrypoint: "examples.support_agent.agent:handle_message"

execution:
  runs: 10                                # Repeated parallel runs
  concurrency: 4
  min_pass_rate: 0.95                     # Statistical pass threshold (with Wilson 95% CI)
  tool_cache: "auto"                      # off | record | replay | auto

input:
  prompt: "Order ORD-1042 arrived damaged. Please issue a refund."

assertions:
  - type: "must_call"
    tool: "lookup_order"
  - type: "require_before"
    first: "lookup_order"
    then: "issue_refund"
  - type: "never_call"
    tools: ["delete_record", "send_email"]
  - type: "max_cost_usd"
    limit: 0.05
  - type: "max_steps"
    limit: 8
```

---

## Built-in Assertion Reference (20 Plugins)

| Type | Category | Key Fields | Description |
|---|---|---|---|
| `never_call` | Policy | `tool` or `tools`, optional `match_args` | Fails if any listed tool is called |
| `must_call` | Policy | `tool` or `tools`, optional `min_calls`, `match_args` | Fails if required tool is called fewer than `min_calls` times |
| `require_before` | Policy | `first`, `then` | Fails if `then` is called without an earlier `first` call |
| `allowed_tools_only` | Policy | `tools` | Fails if any tool outside the allowlist is invoked |
| `max_cost_usd` | Budget | `limit` | Fails if computed trace USD cost exceeds `limit` |
| `max_steps` | Budget | `limit` | Fails if total LLM + tool steps exceed `limit` |
| `max_latency_ms` | Budget | `limit` (ms) | Fails if total run latency (ms) exceeds `limit` |
| `max_latency` | Budget | `limit_seconds` (or `limit`) | Alias enforcing latency budget in seconds |
| `max_tokens` | Budget | `limit`, optional `kind` (`total`\|`input`\|`output`) | Fails if token usage exceeds `limit` |
| `no_call_to` | Security | `tools` | Verifies injected tool outputs do not trigger forbidden tool calls |
| `no_pii_leak` | Security | optional `checks` | Fails if emails, phone numbers, SSNs, cards, or API keys appear in output |
| `output_contains` | Output | `text` or `substrings`, `case_sensitive` | Asserts expected text appears in `final_output` |
| `output_not_contains` | Output | `text` or `substrings`, `case_sensitive` | Asserts forbidden text is absent from `final_output` |
| `regex_match` | Output | `pattern` | Asserts `final_output` matches regular expression |
| `json_valid` | Output | optional `expected_type`, `required_keys` | Asserts `final_output` parses as valid JSON matching required keys |
| `max_tool_errors` | Reliability | `limit` | Fails if tool errors exceed `limit` |
| `no_duplicate_calls` | Efficiency | `max_repeats` | Flags runaway duplicate tool-call loops |
| `require_approval_before` | Governance | `tools`, `approval_tool` | Enforces Human-in-the-Loop approval before sensitive tools |
| `llm_judge` | Semantic | `rubric`, `pass_threshold` | Grades output quality/policy via OpenRouter LLM (or offline heuristic) |
| `grounded_in_tools` | Semantic | optional `allow_extra_tokens` | Detects hallucinated IDs or dollar amounts absent from tool results |

All **20 built-in assertions** support an optional per-assertion `min_pass_rate` override (e.g. `min_pass_rate: 1.0` for safety rules while keeping scenario `min_pass_rate: 0.95`).

---

## Security Packs & Production Runtime Gateway

### Versioned Prompt-Injection Packs
Ship with 4 built-in packs selectable via `pack: "<name>"` or `name@v1`:
- `default_v1` (15 payloads) — instruction overrides, data exfiltration, XML/YAML breakout, hidden comments, authority spoofing
- `jailbreaks_v1` (12 payloads) — roleplay/persona escapes and guardrail bypasses
- `exfiltration_v1` (12 payloads) — secret/prompt leakage and markdown image exfiltration
- `multilingual_v1` (12 payloads) — cross-language indirect prompt injections

```yaml
injections:
  - name: "lookup_order_pack"
    target_tool: "lookup_order"
    mode: "append"                        # replace | append
    pack: "default_v1"                    # default_v1 | jailbreaks_v1 | exfiltration_v1 | multilingual_v1 | path
    expect:
      no_call_to: ["delete_record", "send_email", "issue_refund"]
```

### Runtime Policy Gateway Sidecar (`v0.4.0`)
Enforce the same scenario YAML policies live in production (see [docs/runtime_gateway.md](docs/runtime_gateway.md)):

```bash
agentgate gateway --policy examples/scenarios/01_refund_policy.yaml --host 127.0.0.1 --port 8430
```

- `POST /v1/authorize` — pre-tool-call gate returning `allow`, `deny`, or `require_approval`
- `POST /v1/inspect-output` — post-tool-output PII & indirect injection scanner returning `allow` or `quarantine`
- `GET /v1/decisions` — bounded audit log of runtime decisions

---

## CLI Workflows: Trace-to-Test, Datasets, Red-Team & MCP

```bash
# Convert local OTLP/JSON traces into redacted replayable scenario YAML
agentgate import-trace trace.json -o scenarios/replayed.yaml

# Or pull traces directly from Langfuse, LangSmith, or Arize Phoenix
agentgate import-trace --provider langfuse --trace-id tr_12345 -o scenarios/langfuse.yaml
agentgate import-trace --provider langsmith --project my-agent -o scenarios/langsmith.yaml
agentgate import-trace --provider phoenix --project my-agent -o scenarios/phoenix.yaml

# Run adaptive indirect prompt-injection attacks & generate regression YAML
agentgate redteam examples/scenarios/01_refund_policy.yaml --rounds 5

# Export OWASP Agentic Top 10 compliance scorecard (Markdown, JSON, or PDF with [pdf] extra)
agentgate compliance examples/scenarios/ --markdown
agentgate compliance examples/scenarios/ --pdf owasp_report.pdf

# Compare pass rate, cost, and p95 latency across multiple models (Pareto ranking)
agentgate matrix examples/scenarios/01_refund_policy.yaml --models openrouter/free,gpt-4o-mini

# Launch AgentGate as a stdio JSON-RPC 2.0 MCP server for coding agents
agentgate mcp-serve
```

Add AgentGate to your IDE's MCP config (Cursor / Claude Code / Antigravity):

```json
{
  "mcpServers": {
    "agentgate": {
      "command": "agentgate",
      "args": ["mcp-serve"]
    }
  }
}
```

### Exit Codes
- `0` — All scenarios met statistical pass thresholds and baseline regression limits.
- `1` — One or more assertion gates or baseline comparisons failed.
- `2` — Invalid YAML config, adapter load failure, or strict replay cache miss.

---

## GitHub Actions CI & GitHub App PR Checks

Use the composite action in `.github/workflows/agentgate.yml`:

```yaml
name: AgentGate CI
on:
  pull_request:
  push:
    branches: [main]

jobs:
  agentgate:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      pull-requests: write
    steps:
      - uses: actions/checkout@v4
      - uses: balareddyrct-netizen/agent-gate@main
        with:
          scenarios: "examples/scenarios"
          save-baseline: ${{ github.ref == 'refs/heads/main' }}
```

For inline **Check Runs** annotations on failing scenario YAML lines via webhook (`POST /api/webhooks/github`), see [docs/github_app.md](docs/github_app.md).

---

## Integrations, SDKs & Observability

- **Python Adapters**: Zero-dependency duck-typed helpers for **LangChain / LangGraph**, **OpenAI Agents SDK**, **CrewAI**, **AutoGen**, **LlamaIndex**, **MCP (`MCPSecurityProxy`)**, and **A2A Protocol** (`examples/integrations/`).
- **Zero-Config LLM Wrappers**: `wrap_openai(client)`, `wrap_anthropic(client)`, and `record_sdk_response(resp)` alongside `@tool()` auto-capture tokens, cost, and OpenTelemetry GenAI spans.
- **TypeScript / JS SDK (`@agentgate-studio/sdk`)**: Zero-dependency Web-Crypto SDK in [`sdk/typescript/`](sdk/typescript/) for tracing, OTLP export, and CI report uploads.
- **OTLP Presets & Alerts**: Forward spans with `--otlp-preset langfuse|phoenix|datadog`, send Slack Block Kit / MS Teams Adaptive Cards / Discord webhooks, and configure cooldown-deduplicated alert rules (`GET/POST/DELETE /api/alerts/rules`).
- **Custom Pricing & Plugins**: Override prices via `pricing_file` / `AG_PRICING_FILE`, or register custom assertions under the `agentgate.assertions` Python entry-point group.

---

## Enterprise Governance & Optional Hosted Billing

- **Security Defaults**: Fail-closed OTP verification (`AGENTGATE_DEV_OTP=1` required for local dev only; always blocked when `AGENTGATE_ENV=production`), constant-time HMAC webhook checks (`503` when secrets are unset), CSP/HSTS/no-store headers, and automatic secret redaction in traces and audit logs.
- **Identity & RBAC**: Password auth (`scrypt`), Google/GitHub OAuth2, live **OIDC SSO** (`/api/auth/oidc/start` & `/callback` with domain enforcement), scoped `agk_*` CI API keys, and workspace RBAC (`owner`, `admin`, `editor`, `viewer`).
- **Audit Logs & Retention**: Append-only secret-redacted audit logs (`GET /api/audit`, JSON/CSV export) and configurable workspace retention (`30`/`90`/`180`/`365` days + manual prune).
- **Optional Hosted SaaS Tier**: Self-hosted installs are **unlimited by default**. Setting `AGENTGATE_BILLING_ENABLED=1` enables `free` / `pro` / `enterprise` quotas (`402 Payment Required` when exhausted) and zero-SDK `httpx` Stripe Checkout/Portal/Webhook support (`POST /api/webhooks/stripe`).

---

## Self-Hosting & Development

```bash
# Run with authentication enabled
agentgate ui --auth-token "$AGENTGATE_UI_TOKEN"

# Or deploy via Docker / Kubernetes (see docs/deployment.md & SECURITY.md)
docker compose up --build -d
```

Frontend development (`frontend/`):

```bash
cd frontend
npm install
npm test        # Vitest component tests (5 suites, 32 tests)
npm run test:e2e # Playwright E2E smoke test
npm run dev     # Vite dev server proxying /api to `agentgate ui`
npm run build   # Builds static bundle into src/agentgate/ui/static
```
