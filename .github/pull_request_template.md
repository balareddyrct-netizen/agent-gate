## Summary

<!-- Briefly describe what this PR changes and why. -->

## Related Issue

<!-- Fixes #123 -->

## Type of Change

- [ ] Bug fix
- [ ] New feature / assertion / integration
- [ ] Documentation / examples
- [ ] Refactor / CI / tests

## Checklist

- [ ] `uv run ruff check src tests examples` passes
- [ ] `uv run ruff format --check src tests examples` passes
- [ ] `uv run mypy` passes
- [ ] `uv run pytest` passes (with new tests covering changed behavior)
- [ ] Frontend checks pass if `frontend/` changed (`npm run typecheck`, `npm test`, `npm run build`)
- [ ] `CHANGELOG.md` updated under `[Unreleased]` for user-facing changes
- [ ] Docs updated under `docs/` if CLI, schema, or public API changed
