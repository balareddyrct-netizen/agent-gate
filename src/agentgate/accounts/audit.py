"""Append-only structured audit log store with automatic secret redaction and CSV export."""

from __future__ import annotations

import csv
import io
import json
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agentgate.trace.redaction import redact_value


class AuditLogStore:
    """Thread-safe append-only JSONL audit trail for enterprise governance."""

    def __init__(self, log_file: Path) -> None:
        self.log_file = log_file
        self._lock = threading.Lock()

    def record(
        self,
        *,
        action: str,
        workspace_id: str = "global",
        actor_id: str = "local",
        role: str = "owner",
        target: str = "",
        request_id: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Append one secret-redacted event to the audit log."""
        event: dict[str, Any] = {
            "id": f"aud-{uuid.uuid4().hex[:12]}",
            "timestamp": datetime.now(UTC).isoformat(),
            "workspace_id": workspace_id,
            "actor_id": actor_id,
            "role": role,
            "action": action,
            "target": target,
            "request_id": request_id,
            "metadata": redact_value(metadata or {}),
        }
        with self._lock:
            self.log_file.parent.mkdir(parents=True, exist_ok=True)
            with self.log_file.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(event) + "\n")
        return event

    def list_events(
        self,
        *,
        workspace_id: str | None = None,
        action: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Return newest-first filtered audit events."""
        if not self.log_file.is_file():
            return []
        with self._lock:
            lines = self.log_file.read_text(encoding="utf-8").splitlines()
        out: list[dict[str, Any]] = []
        for raw in reversed(lines):
            if not raw.strip():
                continue
            try:
                item = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if not isinstance(item, dict):
                continue
            if workspace_id and item.get("workspace_id") != workspace_id:
                continue
            if action and item.get("action") != action:
                continue
            out.append(item)
            if len(out) >= max(1, min(1000, limit)):
                break
        return out

    def export_csv(self, *, workspace_id: str | None = None, limit: int = 500) -> str:
        """Render audit events as RFC-4180 CSV."""
        events = self.list_events(workspace_id=workspace_id, limit=limit)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["id", "timestamp", "workspace_id", "actor_id", "role", "action", "target"])
        for ev in events:
            writer.writerow(
                [
                    ev.get("id", ""),
                    ev.get("timestamp", ""),
                    ev.get("workspace_id", ""),
                    ev.get("actor_id", ""),
                    ev.get("role", ""),
                    ev.get("action", ""),
                    ev.get("target", ""),
                ]
            )
        return buf.getvalue()
