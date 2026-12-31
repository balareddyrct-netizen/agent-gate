"""Workspace data retention policies and expired record pruning helpers."""

from __future__ import annotations

import json
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from agentgate.errors import ConfigError

ALLOWED_RETENTION_DAYS: tuple[int, ...] = (30, 90, 180, 365)


def _parse_iso(raw: str) -> datetime | None:
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
    except (ValueError, TypeError):
        return None


class RetentionPolicyStore:
    """Persist per-workspace retention days and prune expired history/audit records."""

    def __init__(self, policy_file: Path) -> None:
        self.policy_file = policy_file
        self._lock = threading.Lock()
        self._policies: dict[str, int] = {}
        self._load()

    def _load(self) -> None:
        if not self.policy_file.is_file():
            return
        try:
            raw = json.loads(self.policy_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if isinstance(raw, dict):
            self._policies = {str(k): int(v) for k, v in raw.items() if isinstance(v, int)}

    def _flush(self) -> None:
        self.policy_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.policy_file.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self._policies, indent=2), encoding="utf-8")
        tmp.replace(self.policy_file)

    def get_retention_days(self, workspace_id: str) -> int:
        with self._lock:
            return self._policies.get(workspace_id, 90)

    def set_retention_days(self, workspace_id: str, days: int) -> int:
        if days not in ALLOWED_RETENTION_DAYS:
            raise ConfigError(
                f"Invalid retention_days '{days}'. Allowed: {list(ALLOWED_RETENTION_DAYS)}"
            )
        with self._lock:
            self._policies[workspace_id] = days
            self._flush()
            return days


def purge_expired_records(
    *,
    retention_days: int,
    history_dir: Path | None = None,
    audit_file: Path | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Delete run history JSON files and audit JSONL lines older than `retention_days`."""
    ref = now or datetime.now(UTC)
    cutoff = ref - timedelta(days=max(1, retention_days))
    removed_runs = 0
    removed_audit = 0

    if history_dir is not None and history_dir.is_dir():
        for path in history_dir.glob("*.json"):
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                stamp = _parse_iso(str(raw.get("generated_at") or ""))
            except (OSError, json.JSONDecodeError):
                continue
            if stamp is not None and stamp < cutoff:
                path.unlink(missing_ok=True)
                removed_runs += 1

    if audit_file is not None and audit_file.is_file():
        kept: list[str] = []
        for line in audit_file.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                item = json.loads(line)
                stamp = _parse_iso(str(item.get("timestamp") or ""))
            except json.JSONDecodeError:
                continue
            if stamp is not None and stamp < cutoff:
                removed_audit += 1
            else:
                kept.append(line)
        audit_file.write_text("\n".join(kept) + ("\n" if kept else ""), encoding="utf-8")

    return {
        "retention_days": retention_days,
        "cutoff": cutoff.isoformat(),
        "removed_runs": removed_runs,
        "removed_audit_events": removed_audit,
    }
