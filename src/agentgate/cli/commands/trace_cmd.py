"""CLI command: import real OTLP/JSON traces into replayable scenario YAMLs."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import click
from rich.console import Console

from agentgate.errors import AgentGateError
from agentgate.replay.trace_importer import import_trace_to_scenario


@click.command("import-trace")
@click.argument("trace_file", type=click.Path(exists=True, path_type=Path))
@click.option("--out", "output_yaml", type=click.Path(path_type=Path), default=None)
@click.option("--name", "scenario_name", default=None)
@click.option("--prompt", default="Replay imported production trace")
def import_trace_cmd(
    trace_file: Path,
    output_yaml: Path | None,
    scenario_name: str | None,
    prompt: str,
) -> None:
    """Convert an exported OTLP/JSON, AgentGate, or generic JSON trace into a scenario YAML."""
    err_console = Console(stderr=True)
    try:
        raw = json.loads(trace_file.read_text(encoding="utf-8"))
        result = import_trace_to_scenario(raw, scenario_name=scenario_name, prompt=prompt)
        yaml_text = str(result["yaml_content"])
        if output_yaml is not None:
            output_yaml.parent.mkdir(parents=True, exist_ok=True)
            output_yaml.write_text(yaml_text, encoding="utf-8")
            click.echo(f"Wrote imported scenario YAML ({result['format']}): {output_yaml}")
        else:
            click.echo(yaml_text)
    except (AgentGateError, ValueError, OSError) as exc:
        err_console.print(f"[bold red]AgentGate error:[/bold red] {exc}")
        sys.exit(2)
