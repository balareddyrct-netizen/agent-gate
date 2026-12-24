"""Zero-dependency stdio JSON-RPC 2.0 MCP server exposing AgentGate to coding agents."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, TextIO

from agentgate import __version__
from agentgate.adapters.base import resolve_adapter
from agentgate.replay.freeze import freeze_trace_to_scenario
from agentgate.reports.compliance import build_compliance_scorecard
from agentgate.runner.executor import run_suite
from agentgate.schema.scenario import load_scenarios
from agentgate.schema.trace import Trace
from agentgate.security.redteam import run_redteam
from agentgate.ui.policy_compiler import compile_policy_to_assertions

MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "agentgate_run_scenario",
        "description": "Execute an AgentGate YAML scenario file and return pass/fail + compliance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenario_path": {"type": "string", "description": "Path to scenario YAML file."},
                "runs": {"type": "integer", "description": "Optional runs override."},
            },
            "required": ["scenario_path"],
        },
    },
    {
        "name": "agentgate_redteam",
        "description": "Run adaptive indirect prompt-injection attacks against a scenario.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenario_path": {"type": "string"},
                "target_tool": {"type": "string", "default": "lookup_order"},
                "rounds": {"type": "integer", "default": 5},
            },
            "required": ["scenario_path"],
        },
    },
    {
        "name": "agentgate_compile_policy",
        "description": "Compile plain-English safety rules into validated YAML assertions.",
        "inputSchema": {
            "type": "object",
            "properties": {"policy": {"type": "string"}},
            "required": ["policy"],
        },
    },
    {
        "name": "agentgate_freeze_trace",
        "description": "Freeze a captured AgentGate Trace JSON into deterministic replay CI YAML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace": {"type": "object"},
                "name": {"type": "string"},
            },
            "required": ["trace"],
        },
    },
    {
        "name": "agentgate_compliance_scorecard",
        "description": "Run scenario(s) and return OWASP Agentic Top 10 compliance scorecard.",
        "inputSchema": {
            "type": "object",
            "properties": {"scenario_path": {"type": "string"}},
            "required": ["scenario_path"],
        },
    },
]


def _dispatch_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "agentgate_compile_policy":
        return compile_policy_to_assertions(str(args.get("policy") or ""))
    if name == "agentgate_freeze_trace":
        trace = Trace.model_validate(args["trace"])
        return freeze_trace_to_scenario(
            trace,
            scenario_name=str(args["name"]) if args.get("name") else None,
        )
    if name == "agentgate_run_scenario":
        scenarios = load_scenarios([Path(str(args["scenario_path"]))])
        runs_raw = args.get("runs")
        runs_override = int(runs_raw) if isinstance(runs_raw, int) else None
        report = run_suite(scenarios, runs_override=runs_override)
        return report.model_dump(mode="json")
    if name == "agentgate_redteam":
        sc = load_scenarios([Path(str(args["scenario_path"]))])[0]
        adapter = resolve_adapter(sc.target)
        return run_redteam(
            adapter,
            sc,
            target_tool=str(args.get("target_tool") or "lookup_order"),
            rounds=int(args.get("rounds") or 5),
        )
    if name == "agentgate_compliance_scorecard":
        scenarios = load_scenarios([Path(str(args["scenario_path"]))])
        report = run_suite(scenarios, runs_override=1)
        return build_compliance_scorecard(report)
    raise ValueError(f"Unknown MCP tool: {name}")


def handle_mcp_request(req: dict[str, Any]) -> dict[str, Any] | None:
    """Handle one JSON-RPC 2.0 MCP message and return response dict (or None for notifications)."""
    method = str(req.get("method") or "")
    msg_id = req.get("id")
    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "agentgate-mcp", "version": __version__},
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": MCP_TOOLS}}
    if method == "tools/call":
        params = req.get("params") or {}
        tool_name = str(params.get("name") or "")
        arguments = params.get("arguments") or {}
        try:
            output = _dispatch_tool(tool_name, arguments)
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(output, indent=2)}],
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}],
                    "isError": True,
                },
            }
    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def serve_stdio(stdin: TextIO = sys.stdin, stdout: TextIO = sys.stdout) -> None:
    """Run blocking line-delimited JSON-RPC 2.0 MCP loop over stdio."""
    for line in stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            req = json.loads(raw)
        except json.JSONDecodeError:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "Parse error"},
            }
            stdout.write(json.dumps(err) + "\n")
            stdout.flush()
            continue
        if isinstance(req, dict):
            resp = handle_mcp_request(req)
            if resp is not None:
                stdout.write(json.dumps(resp) + "\n")
                stdout.flush()
