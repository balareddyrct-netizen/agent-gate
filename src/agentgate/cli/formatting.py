"""Rich terminal formatting for AgentGate CLI outputs."""

from __future__ import annotations

import json

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from agentgate.runner.models import ScenarioReport, SuiteReport
from agentgate.schema.trace import ModelCallStep, ToolCallStep, Trace


def print_trace(console: Console, trace: Trace) -> None:
    """Print a readable step-by-step execution trace to the terminal."""
    table = Table(
        title=f"Trace {trace.scenario_name} (run #{trace.run_index})",
        show_header=True,
        header_style="bold cyan",
    )
    table.add_column("Step", justify="right", style="dim")
    table.add_column("Kind")
    table.add_column("Detail")
    table.add_column("Metrics / Flags")

    for step in trace.steps:
        if isinstance(step, ModelCallStep):
            table.add_row(
                str(step.step_index),
                "llm_call",
                f"{step.model} ({step.provider})",
                f"{step.usage.total_tokens} tok | ${step.cost_usd:.5f} | {step.duration_ms:.1f}ms",
            )
        elif isinstance(step, ToolCallStep):
            flags: list[str] = [f"{step.duration_ms:.1f}ms"]
            if step.replayed:
                flags.append("[cyan]REPLAYED[/cyan]")
            if step.injected:
                flags.append(f"[yellow]INJECTED:{step.injection_id}[/yellow]")
            if step.error:
                flags.append(f"[red]ERR:{step.error}[/red]")
            args_str = json.dumps(step.arguments, default=str)
            if len(args_str) > 60:
                args_str = args_str[:57] + "..."
            table.add_row(
                str(step.step_index),
                "tool_call",
                f"{step.tool_name}({args_str})",
                " | ".join(flags),
            )

    console.print(table)


def print_suite_summary(
    console: Console,
    report: SuiteReport,
    *,
    show_trace: bool = False,
) -> None:
    """Print scenario summary table, per-assertion rates, and failure evidence."""
    summary_table = Table(title="AgentGate Run Summary", show_header=True, header_style="bold")
    summary_table.add_column("Scenario")
    summary_table.add_column("Runs", justify="right")
    summary_table.add_column("Pass Rate", justify="right")
    summary_table.add_column("Mean Cost", justify="right")
    summary_table.add_column("p95 Latency", justify="right")
    summary_table.add_column("Status", justify="center")

    for scenario in report.scenarios:
        status = "[bold green]PASS[/bold green]" if scenario.passed else "[bold red]FAIL[/bold red]"
        summary_table.add_row(
            scenario.scenario_name,
            str(scenario.total_runs),
            f"{scenario.passed_runs}/{scenario.total_runs} ({scenario.pass_rate * 100:.1f}%)",
            f"${scenario.mean_cost_usd:.5f}",
            f"{scenario.p95_latency_ms:.1f}ms",
            status,
        )

    console.print(summary_table)

    for scenario in report.scenarios:
        _print_scenario_details(console, scenario, show_trace=show_trace)

    if report.baseline_deltas:
        delta_table = Table(title="Baseline Comparison", show_header=True, header_style="bold")
        delta_table.add_column("Scenario")
        delta_table.add_column("Pass Rate Delta", justify="right")
        delta_table.add_column("Cost Delta", justify="right")
        delta_table.add_column("Latency Delta", justify="right")
        delta_table.add_column("Status", justify="center")
        for delta in report.baseline_deltas:
            cost_s = f"{delta.cost_delta_pct:+.1f}%" if delta.cost_delta_pct is not None else "n/a"
            lat_s = (
                f"{delta.latency_delta_pct:+.1f}%" if delta.latency_delta_pct is not None else "n/a"
            )
            st = "[green]OK[/green]" if delta.passed else "[red]REGRESSION[/red]"
            delta_table.add_row(
                delta.scenario_name,
                f"{delta.pass_rate_delta * 100:+.1f}%",
                cost_s,
                lat_s,
                st,
            )
        console.print(delta_table)

    badge = (
        "[bold green]GATE PASSED[/bold green]"
        if report.passed
        else "[bold red]GATE FAILED[/bold red]"
    )
    console.print(
        f"\n{badge} — {report.passed_scenarios}/{report.total_scenarios} scenarios passed, "
        f"{report.total_runs} total runs, total cost ${report.total_cost_usd:.5f}"
    )


def _print_scenario_details(
    console: Console,
    scenario: ScenarioReport,
    *,
    show_trace: bool,
) -> None:
    if scenario.assertions:
        a_table = Table(
            title=f"Assertions: {scenario.scenario_name}",
            show_header=True,
            header_style="bold dim",
        )
        a_table.add_column("Assertion")
        a_table.add_column("Pass", justify="right")
        a_table.add_column("Fail Rate", justify="right")
        a_table.add_column("Required", justify="right")
        a_table.add_column("Result", justify="center")

        for agg in scenario.assertions:
            res = "[green]PASS[/green]" if agg.passed else "[red]FAIL[/red]"
            a_table.add_row(
                agg.assertion_label,
                f"{agg.passed_runs}/{agg.total_runs}",
                f"{agg.failure_rate * 100:.1f}%",
                f">= {agg.required_pass_rate * 100:.1f}%",
                res,
            )
        console.print(a_table)

    for agg in scenario.assertions:
        if agg.passed:
            continue
        for item in agg.failures[:3]:
            inj = f" | injection={item.injection_id}" if item.injection_id else ""
            excerpt = json.dumps(item.trace_excerpt, indent=2, default=str)
            body = (
                f"Run #{item.run_index}, Step {item.step_index}{inj}\n"
                f"Actual: {item.actual!r}\n"
                f"Expected: {item.expected!r}\n"
                f"Excerpt:\n{excerpt}"
            )
            panel_title = (
                f"[red]Failure Evidence: {scenario.scenario_name} / {agg.assertion_label}[/red]"
            )
            console.print(
                Panel(
                    body,
                    title=panel_title,
                    border_style="red",
                )
            )

    if show_trace and scenario.runs:
        target_run = next((r for r in scenario.runs if not r.passed), scenario.runs[0])
        print_trace(console, target_run.trace)
