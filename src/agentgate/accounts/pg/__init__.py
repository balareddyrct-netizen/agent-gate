"""Modular PostgreSQL-backed AccountStore package."""

from __future__ import annotations

from agentgate.accounts.pg.base import PostgresBaseStore, normalize_dsn
from agentgate.accounts.pg.scenarios_history_mixin import PostgresScenariosHistoryMixin
from agentgate.accounts.pg.studio_mixin import PostgresStudioMixin
from agentgate.accounts.pg.users_mixin import PostgresUsersMixin
from agentgate.accounts.pg.workspaces_mixin import PostgresWorkspacesMixin


class PostgresAccountStore(
    PostgresUsersMixin,
    PostgresWorkspacesMixin,
    PostgresStudioMixin,
    PostgresScenariosHistoryMixin,
    PostgresBaseStore,
):
    """Persistent PostgreSQL store for accounts, sessions, workspaces, Studio & history."""


__all__ = ["PostgresAccountStore", "normalize_dsn"]
