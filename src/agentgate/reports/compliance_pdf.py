"""Pure-Python monochrome PDF export for OWASP Agentic Top 10 compliance scorecards."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from agentgate.errors import ConfigError


def render_compliance_pdf_bytes(scorecard: dict[str, Any]) -> bytes:
    """Render a clean monochrome PDF audit report using optional fpdf2 dependency."""
    import importlib

    try:
        FPDF = importlib.import_module("fpdf").FPDF
    except ImportError as exc:
        raise ConfigError(
            "PDF export requires optional dependency 'fpdf2'. "
            "Install with: pip install 'agentgate-studio[pdf]'"
        ) from exc

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 12, "AgentGate Studio - OWASP Compliance Report", new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "", 10)
    status_label = "PASS" if scorecard.get("suite_passed") else "FAIL"
    pdf.cell(
        0,
        7,
        f"Framework: {scorecard.get('framework', 'OWASP-Agentic-Top-10')}",
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.cell(
        0,
        7,
        f"Gate Status: {status_label}   |   "
        f"Compliance Score: {scorecard.get('compliance_score_pct', 0)}%   |   "
        f"Coverage: {scorecard.get('coverage_pct', 0)}%",
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.cell(
        0,
        7,
        f"Version: {scorecard.get('agentgate_version', '')}   |   "
        f"Generated: {scorecard.get('generated_at', '')}",
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.ln(5)

    # Monochrome table header
    pdf.set_fill_color(20, 20, 20)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(20, 8, "ID", border=1, fill=True)
    pdf.cell(100, 8, "Control", border=1, fill=True)
    pdf.cell(32, 8, "Status", border=1, fill=True)
    pdf.cell(38, 8, "Checks Passed", border=1, fill=True, new_x="LMARGIN", new_y="NEXT")

    pdf.set_text_color(20, 20, 20)
    pdf.set_font("Helvetica", "", 9)
    for ctrl in scorecard.get("controls") or []:
        pdf.cell(20, 8, str(ctrl.get("control_id", "")), border=1)
        pdf.cell(100, 8, str(ctrl.get("name", ""))[:58], border=1)
        pdf.cell(32, 8, str(ctrl.get("status", "")), border=1)
        checks = f"{ctrl.get('checks_passed', 0)}/{ctrl.get('checks_evaluated', 0)}"
        pdf.cell(38, 8, checks, border=1, new_x="LMARGIN", new_y="NEXT")

    return bytes(pdf.output())


def write_compliance_pdf(scorecard: dict[str, Any], path: Path) -> Path:
    """Write OWASP compliance PDF bytes to disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(render_compliance_pdf_bytes(scorecard))
    return path
