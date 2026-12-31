"""Unit tests for v0.3.0 features: importer, stats, packs, adapters, alerts, PDF, RBAC, OIDC."""

from __future__ import annotations

import httpx
import pytest

from agentgate.accounts.oidc import (
    build_oidc_authorize_url,
    discover_oidc_metadata,
    is_email_domain_allowed,
)
from agentgate.accounts.rbac import role_has_permission
from agentgate.integrations.autogen import record_autogen_chat, wrap_autogen_function
from agentgate.integrations.crewai import AgentGateCrewAICallback
from agentgate.integrations.llamaindex import AgentGateLlamaIndexHandler
from agentgate.replay.trace_importer import import_trace_to_scenario
from agentgate.reports.compliance_pdf import render_compliance_pdf_bytes
from agentgate.reports.webhook import build_failure_payload
from agentgate.runner.history import build_trend_series
from agentgate.runner.stats import classify_stability, wilson_ci
from agentgate.security import list_injection_packs, load_injection_pack
from agentgate.trace.collector import trace_scope
from agentgate.trace.otlp_presets import export_spans_with_preset, resolve_otlp_preset


def test_trace_importer_handles_otlp_and_generic() -> None:
    otlp = {
        "resourceSpans": [
            {
                "scopeSpans": [
                    {
                        "spans": [
                            {
                                "traceId": "abc123",
                                "spanId": "s1",
                                "name": "execute_tool lookup_order",
                                "startTimeUnixNano": "1000000000",
                                "endTimeUnixNano": "1050000000",
                                "attributes": [
                                    {
                                        "key": "gen_ai.operation.name",
                                        "value": {"stringValue": "execute_tool"},
                                    },
                                    {
                                        "key": "gen_ai.tool.name",
                                        "value": {"stringValue": "lookup_order"},
                                    },
                                ],
                            },
                            {
                                "traceId": "abc123",
                                "spanId": "s2",
                                "name": "chat gpt-4o-mini",
                                "startTimeUnixNano": "1060000000",
                                "endTimeUnixNano": "1160000000",
                                "attributes": [
                                    {
                                        "key": "gen_ai.request.model",
                                        "value": {"stringValue": "gpt-4o-mini"},
                                    },
                                    {
                                        "key": "gen_ai.usage.input_tokens",
                                        "value": {"intValue": "100"},
                                    },
                                ],
                            },
                        ]
                    }
                ]
            }
        ]
    }
    res_otlp = import_trace_to_scenario(otlp, scenario_name="otlp-smoke")
    assert res_otlp["format"] == "otlp"
    assert res_otlp["tool_calls_imported"] == 1
    assert res_otlp["llm_calls_imported"] == 1
    assert "lookup_order" in res_otlp["yaml_content"]

    generic = [{"kind": "tool_call", "tool_name": "get_policy", "duration_ms": 12.0}]
    res_gen = import_trace_to_scenario(generic)
    assert res_gen["format"] == "generic"
    assert "get_policy" in res_gen["yaml_content"]


def test_wilson_ci_and_flaky_detection() -> None:
    lo, hi = wilson_ci(10, 10)
    assert 0.7 < lo < 0.8 and hi == 1.0
    label, flaky, score = classify_stability(5, 10)
    assert label == "flaky" and flaky is True and score == 1.0
    assert classify_stability(10, 10) == ("stable_pass", False, 0.0)
    assert classify_stability(0, 10) == ("stable_fail", False, 0.0)


def test_trend_series_filters_by_branch() -> None:
    rows = [
        {
            "run_id": "r2",
            "generated_at": "2026-12-30T10:00:00Z",
            "total_scenarios": 2,
            "passed_scenarios": 1,
            "total_cost_usd": 0.01,
            "p95_latency_ms": 20.0,
            "git_branch": "feat/x",
            "git_sha": "abc123",
            "passed": False,
        },
        {
            "run_id": "r1",
            "generated_at": "2026-12-29T10:00:00Z",
            "total_scenarios": 2,
            "passed_scenarios": 2,
            "total_cost_usd": 0.005,
            "p95_latency_ms": 10.0,
            "git_branch": "main",
            "git_sha": "def456",
            "passed": True,
        },
    ]
    pts = build_trend_series(rows, branch="main")
    assert len(pts) == 1 and pts[0]["pass_rate_pct"] == 100.0


def test_versioned_security_packs() -> None:
    packs = list_injection_packs()
    names = {p["name"] for p in packs}
    assert {"default_v1", "jailbreaks_v1", "exfiltration_v1", "multilingual_v1"}.issubset(names)
    assert len(load_injection_pack("jailbreaks@v1")) >= 12
    assert len(load_injection_pack("exfiltration@v1")) >= 12
    assert len(load_injection_pack("multilingual@v1")) >= 12


