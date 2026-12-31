"""FastAPI + Uvicorn server entrypoint with ThreadingHTTPServer-compatible test shim."""

from __future__ import annotations

import contextlib
import logging
import os
import socket
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn
from fastapi import FastAPI

from agentgate.errors import ConfigError
from agentgate.runner import SuiteReport
from agentgate.schema.config import load_project_config
from agentgate.ui.app import create_app
from agentgate.ui.state import (
    ALLOWED_DEMO_PYTHON_TARGETS,
    MAX_REQUEST_BODY_BYTES,
    UIState,
)

logger = logging.getLogger("agentgate.ui")


class _UvicornServerAdapter:
    """Wraps uvicorn.Server with the legacy server_address/serve_forever/shutdown API."""

    def __init__(self, app: FastAPI, *, host: str, port: int, log_level: str = "warning") -> None:
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((host, port))
        self._sock.listen(128)
        self.server_address: tuple[str, int] = self._sock.getsockname()[:2]
        config = uvicorn.Config(
            app=app,
            host=self.server_address[0],
            port=self.server_address[1],
            log_level=log_level.lower(),
            access_log=False,
        )
        self._uvicorn = uvicorn.Server(config)

    def serve_forever(self) -> None:
        self._uvicorn.run(sockets=[self._sock])

    def shutdown(self) -> None:
        self._uvicorn.should_exit = True
        deadline = time.monotonic() + 3.0
        while not self._uvicorn.started and time.monotonic() < deadline:
            time.sleep(0.02)
        self._uvicorn.should_exit = True

    def server_close(self) -> None:
        with contextlib.suppress(OSError):
            self._sock.close()


def create_ui_app(
    *,
    workspace_root: Path | None = None,
    config_path: Path | None = None,
    report_path: Path | None = None,
    auth_token: str | None = None,
    persist_history: bool = True,
    max_body_bytes: int = MAX_REQUEST_BODY_BYTES,
) -> tuple[FastAPI, UIState]:
    """Build the FastAPI ASGI app and hydrated UIState."""
    root = (workspace_root or Path.cwd()).resolve()
    cfg = load_project_config(config_path)

    initial_report: SuiteReport | None = None
    if report_path is not None:
        if not report_path.exists():
            raise ConfigError(f"Report file not found: {report_path}")
        initial_report = SuiteReport.model_validate_json(report_path.read_text(encoding="utf-8"))

    resolved_token = auth_token if auth_token is not None else os.environ.get("AGENTGATE_UI_TOKEN")
    state = UIState(
        workspace_root=root,
        config=cfg,
        latest_report=initial_report,
        auth_token=resolved_token or None,
        persist_history=persist_history,
    )
    return create_app(state, max_body_bytes=max_body_bytes), state


def create_ui_server(
    *,
    host: str = "127.0.0.1",
    port: int = 8420,
    workspace_root: Path | None = None,
    config_path: Path | None = None,
    report_path: Path | None = None,
    auth_token: str | None = None,
    persist_history: bool = True,
    max_body_bytes: int = MAX_REQUEST_BODY_BYTES,
) -> tuple[_UvicornServerAdapter, UIState]:
    """Instantiate a Uvicorn-backed FastAPI server compatible with legacy test helpers."""
    app, state = create_ui_app(
        workspace_root=workspace_root,
        config_path=config_path,
        report_path=report_path,
        auth_token=auth_token,
        persist_history=persist_history,
        max_body_bytes=max_body_bytes,
    )
    return _UvicornServerAdapter(app, host=host, port=port), state


def serve_ui(
    *,
    host: str = "127.0.0.1",
    port: int = 8420,
    config_path: Path | None = None,
    report_path: Path | None = None,
    open_browser: bool = True,
    auth_token: str | None = None,
    log_level: str = "INFO",
) -> None:
    """Start the AgentGate Studio FastAPI server under Uvicorn until interrupted."""
    logging.basicConfig(
        level=getattr(logging, log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    app, state = create_ui_app(
        config_path=config_path,
        report_path=report_path,
        auth_token=auth_token,
    )
    url = f"http://{host}:{port}"
    if host not in ("127.0.0.1", "localhost", "::1") and not state.auth_token:
        logger.warning(
            "AgentGate UI bound to non-loopback host %s without --auth-token / AGENTGATE_UI_TOKEN",
            host,
        )
    logger.info("AgentGate Studio (FastAPI + Uvicorn) listening on %s", url)
    if open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host=host, port=port, log_level=log_level.lower())


__all__ = [
    "ALLOWED_DEMO_PYTHON_TARGETS",
    "MAX_REQUEST_BODY_BYTES",
    "UIState",
    "create_ui_app",
    "create_ui_server",
    "serve_ui",
]
