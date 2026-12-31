# GitHub App Setup (Inline PR Checks & Annotations)

In addition to the composite GitHub Action (`action.yml`), AgentGate supports a **GitHub App** webhook that creates inline Check Runs with failure annotations pinned directly to scenario YAML lines.

## Minimal Permissions Manifest

| Permission | Access | Purpose |
| --- | --- | --- |
| Checks | Read & write | Create inline PR Check Runs & annotations |
| Pull requests | Read | Inspect PR head SHA metadata |
| Contents | Read | Read scenario YAML paths |

## Environment Variables

- `GITHUB_WEBHOOK_SECRET` — HMAC-SHA256 secret configured in your GitHub App webhook settings (`POST /api/webhooks/github`).
- `GITHUB_APP_ID` — Numeric App ID (for minting short-lived RS256 JWTs).
- `GITHUB_APP_PRIVATE_KEY` — PEM private key (install optional `PyJWT[crypto]` when minting JWTs server-side).
