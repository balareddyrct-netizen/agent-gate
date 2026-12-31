"""PostgreSQL connection management base class."""

from __future__ import annotations

import threading
from typing import Any

from agentgate.accounts.pg.schema import SCHEMA_SQL
from agentgate.errors import ConfigError


def normalize_dsn(dsn: str) -> str:
    clean = dsn.strip()
    if clean.startswith("postgres://"):
        clean = "postgresql://" + clean.removeprefix("postgres://")
    return clean


class PostgresBaseStore:
    """Thread-safe autocommit psycopg connection manager with automatic reconnect."""

    backend_name = "postgres"

    def __init__(self, database_url: str) -> None:
        try:
            import psycopg  # type: ignore[import-not-found]
        except ImportError as exc:  # pragma: no cover
            raise ConfigError(
                "DATABASE_URL is set, but 'psycopg' is not installed. "
                "Install it with: pip install 'agentgate-studio[postgres]'"
            ) from exc

        self._psycopg: Any = psycopg
        self._dsn = normalize_dsn(database_url)
        self._conn_lock = threading.Lock()
        self._conn: Any = None
        self._ensure_schema()

    def _connect(self) -> Any:
        """Return a reusable autocommit connection, reconnecting automatically if dropped."""
        with self._conn_lock:
            if self._conn is not None and not getattr(self._conn, "closed", False):
                try:
                    with self._conn.cursor() as cur:
                        cur.execute("SELECT 1")
                    return self._conn
                except Exception:
                    self._conn = None
            self._conn = self._psycopg.connect(self._dsn, autocommit=True)
            return self._conn

    def _ensure_schema(self) -> None:
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute(SCHEMA_SQL)
