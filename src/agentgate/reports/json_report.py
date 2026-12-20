"""JSON report serializer."""

from __future__ import annotations

from pathlib import Path

from agentgate.runner.models import SuiteReport


def render_json_report(report: SuiteReport) -> str:
    """Serialize a SuiteReport to formatted JSON."""
    return report.model_dump_json(indent=2)


def write_json_report(report: SuiteReport, path: Path) -> None:
    """Write a SuiteReport JSON file to disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_json_report(report), encoding="utf-8")
