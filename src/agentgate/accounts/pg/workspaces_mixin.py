"""PostgreSQL mixin for workspaces, roles/memberships, environments, and collections."""

from __future__ import annotations

import json
import uuid
from typing import Any

from agentgate.accounts.models import EnvVarItem, ServerEnvironment, UserRecord, Workspace
from agentgate.accounts.store import _SAFE_ID_RE, _now_iso
from agentgate.errors import ConfigError


class PostgresWorkspacesMixin:
    """Workspace CRUD, RBAC memberships, environments, and workbench collections."""

    _connect: Any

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
        now = _now_iso()
        ws = Workspace(
            id=f"ws-{uuid.uuid4().hex[:8]}",
            name=f"{first_name}'s Workspace",
            owner_id=user.id,
            member_ids=[user.id],
            created_at=now,
        )
        cur.execute(
            "INSERT INTO ag_workspaces (id, name, owner_id, member_ids, created_at) "
            "VALUES (%s, %s, %s, %s, %s)",
            (ws.id, ws.name, ws.owner_id, json.dumps(ws.member_ids), ws.created_at),
        )
        cur.execute(
            "INSERT INTO ag_workspace_members (workspace_id, user_id, email, role, invited_at) "
            "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (workspace_id, user_id) DO NOTHING",
            (ws.id, user.id, user.email, "owner", now),
        )
        env_vars = [
            EnvVarItem(key="order_id", value="ORD-1042", secret=False).model_dump(mode="json"),
            EnvVarItem(key="api_token", value="", secret=True).model_dump(mode="json"),
        ]
        cur.execute(
            "INSERT INTO ag_environments (id, workspace_id, name, variables, updated_at) "
            "VALUES (%s, %s, %s, %s, %s)",
            (f"env-{uuid.uuid4().hex[:8]}", ws.id, "Development", json.dumps(env_vars), now),
        )
        return ws

    def _workspaces_for_user(self, cur: Any, user_id: str) -> list[dict[str, Any]]:
        cur.execute("SELECT id, name, owner_id, member_ids, created_at FROM ag_workspaces")
        items: list[dict[str, Any]] = []
        for row in cur.fetchall():
            ws = self._row_to_workspace(row)
            if user_id in ws.member_ids:
                items.append(ws.model_dump(mode="json"))
        return items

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
        now = _now_iso()
        ws = Workspace(
            id=f"ws-{uuid.uuid4().hex[:8]}",
            name=clean_name,
            owner_id=owner_id,
            member_ids=[owner_id],
            created_at=now,
        )
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO ag_workspaces (id, name, owner_id, member_ids, created_at) "
                "VALUES (%s, %s, %s, %s, %s)",
                (ws.id, ws.name, ws.owner_id, json.dumps(ws.member_ids), ws.created_at),
            )
            cur.execute(
                "INSERT INTO ag_workspace_members (workspace_id, user_id, email, role, invited_at) "
                "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (workspace_id, user_id) DO NOTHING",
                (ws.id, owner_id, "", "owner", now),
            )
            env_vars = [
                EnvVarItem(key="order_id", value="ORD-1042", secret=False).model_dump(mode="json")
            ]
            cur.execute(
                "INSERT INTO ag_environments (id, workspace_id, name, variables, updated_at) "
                "VALUES (%s, %s, %s, %s, %s)",
                (f"env-{uuid.uuid4().hex[:8]}", ws.id, "Development", json.dumps(env_vars), now),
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

    def list_workspace_members(self, workspace_id: str) -> list[dict[str, Any]]:
        if not _SAFE_ID_RE.match(workspace_id):
            raise ConfigError(f"Invalid workspace id '{workspace_id}'")
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT workspace_id, user_id, email, role, invited_at "
                "FROM ag_workspace_members WHERE workspace_id = %s ORDER BY invited_at",
                (workspace_id,),
            )
            return [
                {
                    "workspace_id": str(r[0]),
                    "user_id": str(r[1]),
                    "email": str(r[2]),
                    "role": str(r[3]),
                    "invited_at": str(r[4]),
                }
                for r in cur.fetchall()
            ]

    def upsert_workspace_member(
        self, workspace_id: str, *, user_id: str, email: str, role: str
    ) -> dict[str, Any]:
        if not _SAFE_ID_RE.match(workspace_id):
            raise ConfigError(f"Invalid workspace id '{workspace_id}'")
        if role not in ("owner", "admin", "editor", "viewer"):
            raise ConfigError(f"Invalid role '{role}'")
        now = _now_iso()
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute("SELECT member_ids FROM ag_workspaces WHERE id = %s", (workspace_id,))
            row = cur.fetchone()
            if row is None:
                raise ConfigError(f"Workspace '{workspace_id}' not found.")
            members: list[str] = list(json.loads(str(row[0])))
            if user_id not in members:
                members.append(user_id)
                cur.execute(
                    "UPDATE ag_workspaces SET member_ids = %s WHERE id = %s",
                    (json.dumps(members), workspace_id),
                )
            cur.execute(
                "INSERT INTO ag_workspace_members (workspace_id, user_id, email, role, invited_at) "
                "VALUES (%s, %s, %s, %s, %s) "
                "ON CONFLICT (workspace_id, user_id) DO UPDATE SET "
                "role = EXCLUDED.role, email = EXCLUDED.email",
                (workspace_id, user_id, email.strip().lower(), role, now),
            )
        return {
            "workspace_id": workspace_id,
            "user_id": user_id,
            "email": email.strip().lower(),
            "role": role,
            "invited_at": now,
        }

    def remove_workspace_member(self, workspace_id: str, user_id: str) -> bool:
        if not _SAFE_ID_RE.match(workspace_id):
            raise ConfigError(f"Invalid workspace id '{workspace_id}'")
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT owner_id, member_ids FROM ag_workspaces WHERE id = %s",
                (workspace_id,),
            )
            row = cur.fetchone()
            if row is None:
                return False
            if str(row[0]) == user_id:
                raise ConfigError("Cannot remove the workspace owner.")
            members = [m for m in json.loads(str(row[1])) if m != user_id]
            cur.execute(
                "UPDATE ag_workspaces SET member_ids = %s WHERE id = %s",
                (json.dumps(members), workspace_id),
            )
            cur.execute(
                "DELETE FROM ag_workspace_members WHERE workspace_id = %s AND user_id = %s",
                (workspace_id, user_id),
            )
            return True

    def get_workspace_role(self, workspace_id: str, user_id: str) -> str | None:
        if not _SAFE_ID_RE.match(workspace_id):
            return None
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT role FROM ag_workspace_members WHERE workspace_id = %s AND user_id = %s",
                (workspace_id, user_id),
            )
            row = cur.fetchone()
            if row is not None:
                return str(row[0])
            cur.execute(
                "SELECT owner_id, member_ids FROM ag_workspaces WHERE id = %s",
                (workspace_id,),
            )
            ws_row = cur.fetchone()
            if ws_row is None:
                return None
            if str(ws_row[0]) == user_id:
                return "owner"
            return "editor" if user_id in json.loads(str(ws_row[1])) else None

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
        return self.get_workspace_role(workspace_id, user_id) is not None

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
