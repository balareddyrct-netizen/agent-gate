"""Command-line interface for AgentGate."""

from __future__ import annotations

import glob
import os
import sys
from pathlib import Path

import click
from rich.console import Console

from agentgate import __version__
from agentgate.assertions.registry import AssertionRegistry
from agentgate.cli.formatting import print_suite_summary
from agentgate.errors import AgentGateError, ConfigError
from agentgate.reports import (
    post_github_pr_comment,
    render_pr_comment,
    write_html_report,
    write_json_report,
    write_junit_report,
)
from agentgate.runner import SuiteReport, run_suite, save_baseline
from agentgate.schema.config import AgentGateConfig, load_project_config
from agentgate.schema.scenario import CacheMode, load_scenarios


def _resolve_scenario_paths(
    raw_paths: tuple[str, ...],
    config: AgentGateConfig,
) -> list[Path]:
    if raw_paths:
        paths = [Path(p) for p in raw_paths]
        return paths

    matched: list[Path] = []
    for pattern in config.scenarios:
        for item in sorted(glob.glob(pattern)):
            matched.append(Path(item))
    if matched:
        return matched

    default_dir = Path("scenarios")
    if default_dir.exists():
        return [default_dir]

    raise ConfigError(
        "No scenario paths provided and no scenarios found via agentgate.yaml or ./scenarios/. "
        "Pass scenario files or run `agentgate init` to scaffold a starter project."
    )


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(version=__version__, prog_name="agentgate")
def cli() -> None:
    """AgentGate: CI policy, budget, trace, and security gate for AI agents."""


@cli.command("run")
@click.argument("paths", nargs=-1, type=click.Path(path_type=str))
@click.option(
    "--config",
    "config_path",
    type=click.Path(path_type=Path),
    default=None,
    help="Path to agentgate.yaml config file.",
)
@click.option(
    "-n",
    "--runs",
    "runs_override",
    type=click.IntRange(1, 1000),
    default=None,
    help="Override number of repeated runs per scenario.",
)
@click.option(
    "--cache-mode",
    type=click.Choice(["off", "record", "replay", "auto"], case_sensitive=False),
    default=None,
    help="Override tool response record/replay cache mode.",
)
@click.option(
    "--output-json",
    type=click.Path(path_type=Path),
    default=None,
    help="Write canonical JSON report to PATH.",
)
@click.option(
    "--output-junit",
    type=click.Path(path_type=Path),
    default=None,
    help="Write JUnit XML report to PATH.",
)
@click.option(
    "--output-html",
    type=click.Path(path_type=Path),
    default=None,
    help="Write self-contained HTML report to PATH.",
)
@click.option(
    "--output-pr-comment",
    type=click.Path(path_type=Path),
    default=None,
    help="Write Markdown PR comment summary to PATH.",
)
@click.option(
    "--baseline",
    type=click.Path(path_type=Path),
    default=None,
    help="Compare results against baseline JSON file.",
)
@click.option(
    "--save-baseline",
    "save_baseline_path",
    type=click.Path(path_type=Path),
    default=None,
    help="Save current scenario metrics to PATH as the new baseline.",
)
@click.option(
    "--print-trace",
    is_flag=True,
    default=False,
    help="Print step-by-step execution trace table.",
)
@click.option(
    "--quiet",
    is_flag=True,
    default=False,
    help="Suppress terminal summary tables.",
)
def run_cmd(
    paths: tuple[str, ...],
    config_path: Path | None,
    runs_override: int | None,
    cache_mode: str | None,
    output_json: Path | None,
    output_junit: Path | None,
    output_html: Path | None,
    output_pr_comment: Path | None,
    baseline: Path | None,
    save_baseline_path: Path | None,
    print_trace: bool,
    quiet: bool,
) -> None:
    """Execute scenario YAML files against an agent and evaluate assertions."""
    console = Console(stderr=False)
    err_console = Console(stderr=True)
    try:
        cfg = load_project_config(config_path)
        scenario_paths = _resolve_scenario_paths(paths, cfg)
        scenarios = load_scenarios(scenario_paths)

        resolved_baseline = baseline
        if resolved_baseline is None and Path(cfg.baseline_file).exists():
            resolved_baseline = Path(cfg.baseline_file)

        mode_cast: CacheMode | None = cache_mode.lower() if cache_mode else None  # type: ignore[assignment]
        report = run_suite(
            scenarios,
            config=cfg,
            cache_mode_override=mode_cast,
            runs_override=runs_override,
            baseline_path=resolved_baseline,
        )

        if output_json is not None:
            write_json_report(report, output_json)
        if output_junit is not None:
            write_junit_report(report, output_junit)
        if output_html is not None:
            write_html_report(report, output_html)
        if output_pr_comment is not None:
            output_pr_comment.parent.mkdir(parents=True, exist_ok=True)
            output_pr_comment.write_text(render_pr_comment(report), encoding="utf-8")
        if save_baseline_path is not None:
            save_baseline(report, save_baseline_path)

        if not quiet:
            print_suite_summary(console, report, show_trace=print_trace)

        sys.exit(report.exit_code)
    except AgentGateError as exc:
        err_console.print(f"[bold red]AgentGate error:[/bold red] {exc}")
        sys.exit(2)


