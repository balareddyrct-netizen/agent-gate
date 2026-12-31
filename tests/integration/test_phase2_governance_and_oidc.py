"""Integration tests for GitHub webhook, audit/retention APIs, alert rules, and OIDC exchange."""

from __future__ import annotations

import hashlib
import hmac
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from agentgate.accounts.oidc import (
    consume_oidc_state,
    exchange_oidc_code,
    issue_oidc_state,
)
from agentgate.schema.config import AgentGateConfig
from agentgate.ui.app import create_app
from agentgate.ui.state import UIState


def test_phase2_webhook_audit_retention_alerts_and_oidc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = AgentGateConfig(
        project="phase2-api",
        cache_dir=str(tmp_path / "cache"),
        history_dir=str(tmp_path / "history"),
        baseline_file=str(tmp_path / "baseline.json"),
    )
    state = UIState(workspace_root=tmp_path, config=cfg, persist_history=False)
    client = TestClient(create_app(state))

    # GitHub webhook fails closed without secret
    monkeypatch.delenv("GITHUB_WEBHOOK_SECRET", raising=False)
    assert client.post("/api/webhooks/github", content=b"{}").status_code == 503

    # Signed GitHub webhook accepted and recorded in audit log
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", "gh-wh-secret")
    body = b'{"repository":{"full_name":"acme/agent"}}'
    sig = "sha256=" + hmac.new(b"gh-wh-secret", body, hashlib.sha256).hexdigest()
    bad_wh = client.post(
        "/api/webhooks/github", content=body, headers={"x-hub-signature-256": "sha256=bad"}
    )
    assert bad_wh.status_code == 401
    ok_wh = client.post(
        "/api/webhooks/github",
        content=body,
        headers={"x-hub-signature-256": sig, "x-github-event": "pull_request"},
    )
    assert ok_wh.status_code == 200 and ok_wh.json()["repository"] == "acme/agent"

    # Audit log JSON & CSV
    audit_json = client.get("/api/audit")
    assert audit_json.status_code == 200
    assert any(e["action"] == "github.webhook.pull_request" for e in audit_json.json()["events"])
    audit_csv = client.get("/api/audit?format=csv")
    assert audit_csv.status_code == 200 and "github.webhook.pull_request" in audit_csv.text

    # Retention get / update / prune
    ws_id = client.post("/api/workspaces", json={"name": "Ent WS"}).json()["id"]
    assert client.get(f"/api/workspaces/{ws_id}/retention").json()["retention_days"] == 90
    assert (
        client.post(f"/api/workspaces/{ws_id}/retention", json={"retention_days": 30}).json()[
            "retention_days"
        ]
        == 30
    )
    assert client.post(f"/api/workspaces/{ws_id}/retention/prune").status_code == 200

    # Alert rules CRUD
    rule = client.post(
        "/api/alerts/rules",
        json={"name": "Cost spike", "metric": "cost_usd", "operator": "gt", "threshold": 1.0},
    )
    assert rule.status_code == 200
    rid = rule.json()["id"]
    assert len(client.get("/api/alerts/rules").json()["rules"]) == 1
    assert client.delete(f"/api/alerts/rules/{rid}").status_code == 200

    # OIDC CSRF state + code exchange helper
    st = issue_oidc_state()
    assert consume_oidc_state(st) is True
    assert consume_oidc_state(st) is False

    def _oidc_mock(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "tok-1"})
        return httpx.Response(200, json={"email": "sso@acme.com", "name": "SSO User"})

    monkeypatch.setenv("OAUTH_OIDC_ALLOWED_DOMAINS", "acme.com")
    profile = exchange_oidc_code(
        discovery={
            "token_endpoint": "https://idp.example/token",
            "userinfo_endpoint": "https://idp.example/userinfo",
        },
        code="abc",
        redirect_uri="https://app.example/cb",
        client_id="cid",
        client_secret="csec",
        transport=httpx.MockTransport(_oidc_mock),
    )
    assert profile["email"] == "sso@acme.com"
