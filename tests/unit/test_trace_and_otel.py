"""Tests for trace collection, @tool wrapping, and OpenTelemetry GenAI spans."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from agentgate import tool, trace_scope, wrap_tools


@tool()
def sample_tool(x: int) -> dict[str, int]:
    return {"doubled": x * 2}


def test_trace_scope_records_steps_and_otel_spans() -> None:
    def raw_helper(val: str) -> str:
        return val.upper()

    wrapped = wrap_tools({"helper": raw_helper})

    with trace_scope("otel-test", run_index=0) as ctx:
        ctx.record_llm_call(
            model="gpt-4o-mini",
            provider="openai",
            input_tokens=1000,
            output_tokens=500,
            duration_ms=25.0,
            finish_reason="stop",
        )
        res1 = sample_tool(7)
        res2 = wrapped["helper"]("abc")
        trace = ctx.build_trace(final_output={"a": res1, "b": res2})

    assert res1 == {"doubled": 14}
    assert res2 == "ABC"
    assert trace.step_count == 3
    assert len(trace.llm_calls) == 1
    assert len(trace.tool_calls) == 2
    assert trace.total_tokens == 1500
    assert trace.total_cost_usd > 0

    span_names = {s["name"] for s in trace.otel_spans}
    assert "agentgate.scenario" in span_names
    assert "chat gpt-4o-mini" in span_names
    assert "execute_tool sample_tool" in span_names
    assert "execute_tool helper" in span_names

    llm_span = next(s for s in trace.otel_spans if s["name"] == "chat gpt-4o-mini")
    assert llm_span["attributes"]["gen_ai.operation.name"] == "chat"
    assert llm_span["attributes"]["gen_ai.usage.input_tokens"] == 1000


def test_parallel_trace_scopes_remain_isolated() -> None:
    def worker(idx: int) -> tuple[int, str]:
        with trace_scope("parallel-isolation", run_index=idx) as ctx:
            sample_tool(idx)
            trace = ctx.build_trace(final_output=idx)
            return trace.tool_calls[0].arguments["x"], trace.trace_id

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(worker, range(8)))

    assert [arg for arg, _ in results] == list(range(8))
    assert len({tid for _, tid in results}) == 8
