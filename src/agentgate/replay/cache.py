"""Deterministic tool response record and replay cache."""

from __future__ import annotations

import hashlib
import json
import re
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agentgate.errors import ReplayCacheMissError
from agentgate.schema.scenario import CacheMode


def _slugify(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", name).strip("_")
    return cleaned or "scenario"


def canonical_tool_key(tool_name: str, arguments: dict[str, Any]) -> str:
    """Compute a deterministic SHA-256 cache key from tool name and canonical JSON args."""
    payload = json.dumps(
        {"tool": tool_name, "arguments": arguments},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class ToolReplayCache:
    """Thread-safe disk cache for deterministic tool response recording and replay."""

    def __init__(
        self,
        *,
        cache_dir: Path,
        scenario_name: str,
        mode: CacheMode = "auto",
    ) -> None:
        self.cache_dir = cache_dir
        self.scenario_name = scenario_name
        self.mode: CacheMode = mode
        self.cache_file = cache_dir / f"{_slugify(scenario_name)}.json"
        self._lock = threading.Lock()
        self._entries: dict[str, dict[str, Any]] = self._load()

    def _load(self) -> dict[str, dict[str, Any]]:
        if self.mode == "off" or not self.cache_file.exists():
            return {}
        try:
            raw = json.loads(self.cache_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        entries = raw.get("entries")
        if isinstance(entries, dict):
            return {str(k): v for k, v in entries.items() if isinstance(v, dict)}
        return {}

    def _persist(self) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": "1",
            "scenario": self.scenario_name,
            "entries": self._entries,
        }
        tmp = self.cache_file.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        tmp.replace(self.cache_file)

    def lookup(self, tool_name: str, arguments: dict[str, Any]) -> tuple[bool, Any]:
        """Check whether a cached response exists according to the configured CacheMode."""
        if self.mode in ("off", "record"):
            return False, None

        key = canonical_tool_key(tool_name, arguments)
        with self._lock:
            entry = self._entries.get(key)
        if entry is not None:
            return True, entry.get("response")

        if self.mode == "replay":
            raise ReplayCacheMissError(
                f"Replay cache miss for tool '{tool_name}' in scenario '{self.scenario_name}' "
                f"with arguments {arguments}. Run once with --cache-mode record to populate."
            )
        return False, None

    def store(self, tool_name: str, arguments: dict[str, Any], response: Any) -> None:
        """Persist a raw tool response when recording is active."""
        if self.mode not in ("record", "auto"):
            return
        key = canonical_tool_key(tool_name, arguments)
        with self._lock:
            self._entries[key] = {
                "tool_name": tool_name,
                "arguments": arguments,
                "response": response,
                "recorded_at": datetime.now(UTC).isoformat(),
            }
            self._persist()
