"""Compatibility shim re-exporting PostgresAccountStore from accounts.pg."""

from __future__ import annotations

from agentgate.accounts.pg import PostgresAccountStore
from agentgate.accounts.pg.base import normalize_dsn as _normalize_dsn

__all__ = ["PostgresAccountStore", "_normalize_dsn"]
