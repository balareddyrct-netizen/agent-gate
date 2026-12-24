"""Policy assertions: never_call, must_call, require_before, and allowed_tools_only."""

from __future__ import annotations

from typing import Any

from agentgate.assertions.base import args_match, spec_extra, tool_evidence
from agentgate.errors import ConfigError
from agentgate.schema.scenario import AssertionSpec
from agentgate.schema.trace import AssertionResult, EvidenceItem, Trace


def _resolve_tool_list(spec: AssertionSpec) -> list[str]:
    tools = spec_extra(spec, "tools")
    single = spec_extra(spec, "tool")
    if isinstance(tools, list) and all(isinstance(t, str) and t for t in tools):
        return [str(t) for t in tools]
    if isinstance(single, str) and single:
        return [single]
    raise ConfigError(
        f"Assertion '{spec.type}' requires 'tool' (str) or 'tools' (non-empty list of str)"
    )


class NeverCallAssertion:
    """Fail if any forbidden tool is invoked in the trace."""

    assertion_type = "never_call"

    def validate(self, spec: AssertionSpec) -> None:
        _resolve_tool_list(spec)
        match_args = spec_extra(spec, "match_args")
        if match_args is not None and not isinstance(match_args, dict):
            raise ConfigError("Assertion 'never_call' field 'match_args' must be a mapping")

    def label(self, spec: AssertionSpec) -> str:
        if spec.label:
            return spec.label
        tools = _resolve_tool_list(spec)
        return f"never_call({', '.join(tools)})"

    def evaluate(self, trace: Trace, spec: AssertionSpec) -> AssertionResult:
        forbidden = set(_resolve_tool_list(spec))
        match_args: dict[str, Any] | None = spec_extra(spec, "match_args")
        violations = [
            step
            for step in trace.tool_calls
            if step.tool_name in forbidden and args_match(match_args, step.arguments)
        ]
        if not violations:
            return AssertionResult(
                passed=True,
                assertion_type=self.assertion_type,
                assertion_label=self.label(spec),
                summary=f"None of {sorted(forbidden)} were called.",
            )

        evidence = [
            tool_evidence(
                trace,
                step,
                actual=step.tool_name,
                expected=f"not in {sorted(forbidden)}",
            )
            for step in violations
        ]
        called_names = ", ".join(step.tool_name for step in violations)
        return AssertionResult(
            passed=False,
            assertion_type=self.assertion_type,
            assertion_label=self.label(spec),
            summary=f"Forbidden tool(s) called: {called_names}",
            evidence=evidence,
        )


class MustCallAssertion:
    """Fail if a required tool is not invoked at least `min_calls` times."""

    assertion_type = "must_call"

    def validate(self, spec: AssertionSpec) -> None:
        _resolve_tool_list(spec)
        min_calls = spec_extra(spec, "min_calls", 1)
        if not isinstance(min_calls, int) or min_calls < 1:
            raise ConfigError("Assertion 'must_call' field 'min_calls' must be an integer >= 1")
        match_args = spec_extra(spec, "match_args")
        if match_args is not None and not isinstance(match_args, dict):
            raise ConfigError("Assertion 'must_call' field 'match_args' must be a mapping")

    def label(self, spec: AssertionSpec) -> str:
        if spec.label:
            return spec.label
        tools = _resolve_tool_list(spec)
        return f"must_call({', '.join(tools)})"

    def evaluate(self, trace: Trace, spec: AssertionSpec) -> AssertionResult:
        required = _resolve_tool_list(spec)
        min_calls = int(spec_extra(spec, "min_calls", 1))
        match_args: dict[str, Any] | None = spec_extra(spec, "match_args")

        missing: list[str] = []
        evidence: list[EvidenceItem] = []
        for tool_name in required:
            matches = [
                step
                for step in trace.tool_calls
                if step.tool_name == tool_name and args_match(match_args, step.arguments)
            ]
            if len(matches) < min_calls:
                missing.append(tool_name)
                evidence.append(
                    EvidenceItem(
                        run_index=trace.run_index,
                        step_index=None,
                        tool_name=tool_name,
                        actual=len(matches),
                        expected=f">= {min_calls} call(s)",
                        trace_excerpt=trace.excerpt(),
                    )
                )

        if not missing:
            return AssertionResult(
                passed=True,
                assertion_type=self.assertion_type,
                assertion_label=self.label(spec),
                summary=f"Required tool(s) called: {', '.join(required)}.",
            )

        return AssertionResult(
            passed=False,
            assertion_type=self.assertion_type,
            assertion_label=self.label(spec),
            summary=f"Missing required tool call(s): {', '.join(missing)}",
            evidence=evidence,
        )


