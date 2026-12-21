"""Unit tests for PostgreSQL DSN normalization and account store selection."""

from __future__ import annotations

from pathlib import Path

import pytest

from agentgate.accounts import AccountStore, create_account_store
from agentgate.accounts.postgres_store import _normalize_dsn


def test_normalize_dsn_handles_postgres_scheme() -> None:
    assert _normalize_dsn("postgres://u:p@host:5432/db") == "postgresql://u:p@host:5432/db"
    assert _normalize_dsn("postgresql://u:p@host/db?sslmode=require") == (
        "postgresql://u:p@host/db?sslmode=require"
    )


def test_create_account_store_defaults_to_local_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    store = create_account_store(tmp_path / "accounts")
    assert isinstance(store, AccountStore)
    assert store.backend_name == "local_json"
