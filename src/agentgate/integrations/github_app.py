"""GitHub App webhook signature verification and inline Check Run annotations."""

from __future__ import annotations

import hashlib
import hmac
import importlib
import time
from typing import Any

import httpx

from agentgate.errors import ConfigError
from agentgate.runner.models import SuiteReport


def verify_github_webhook_signature(
    raw_body: bytes,
    signature_header: str | None,
    secret: str,
) -> bool:
    """Constant-time verification of X-Hub-Signature-256 against webhook secret."""
    if not secret or not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())


def generate_app_jwt(app_id: str, private_key_pem: str) -> str:
    """Mint a short-lived RS256 GitHub App JWT (requires optional PyJWT[crypto])."""
    try:
        jwt_mod = importlib.import_module("jwt")
    except ImportError as exc:
        raise ConfigError(
            "GitHub App JWT signing requires optional 'PyJWT[crypto]'. "
            "Install with: pip install 'PyJWT[crypto]'"
        ) from exc
    now = int(time.time())
    payload = {"iat": now - 60, "exp": now + 540, "iss": str(app_id)}
    return str(jwt_mod.encode(payload, private_key_pem, algorithm="RS256"))


def build_check_run_payload(
    report: SuiteReport,
    *,
    head_sha: str,
    name: str = "AgentGate CI Gate",
    scenario_paths: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Build a GitHub Check Runs API payload with inline annotations for failing rules."""
    path_map = scenario_paths or {}
    annotations: list[dict[str, Any]] = []
    for sc in report.scenarios:
        file_path = path_map.get(sc.scenario_name, f"scenarios/{sc.scenario_name}.yaml")
        for agg in sc.assertions:
            if agg.passed:
                continue
            detail = (
                f"{agg.passed_runs}/{agg.total_runs} passed "
                f"(required >= {agg.required_pass_rate * 100:.0f}%, "
                f"95% CI [{agg.ci_low * 100:.0f}%, {agg.ci_high * 100:.0f}%])"
            )
            annotations.append(
                {
                    "path": file_path,
                    "start_line": 1,
                    "end_line": 1,
                    "annotation_level": "failure",
                    "title": f"{sc.scenario_name}: {agg.assertion_label}",
                    "message": detail,
                }
            )
            if len(annotations) >= 50:
                break

    conclusion = "success" if report.passed else "failure"
    summary = (
        f"Evaluated **{report.total_scenarios}** scenario(s) across "
        f"**{report.total_runs}** run(s) — total cost **\\${report.total_cost_usd:.5f}**."
    )
    return {
        "name": name,
        "head_sha": head_sha,
        "status": "completed",
        "conclusion": conclusion,
        "output": {
            "title": "AgentGate PASS" if report.passed else "AgentGate FAIL",
            "summary": summary,
            "annotations": annotations,
        },
    }


def create_github_check_run(
    *,
    repo: str,
    installation_token: str,
    payload: dict[str, Any],
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """POST a Check Run with inline PR annotations to GitHub REST API."""
    url = f"https://api.github.com/repos/{repo}/check-runs"
    headers = {
        "Authorization": f"Bearer {installation_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    try:
        with httpx.Client(timeout=15.0, transport=transport) as client:
            resp = client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPError as exc:
        raise ConfigError(f"Failed to create GitHub Check Run on {repo}: {exc}") from exc
    return data if isinstance(data, dict) else {"raw": data}
