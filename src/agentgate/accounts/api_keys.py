"""Scoped, revocable, SHA-256-hashed Project API Keys (agk_*) for CI uploads."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agentgate.errors import ConfigError


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def _public_key(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(record["id"]),
        "workspace_id": str(record.get("workspace_id") or "global"),
        "label": str(record.get("label") or "CI Key"),
        "key_prefix": str(record.get("key_prefix") or "agk_..."),
        "scopes": list(record.get("scopes") or ["reports:write", "runs:read"]),
        "created_at": str(record.get("created_at") or ""),
        "last_used_at": record.get("last_used_at"),
    }


class APIKeyStore:
    """Thread-safe store for long-lived revocable CI API keys (`agk_*`)."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._items: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if isinstance(raw, list):
            for rec in raw:
                if isinstance(rec, dict) and rec.get("id") and rec.get("key_hash"):
                    self._items[str(rec["id"])] = rec

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(list(self._items.values()), indent=2), encoding="utf-8")

    def create_key(
        self,
        label: str,
        *,
        workspace_id: str = "global",
        scopes: list[str] | None = None,
    ) -> dict[str, Any]:
        """Create a new `agk_*` API key; returns plaintext `api_key` ONCE."""
        clean_label = label.strip()
        if not clean_label:
            raise ConfigError("API key label is required.")
        raw_key = f"agk_{secrets.token_urlsafe(24)}"
        key_id = f"key-{uuid.uuid4().hex[:10]}"
        record: dict[str, Any] = {
            "id": key_id,
            "workspace_id": workspace_id or "global",
            "label": clean_label[:80],
            "key_prefix": raw_key[:12] + "...",
            "key_hash": _hash_key(raw_key),
            "scopes": list(scopes or ["reports:write", "runs:read"]),
            "created_at": _now_iso(),
            "last_used_at": None,
        }
        with self._lock:
            self._items[key_id] = record
            self._save()
        out = _public_key(record)
        out["api_key"] = raw_key
        return out

    def list_keys(self, workspace_id: str | None = None) -> list[dict[str, Any]]:
        """List non-secret API key metadata."""
        with self._lock:
            rows = list(self._items.values())
        if workspace_id:
            rows = [r for r in rows if r.get("workspace_id") == workspace_id]
        return [_public_key(r) for r in rows]

    def revoke_key(self, key_id: str) -> bool:
        """Permanently revoke an API key by ID."""
        with self._lock:
            existed = self._items.pop(key_id, None) is not None
            if existed:
                self._save()
            return existed

    def verify_key(self, raw_key: str) -> dict[str, Any] | None:
        """Constant-time check for an `agk_*` key; returns public metadata if valid."""
        if not raw_key or not raw_key.startswith("agk_"):
            return None
        candidate_hash = _hash_key(raw_key)
        with self._lock:
            for rec in self._items.values():
                if hmac.compare_digest(candidate_hash, str(rec["key_hash"])):
                    rec["last_used_at"] = _now_iso()
                    self._save()
                    return _public_key(rec)
        return None
