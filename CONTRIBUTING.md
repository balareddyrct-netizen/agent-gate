# Contributing to AgentGate Studio

Thank you for helping improve AgentGate Studio! We welcome bug reports, documentation updates, assertion plugins, integration examples, security packs, and UI enhancements.

## Development Setup

### Prerequisites
- Python **3.11+** and [`uv`](https://docs.astral.sh/uv/)
- Node.js **20+** (Node 22 recommended) and `npm`

### Install Dependencies
```bash
git clone https://github.com/balareddyrct-netizen/agent-gate.git
cd agent-gate
uv sync --all-groups
cd frontend && npm ci && cd ..
```

### Run Local Dev Mode
```bash
# Terminal 1: Backend API + Studio UI
uv run agentgate ui --no-open

# Terminal 2: React/Vite dev server with /api proxy
cd frontend && npm run dev
```

## Pre-PR Verification Checklist

Run the same checks GitHub Actions runs before opening a pull request:

```bash
# Python lint, format, type check, tests
uv run ruff check src tests examples
uv run ruff format --check src tests examples
uv run mypy
uv run pytest --cov=agentgate --cov-report=term-missing

# Frontend typecheck, unit tests, production build
cd frontend
npm run typecheck
npm test
npm run build
cd ..

# Documentation build (if docs/ or mkdocs.yml changed)
uv run --group docs mkdocs build --strict
```

Optional pre-commit hooks:
```bash
pip install pre-commit
pre-commit install
```

## Adding New Features

- **Assertion Plugins**: Subclass/implement `AssertionPlugin` (`assertion_type`, `validate`, `label`, `evaluate`), register in `src/agentgate/assertions/registry.py`, add unit tests under `tests/unit/`, and document it in `docs/assertions.md`.
- **Framework Integrations**: Keep integrations zero-dependency / duck-typed in `src/agentgate/integrations/` with an offline runnable example under `examples/integrations/`.
- **Security Packs**: Add versioned YAML packs under `src/agentgate/security/packs/<name>_v1.yaml` with clear categories and payload IDs.
- **Changelog**: Add user-facing changes under `[Unreleased]` in `CHANGELOG.md`.

## Security Disclosures

Please do **not** open public GitHub issues for security vulnerabilities. Follow [SECURITY.md](SECURITY.md) instead.

## Code of Conduct

All contributors are expected to uphold our [Code of Conduct](CODE_OF_CONDUCT.md).
