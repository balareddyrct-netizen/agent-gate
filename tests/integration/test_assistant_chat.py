"""Integration tests for the built-in & LLM-backed Ask AI Help Assistant."""

from __future__ import annotations

from pathlib import Path
from threading import Thread

import httpx
import pytest

from agentgate.ui.server import create_ui_server


def test_assistant_chat_builtin_modes_and_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    cfg_file = tmp_path / "agentgate.yaml"
    cfg_file.write_text(
        f'version: "1"\nproject: "help-test"\n'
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
            # Empty question rejected
            empty = client.post("/api/assistant/chat", json={"message": "   "})
            assert empty.status_code == 400

            # YAML generation query
            yaml_resp = client.post(
                "/api/assistant/chat",
                json={"message": "Write a scenario YAML example"},
            )
            assert yaml_resp.status_code == 200
            data = yaml_resp.json()
            assert data["mode"] == "builtin"
            assert 'version: "1"' in data["reply"]
            assert "no_pii_leak" in data["reply"]

            # Plugins query
            plug_resp = client.post(
                "/api/assistant/chat",
                json={"message": "List installed plugins"},
            )
            assert plug_resp.status_code == 200
            assert "17 built-in" in plug_resp.json()["reply"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)
