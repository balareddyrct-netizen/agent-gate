"""Unit tests for append-only audit logs and data retention pruning."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from agentgate.accounts.audit import AuditLogStore
from agentgate.accounts.retention import RetentionPolicyStore, purge_expired_records


def test_audit_log_redaction_filtering_and_csv(tmp_path: Path) -> None:
    store = AuditLogStore(tmp_path / "audit.jsonl")
    store.record(
        action="api_key.created",
        workspace_id="ws-1",
        actor_id="u1",
        target="ci-key",
        metadata={"token": "sk-1234567890abcdef123456"},
    )
    store.record(
        action="member.invited",
        workspace_id="ws-2",
        actor_id="u2",
        target="bob@example.com",
    )
    rows = store.list_events(workspace_id="ws-1")
    assert len(rows) == 1
    assert "sk-1234567890abcdef123456" not in json.dumps(rows[0])
    csv_out = store.export_csv(workspace_id="ws-1")
    assert "api_key.created" in csv_out and "ws-2" not in csv_out


def test_retention_policy_and_pruning(tmp_path: Path) -> None:
    policy = RetentionPolicyStore(tmp_path / "retention.json")
    assert policy.get_retention_days("ws-1") == 90
    assert policy.set_retention_days("ws-1", 30) == 30

    hist_dir = tmp_path / "history"
    hist_dir.mkdir()
    now = datetime.now(UTC)
    old_ts = (now - timedelta(days=45)).isoformat()
    fresh_ts = (now - timedelta(days=5)).isoformat()
    (hist_dir / "old.json").write_text(json.dumps({"generated_at": old_ts}), encoding="utf-8")
    (hist_dir / "fresh.json").write_text(json.dumps({"generated_at": fresh_ts}), encoding="utf-8")

    audit_file = tmp_path / "audit.jsonl"
    audit_file.write_text(
        json.dumps({"id": "1", "timestamp": old_ts})
        + "\n"
        + json.dumps({"id": "2", "timestamp": fresh_ts})
        + "\n",
        encoding="utf-8",
    )
    result = purge_expired_records(
        retention_days=30, history_dir=hist_dir, audit_file=audit_file, now=now
    )
    assert result["removed_runs"] == 1
    assert result["removed_audit_events"] == 1
    assert not (hist_dir / "old.json").exists()
    assert (hist_dir / "fresh.json").exists()
