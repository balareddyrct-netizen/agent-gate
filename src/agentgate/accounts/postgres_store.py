"""PostgreSQL-backed AccountStore compatible with Neon, Supabase, and Render Postgres."""

from __future__ import annotations

import hmac
import json
import re
import secrets
import threading
import time
import uuid
from typing import Any

from agentgate.accounts.models import (
    EnvVarItem,
    ServerEnvironment,
    UserPublic,
    UserRecord,
    Workspace,
)
from agentgate.accounts.store import (
    _EMAIL_RE,
    _SAFE_ID_RE,
    _SESSION_TTL_SECONDS,
    _hash_password,
    _hash_token,
    _now_iso,
    _public_user,
)
from agentgate.errors import ConfigError

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS ag_users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    phone TEXT,
    auth_provider TEXT NOT NULL DEFAULT 'password',
    role TEXT NOT NULL DEFAULT 'owner',
    password_hash TEXT NOT NULL,
    salt TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ag_sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES ag_users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    expires_at DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS ag_workspaces (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    owner_id TEXT NOT NULL,
    member_ids TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ag_environments (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES ag_workspaces(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    variables TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ag_collections (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES ag_workspaces(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    requests TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ag_studio_agents (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL DEFAULT 'global',
    payload TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ag_studio_workflows (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL DEFAULT 'global',
    payload TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ag_run_history (
    run_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL DEFAULT 'global',
    summary TEXT NOT NULL,
    report TEXT NOT NULL,
    generated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ag_custom_scenarios (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL DEFAULT 'global',
    payload TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ag_studio_models (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL DEFAULT 'global',
    payload TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ag_studio_models (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL DEFAULT 'global',
    payload TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def _normalize_dsn(dsn: str) -> str:
    clean = dsn.strip()
    if clean.startswith("postgres://"):
        clean = "postgresql://" + clean.removeprefix("postgres://")
    return clean


class PostgresAccountStore:
    """Persistent PostgreSQL store for accounts, sessions, workspaces, and environments."""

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
        self._dsn = _normalize_dsn(database_url)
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
            cur.execute(_SCHEMA_SQL)

    def _row_to_user(self, row: tuple[Any, ...]) -> UserRecord:
        return UserRecord(
            id=str(row[0]),
            email=str(row[1]),
            name=str(row[2]),
            phone=str(row[3]) if row[3] is not None else None,
            auth_provider=str(row[4]),
            role=str(row[5]),
            password_hash=str(row[6]),
            salt=str(row[7]),
            created_at=str(row[8]),
        )

    def _row_to_workspace(self, row: tuple[Any, ...]) -> Workspace:
        return Workspace(
            id=str(row[0]),
            name=str(row[1]),
            owner_id=str(row[2]),
            member_ids=list(json.loads(str(row[3]))),
            created_at=str(row[4]),
        )

    def _row_to_env(self, row: tuple[Any, ...]) -> ServerEnvironment:
        raw_vars = json.loads(str(row[3]))
        return ServerEnvironment(
            id=str(row[0]),
            workspace_id=str(row[1]),
            name=str(row[2]),
            variables=[EnvVarItem.model_validate(v) for v in raw_vars],
            updated_at=str(row[4]),
        )

    def _create_default_ws_and_env(self, cur: Any, user: UserRecord) -> Workspace:
        first_name = user.name.strip().split()[0] if user.name.strip() else "My"
        ws = Workspace(
            id=f"ws-{uuid.uuid4().hex[:8]}",
            name=f"{first_name}'s Workspace",
            owner_id=user.id,
            member_ids=[user.id],
            created_at=_now_iso(),
        )
        cur.execute(
            "INSERT INTO ag_workspaces (id, name, owner_id, member_ids, created_at) "
            "VALUES (%s, %s, %s, %s, %s)",
            (ws.id, ws.name, ws.owner_id, json.dumps(ws.member_ids), ws.created_at),
        )
        env_vars = [
            EnvVarItem(key="order_id", value="ORD-1042", secret=False).model_dump(mode="json"),
            EnvVarItem(key="api_token", value="", secret=True).model_dump(mode="json"),
        ]
        cur.execute(
            "INSERT INTO ag_environments (id, workspace_id, name, variables, updated_at) "
            "VALUES (%s, %s, %s, %s, %s)",
            (f"env-{uuid.uuid4().hex[:8]}", ws.id, "Development", json.dumps(env_vars), _now_iso()),
        )
        return ws

    def _issue_session(self, cur: Any, user_id: str) -> str:
        raw_token = f"ag_{secrets.token_urlsafe(32)}"
        cur.execute(
            "INSERT INTO ag_sessions (token_hash, user_id, created_at, expires_at) "
            "VALUES (%s, %s, %s, %s)",
            (_hash_token(raw_token), user_id, _now_iso(), time.time() + _SESSION_TTL_SECONDS),
        )
        return raw_token

    def _workspaces_for_user(self, cur: Any, user_id: str) -> list[dict[str, Any]]:
        cur.execute("SELECT id, name, owner_id, member_ids, created_at FROM ag_workspaces")
        items: list[dict[str, Any]] = []
        for row in cur.fetchall():
            ws = self._row_to_workspace(row)
            if user_id in ws.member_ids:
                items.append(ws.model_dump(mode="json"))
        return items

    def register(self, email: str, name: str, password: str) -> dict[str, Any]:
        """Register a new user account in PostgreSQL."""
        clean_email = email.strip().lower()
        clean_name = name.strip()
        if not _EMAIL_RE.match(clean_email):
            raise ConfigError("Please enter a valid email address.")
        if not clean_name:
            raise ConfigError("Please enter your name.")
        if len(password) < 6:
            raise ConfigError("Password must be at least 6 characters.")

        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM ag_users WHERE email = %s", (clean_email,))
            if cur.fetchone() is not None:
                raise ConfigError("An account with this email already exists.")
            salt_hex = secrets.token_hex(16)
            user = UserRecord(
                id=f"usr-{uuid.uuid4().hex[:8]}",
                email=clean_email,
                name=clean_name,
                role="owner",
                password_hash=_hash_password(password, salt_hex),
                salt=salt_hex,
                created_at=_now_iso(),
            )
            cur.execute(
                "INSERT INTO ag_users "
                "(id, email, name, phone, auth_provider, role, password_hash, salt, created_at) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    user.id,
                    user.email,
                    user.name,
                    user.phone,
                    user.auth_provider,
                    user.role,
                    user.password_hash,
                    user.salt,
                    user.created_at,
                ),
            )
            ws = self._create_default_ws_and_env(cur, user)
            token = self._issue_session(cur, user.id)
            return {
                "token": token,
                "user": _public_user(user).model_dump(mode="json"),
                "workspaces": [ws.model_dump(mode="json")],
            }

    def login(self, email: str, password: str) -> dict[str, Any]:
        """Authenticate an existing account and return a new session token."""
        clean_email = email.strip().lower()
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, email, name, phone, auth_provider, role, password_hash, salt, "
                "created_at FROM ag_users WHERE email = %s",
                (clean_email,),
            )
            row = cur.fetchone()
            if row is None:
                raise ConfigError("Invalid email or password.")
            user = self._row_to_user(row)
            expected = _hash_password(password, user.salt)
            if not hmac.compare_digest(expected, user.password_hash):
                raise ConfigError("Invalid email or password.")
            token = self._issue_session(cur, user.id)
            return {
                "token": token,
                "user": _public_user(user).model_dump(mode="json"),
                "workspaces": self._workspaces_for_user(cur, user.id),
            }

    def login_or_create_external(
        self,
        *,
        provider: str,
        email: str | None = None,
        phone: str | None = None,
        name: str | None = None,
    ) -> dict[str, Any]:
        """Find or create a user authenticated via OTP or OAuth2 and issue a session."""
        clean_email = (email or "").strip().lower()
        clean_phone = (phone or "").strip()
        if not clean_email and not clean_phone:
            raise ConfigError("External login requires an email or phone number.")
        synthetic_email = clean_email or f"{re.sub(r'[^0-9]+', '', clean_phone)}@phone.local"
        display_name = (name or "").strip() or (
            clean_email.split("@")[0] if clean_email else clean_phone
        )

        conn = self._connect()
        with conn.cursor() as cur:
            row = None
            if clean_email:
                cur.execute(
                    "SELECT id, email, name, phone, auth_provider, role, password_hash, salt, "
                    "created_at FROM ag_users WHERE email = %s",
                    (clean_email,),
                )
                row = cur.fetchone()
            if row is None and clean_phone:
                cur.execute(
                    "SELECT id, email, name, phone, auth_provider, role, password_hash, salt, "
                    "created_at FROM ag_users WHERE phone = %s",
                    (clean_phone,),
                )
                row = cur.fetchone()
            if row is None:
                salt_hex = secrets.token_hex(16)
                user = UserRecord(
                    id=f"usr-{uuid.uuid4().hex[:8]}",
                    email=synthetic_email,
                    name=display_name,
                    phone=clean_phone or None,
                    auth_provider=provider,
                    role="owner",
                    password_hash=_hash_password(secrets.token_urlsafe(24), salt_hex),
                    salt=salt_hex,
                    created_at=_now_iso(),
                )
                cur.execute(
                    "INSERT INTO ag_users "
                    "(id, email, name, phone, auth_provider, role, password_hash, salt, created_at)"
                    " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (
                        user.id,
                        user.email,
                        user.name,
                        user.phone,
                        user.auth_provider,
                        user.role,
                        user.password_hash,
                        user.salt,
                        user.created_at,
                    ),
                )
                self._create_default_ws_and_env(cur, user)
            else:
                user = self._row_to_user(row)
            token = self._issue_session(cur, user.id)
            return {
                "token": token,
                "user": _public_user(user).model_dump(mode="json"),
                "workspaces": self._workspaces_for_user(cur, user.id),
            }

    def authenticate_token(self, raw_token: str) -> UserPublic | None:
        if not raw_token:
            return None
        tok_hash = _hash_token(raw_token)
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT s.expires_at, u.id, u.email, u.name, u.phone, u.auth_provider, "
                "u.role, u.password_hash, u.salt, u.created_at "
                "FROM ag_sessions s JOIN ag_users u ON u.id = s.user_id "
                "WHERE s.token_hash = %s",
                (tok_hash,),
            )
            row = cur.fetchone()
            if row is None:
                return None
            if float(row[0]) <= time.time():
                cur.execute("DELETE FROM ag_sessions WHERE token_hash = %s", (tok_hash,))
                return None
            return _public_user(self._row_to_user(row[1:]))

    def logout(self, raw_token: str) -> bool:
        if not raw_token:
            return False
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute("DELETE FROM ag_sessions WHERE token_hash = %s", (_hash_token(raw_token),))
            return bool(cur.rowcount and cur.rowcount > 0)

    def list_workspaces(self, user_id: str | None = None) -> list[Workspace]:
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute("SELECT id, name, owner_id, member_ids, created_at FROM ag_workspaces")
            all_ws = [self._row_to_workspace(r) for r in cur.fetchall()]
            if user_id is None:
                return all_ws
            return [w for w in all_ws if user_id in w.member_ids]

    def create_workspace(self, name: str, owner_id: str = "local") -> Workspace:
        clean_name = name.strip()
        if not clean_name:
            raise ConfigError("Workspace name is required.")
        ws = Workspace(
            id=f"ws-{uuid.uuid4().hex[:8]}",
            name=clean_name,
            owner_id=owner_id,
            member_ids=[owner_id],
            created_at=_now_iso(),
        )
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO ag_workspaces (id, name, owner_id, member_ids, created_at) "
                "VALUES (%s, %s, %s, %s, %s)",
                (ws.id, ws.name, ws.owner_id, json.dumps(ws.member_ids), ws.created_at),
            )
            env_vars = [
                EnvVarItem(key="order_id", value="ORD-1042", secret=False).model_dump(mode="json")
            ]
            cur.execute(
                "INSERT INTO ag_environments (id, workspace_id, name, variables, updated_at) "
                "VALUES (%s, %s, %s, %s, %s)",
                (
                    f"env-{uuid.uuid4().hex[:8]}",
                    ws.id,
                    "Development",
                    json.dumps(env_vars),
                    _now_iso(),
                ),
            )
        return ws

    def delete_workspace(self, workspace_id: str, user_id: str | None = None) -> bool:
        if not _SAFE_ID_RE.match(workspace_id):
            raise ConfigError(f"Invalid workspace id '{workspace_id}'")
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute("SELECT owner_id FROM ag_workspaces WHERE id = %s", (workspace_id,))
            row = cur.fetchone()
            if row is None:
                return False
            if user_id is not None and str(row[0]) != user_id:
                raise ConfigError("Only the workspace owner can delete this workspace.")
            cur.execute("DELETE FROM ag_workspaces WHERE id = %s", (workspace_id,))
            return True

    def list_environments(self, workspace_id: str) -> list[ServerEnvironment]:
        if not _SAFE_ID_RE.match(workspace_id):
            raise ConfigError(f"Invalid workspace id '{workspace_id}'")
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, workspace_id, name, variables, updated_at "
                "FROM ag_environments WHERE workspace_id = %s",
                (workspace_id,),
            )
            return [self._row_to_env(r) for r in cur.fetchall()]

    def save_environment(self, workspace_id: str, data: dict[str, Any]) -> ServerEnvironment:
        if not _SAFE_ID_RE.match(workspace_id):
            raise ConfigError(f"Invalid workspace id '{workspace_id}'")
        raw_id = str(data.get("id") or "").strip()
        env_id = raw_id if raw_id and _SAFE_ID_RE.match(raw_id) else f"env-{uuid.uuid4().hex[:8]}"
        name = str(data.get("name") or "").strip()
        if not name:
            raise ConfigError("Environment name is required.")
        raw_vars = data.get("variables") or []
        if not isinstance(raw_vars, list):
            raise ConfigError("'variables' must be a list.")
        variables = [EnvVarItem.model_validate(v) for v in raw_vars]
        env = ServerEnvironment(
            id=env_id,
            workspace_id=workspace_id,
            name=name,
            variables=variables,
            updated_at=_now_iso(),
        )
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM ag_workspaces WHERE id = %s", (workspace_id,))
            if cur.fetchone() is None:
                raise ConfigError(f"Workspace '{workspace_id}' not found.")
            vars_json = json.dumps([v.model_dump(mode="json") for v in env.variables])
            cur.execute(
                "INSERT INTO ag_environments (id, workspace_id, name, variables, updated_at) "
                "VALUES (%s, %s, %s, %s, %s) "
                "ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name, "
                "variables = EXCLUDED.variables, updated_at = EXCLUDED.updated_at",
                (env.id, env.workspace_id, env.name, vars_json, env.updated_at),
            )
        return env

    def delete_environment(self, workspace_id: str, env_id: str) -> bool:
        if not _SAFE_ID_RE.match(workspace_id) or not _SAFE_ID_RE.match(env_id):
            raise ConfigError("Invalid workspace or environment id.")
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM ag_environments WHERE id = %s AND workspace_id = %s",
                (env_id, workspace_id),
            )
            return bool(cur.rowcount and cur.rowcount > 0)

    def has_workspace_member(self, workspace_id: str, user_id: str) -> bool:
        if not _SAFE_ID_RE.match(workspace_id):
            return False
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute("SELECT member_ids FROM ag_workspaces WHERE id = %s", (workspace_id,))
            row = cur.fetchone()
            if row is None:
                return False
            members = json.loads(str(row[0]))
            return user_id in members

    def list_collections(self, workspace_id: str) -> list[dict[str, Any]]:
        if not _SAFE_ID_RE.match(workspace_id):
            raise ConfigError(f"Invalid workspace id '{workspace_id}'")
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, workspace_id, name, requests, updated_at "
                "FROM ag_collections WHERE workspace_id = %s ORDER BY updated_at DESC",
                (workspace_id,),
            )
            return [
                {
                    "id": str(r[0]),
                    "workspace_id": str(r[1]),
                    "name": str(r[2]),
                    "requests": json.loads(str(r[3])),
                    "updated_at": str(r[4]),
                }
                for r in cur.fetchall()
            ]

    def save_collection(self, workspace_id: str, data: dict[str, Any]) -> dict[str, Any]:
        if not _SAFE_ID_RE.match(workspace_id):
            raise ConfigError(f"Invalid workspace id '{workspace_id}'")
        raw_id = str(data.get("id") or "").strip()
        col_id = raw_id if raw_id and _SAFE_ID_RE.match(raw_id) else f"col-{uuid.uuid4().hex[:8]}"
        name = str(data.get("name") or "").strip()
        if not name:
            raise ConfigError("Collection name is required.")
        requests = data.get("requests") or []
        if not isinstance(requests, list):
            raise ConfigError("'requests' must be a list.")
        now = _now_iso()
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM ag_workspaces WHERE id = %s", (workspace_id,))
            if cur.fetchone() is None:
                raise ConfigError(f"Workspace '{workspace_id}' not found.")
            cur.execute(
                "INSERT INTO ag_collections (id, workspace_id, name, requests, updated_at) "
                "VALUES (%s, %s, %s, %s, %s) "
                "ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name, "
                "requests = EXCLUDED.requests, updated_at = EXCLUDED.updated_at",
                (col_id, workspace_id, name, json.dumps(requests), now),
            )
        return {
            "id": col_id,
            "workspace_id": workspace_id,
            "name": name,
            "requests": requests,
            "updated_at": now,
        }

    def delete_collection(self, workspace_id: str, col_id: str) -> bool:
        if not _SAFE_ID_RE.match(workspace_id) or not _SAFE_ID_RE.match(col_id):
            raise ConfigError("Invalid workspace or collection id.")
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM ag_collections WHERE id = %s AND workspace_id = %s",
                (col_id, workspace_id),
            )
            return bool(cur.rowcount and cur.rowcount > 0)

    def save_run_history(
        self, summary: dict[str, Any], report_dict: dict[str, Any], workspace_id: str = "global"
    ) -> None:
        run_id = str(summary.get("run_id") or uuid.uuid4().hex[:12])
        generated_at = str(summary.get("generated_at") or _now_iso())
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO ag_run_history (run_id, workspace_id, summary, report, generated_at) "
                "VALUES (%s, %s, %s, %s, %s) "
                "ON CONFLICT (run_id) DO UPDATE SET summary = EXCLUDED.summary, "
                "report = EXCLUDED.report, generated_at = EXCLUDED.generated_at",
                (run_id, workspace_id, json.dumps(summary), json.dumps(report_dict), generated_at),
            )

    def list_run_history(self, limit: int = 50) -> list[dict[str, Any]]:
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT summary FROM ag_run_history ORDER BY generated_at DESC LIMIT %s",
                (limit,),
            )
            return [json.loads(str(r[0])) for r in cur.fetchall()]

    def load_run_history(self, run_id: str) -> dict[str, Any] | None:
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute("SELECT report FROM ag_run_history WHERE run_id = %s", (run_id,))
            row = cur.fetchone()
            return json.loads(str(row[0])) if row is not None else None

    def list_studio_agents(self, workspace_id: str = "global") -> list[dict[str, Any]]:
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT payload FROM ag_studio_agents WHERE workspace_id = %s ORDER BY updated_at",
                (workspace_id,),
            )
            return [json.loads(str(r[0])) for r in cur.fetchall()]

    def save_studio_agent(self, agent_dict: dict[str, Any], workspace_id: str = "global") -> None:
        agent_id = str(agent_dict["id"])
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO ag_studio_agents (id, workspace_id, payload, updated_at) "
                "VALUES (%s, %s, %s, %s) "
                "ON CONFLICT (id) DO UPDATE SET payload = EXCLUDED.payload, "
                "updated_at = EXCLUDED.updated_at",
                (agent_id, workspace_id, json.dumps(agent_dict), _now_iso()),
            )

    def delete_studio_agent(self, agent_id: str) -> None:
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute("DELETE FROM ag_studio_agents WHERE id = %s", (agent_id,))

    def list_studio_workflows(self, workspace_id: str = "global") -> list[dict[str, Any]]:
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT payload FROM ag_studio_workflows WHERE workspace_id = %s "
                "ORDER BY updated_at",
                (workspace_id,),
            )
            return [json.loads(str(r[0])) for r in cur.fetchall()]

    def save_studio_workflow(self, wf_dict: dict[str, Any], workspace_id: str = "global") -> None:
        wf_id = str(wf_dict["id"])
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO ag_studio_workflows (id, workspace_id, payload, updated_at) "
                "VALUES (%s, %s, %s, %s) "
                "ON CONFLICT (id) DO UPDATE SET payload = EXCLUDED.payload, "
                "updated_at = EXCLUDED.updated_at",
                (wf_id, workspace_id, json.dumps(wf_dict), _now_iso()),
            )

    def delete_studio_workflow(self, wf_id: str) -> None:
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute("DELETE FROM ag_studio_workflows WHERE id = %s", (wf_id,))

    def list_custom_scenarios(self, workspace_id: str = "global") -> list[dict[str, Any]]:
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT payload FROM ag_custom_scenarios WHERE workspace_id = %s "
                "ORDER BY updated_at",
                (workspace_id,),
            )
            return [json.loads(str(r[0])) for r in cur.fetchall()]

    def save_custom_scenario(self, record: dict[str, Any], workspace_id: str = "global") -> None:
        scenario_id = str(record["id"])
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO ag_custom_scenarios (id, workspace_id, payload, updated_at) "
                "VALUES (%s, %s, %s, %s) "
                "ON CONFLICT (id) DO UPDATE SET payload = EXCLUDED.payload, "
                "updated_at = EXCLUDED.updated_at",
                (scenario_id, workspace_id, json.dumps(record), _now_iso()),
            )

    def delete_custom_scenario(self, scenario_id: str) -> None:
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute("DELETE FROM ag_custom_scenarios WHERE id = %s", (scenario_id,))

    def list_studio_models(self, workspace_id: str = "global") -> list[dict[str, Any]]:
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT payload FROM ag_studio_models WHERE workspace_id = %s ORDER BY updated_at",
                (workspace_id,),
            )
            return [json.loads(str(r[0])) for r in cur.fetchall()]

    def save_studio_model(self, model_dict: dict[str, Any], workspace_id: str = "global") -> None:
        model_id = str(model_dict["id"])
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO ag_studio_models (id, workspace_id, payload, updated_at) "
                "VALUES (%s, %s, %s, %s) "
                "ON CONFLICT (id) DO UPDATE SET payload = EXCLUDED.payload, "
                "updated_at = EXCLUDED.updated_at",
                (model_id, workspace_id, json.dumps(model_dict), _now_iso()),
            )

    def delete_studio_model(self, model_id: str) -> None:
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute("DELETE FROM ag_studio_models WHERE id = %s", (model_id,))
