"""Accounts, sessions, workspaces, and synced environments package."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from agentgate.accounts.models import (
    EnvVarItem,
    ServerEnvironment,
    UserPublic,
    Workspace,
)
from agentgate.accounts.security import (
    OAuthService,
    OtpManager,
    RateLimiter,
    RateLimitExceededError,
)
from agentgate.accounts.store import AccountStore


def create_account_store(accounts_dir: Path, database_url: str | None = None) -> Any:
    """Return PostgresAccountStore when DATABASE_URL is set, else local JSON AccountStore."""
    dsn = (database_url if database_url is not None else os.environ.get("DATABASE_URL", "")).strip()
    if dsn.startswith(("postgres://", "postgresql://")):
        from agentgate.accounts.postgres_store import PostgresAccountStore

        return PostgresAccountStore(dsn)
    return AccountStore(accounts_dir)


__all__ = [
    "AccountStore",
    "EnvVarItem",
    "OAuthService",
    "OtpManager",
    "RateLimitExceededError",
    "RateLimiter",
    "ServerEnvironment",
    "UserPublic",
    "Workspace",
    "create_account_store",
]
