"""Integration tests for OTP login, OAuth2 state/URL, providers, and rate limiting."""

from __future__ import annotations

from pathlib import Path
from threading import Thread

import httpx
import pytest

from agentgate.ui.server import create_ui_server


def test_otp_oauth_providers_and_rate_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Ensure no external SMTP/SMS/OAuth env vars leak into test
    for var in (
        "AGENTGATE_ENV",
        "AGENTGATE_DEV_OTP",
        "SMTP_HOST",
        "TWILIO_ACCOUNT_SID",
        "GOOGLE_CLIENT_ID",
        "GOOGLE_CLIENT_SECRET",
        "GITHUB_CLIENT_ID",
        "GITHUB_CLIENT_SECRET",
    ):
        monkeypatch.delenv(var, raising=False)

    cfg_file = tmp_path / "agentgate.yaml"
    cfg_file.write_text(
        f'version: "1"\nproject: "sec-test"\n'
        f'cache_dir: "{(tmp_path / "cache").as_posix()}"\n'
        f'history_dir: "{(tmp_path / "history").as_posix()}"\n'
        f'baseline_file: "{(tmp_path / "baseline.json").as_posix()}"\n',
        encoding="utf-8",
    )
    server, _ = create_ui_server(
        host="127.0.0.1",
        port=0,
        config_path=cfg_file,
        workspace_root=tmp_path,
        persist_history=False,
    )
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=10.0
        ) as client:
            # Providers status
            prov = client.get("/api/auth/providers")
            assert prov.status_code == 200
            pdata = prov.json()
            assert pdata["email_otp"] is True
            assert pdata["phone_otp"] is True
            assert pdata["google"] is False
            assert pdata["github"] is False

            # Google OAuth start fails cleanly when env vars missing
            assert client.get("/api/auth/oauth/google/start").status_code == 400

            # With client ID set, OAuth start returns valid URL + CSRF state
            monkeypatch.setenv("GITHUB_CLIENT_ID", "gh-demo-id")
            gh = client.get("/api/auth/oauth/github/start")
            assert gh.status_code == 200
            assert "github.com/login/oauth/authorize" in gh.json()["url"]
            assert gh.json()["state"]

            # Fail closed by default: without SMTP/Twilio or AGENTGATE_DEV_OTP=1, never leak code
            closed = client.post(
                "/api/auth/otp/send",
                json={"channel": "email", "target": "closed@example.com"},
            )
            assert closed.status_code == 400
            assert "dev_code" not in closed.json()

            # Even AGENTGATE_DEV_OTP=1 cannot override AGENTGATE_ENV=production
            monkeypatch.setenv("AGENTGATE_ENV", "production")
            monkeypatch.setenv("AGENTGATE_DEV_OTP", "1")
            prod_closed = client.post(
                "/api/auth/otp/send",
                json={"channel": "email", "target": "prod@example.com"},
            )
            assert prod_closed.status_code == 400
            assert "dev_code" not in prod_closed.json()

            # Explicit local dev opt-in allows testing OTP verify + rate-limit flow
            monkeypatch.delenv("AGENTGATE_ENV", raising=False)
            sent = client.post(
                "/api/auth/otp/send",
                json={"channel": "email", "target": "otp@example.com"},
            )
            assert sent.status_code == 200
            code = sent.json()["dev_code"]
            assert len(code) == 6

            bad = client.post(
                "/api/auth/otp/verify",
                json={"channel": "email", "target": "otp@example.com", "code": "000000"},
            )
            assert bad.status_code == 400

            ok = client.post(
                "/api/auth/otp/verify",
                json={
                    "channel": "email",
                    "target": "otp@example.com",
                    "code": code,
                    "name": "OTP User",
                },
            )
            assert ok.status_code == 200
            assert ok.json()["token"].startswith("ag_")
            assert ok.json()["user"]["auth_provider"] == "email_otp"

            # Phone OTP flow
            psent = client.post(
                "/api/auth/otp/send",
                json={"channel": "phone", "target": "+919876543210"},
            )
            assert psent.status_code == 200
            pcode = psent.json()["dev_code"]
            pok = client.post(
                "/api/auth/otp/verify",
                json={"channel": "phone", "target": "+919876543210", "code": pcode},
            )
            assert pok.status_code == 200
            assert pok.json()["user"]["phone"] == "+919876543210"

            # Rate limiting kicks in after 5 OTP sends for the same target
            codes = []
            for _ in range(6):
                r = client.post(
                    "/api/auth/otp/send",
                    json={"channel": "email", "target": "limit@example.com"},
                )
                codes.append(r.status_code)
            assert 429 in codes
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)
