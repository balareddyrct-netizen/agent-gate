"""PostgreSQL mixin for custom scenarios and persisted run history."""

from __future__ import annotations

import json
import uuid
from typing import Any

from agentgate.accounts.store import _now_iso


class PostgresScenariosHistoryMixin:
    """CRUD helpers for custom scenarios and suite run history."""

    _connect: Any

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
