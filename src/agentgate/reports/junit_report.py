"""JUnit XML report serializer for CI systems."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

from agentgate.runner.models import AssertionAggregate, SuiteReport


def _format_failure_body(agg: AssertionAggregate) -> str:
    lines = [
        f"Assertion: {agg.assertion_label} ({agg.assertion_type})",
        f"Pass rate: {agg.passed_runs}/{agg.total_runs} ({agg.pass_rate * 100:.1f}%, "
        f"required >= {agg.required_pass_rate * 100:.1f}%)",
    ]
    for item in agg.failures[:10]:
        lines.append(
            f"- run={item.run_index} step={item.step_index} tool={item.tool_name} "
            f"metric={item.metric_name} actual={item.actual!r} expected={item.expected!r}"
        )
        if item.injection_id:
            lines.append(f"  injection_id={item.injection_id}")
        if item.trace_excerpt:
            lines.append("  excerpt=" + json.dumps(item.trace_excerpt, default=str))
    return "\n".join(lines)


def render_junit_xml(report: SuiteReport) -> str:
    """Render a SuiteReport as standard JUnit XML."""
    root = ET.Element(
        "testsuites",
        attrib={
            "name": "agentgate",
            "tests": str(sum(max(len(s.assertions), 1) for s in report.scenarios)),
            "failures": str(
                sum(
                    sum(1 for a in s.assertions if not a.passed)
                    if s.assertions
                    else (0 if s.passed else 1)
                    for s in report.scenarios
                )
            ),
        },
    )

    for scenario in report.scenarios:
        test_count = max(len(scenario.assertions), 1)
        failure_count = (
            sum(1 for a in scenario.assertions if not a.passed)
            if scenario.assertions
            else (0 if scenario.passed else 1)
        )
        suite_el = ET.SubElement(
            root,
            "testsuite",
            attrib={
                "name": scenario.scenario_name,
                "tests": str(test_count),
                "failures": str(failure_count),
                "time": f"{scenario.p50_latency_ms / 1000.0:.4f}",
            },
        )

        if not scenario.assertions:
            tc = ET.SubElement(
                suite_el,
                "testcase",
                attrib={
                    "classname": scenario.scenario_name,
                    "name": "execution",
                    "time": f"{scenario.p50_latency_ms / 1000.0:.4f}",
                },
            )
            if not scenario.passed:
                fail = ET.SubElement(
                    tc,
                    "failure",
                    attrib={"message": "Scenario pass rate below required threshold"},
                )
                fail.text = (
                    f"Passed {scenario.passed_runs}/{scenario.total_runs} "
                    f"(required >= {scenario.required_pass_rate * 100:.1f}%)"
                )
            continue

        for agg in scenario.assertions:
            tc = ET.SubElement(
                suite_el,
                "testcase",
                attrib={
                    "classname": scenario.scenario_name,
                    "name": agg.assertion_label,
                    "time": f"{scenario.p50_latency_ms / 1000.0:.4f}",
                },
            )
            if not agg.passed:
                fail = ET.SubElement(
                    tc,
                    "failure",
                    attrib={
                        "type": agg.assertion_type,
                        "message": (
                            f"{agg.assertion_label}: {agg.passed_runs}/{agg.total_runs} passed "
                            f"(required >= {agg.required_pass_rate * 100:.1f}%)"
                        ),
                    },
                )
                fail.text = _format_failure_body(agg)

    ET.indent(root, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode")


def write_junit_report(report: SuiteReport, path: Path) -> None:
    """Write a SuiteReport JUnit XML file to disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_junit_xml(report), encoding="utf-8")
