"""Integration tests for `agentgate plugin` CLI commands and `GET /api/plugins`."""

from __future__ import annotations

from pathlib import Path
from threading import Thread

import httpx
from click.testing import CliRunner

from agentgate.cli.main import cli
from agentgate.ui.server import create_ui_server


def test_cli_plugin_list_and_new(tmp_path: Path) -> None:
    runner = CliRunner()

    list_res = runner.invoke(cli, ["plugin", "list"])
    assert list_res.exit_code == 0
    assert "no_pii_leak" in list_res.output
    assert "json_valid" in list_res.output

    new_res = runner.invoke(cli, ["plugin", "new", "tone-check", "--dir", str(tmp_path)])
    assert new_res.exit_code == 0
    pkg_dir = tmp_path / "agentgate-plugin-tone-check"
    assert (pkg_dir / "pyproject.toml").exists()
    assert (pkg_dir / "src" / "agentgate_plugin_tone_check" / "plugin.py").exists()
    assert (pkg_dir / "tests" / "test_plugin.py").exists()
    pyproject_text = (pkg_dir / "pyproject.toml").read_text(encoding="utf-8")
    assert "agentgate.assertions" in pyproject_text
    assert "ToneCheckAssertion" in pyproject_text


def test_api_plugins_endpoint(tmp_path: Path) -> None:
    cfg_file = tmp_path / "agentgate.yaml"
    cfg_file.write_text(
        f'version: "1"\nproject: "plugin-api"\n'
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
            base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=5.0
        ) as client:
            resp = client.get("/api/plugins")
            assert resp.status_code == 200
            plugins = resp.json()["plugins"]
            types = {p["type"] for p in plugins}
            assert "no_pii_leak" in types
            assert "regex_match" in types
            assert "no_duplicate_calls" in types
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)
