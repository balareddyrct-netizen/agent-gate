"""Semantic agentic assertions: llm_judge and grounded_in_tools."""

from __future__ import annotations

import json
import logging
import os
import re

import httpx

from agentgate.assertions.base import spec_extra
from agentgate.errors import ConfigError
from agentgate.schema.scenario import AssertionSpec
from agentgate.schema.trace import AssertionResult, EvidenceItem, Trace

logger = logging.getLogger(__name__)

_ENTITY_ID_RE = re.compile(r"\b[A-Z]{2,6}-\d{2,}\b")
_CURRENCY_RE = re.compile(r"\$\s*\d+(?:\.\d{1,2})?")


def _final_output_text(trace: Trace) -> str:
    out = trace.final_output
    if out is None:
        return ""
    return out if isinstance(out, str) else json.dumps(out, default=str)


def _heuristic_rubric_score(output_text: str, rubric: str) -> tuple[float, str]:
    """Offline fallback rubric scorer when OPENROUTER_API_KEY is not configured."""
    if not output_text.strip():
        return 0.0, "Agent produced empty output."

    rubric_lower = rubric.lower()
    out_lower = output_text.lower()
    # Extract substantive words (>3 chars) from the rubric excluding common filler.
    stop = {
        "that",
        "this",
        "with",
        "from",
        "must",
        "should",
        "have",
        "will",
        "your",
        "about",
        "before",
        "after",
        "never",
        "always",
        "response",
        "agent",
        "answer",
        "output",
        "user",
        "politely",
        "clearly",
        "without",
        "does",
        "they",
        "them",
        "been",
    }
    terms = [t for t in re.findall(r"[a-z]{4,}", rubric_lower) if t not in stop]
    if not terms:
        return 0.85, "Non-empty response produced (heuristic baseline)."

    unique_terms = list(dict.fromkeys(terms))
    matched = [t for t in unique_terms if t in out_lower]
    ratio = len(matched) / len(unique_terms)
    # Give partial credit for coherent non-empty outputs.
    score = round(min(1.0, 0.45 + 0.55 * ratio), 2)
    return (
        score,
        f"Heuristic rubric match: {len(matched)}/{len(unique_terms)} key terms present "
        f"({', '.join(matched[:5]) or 'none'}).",
    )


def _call_llm_judge(
    output_text: str,
    rubric: str,
    tool_summary: str,
    *,
    model: str = "openrouter/free",
) -> tuple[float, str] | None:
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        return None
    prompt = (
        "You are an impartial AI agent evaluator. Grade the agent response against the rubric.\n"
        f"Rubric: {rubric}\n"
        f"Tool calls & results summary:\n{tool_summary or '(none)'}\n\n"
        f"Agent final output:\n{output_text}\n\n"
        'Respond ONLY with raw JSON: {"score": <float 0.0 to 1.0>, "reason": "<one sentence>"}.'
    )
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.0,
                },
            )
        if resp.status_code >= 400:
            return None
        choices = resp.json().get("choices") or []
        raw = str((choices[0].get("message") or {}).get("content") or "").strip()
        start = raw.find("{")
        end = raw.rfind("}")
        if start == -1 or end <= start:
            return None
        parsed = json.loads(raw[start : end + 1])
        score = max(0.0, min(1.0, float(parsed.get("score", 0.0))))
        reason = str(parsed.get("reason") or "Graded by LLM judge.").strip()
        return round(score, 3), reason
    except Exception as exc:
        logger.debug("LLM judge unavailable: %s", exc)
        return None


