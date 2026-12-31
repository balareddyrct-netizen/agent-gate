# Deployment Guide

This guide covers running **AgentGate** in CI pipelines, Docker containers, and Kubernetes clusters.

---

## 1. Docker & Docker Compose

Build and start the production multi-stage image (Node 22 frontend builder + Python 3.11 non-root runtime):

```bash
export AGENTGATE_UI_TOKEN="$(openssl rand -hex 32)"
docker compose up --build -d
```

The UI is served at `http://localhost:8420`. Because `AGENTGATE_UI_TOKEN` is set, users must enter the bearer token in the web console unlock prompt (or pass `Authorization: Bearer <token>` to `/api/*`).

---

## 2. Kubernetes Deployment

Manifests are provided in [deploy/k8s-deployment.yaml](https://github.com/balareddyrct-netizen/agent-gate/blob/main/deploy/k8s-deployment.yaml).

Create the UI bearer token secret before applying:

```bash
kubectl create secret generic agentgate-secrets \
  --from-literal=ui-bearer-token="$(openssl rand -hex 32)"
kubectl apply -f deploy/k8s-deployment.yaml
```

### Health & Observability Endpoints

| Endpoint | Auth Required | Purpose |
|---|---|---|
| `GET /api/health` | No | Liveness probe (`status`, `version`, `uptime_seconds`, `auth_required`) |
| `GET /api/readyz` | No | Readiness probe (`ready`, `scenarios_discovered`) |
| `GET /api/metrics` | Yes (when token set) | Prometheus text exposition (`agentgate_ui_runs_total`, pass/fail counters, last cost) |

---

## 3. OpenTelemetry Collector Export

Configure `otel_endpoint` in `agentgate.yaml` or export `AGENTGATE_OTEL_ENDPOINT`:

```bash
export AGENTGATE_OTEL_ENDPOINT="http://otel-collector:4318"
agentgate run scenarios/
```

AgentGate automatically exports GenAI spans (`gen_ai.operation.name`, `gen_ai.request.model`, `gen_ai.usage.*`, `gen_ai.tool.name`, `agentgate.cost_usd`) to `<endpoint>/v1/traces` via OTLP/HTTP JSON.

---

## 4. Secret Redaction & Timeout Safeguards

- **Automatic Redaction**: Enabled by default (`redact_secrets: true` in `agentgate.yaml`). Sensitive keys (`api_key`, `authorization`, `password`, `token`) and common token prefixes (`sk-...`, `ghp_...`, `AKIA...`, `Bearer ...`) are scrubbed before trace serialization.
- **Execution Timeouts**: Set `execution.timeout_seconds: 30` in scenario YAML to prevent hung agents from blocking CI workers.

---

## 5. Automated PyPI & GHCR Releases

Tagging `vX.Y.Z` triggers [.github/workflows/release.yml](https://github.com/balareddyrct-netizen/agent-gate/blob/main/.github/workflows/release.yml):
1. Runs frontend TypeScript, Vitest, and Vite production build checks.
2. Runs Python `ruff`, `mypy`, `pytest`, and `uv build`.
3. Publishes wheel/sdist to PyPI via Trusted Publishing (`id-token: write`).
4. Builds and pushes the container image to `ghcr.io`.
