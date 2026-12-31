"""Command-line interface entrypoint for AgentGate Studio."""

from __future__ import annotations

import click

from agentgate import __version__
from agentgate.cli.commands.gateway_cmd import gateway_cmd
from agentgate.cli.commands.init_run import (
    init_cmd,
    list_assertions_cmd,
    pr_comment_cmd,
    run_cmd,
)
from agentgate.cli.commands.plugins_cmd import plugin_group
from agentgate.cli.commands.security_cmd import (
    compliance_cmd,
    matrix_cmd,
    mcp_serve_cmd,
    redteam_cmd,
)
from agentgate.cli.commands.trace_cmd import import_trace_cmd
from agentgate.cli.commands.ui_cmd import ui_cmd


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(version=__version__, prog_name="agentgate")
def cli() -> None:
    """AgentGate: CI policy, budget, trace, and security gate for AI agents."""


cli.add_command(run_cmd)
cli.add_command(init_cmd)
cli.add_command(pr_comment_cmd)
cli.add_command(list_assertions_cmd)
cli.add_command(ui_cmd)
cli.add_command(plugin_group)
cli.add_command(redteam_cmd)
cli.add_command(compliance_cmd)
cli.add_command(mcp_serve_cmd)
cli.add_command(matrix_cmd)
cli.add_command(import_trace_cmd)
cli.add_command(gateway_cmd)


if __name__ == "__main__":
    cli()
