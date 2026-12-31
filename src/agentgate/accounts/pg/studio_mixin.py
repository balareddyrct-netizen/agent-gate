"""PostgreSQL mixin for Studio agents, workflows, and model connections."""

from __future__ import annotations

import json
from typing import Any

from agentgate.accounts.store import _now_iso


class PostgresStudioMixin:
    """CRUD helpers for Studio agents, workflows, and model connections."""

    _connect: Any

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
