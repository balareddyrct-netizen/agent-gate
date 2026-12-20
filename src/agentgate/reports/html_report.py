"""Single-file shareable HTML report generator."""

from __future__ import annotations

import html
import json
from pathlib import Path

from agentgate.runner.models import SuiteReport


def render_html_report(report: SuiteReport) -> str:
    """Render a self-contained HTML report with scenarios, assertions, and traces."""
    status_class = "pass" if report.passed else "fail"
    status_text = "PASSED" if report.passed else "FAILED"

    scenario_sections: list[str] = []
    for scenario in report.scenarios:
        s_cls = "pass" if scenario.passed else "fail"
        s_badge = "PASS" if scenario.passed else "FAIL"

        assertion_rows: list[str] = []
        for agg in scenario.assertions:
            a_cls = "pass" if agg.passed else "fail"
            a_badge = "PASS" if agg.passed else "FAIL"
            evidence_html = ""
            if agg.failures:
                items_html = []
                for item in agg.failures[:5]:
                    excerpt = html.escape(json.dumps(item.trace_excerpt, indent=2, default=str))
                    items_html.append(
                        f"<li>Run #{item.run_index}, Step {html.escape(str(item.step_index))}: "
                        f"actual=<code>{html.escape(repr(item.actual))}</code>, "
                        f"expected=<code>{html.escape(repr(item.expected))}</code>"
                        f"<pre>{excerpt}</pre></li>"
                    )
                evidence_html = "<ul>" + "".join(items_html) + "</ul>"
            assertion_rows.append(
                f"<tr>"
                f"<td><code>{html.escape(agg.assertion_label)}</code></td>"
                f"<td>{agg.passed_runs}/{agg.total_runs} ({agg.pass_rate * 100:.1f}%)</td>"
                f"<td>&ge; {agg.required_pass_rate * 100:.1f}%</td>"
                f"<td><span class='badge {a_cls}'>{a_badge}</span></td>"
                f"<td>{evidence_html or '&mdash;'}</td>"
                f"</tr>"
            )

        run_details: list[str] = []
        for run in scenario.runs[:25]:
            r_cls = "pass" if run.passed else "fail"
            r_label = f"Run #{run.run_index}"
            if run.injection_id:
                r_label += f" ({run.injection_id})"
            steps_json = html.escape(
                json.dumps([s.model_dump(mode="json") for s in run.trace.steps], indent=2)
            )
            run_details.append(
                f"<details><summary><span class='badge {r_cls}'>"
                f"{'PASS' if run.passed else 'FAIL'}</span> {html.escape(r_label)} "
                f"&mdash; ${run.trace.total_cost_usd:.5f}, {run.trace.duration_ms:.1f}ms, "
                f"{run.trace.step_count} steps</summary>"
                f"<pre>{steps_json}</pre></details>"
            )

        scenario_sections.append(
            f"<section class='card'>"
            f"<div class='card-head'>"
            f"<div><h2>{html.escape(scenario.scenario_name)}</h2>"
            f"<p class='muted'>{html.escape(scenario.description)}</p></div>"
            f"<span class='badge {s_cls}'>{s_badge}</span>"
            f"</div>"
            f"<div class='stats'>"
            f"<div><strong>Pass Rate:</strong> {scenario.passed_runs}/{scenario.total_runs} "
            f"({scenario.pass_rate * 100:.1f}%)</div>"
            f"<div><strong>Mean Cost:</strong> ${scenario.mean_cost_usd:.5f}</div>"
            f"<div><strong>p50 / p95 Latency:</strong> "
            f"{scenario.p50_latency_ms:.1f}ms / {scenario.p95_latency_ms:.1f}ms</div>"
            f"<div><strong>Mean Tokens:</strong> {scenario.mean_tokens:.0f}</div>"
            f"</div>"
            f"<table><thead><tr><th>Assertion</th><th>Pass Rate</th><th>Required</th>"
            f"<th>Status</th><th>Evidence</th></tr></thead>"
            f"<tbody>{''.join(assertion_rows)}</tbody></table>"
            f"<h3>Execution Traces</h3>"
            f"{''.join(run_details)}"
            f"</section>"
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AgentGate Report — {status_text}</title>
<style>
  :root {{ color-scheme: light; --bg: #ffffff; --card: #ffffff; --subtle: #f6f6f6;
           --text: #000000; --muted: #52525b; --border: #d4d4d8; --strong: #000000; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: "Inter", system-ui, -apple-system, sans-serif; background: var(--bg);
         color: var(--text); margin: 0; padding: 24px; line-height: 1.5; }}
  ::selection {{ background: #000000; color: #ffffff; }}
  .wrap {{ max-width: 1120px; margin: 0 auto; }}
  header {{ display: flex; justify-content: space-between; align-items: center;
           background: #000000; color: #ffffff; padding: 18px 22px; border-radius: 6px;
           margin-bottom: 24px; }}
  header h1 {{ margin: 0; font-size: 20px; letter-spacing: -0.02em; }}
  header .muted {{ color: #a1a1aa; font-size: 13px; }}
  .summary {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
             gap: 12px; margin-bottom: 24px; }}
  .kpi {{ background: var(--card); padding: 14px 16px; border-radius: 4px;
          border: 1px solid var(--border); border-top: 3px solid var(--strong); }}
  .kpi span {{ display: block; color: var(--muted); font-size: 11px; font-weight: 700;
               letter-spacing: 0.06em; text-transform: uppercase; }}
  .kpi strong {{ font-size: 22px; font-variant-numeric: tabular-nums; }}
  .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 6px;
          padding: 20px; margin-bottom: 20px; }}
  .card-head {{ display: flex; justify-content: space-between; align-items: flex-start; }}
  .muted {{ color: var(--muted); margin-top: 4px; }}
  .stats {{ display: flex; flex-wrap: wrap; gap: 18px; margin: 12px 0 16px; font-size: 13px;
            padding: 10px 12px; background: var(--subtle); border-radius: 4px; }}
  .badge {{ display: inline-block; padding: 3px 10px; border-radius: 3px;
            font-weight: 700; font-size: 11px; letter-spacing: 0.05em;
            font-family: ui-monospace, monospace; }}
  .badge.pass {{ background: #000000; color: #ffffff; border: 1px solid #000000; }}
  .badge.fail {{ background: #ffffff; color: #000000; border: 1.5px solid #000000;
                 box-shadow: inset 0 0 0 1px #000000; }}
  header .badge.pass {{ background: #ffffff; color: #000000; border-color: #ffffff; }}
  header .badge.fail {{ background: #000000; color: #ffffff; border: 1.5px dashed #ffffff;
                        box-shadow: none; }}
  table {{ width: 100%; border-collapse: collapse; margin-bottom: 16px; font-size: 13px; }}
  th, td {{ text-align: left; padding: 10px; border-bottom: 1px solid var(--border);
            vertical-align: top; }}
  th {{ color: var(--muted); font-size: 11px; text-transform: uppercase;
       letter-spacing: 0.06em; border-bottom: 2px solid var(--strong); }}
  pre {{ background: #09090b; color: #fafafa; padding: 12px; border-radius: 4px;
         overflow-x: auto; font-size: 12px; }}
  details {{ margin-bottom: 8px; border: 1px solid var(--border); border-radius: 4px;
             padding: 6px 10px; background: var(--subtle); }}
  summary {{ cursor: pointer; font-weight: 600; font-size: 13px; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>AgentGate Verification Report</h1>
      <div class="muted">
        Generated {html.escape(report.generated_at)} &bull;
        v{html.escape(report.agentgate_version)}
      </div>
    </div>
    <span class="badge {status_class}">{status_text}</span>
  </header>
  <div class="summary">
    <div class="kpi">
      <span>Scenarios Passed</span>
      <strong>{report.passed_scenarios} / {report.total_scenarios}</strong>
    </div>
    <div class="kpi"><span>Total Runs</span><strong>{report.total_runs}</strong></div>
    <div class="kpi"><span>Total Cost</span><strong>${report.total_cost_usd:.5f}</strong></div>
    <div class="kpi"><span>Exit Code</span><strong>{report.exit_code}</strong></div>
  </div>
  {"".join(scenario_sections)}
</div>
</body>
</html>
"""


def write_html_report(report: SuiteReport, path: Path) -> None:
    """Write a self-contained HTML report file to disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_html_report(report), encoding="utf-8")