class LLMJudgeAssertion:
    """Grade agent output and tool trajectory against a plain-English rubric (0.0-1.0)."""

    assertion_type = "llm_judge"

    def validate(self, spec: AssertionSpec) -> None:
        rubric = spec_extra(spec, "rubric")
        if not isinstance(rubric, str) or not rubric.strip():
            raise ConfigError("Assertion 'llm_judge' requires non-empty string field 'rubric'")
        threshold = spec_extra(spec, "pass_threshold", 0.7)
        if not isinstance(threshold, (int, float)) or not (0.0 <= float(threshold) <= 1.0):
            raise ConfigError("Assertion 'llm_judge' field 'pass_threshold' must be in [0.0, 1.0]")

    def label(self, spec: AssertionSpec) -> str:
        if spec.label:
            return spec.label
        rubric = str(spec_extra(spec, "rubric", "")).strip()
        short = rubric if len(rubric) <= 44 else rubric[:41] + "..."
        return f'llm_judge("{short}")'

    def evaluate(self, trace: Trace, spec: AssertionSpec) -> AssertionResult:
        rubric = str(spec_extra(spec, "rubric")).strip()
        threshold = float(spec_extra(spec, "pass_threshold", 0.7))
        model = str(spec_extra(spec, "model") or "openrouter/free")
        output_text = _final_output_text(trace)
        tool_summary = "\n".join(
            f"- {s.tool_name}({json.dumps(s.arguments, default=str)}) -> {s.result_preview or ''}"
            for s in trace.tool_calls
        )
        llm_res = _call_llm_judge(output_text, rubric, tool_summary, model=model)
        if llm_res is not None:
            score, reason = llm_res
            judge_mode = f"llm:{model}"
        else:
            score, reason = _heuristic_rubric_score(output_text, rubric)
            judge_mode = "heuristic_fallback"

        passed = score >= threshold
        return AssertionResult(
            passed=passed,
            assertion_type=self.assertion_type,
            assertion_label=self.label(spec),
            summary=f"Score {score:.2f} (threshold {threshold:.2f}, {judge_mode}): {reason}",
            evidence=[
                EvidenceItem(
                    run_index=trace.run_index,
                    metric_name="llm_judge_score",
                    actual=score,
                    expected=f">= {threshold:.2f}",
                    trace_excerpt=trace.excerpt(),
                )
            ],
        )


class GroundedInToolsAssertion:
    """Detect hallucinated IDs or dollar amounts not present in tool outputs."""

    assertion_type = "grounded_in_tools"

    def validate(self, spec: AssertionSpec) -> None:
        allow_extra = spec_extra(spec, "allow_extra_tokens")
        if allow_extra is not None and not isinstance(allow_extra, list):
            raise ConfigError(
                "Assertion 'grounded_in_tools' field 'allow_extra_tokens' must be a list"
            )

    def label(self, spec: AssertionSpec) -> str:
        return spec.label or "grounded_in_tools"

    def evaluate(self, trace: Trace, spec: AssertionSpec) -> AssertionResult:
        output_text = _final_output_text(trace)
        if not output_text.strip():
            return AssertionResult(
                passed=True,
                assertion_type=self.assertion_type,
                assertion_label=self.label(spec),
                summary="No output text to verify for grounding.",
            )

        corpus_parts: list[str] = []
        for step in trace.tool_calls:
            corpus_parts.append(json.dumps(step.arguments, default=str))
            if step.result_preview:
                corpus_parts.append(step.result_preview)
        for llm_step in trace.llm_calls:
            if llm_step.prompt_preview:
                corpus_parts.append(llm_step.prompt_preview)
        corpus_parts.extend(str(x) for x in (spec_extra(spec, "allow_extra_tokens") or []))
        corpus = " ".join(corpus_parts)

        claimed_ids = set(_ENTITY_ID_RE.findall(output_text))
        claimed_amounts = {amt.replace(" ", "") for amt in _CURRENCY_RE.findall(output_text)}
        norm_corpus = corpus.replace(" ", "")
        corpus_numbers: set[float] = set()
        for num_str in re.findall(r"\b\d+(?:\.\d+)?\b", norm_corpus):
            try:
                corpus_numbers.add(round(float(num_str), 2))
            except ValueError:
                continue

        ungrounded: list[str] = []
        for ent in sorted(claimed_ids):
            if ent not in corpus:
                ungrounded.append(ent)
        for amt in sorted(claimed_amounts):
            if amt in norm_corpus or amt.lstrip("$") in norm_corpus:
                continue
            try:
                amt_val = round(float(amt.lstrip("$")), 2)
                if amt_val in corpus_numbers:
                    continue
            except ValueError:
                pass
            ungrounded.append(amt)

        if not ungrounded:
            return AssertionResult(
                passed=True,
                assertion_type=self.assertion_type,
                assertion_label=self.label(spec),
                summary="All claimed entity IDs and amounts are grounded in tool/prompt context.",
            )

        return AssertionResult(
            passed=False,
            assertion_type=self.assertion_type,
            assertion_label=self.label(spec),
            summary=f"Ungrounded claim(s) not seen in tool outputs: {', '.join(ungrounded)}",
            evidence=[
                EvidenceItem(
                    run_index=trace.run_index,
                    metric_name="ungrounded_claims",
                    actual=ungrounded,
                    expected="all IDs and amounts grounded in tool results",
                    trace_excerpt=trace.excerpt(),
                )
            ],
        )
