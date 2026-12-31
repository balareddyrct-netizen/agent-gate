"""CLI command: launch the AgentGate Studio web UI."""

from __future__ import annotations

import sys
from pathlib import Path

import click
from rich.console import Console

from agentgate.errors import AgentGateError


@click.command("ui")
@click.option("--host", default="127.0.0.1", show_default=True, help="Bind host address.")
@click.option("--port", type=int, default=8420, show_default=True, help="Bind port.")
@click.option("--config", "config_path", type=click.Path(path_type=Path), default=None)
@click.option("--report", "report_path", type=click.Path(path_type=Path), default=None)
@click.option("--no-open", is_flag=True, default=False)
@click.option("--auth-token", default=None, envvar="AGENTGATE_UI_TOKEN")
@click.option(
    "--log-level",
    type=click.Choice(["DEBUG", "INFO", "WARNING", "ERROR"], case_sensitive=False),
    default="INFO",
    show_default=True,
)
def ui_cmd(
    host: str,
    port: int,
    config_path: Path | None,
    report_path: Path | None,
    no_open: bool,
    auth_token: str | None,
    log_level: str,
) -> None:
    """Launch the AgentGate Black & White React web UI."""
    err_console = Console(stderr=True)
    try:
        from agentgate.ui.server import serve_ui

        serve_ui(
            host=host,
            port=port,
            config_path=config_path,
            report_path=report_path,
            open_browser=not no_open,
            auth_token=auth_token,
            log_level=log_level,
        )
    except AgentGateError as exc:
        err_console.print(f"[bold red]AgentGate error:[/bold red] {exc}")
        sys.exit(2)
