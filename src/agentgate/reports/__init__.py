"""Report generators for JSON, JUnit XML, GitHub PR comments, and HTML."""

from agentgate.reports.compliance import build_compliance_scorecard, render_compliance_markdown
from agentgate.reports.html_report import render_html_report, write_html_report
from agentgate.reports.json_report import render_json_report, write_json_report
from agentgate.reports.junit_report import render_junit_xml, write_junit_report
from agentgate.reports.pr_comment import (
    PR_COMMENT_MARKER,
    post_github_pr_comment,
    render_pr_comment,
)

__all__ = [
    "PR_COMMENT_MARKER",
    "build_compliance_scorecard",
    "post_github_pr_comment",
    "render_compliance_markdown",
    "render_html_report",
    "render_json_report",
    "render_junit_xml",
    "render_pr_comment",
    "write_html_report",
    "write_json_report",
    "write_junit_report",
]
