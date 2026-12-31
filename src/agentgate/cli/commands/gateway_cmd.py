"""CLI command: launch the AgentGate Runtime Policy Gateway sidecar."""

from __future__ import annotations

import sys
from pathlib import Path

import click
from rich.console import Console

from agentgate.errors import AgentGateError
from agentgate.gateway import load_gateway_policy
from agentgate.gateway.app import create_gateway_app


@click.command("gateway")
@click.option(
    "--policy",
    "policy_path",
    required=True,
    type=click.Path(exists=True, path_type=Path),
    help="Scenario YAML or standalone GatewayPolicy YAML file.",
)
@click.option("--host", default="127.0.0.1", show_default=True)
@click.option("--port", type=int, default=8430, show_default=True)
def gateway_cmd(policy_path: Path, host: str, port: int) -> None:
    """Run the live HTTP/MCP policy gateway enforcing scenario rules in production."""
    import uvicorn

    err_console = Console(stderr=True)
    try:
        policy = load_gateway_policy(policy_path)
        app, _ = create_gateway_app(policy)
        click.echo(f"AgentGate Policy Gateway ({policy.name}) listening on http://{host}:{port}")
        uvicorn.run(app, host=host, port=port, log_level="info")
    except AgentGateError as exc:
        err_console.print(f"[bold red]AgentGate error:[/bold red] {exc}")
        sys.exit(2)
