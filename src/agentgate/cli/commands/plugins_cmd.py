"""CLI commands: plugin listing and scaffolding."""

from __future__ import annotations

import re
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from agentgate.assertions.registry import AssertionRegistry


@click.group("plugin")
def plugin_group() -> None:
    """List installed assertion plugins or scaffold a new plugin package."""


@plugin_group.command("list")
def plugin_list_cmd() -> None:
    """List all built-in and entry-point AgentGate assertion plugins."""
    console = Console()
    plugins = AssertionRegistry.default().list_plugins()
    table = Table(title=f"AgentGate Assertion Plugins ({len(plugins)})")
    table.add_column("Type", style="bold")
    table.add_column("Category")
    table.add_column("Source")
    table.add_column("Description")
    for item in plugins:
        table.add_row(
            str(item["type"]),
            str(item["category"]),
            str(item["source"]),
            str(item["description"]),
        )
    console.print(table)


@plugin_group.command("new")
@click.argument("name")
@click.option("--dir", "parent_dir", type=click.Path(path_type=Path), default=Path("."))
@click.option("--force", is_flag=True, default=False)
def plugin_new_cmd(name: str, parent_dir: Path, force: bool) -> None:
    """Scaffold a standalone pip-installable AgentGate assertion plugin."""
    console = Console()
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", name.strip().lower()).strip("-")
    if not slug:
        raise click.BadParameter("Plugin name must contain letters or digits.")
    pkg_name = slug.replace("-", "_")
    assertion_type = pkg_name
    class_name = "".join(part.capitalize() for part in pkg_name.split("_")) + "Assertion"
    dist_name = f"agentgate-plugin-{slug}"

    root = parent_dir / dist_name
    src_dir = root / "src" / f"agentgate_plugin_{pkg_name}"
    tests_dir = root / "tests"

    files: dict[Path, str] = {
        root / "pyproject.toml": (
            "[build-system]\n"
            'requires = ["hatchling>=1.25.0"]\n'
            'build-backend = "hatchling.build"\n\n'
            "[project]\n"
            f'name = "{dist_name}"\n'
            'version = "0.1.0"\n'
            f'description = "Custom AgentGate assertion plugin: {assertion_type}"\n'
            'readme = "README.md"\n'
            'requires-python = ">=3.11"\n'
            'dependencies = ["agentgate-studio>=0.1.1"]\n\n'
            '[project.entry-points."agentgate.assertions"]\n'
            f'{assertion_type} = "agentgate_plugin_{pkg_name}.plugin:{class_name}"\n\n'
            "[tool.hatch.build.targets.wheel]\n"
            f'packages = ["src/agentgate_plugin_{pkg_name}"]\n'
        ),
        root / "README.md": (
            f"# {dist_name}\n\n"
            f"Custom AgentGate assertion plugin providing `{assertion_type}`.\n\n"
            "## Install\n\n```bash\npip install -e .\nagentgate plugin list\n```\n\n"
            f'## Usage\n\n```yaml\nassertions:\n  - type: "{assertion_type}"\n```\n'
        ),
        src_dir / "__init__.py": (
            f'"""{dist_name} package."""\n\n'
            f"from agentgate_plugin_{pkg_name}.plugin import {class_name}\n\n"
            f'__all__ = ["{class_name}"]\n'
        ),
        src_dir / "plugin.py": (
            f'"""Custom AgentGate assertion plugin: {assertion_type}."""\n\n'
            "from __future__ import annotations\n\n"
            "from agentgate.assertions.base import spec_extra\n"
            "from agentgate.schema.scenario import AssertionSpec\n"
            "from agentgate.schema.trace import AssertionResult, EvidenceItem, Trace\n\n\n"
            f"class {class_name}:\n"
            '    """Example custom assertion checking output length."""\n\n'
            f'    assertion_type = "{assertion_type}"\n\n'
            "    def validate(self, spec: AssertionSpec) -> None:\n"
            '        _ = spec_extra(spec, "max_chars", 500)\n\n'
            "    def label(self, spec: AssertionSpec) -> str:\n"
            f'        return spec.label or "{assertion_type}"\n\n'
            "    def evaluate(self, trace: Trace, spec: AssertionSpec) -> AssertionResult:\n"
            '        limit = int(spec_extra(spec, "max_chars", 500))\n'
            '        text = "" if trace.final_output is None else str(trace.final_output)\n'
            "        if len(text) <= limit:\n"
            "            return AssertionResult(\n"
            "                passed=True,\n"
            "                assertion_type=self.assertion_type,\n"
            "                assertion_label=self.label(spec),\n"
            '                summary=f"Output length {len(text)} <= {limit}.",\n'
            "            )\n"
            "        return AssertionResult(\n"
            "            passed=False,\n"
            "            assertion_type=self.assertion_type,\n"
            "            assertion_label=self.label(spec),\n"
            '            summary=f"Output length {len(text)} exceeded {limit}.",\n'
            "            evidence=[\n"
            "                EvidenceItem(\n"
            "                    run_index=trace.run_index,\n"
            '                    metric_name="output_chars",\n'
            "                    actual=len(text),\n"
            '                    expected=f"<= {limit}",\n'
            "                    trace_excerpt=trace.excerpt(),\n"
            "                )\n"
            "            ],\n"
            "        )\n"
        ),
        tests_dir / "test_plugin.py": (
            "from agentgate.schema.scenario import AssertionSpec\n"
            "from agentgate.schema.trace import Trace\n"
            f"from agentgate_plugin_{pkg_name}.plugin import {class_name}\n\n\n"
            "def test_plugin_passes_and_fails() -> None:\n"
            f"    plugin = {class_name}()\n"
            f'    spec = AssertionSpec(type="{assertion_type}", max_chars=10)\n'
            "    ok_trace = Trace(\n"
            '        trace_id="t1", scenario_name="s", run_index=0,\n'
            '        started_at="2026-01-01T00:00:00Z", duration_ms=1.0, final_output="ok",\n'
            "    )\n"
            "    assert plugin.evaluate(ok_trace, spec).passed is True\n"
            "    bad_trace = ok_trace.model_copy(update={'final_output': 'x' * 20})\n"
            "    assert plugin.evaluate(bad_trace, spec).passed is False\n"
        ),
    }

    for path, content in files.items():
        if path.exists() and not force:
            console.print(f"[yellow]Skipping existing[/yellow] {path}")
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        console.print(f"[green]Created[/green] {path}")

    console.print(f"\nNext steps:\n  cd {root}\n  pip install -e .\n  agentgate plugin list")