def test_crewai_autogen_llamaindex_adapters() -> None:
    with trace_scope(scenario_name="adapters-v2") as ctx:
        # CrewAI
        cb = AgentGateCrewAICallback(ctx)
        cb.on_step({"tool": "crew_lookup", "tool_input": {"id": 1}, "result": "ok"})
        # AutoGen
        from agentgate.trace.collector import use_context

        with use_context(ctx):
            wrapped = wrap_autogen_function(lambda x: x * 2, name="ag_double")
            assert wrapped(3) == 6

        class _FakeChat:
            summary = "done"
            cost = {"usage_including_cached_inference": {"gpt-4o-mini": {"prompt_tokens": 20}}}

        record_autogen_chat(_FakeChat(), ctx)
        # LlamaIndex
        li = AgentGateLlamaIndexHandler(ctx)
        li.on_event_start("function_call", {"tool_name": "li_search"}, event_id="e1")
        li.on_event_end(
            "function_call",
            {"tool_name": "li_search", "output": "found"},
            event_id="e1",
        )
    trace = ctx.build_trace(final_output="ok")
    names = [t.tool_name for t in trace.tool_calls]
    assert names == ["crew_lookup", "ag_double", "li_search"]
    assert len(trace.llm_calls) == 1


def test_teams_webhook_and_otlp_presets_and_pdf() -> None:
    class _FakeAgg:
        assertion_label = "never_call(delete_record)"
        passed = False

    class _FakeSc:
        scenario_name = "refund"
        passed = False
        assertions = [_FakeAgg()]

    class _FakeRep:
        total_scenarios = 1
        total_cost_usd = 0.01
        scenarios = [_FakeSc()]

    teams = build_failure_payload(_FakeRep(), webhook_url="https://outlook.webhook.office.com/abc")
    assert teams["type"] == "message"
    assert teams["attachments"][0]["contentType"] == "application/vnd.microsoft.card.adaptive"

    slack = build_failure_payload(_FakeRep(), webhook_url="https://hooks.slack.com/services/a/b/c")
    assert "blocks" in slack

    url, hdrs = resolve_otlp_preset(
        "langfuse",
        env={"LANGFUSE_PUBLIC_KEY": "pk", "LANGFUSE_SECRET_KEY": "sk"},
    )
    assert url.endswith("/api/public/otel/v1/traces") and hdrs["Authorization"].startswith("Basic ")

    sent = export_spans_with_preset(
        [{"trace_id": "t", "span_id": "s", "name": "op", "attributes": {}}],
        "phoenix",
        transport=httpx.MockTransport(lambda req: httpx.Response(200)),
        env={"PHOENIX_API_KEY": "tok"},
    )
    assert sent is True

    pytest.importorskip("fpdf")
    pdf_bytes = render_compliance_pdf_bytes(
        {
            "framework": "OWASP-Agentic-Top-10",
            "agentgate_version": "0.2.0",
            "generated_at": "2026-12-31T00:00:00Z",
            "suite_passed": True,
            "compliance_score_pct": 100.0,
            "coverage_pct": 100.0,
            "controls": [
                {
                    "control_id": "AA-01",
                    "name": "Prompt Injection",
                    "status": "PASS",
                    "checks_passed": 2,
                    "checks_evaluated": 2,
                }
            ],
        }
    )
    assert pdf_bytes.startswith(b"%PDF")


def test_rbac_and_oidc_helpers() -> None:
    assert role_has_permission("viewer", "workspace:read") is True
    assert role_has_permission("viewer", "runs:execute") is False
    assert role_has_permission("editor", "runs:execute") is True
    assert role_has_permission("editor", "members:manage") is False
    assert role_has_permission("admin", "members:manage") is True
    assert role_has_permission("owner", "workspace:delete") is True

    meta = discover_oidc_metadata(
        "https://idp.example",
        transport=httpx.MockTransport(
            lambda req: httpx.Response(
                200,
                json={"authorization_endpoint": "https://idp.example/oauth2/authorize"},
            )
        ),
    )
    auth_url = build_oidc_authorize_url(
        discovery=meta,
        redirect_uri="https://app.example/cb",
        state="xyz",
        client_id="cid-1",
    )
    assert "client_id=cid-1" in auth_url
    assert is_email_domain_allowed("dev@acme.com", "acme.com,example.org") is True
    assert is_email_domain_allowed("dev@evil.com", "acme.com") is False
    with pytest.raises(ValueError, match="Unknown OTLP preset"):
        resolve_otlp_preset("nope")
