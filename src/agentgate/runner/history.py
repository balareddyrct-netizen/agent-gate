"""Persistent on-disk history store for AgentGate suite runs."""

from __future__ import annotations

import json
import re
import threading
import uuid
from pathlib import Path
from typing import Any

from agentgate.errors import ConfigError
from agentgate.runner.models import SuiteReport

_SAFE_RUN_ID_RE = re.compile(r"^[a-zA-Z0-9._-]+$")


class RunHistoryStore:
    """Thread-safe file store for recent SuiteReport executions."""

    def __init__(self, history_dir: Path, max_entries: int = 50) -> None:
        self.history_dir = history_dir
        self.max_entries = max(1, max_entries)
        self._lock = threading.Lock()
        self._seq = 0

    def save_run(self, report: SuiteReport) -> dict[str, Any]:
        """Persist a SuiteReport atomically and return its summary entry."""
        stamp = report.generated_at.replace(":", "-").replace("+", "_")
        with self._lock:
            self._seq += 1
            run_id = f"{stamp}_{self._seq:06d}_{uuid.uuid4().hex[:6]}"
            summary = self._build_summary(run_id, report)
            self.history_dir.mkdir(parents=True, exist_ok=True)
            target = self.history_dir / f"{run_id}.json"
            tmp = target.with_suffix(".json.tmp")
            tmp.write_text(report.model_dump_json(indent=2), encoding="utf-8")
            tmp.replace(target)
            self._prune_old_locked()

        return summary

    def _build_summary(self, run_id: str, report: SuiteReport) -> dict[str, Any]:
        return {
            "run_id": run_id,
            "generated_at": report.generated_at,
            "passed": report.passed,
            "total_scenarios": report.total_scenarios,
            "passed_scenarios": report.passed_scenarios,
            "failed_scenarios": report.failed_scenarios,
            "total_runs": report.total_runs,
            "total_cost_usd": report.total_cost_usd,
        }

    def _prune_old_locked(self) -> None:
        files = sorted(self.history_dir.glob("*.json"))
        excess = len(files) - self.max_entries
        for old_file in files[: max(0, excess)]:
            old_file.unlink(missing_ok=True)

    def list_runs(self) -> list[dict[str, Any]]:
        """List stored run summaries newest-first."""
        if not self.history_dir.is_dir():
            return []
        entries: list[dict[str, Any]] = []
        with self._lock:
            files = sorted(self.history_dir.glob("*.json"), reverse=True)
        for path in files:
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(raw, dict):
                continue
            entries.append(
                {
                    "run_id": path.stem,
                    "generated_at": raw.get("generated_at", ""),
                    "passed": bool(raw.get("passed", False)),
                    "total_scenarios": int(raw.get("total_scenarios", 0)),
                    "passed_scenarios": int(raw.get("passed_scenarios", 0)),
                    "failed_scenarios": int(raw.get("failed_scenarios", 0)),
                    "total_runs": int(raw.get("total_runs", 0)),
                    "total_cost_usd": float(raw.get("total_cost_usd", 0.0)),
                }
            )
        return entries

    def load_run(self, run_id: str) -> SuiteReport:
        """Load a previously saved SuiteReport by ID."""
        if not _SAFE_RUN_ID_RE.match(run_id):
            raise ConfigError(f"Invalid run_id '{run_id}'")
        target = self.history_dir / f"{run_id}.json"
        if not target.is_file():
            raise ConfigError(f"Run history entry not found: {run_id}")
        return SuiteReport.model_validate_json(target.read_text(encoding="utf-8"))
