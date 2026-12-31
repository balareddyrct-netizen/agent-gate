"""Persistent on-disk history store for AgentGate suite runs + commit/PR trend builder."""

from __future__ import annotations

import json
import os
import re
import threading
import uuid
from pathlib import Path
from typing import Any

from agentgate.errors import ConfigError
from agentgate.runner.models import SuiteReport

_SAFE_RUN_ID_RE = re.compile(r"^[a-zA-Z0-9._-]+$")


def detect_git_context() -> dict[str, Any]:
    """Read optional CI commit/branch/PR metadata from environment variables."""
    git_sha = (
        os.environ.get("AGENTGATE_GIT_SHA")
        or os.environ.get("GITHUB_SHA")
        or os.environ.get("RENDER_GIT_COMMIT")
        or ""
    ).strip()
    git_branch = (
        os.environ.get("AGENTGATE_GIT_BRANCH")
        or os.environ.get("GITHUB_HEAD_REF")
        or os.environ.get("GITHUB_REF_NAME")
        or ""
    ).strip()
    pr_raw = os.environ.get("AGENTGATE_PR_NUMBER", "").strip()
    pr_number: int | None = int(pr_raw) if pr_raw.isdigit() else None
    return {
        "git_sha": git_sha[:12] if git_sha else None,
        "git_branch": git_branch or None,
        "pr_number": pr_number,
    }


def build_trend_series(
    entries: list[dict[str, Any]],
    *,
    branch: str | None = None,
    limit: int = 40,
) -> list[dict[str, Any]]:
    """Build oldest-to-newest chart points for pass rate, cost, and latency trends."""
    filtered = entries
    if branch:
        b = branch.strip().lower()
        filtered = [e for e in entries if str(e.get("git_branch") or "").lower() == b]
    ordered = list(reversed(filtered[: max(1, limit)]))
    points: list[dict[str, Any]] = []
    for e in ordered:
        total_sc = max(1, int(e.get("total_scenarios", 0) or 0))
        passed_sc = int(e.get("passed_scenarios", 0) or 0)
        points.append(
            {
                "run_id": e.get("run_id", ""),
                "generated_at": e.get("generated_at", ""),
                "pass_rate_pct": round((passed_sc / total_sc) * 100.0, 1),
                "total_cost_usd": float(e.get("total_cost_usd", 0.0) or 0.0),
                "p95_latency_ms": float(e.get("p95_latency_ms", 0.0) or 0.0),
                "git_sha": e.get("git_sha"),
                "git_branch": e.get("git_branch"),
                "pr_number": e.get("pr_number"),
                "passed": bool(e.get("passed", False)),
            }
        )
    return points


class RunHistoryStore:
    """Thread-safe file store for recent SuiteReport executions."""

    def __init__(self, history_dir: Path, max_entries: int = 50) -> None:
        self.history_dir = history_dir
        self.max_entries = max(1, max_entries)
        self._lock = threading.Lock()
        self._seq = 0

    def save_run(
        self, report: SuiteReport, *, git_meta: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Persist a SuiteReport atomically and return its summary entry."""
        stamp = report.generated_at.replace(":", "-").replace("+", "_")
        with self._lock:
            self._seq += 1
            run_id = f"{stamp}_{self._seq:06d}_{uuid.uuid4().hex[:6]}"
            summary = self._build_summary(run_id, report, git_meta=git_meta)
            self.history_dir.mkdir(parents=True, exist_ok=True)
            target = self.history_dir / f"{run_id}.json"
            tmp = target.with_suffix(".json.tmp")
            payload = report.model_dump(mode="json")
            payload["_meta"] = {
                "git_sha": summary.get("git_sha"),
                "git_branch": summary.get("git_branch"),
                "pr_number": summary.get("pr_number"),
                "p95_latency_ms": summary.get("p95_latency_ms"),
            }
            tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            tmp.replace(target)
            self._prune_old_locked()

        return summary

    def _build_summary(
        self, run_id: str, report: SuiteReport, *, git_meta: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        meta = git_meta if git_meta is not None else detect_git_context()
        max_p95 = max((sc.p95_latency_ms for sc in report.scenarios), default=0.0)
        return {
            "run_id": run_id,
            "generated_at": report.generated_at,
            "passed": report.passed,
            "total_scenarios": report.total_scenarios,
            "passed_scenarios": report.passed_scenarios,
            "failed_scenarios": report.failed_scenarios,
            "total_runs": report.total_runs,
            "total_cost_usd": report.total_cost_usd,
            "p95_latency_ms": round(max_p95, 2),
            "git_sha": meta.get("git_sha"),
            "git_branch": meta.get("git_branch"),
            "pr_number": meta.get("pr_number"),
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
            raw_meta = raw.get("_meta")
            meta: dict[str, Any] = raw_meta if isinstance(raw_meta, dict) else {}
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
                    "p95_latency_ms": float(meta.get("p95_latency_ms", 0.0) or 0.0),
                    "git_sha": meta.get("git_sha"),
                    "git_branch": meta.get("git_branch"),
                    "pr_number": meta.get("pr_number"),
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
