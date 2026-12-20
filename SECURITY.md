# Security Policy

## Built-in Security Controls

AgentGate includes defense-in-depth protections for CI runners and deployed UI instances:

1. **Trace Secret Redaction (`redact_secrets: true`)**: API keys (`sk-...`, `ghp_...`, `AKIA...`, `AIza...`, `xox...`), Bearer tokens, private key headers, and sensitive dictionary keys (`api_key`, `authorization`, `password`, `token`, `secret`) are automatically scrubbed before writing traces or reports.
2. **UI API Authentication**: Setting `--auth-token` or `AGENTGATE_UI_TOKEN` protects all workspace, scenario execution, history, baseline, and metrics endpoints using constant-time (`hmac.compare_digest`) Bearer token checks.
3. **Workspace Path Confinement**: The UI server rejects any scenario read or execution path resolving outside the configured workspace root.
4. **HTTP Hardening**: All UI server responses enforce `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, strict `Content-Security-Policy` on HTML, and a 10 MiB request body limit (`413 Payload Too Large`).
5. **Non-Root Container Runtime**: The official `Dockerfile` and Kubernetes manifests run as unprivileged UID/GID `10001` with dropped Linux capabilities.

## Reporting a Vulnerability

Please report suspected vulnerabilities privately via GitHub Security Advisories rather than opening a public issue. Include reproduction steps, affected version, and impact assessment.
