"""Report upload, HTML export, OWASP compliance scorecard, and PDF export routes."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response

from agentgate.errors import ConfigError
from agentgate.reports.compliance import build_compliance_scorecard, render_compliance_markdown
from agentgate.reports.compliance_pdf import render_compliance_pdf_bytes
from agentgate.reports.html_report import render_html_report
from agentgate.runner import SuiteReport
from agentgate.ui.middleware import read_json_object, require_auth
from agentgate.ui.state import UIState


def build_reports_router(state: UIState) -> APIRouter:
    router = APIRouter()

    @router.post("/api/report/compliance", response_model=None)
    async def compliance(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        raw_report = payload.get("report")
        if not isinstance(raw_report, dict):
            raise ConfigError("Missing 'report' object")
        rep_obj = SuiteReport.model_validate(raw_report)
        card = build_compliance_scorecard(rep_obj)
        return {"scorecard": card, "markdown": render_compliance_markdown(card)}

    @router.post("/api/report/compliance.pdf", response_model=None)
    async def compliance_pdf(request: Request) -> Response:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        raw_report = payload.get("report")
        if isinstance(raw_report, dict):
            rep_obj = SuiteReport.model_validate(raw_report)
        else:
            with state._lock:
                if state.latest_report is None:
                    raise ConfigError("No report available to export as PDF.")
                rep_obj = state.latest_report
        card = build_compliance_scorecard(rep_obj)
        pdf_bytes = render_compliance_pdf_bytes(card)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": 'attachment; filename="agentgate-owasp-compliance.pdf"'
            },
        )

    @router.post("/api/reports/upload", response_model=None)
    async def upload_report(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        raw_report = payload.get("report")
        if not isinstance(raw_report, dict):
            raise ConfigError("Missing 'report' object.")
        uploaded = SuiteReport.model_validate(raw_report)
        with state._lock:
            state.latest_report = uploaded
            state._runs_total += 1
            if uploaded.passed:
                state._runs_passed += 1
            else:
                state._runs_failed += 1
        git_meta = {
            "git_sha": str(payload["git_sha"])[:12] if payload.get("git_sha") else None,
            "git_branch": str(payload["git_branch"]) if payload.get("git_branch") else None,
            "pr_number": int(payload["pr_number"]) if payload.get("pr_number") else None,
        }
        has_git = any(v is not None for v in git_meta.values())
        state._persist_report(uploaded, git_meta=git_meta if has_git else None)
        return {
            "accepted": True,
            "passed": uploaded.passed,
            "total_scenarios": uploaded.total_scenarios,
            "total_runs": uploaded.total_runs,
        }

    @router.post("/api/report/html", response_model=None)
    async def export_html(request: Request) -> Response:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        raw_report = payload.get("report")
        if not isinstance(raw_report, dict):
            raise ConfigError("Missing 'report' object")
        report = SuiteReport.model_validate(raw_report)
        return HTMLResponse(content=render_html_report(report))

    return router