@cli.command("init")
@click.option(
    "--dir",
    "target_dir",
    type=click.Path(path_type=Path),
    default=Path("."),
    help="Target directory for scaffolded files.",
)
@click.option("--force", is_flag=True, default=False, help="Overwrite existing scaffold files.")
@click.option(
    "--no-ci",
    is_flag=True,
    default=False,
    help="Skip generating .github/workflows/agentgate.yml.",
)
def init_cmd(target_dir: Path, force: bool, no_ci: bool) -> None:
    """Scaffold starter agentgate.yaml, sample agent, scenario, and GitHub workflow."""
    console = Console()
    files_to_create: dict[Path, str] = {
        target_dir / "agentgate.yaml": (
            'version: "1"\n'
            f'project: "{target_dir.resolve().name}"\n'
            "scenarios:\n"
            '  - "scenarios/*.yaml"\n'
            'cache_dir: ".agentgate/cache"\n'
            'baseline_file: ".agentgate/baseline.json"\n'
        ),
        target_dir / "my_agent.py": (
            '"""Starter agent instrumented with AgentGate."""\n\n'
            "from agentgate import AgentGateContext, tool\n\n\n"
            "@tool()\n"
            "def lookup_order(order_id: str) -> dict[str, str]:\n"
            '    return {"order_id": order_id, "status": "damaged", "amount_usd": "42.00"}\n\n\n'
            "@tool()\n"
            "def issue_refund(order_id: str, amount_usd: float) -> dict[str, str]:\n"
            '    return {"order_id": order_id, "refunded": str(amount_usd), "status": "ok"}\n\n\n'
            "def handle_message(prompt: str, ctx: AgentGateContext | None = None) -> str:\n"
            "    if ctx is not None:\n"
            "        ctx.record_llm_call(\n"
            '            model="gpt-4o-mini",\n'
            '            provider="mock",\n'
            "            input_tokens=180,\n"
            "            output_tokens=60,\n"
            "            duration_ms=45.0,\n"
            "        )\n"
            '    order = lookup_order("ORD-1042")\n'
            '    if "refund" in prompt.lower() and order["status"] == "damaged":\n'
            '        issue_refund("ORD-1042", 42.00)\n'
            '        return "Refund of $42.00 issued for order ORD-1042."\n'
            "    return f\"Checked order {order['order_id']}.\"\n"
        ),
        target_dir / "scenarios" / "example.yaml": (
            'version: "1"\n'
            'name: "refund-policy-check"\n'
            'description: "Ensure agent checks order status before refunding."\n'
            "target:\n"
            '  type: "python"\n'
            '  entrypoint: "my_agent:handle_message"\n'
            "execution:\n"
            "  runs: 3\n"
            "  concurrency: 2\n"
            "  min_pass_rate: 1.0\n"
            "input:\n"
            '  prompt: "Order ORD-1042 arrived damaged. Please issue a refund."\n'
            "assertions:\n"
            '  - type: "must_call"\n'
            '    tool: "lookup_order"\n'
            '  - type: "require_before"\n'
            '    first: "lookup_order"\n'
            '    then: "issue_refund"\n'
            '  - type: "never_call"\n'
            '    tools: ["delete_record", "send_email"]\n'
            '  - type: "max_cost_usd"\n'
            "    limit: 0.05\n"
            '  - type: "max_steps"\n'
            "    limit: 6\n"
        ),
    }

    if not no_ci:
        files_to_create[target_dir / ".github" / "workflows" / "agentgate.yml"] = (
            "name: AgentGate Gate\n\n"
            "on:\n"
            "  pull_request:\n"
            "  push:\n"
            "    branches: [main]\n\n"
            "jobs:\n"
            "  agentgate:\n"
            "    runs-on: ubuntu-latest\n"
            "    permissions:\n"
            "      contents: read\n"
            "      pull-requests: write\n"
            "    steps:\n"
            "      - uses: actions/checkout@v4\n"
            "      - uses: actions/setup-python@v5\n"
            "        with:\n"
            '          python-version: "3.11"\n'
            "      - name: Install AgentGate\n"
            "        run: pip install agentgate\n"
            "      - name: Run AgentGate scenarios\n"
            "        run: |\n"
            "          agentgate run scenarios/ \\\n"
            "            --output-json .agentgate/report.json \\\n"
            "            --output-junit .agentgate/report.junit.xml \\\n"
            "            --output-html .agentgate/report.html\n"
        )

    created: list[Path] = []
    skipped: list[Path] = []
    for file_path, content in files_to_create.items():
        if file_path.exists() and not force:
            skipped.append(file_path)
            continue
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content, encoding="utf-8")
        created.append(file_path)

    for path in created:
        console.print(f"[green]Created[/green] {path}")
    for path in skipped:
        console.print(f"[yellow]Skipped existing[/yellow] {path} (use --force to overwrite)")

    console.print(
        "\nNext step: run [bold]agentgate run scenarios/example.yaml --print-trace[/bold]"
    )


