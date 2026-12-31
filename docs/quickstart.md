# Quickstart

Get AgentGate Studio running locally or in GitHub Actions in under 5 minutes.

## 1. Install

```bash
pip install agentgate-studio
```

With PostgreSQL persistence for accounts, workspaces, Studio agents, and run history:

```bash
pip install "agentgate-studio[postgres]"
```

## 2. Launch the Interactive Studio (`BUILD | TEST`)

```bash
agentgate ui
```

Open `http://127.0.0.1:8420`:

- **BUILD** — Create agents (`mock`, `openrouter`, `openai`, `anthropic`, `gemini`, `ollama`, `custom`), manage model connections, visually wire agents to models on the **Connection Map**, and orchestrate multi-agent workflows (`graph`, `sequential`, `supervisor`, `parallel`).
- **TEST** — Execute scenarios, inspect step-level assertion evidence, explore the time-offset **Trace & OTel Spans** Gantt waterfall, run the **Adaptive AI Red-Teamer**, and freeze live traces into deterministic CI YAML.

## 3. Scaffold a CLI / CI Project

```bash
agentgate init
agentgate run scenarios/example.yaml --print-trace
```

Run the bundled examples:

```bash
agentgate run examples/scenarios/ --print-trace
```

## 4. Key CLI Commands

```bash
# Run scenarios with optional repeats and baseline comparison
agentgate run examples/scenarios/ --runs 5 --print-trace

# Adaptive indirect prompt-injection red-team scan
agentgate redteam examples/scenarios/01_refund_policy.yaml --rounds 5

# OWASP Agentic Top 10 compliance evidence scorecard
agentgate compliance examples/scenarios/ --markdown

# Multi-model Pareto comparison (pass rate x cost x p95 latency)
agentgate matrix examples/scenarios/01_refund_policy.yaml --models openrouter/free,gpt-4o-mini

# Start stdio JSON-RPC 2.0 MCP server for coding agents
agentgate mcp-serve

# List all registered built-in and entry-point assertion plugins
agentgate plugins list
```

## 5. Gate Pull Requests in GitHub Actions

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

### Exit Codes

| Code | Meaning |
| --- | --- |
| `0` | All scenarios met pass thresholds and baseline regression limits |
| `1` | One or more assertions or baseline checks failed |
| `2` | Invalid YAML config, adapter error, or strict replay cache miss |
