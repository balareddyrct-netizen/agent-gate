# Changelog

## v0.1.0

### Added
- **Scenario & Config Schemas**: Pydantic v2 validation for `agentgate.yaml` and scenario YAMLs with execution timeouts, statistical `min_pass_rate`, and cache modes.
- **Trace & OpenTelemetry GenAI Instrumentation**: `AgentGateContext`, `@tool()`, `wrap_tools()`, duck-typed `wrap_openai()` / `wrap_anthropic()` / `record_sdk_response()`, automatic secret redaction, updatable model pricing table, and OTLP/HTTP trace export (`export_otlp_spans`).
- **Assertions & Plugin Registry**: Built-in `never_call`, `must_call`, `require_before`, `allowed_tools_only`, `max_cost_usd`, `max_steps`, `max_latency_ms`, `max_tokens`, `no_call_to`, `output_contains`, and `output_not_contains`, plus `agentgate.assertions` entry-point discovery.
- **Record/Replay & Prompt-Injection Security**: SHA-256 deterministic tool cache and 15-payload `default_v1` tool-output injection pack.
- **CI/CD & Reporting**: Parallel runner, baseline regression detection, Rich terminal output, JSON, JUnit XML, monochrome HTML report, sticky GitHub PR comment bot, and composite GitHub Action (`action.yml`).
- **React Monochrome UI & Production Deployment**: Black & White React + TypeScript dashboard (`agentgate ui`) with polarity toggle, trace/OTel waterfall, injection matrix, persistent run history, bearer token protection, `/api/health`, `/api/readyz`, `/api/metrics`, `Dockerfile`, `docker-compose.yml`, and Kubernetes manifests.