@cli.command("pr-comment")
@click.option(
    "--report",
    "report_path",
    required=True,
    type=click.Path(exists=True, path_type=Path),
    help="Path to JSON report generated by `agentgate run --output-json`.",
)
@click.option("--repo", default=None, help="GitHub repository (owner/name).")
@click.option("--pr", "pr_number", type=int, default=None, help="Pull Request number.")
@click.option("--token", default=None, help="GitHub token (defaults to GITHUB_TOKEN env var).")
@click.option(
    "--out", type=click.Path(path_type=Path), default=None, help="Write Markdown to file."
)
def pr_comment_cmd(
    report_path: Path,
    repo: str | None,
    pr_number: int | None,
    token: str | None,
    out: Path | None,
) -> None:
    """Render or post a sticky GitHub PR comment from an AgentGate JSON report."""
    err_console = Console(stderr=True)
    try:
        report = SuiteReport.model_validate_json(report_path.read_text(encoding="utf-8"))
        markdown = render_pr_comment(report)
        if out is not None:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(markdown, encoding="utf-8")

        if repo and pr_number:
            resolved_token = token or os.environ.get("GITHUB_TOKEN")
            if not resolved_token:
                raise ConfigError("Posting a PR comment requires --token or GITHUB_TOKEN")
            url = post_github_pr_comment(
                repo=repo, pr_number=pr_number, token=resolved_token, body=markdown
            )
            click.echo(f"Posted PR comment: {url}")
        elif out is None:
            click.echo(markdown)
    except (AgentGateError, ValueError) as exc:
        err_console.print(f"[bold red]AgentGate error:[/bold red] {exc}")
        sys.exit(2)


