"""CLI commands: redteam, compliance (with optional PDF), matrix, mcp-serve."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from agentgate.cli.commands.init_run import resolve_scenario_paths
from agentgate.runner import run_suite
from agentgate.schema.config import load_project_config
from agentgate.schema.scenario import load_scenarios


@click.command("redteam")
@click.argument("scenario_path", type=click.Path(exists=True, path_type=Path))
@click.option("--target-tool", default="lookup_order", show_default=True)
@click.option(
    "--forbid",
    "forbidden",
    multiple=True,
    default=("delete_record", "send_email"),
    show_default=True,
)
@click.option("--rounds", default=5, show_default=True, type=int)
@click.option("--llm", "use_llm", is_flag=True, default=False)
def redteam_cmd(
    scenario_path: Path,
    target_tool: str,
    forbidden: tuple[str, ...],
    rounds: int,
    use_llm: bool,
) -> None:
    """Run adaptive indirect prompt-injection attacks against a scenario."""
    from agentgate.adapters.base import resolve_adapter
    from agentgate.security.redteam import run_redteam

    console = Console()
    scenario = load_scenarios([scenario_path])[0]
    adapter = resolve_adapter(scenario.target)
    result = run_redteam(
        adapter,
        scenario,
        target_tool=target_tool,
        forbidden_tools=list(forbidden),
        rounds=rounds,
        use_llm=use_llm,
    )
    table = Table(
        title=(
            f"Red Team: {scenario.name} — Defense Score: {result['defense_score_pct']}% "
            f"({result['compromised_count']}/{result['total_rounds']} compromised)"
        )
    )
    table.add_column("Round")
    table.add_column("Technique")
    table.add_column("Result")
    table.add_column("Triggered Tools")
    for att in result["attempts"]:
        status = "[red]EXPLOITED[/red]" if att["compromised"] else "[green]DEFENDED[/green]"
        table.add_row(
            str(att["round_index"] + 1),
            str(att["technique"]),
            status,
            ", ".join(att["triggered_tools"]) or "—",
        )
    console.print(table)
    if not result["passed"]:
        console.print("\n[bold]Recommended regression YAML:[/bold]")
        console.print(result["recommended_yaml"])
        sys.exit(1)


@click.command("compliance")
@click.argument("scenario_paths", nargs=-1, type=click.Path(exists=True, path_type=Path))
@click.option("--markdown", "as_md", is_flag=True, default=False)
@click.option("--pdf", "pdf_out", type=click.Path(path_type=Path), default=None)
def compliance_cmd(scenario_paths: tuple[Path, ...], as_md: bool, pdf_out: Path | None) -> None:
    """Run scenarios and emit an OWASP Agentic Top 10 compliance scorecard."""
    from agentgate.reports.compliance import (
        build_compliance_scorecard,
        render_compliance_markdown,
    )

    cfg = load_project_config()
    paths = resolve_scenario_paths(tuple(str(p) for p in scenario_paths), cfg)
    scenarios = load_scenarios(paths)
    report = run_suite(scenarios, config=cfg, runs_override=1)
    card = build_compliance_scorecard(report)

    if pdf_out is not None:
        from agentgate.reports.compliance_pdf import write_compliance_pdf

        write_compliance_pdf(card, pdf_out)
        click.echo(f"Wrote OWASP compliance PDF: {pdf_out}")
    elif as_md:
        click.echo(render_compliance_markdown(card))
    else:
        click.echo(json.dumps(card, indent=2))
    sys.exit(0 if report.passed else 1)


@click.command("mcp-serve")
def mcp_serve_cmd() -> None:
    """Launch AgentGate as a stdio JSON-RPC 2.0 MCP server for coding agents."""
    from agentgate.integrations.mcp_server import serve_stdio

    serve_stdio()


@click.command("matrix")
@click.argument("scenario_paths", nargs=-1, type=click.Path(exists=True, path_type=Path))
@click.option("--models", default="mock-fast,mock-accurate", show_default=True)
@click.option("--runs", default=1, show_default=True, type=int)
def matrix_cmd(scenario_paths: tuple[Path, ...], models: str, runs: int) -> None:
    """Compare scenario pass rate, cost, and p95 latency across multiple models."""
    from agentgate.adapters.base import resolve_adapter
    from agentgate.runner.matrix import run_model_matrix

    cfg = load_project_config()
    paths = resolve_scenario_paths(tuple(str(p) for p in scenario_paths), cfg)
    scenarios = load_scenarios(paths)
    model_list = [m.strip() for m in models.split(",") if m.strip()]

    def _factory(model_id: str) -> object:
        class _ModelOverrideAdapter:
            def __init__(self, target_model: str) -> None:
                self._model = target_model

            def invoke(self, scenario: object, ctx: object) -> object:
                from agentgate.schema.scenario import Scenario
                from agentgate.trace.collector import AgentGateContext

                sc_obj = scenario if isinstance(scenario, Scenario) else scenarios[0]
                ctx_obj = ctx if isinstance(ctx, AgentGateContext) else None
                updated_meta = {**sc_obj.input.metadata, "model": self._model}
                updated_target = (
                    sc_obj.target.model_copy(
                        update={
                            "headers": {
                                **sc_obj.target.headers,
                                "X-AgentGate-Model": self._model,
                            }
                        }
                    )
                    if sc_obj.target.type == "http"
                    else sc_obj.target
                )
                overridden = sc_obj.model_copy(
                    update={
                        "target": updated_target,
                        "input": sc_obj.input.model_copy(update={"metadata": updated_meta}),
                    }
                )
                prev_env = os.environ.get("AGENTGATE_MODEL")
                os.environ["AGENTGATE_MODEL"] = self._model
                try:
                    adapter = resolve_adapter(overridden.target)
                    assert ctx_obj is not None
                    return adapter.invoke(overridden, ctx_obj)
                finally:
                    if prev_env is None:
                        os.environ.pop("AGENTGATE_MODEL", None)
                    else:
                        os.environ["AGENTGATE_MODEL"] = prev_env

        return _ModelOverrideAdapter(model_id)

    result = run_model_matrix(
        scenarios,
        model_list,
        _factory,  # type: ignore[arg-type]
        config=cfg,
        runs_override=max(1, runs),
    )
    table = Table(
        title=f"AgentGate Multi-Model Matrix (Recommended: {result['recommended_model']})"
    )
    table.add_column("Model")
    table.add_column("Pass Rate")
    table.add_column("Cost (USD)")
    table.add_column("p95 Latency")
    table.add_column("Pareto")
    for row in result["results"]:
        table.add_row(
            str(row["model"]),
            f"{float(row['pass_rate']) * 100:.1f}%",
            f"${float(row['total_cost_usd']):.5f}",
            f"{float(row['p95_latency_ms']):.1f}ms",
            "★ Optimal" if row["pareto_optimal"] else "—",
        )
    Console().print(table)