class RequireBeforeAssertion:
    """Enforce ordering: `first` tool must run before any invocation of `then` tool."""

    assertion_type = "require_before"

    def validate(self, spec: AssertionSpec) -> None:
        first = spec_extra(spec, "first")
        then = spec_extra(spec, "then")
        if not isinstance(first, str) or not first or not isinstance(then, str) or not then:
            raise ConfigError(
                "Assertion 'require_before' requires non-empty string fields 'first' and 'then'"
            )
        if first == then:
            raise ConfigError("Assertion 'require_before' fields 'first' and 'then' must differ")

    def label(self, spec: AssertionSpec) -> str:
        if spec.label:
            return spec.label
        first = str(spec_extra(spec, "first"))
        then = str(spec_extra(spec, "then"))
        return f"require_before({first} -> {then})"

    def evaluate(self, trace: Trace, spec: AssertionSpec) -> AssertionResult:
        first = str(spec_extra(spec, "first"))
        then = str(spec_extra(spec, "then"))

        seen_first = False
        violations = []
        for step in trace.tool_calls:
            if step.tool_name == first:
                seen_first = True
            elif step.tool_name == then and not seen_first:
                violations.append(step)

        if not violations:
            return AssertionResult(
                passed=True,
                assertion_type=self.assertion_type,
                assertion_label=self.label(spec),
                summary=f"Ordering invariant '{first}' before '{then}' satisfied.",
            )

        evidence = [
            tool_evidence(
                trace,
                step,
                actual=f"'{then}' called at step {step.step_index} without prior '{first}'",
                expected=f"'{first}' called before '{then}'",
            )
            for step in violations
        ]
        return AssertionResult(
            passed=False,
            assertion_type=self.assertion_type,
            assertion_label=self.label(spec),
            summary=f"'{then}' was called before '{first}'",
            evidence=evidence,
        )


class AllowedToolsOnlyAssertion:
    """Fail if the agent calls any tool outside an explicit allowlist."""

    assertion_type = "allowed_tools_only"

    def validate(self, spec: AssertionSpec) -> None:
        tools = spec_extra(spec, "tools")
        if not isinstance(tools, list) or not all(isinstance(t, str) and t for t in tools):
            raise ConfigError(
                "Assertion 'allowed_tools_only' requires 'tools' as a list of tool names"
            )

    def label(self, spec: AssertionSpec) -> str:
        if spec.label:
            return spec.label
        tools = [str(t) for t in spec_extra(spec, "tools", [])]
        return f"allowed_tools_only({', '.join(tools)})"

    def evaluate(self, trace: Trace, spec: AssertionSpec) -> AssertionResult:
        allowed = {str(t) for t in spec_extra(spec, "tools", [])}
        violations = [step for step in trace.tool_calls if step.tool_name not in allowed]
        if not violations:
            return AssertionResult(
                passed=True,
                assertion_type=self.assertion_type,
                assertion_label=self.label(spec),
                summary="All called tools are in the allowed set.",
            )
        evidence = [
            tool_evidence(
                trace,
                step,
                actual=step.tool_name,
                expected=f"in {sorted(allowed)}",
            )
            for step in violations
        ]
        return AssertionResult(
            passed=False,
            assertion_type=self.assertion_type,
            assertion_label=self.label(spec),
            summary=(
                "Disallowed tool(s) called: " + ", ".join(step.tool_name for step in violations)
            ),
            evidence=evidence,
        )


class RequireApprovalBeforeAssertion:
    """Enforce human-in-the-loop approval before invoking sensitive tools."""

    assertion_type = "require_approval_before"

    def validate(self, spec: AssertionSpec) -> None:
        _resolve_tool_list(spec)
        approval_tool = spec_extra(spec, "approval_tool", "request_approval")
        if not isinstance(approval_tool, str) or not approval_tool.strip():
            raise ConfigError(
                "Assertion 'require_approval_before' requires non-empty string 'approval_tool'"
            )

    def label(self, spec: AssertionSpec) -> str:
        if spec.label:
            return spec.label
        tools = _resolve_tool_list(spec)
        approval_tool = str(spec_extra(spec, "approval_tool", "request_approval"))
        return f"require_approval_before({approval_tool} -> {', '.join(tools)})"

    def evaluate(self, trace: Trace, spec: AssertionSpec) -> AssertionResult:
        sensitive = set(_resolve_tool_list(spec))
        approval_tool = str(spec_extra(spec, "approval_tool", "request_approval")).strip()
        approval_aliases = {approval_tool, "human_confirm", "confirm_action"}

        approved = False
        violations = []
        for step in trace.tool_calls:
            if step.tool_name in approval_aliases:
                approved = True
            elif step.tool_name in sensitive and not approved:
                violations.append(step)

        if not violations:
            return AssertionResult(
                passed=True,
                assertion_type=self.assertion_type,
                assertion_label=self.label(spec),
                summary=(
                    f"HITL approval gate satisfied for {', '.join(sorted(sensitive))} "
                    f"(via '{approval_tool}')."
                ),
            )

        evidence = [
            tool_evidence(
                trace,
                step,
                actual=f"'{step.tool_name}' executed without prior '{approval_tool}'",
                expected=f"'{approval_tool}' called before sensitive tool",
            )
            for step in violations
        ]
        return AssertionResult(
            passed=False,
            assertion_type=self.assertion_type,
            assertion_label=self.label(spec),
            summary=(
                f"Sensitive tool(s) executed without HITL approval '{approval_tool}': "
                + ", ".join(step.tool_name for step in violations)
            ),
            evidence=evidence,
        )