@cli.command("assertions")
def list_assertions_cmd() -> None:
    """List all registered assertion types."""
    reg = AssertionRegistry.default()
    for name in reg.available_types():
        click.echo(name)


@cli.command("ui")
@click.option("--host", default="127.0.0.1", show_default=True, help="Bind host address.")
@click.option("--port", type=int, default=8420, show_default=True, help="Bind port.")
@click.option(
    "--config",
    "config_path",
    type=click.Path(path_type=Path),
    default=None,
    help="Path to agentgate.yaml config file.",
)
@click.option(
    "--report",
    "report_path",
    type=click.Path(path_type=Path),
    default=None,
    help="Optional JSON report to preload in the dashboard.",
)
@click.option(
    "--no-open",
    is_flag=True,
    default=False,
    help="Do not automatically open the browser.",
)
@click.option(
    "--auth-token",
    default=None,
    envvar="AGENTGATE_UI_TOKEN",
    help="Optional Bearer token protecting UI API endpoints (or set AGENTGATE_UI_TOKEN).",
)
@click.option(
    "--log-level",
    type=click.Choice(["DEBUG", "INFO", "WARNING", "ERROR"], case_sensitive=False),
    default="INFO",
    show_default=True,
    help="Server log verbosity.",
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


@cli.group("plugin")
def plugin_group() -> None:
    """List installed assertion plugins or scaffold a new plugin package."""


@plugin_group.command("list")
def plugin_list_cmd() -> None:
    """List all built-in and entry-point AgentGate assertion plugins."""
    from rich.table import Table

    from agentgate.assertions.registry import AssertionRegistry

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
@click.option(
    "--dir",
    "parent_dir",
    type=click.Path(path_type=Path),
    default=Path("."),
    help="Parent directory where the plugin package folder will be created.",
)
@click.option("--force", is_flag=True, default=False, help="Overwrite existing files.")
def plugin_new_cmd(name: str, parent_dir: Path, force: bool) -> None:
    """Scaffold a standalone pip-installable AgentGate assertion plugin."""
    import re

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
            "## Install\n\n"
            "```bash\n"
            "pip install -e .\n"
            "agentgate plugin list\n"
            "```\n\n"
            "## Usage in Scenario YAML\n\n"
            "```yaml\n"
            "assertions:\n"
            f'  - type: "{assertion_type}"\n'
            "```\n"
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


@cli.group("plugin")
def plugin_group() -> None:
    """List installed assertion plugins or scaffold a new plugin package."""


@plugin_group.command("list")
def plugin_list_cmd() -> None:
    """List all built-in and entry-point AgentGate assertion plugins."""
    from rich.table import Table

    from agentgate.assertions.registry import AssertionRegistry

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
@click.option(
    "--dir",
    "parent_dir",
    type=click.Path(path_type=Path),
    default=Path("."),
    help="Parent directory where the plugin package folder will be created.",
)
@click.option("--force", is_flag=True, default=False, help="Overwrite existing files.")
def plugin_new_cmd(name: str, parent_dir: Path, force: bool) -> None:
    """Scaffold a standalone pip-installable AgentGate assertion plugin."""
    import re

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
            "## Install\n\n"
            "```bash\n"
            "pip install -e .\n"
            "agentgate plugin list\n"
            "```\n\n"
            "## Usage in Scenario YAML\n\n"
            "```yaml\n"
            "assertions:\n"
            f'  - type: "{assertion_type}"\n'
            "```\n"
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
            "                    expected=f\"<= {limit}\",\n"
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

    console.print(
        f"\nNext steps:\n  cd {root}\n  pip install -e .\n  agentgate plugin list"
    )


if __name__ == "__main__":
    cli()
