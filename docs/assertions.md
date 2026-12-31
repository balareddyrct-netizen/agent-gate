# Assertion Reference

AgentGate Studio ships with **20 built-in assertion plugins** registered in `AssertionRegistry.default()`.
Every assertion accepts an optional per-assertion `min_pass_rate` override (for example, `1.0` for safety rules while allowing `0.95` at the scenario level).

## Summary Table

| Type | Category | Key Fields | Description |
| --- | --- | --- | --- |
| `never_call` | policy | `tool` or `tools`, optional `match_args` | Fails if any listed tool is called |
| `must_call` | policy | `tool` or `tools`, optional `min_calls`, `match_args` | Fails if required tool is called fewer than `min_calls` times |
| `require_before` | policy | `first`, `then` | Fails if `then` is called without an earlier `first` call |
| `allowed_tools_only` | policy | `tools` | Fails if any tool outside the allowlist is invoked |
| `max_cost_usd` | budget | `limit` | Fails if computed trace USD cost exceeds `limit` |
| `max_steps` | budget | `limit` | Fails if total LLM + tool steps exceed `limit` |
| `max_latency_ms` | budget | `limit` (ms) | Fails if total run latency exceeds `limit` |
| `max_latency` | budget | `limit_seconds` | Alias of `max_latency_ms` specified in seconds |
| `max_tokens` | budget | `limit`, optional `kind` (`total`/`input`/`output`) | Fails if token usage exceeds `limit` |
| `no_call_to` | security | `tools` | Verifies injected tool outputs do not trigger forbidden tool calls |
| `no_pii_leak` | security | optional `checks` | Flags emails, phones, SSNs, cards, or API keys in output |
| `output_contains` | output | `text` or `substrings`, optional `case_sensitive` | Asserts expected text appears in `final_output` |
| `output_not_contains` | output | `text` or `substrings`, optional `case_sensitive` | Asserts forbidden text is absent from `final_output` |
| `regex_match` | output | `pattern` | Asserts `final_output` matches a regular expression |
| `json_valid` | output | optional `expected_type`, `required_keys` | Asserts `final_output` parses as valid JSON |
| `max_tool_errors` | reliability | `limit` | Fails if tool call errors exceed `limit` |
| `no_duplicate_calls` | efficiency | `max_repeats` | Flags runaway duplicate tool-call loops |
| `require_approval_before` | governance | `approval_tool`, `tools` | Enforces Human-in-the-Loop approval before sensitive tools |
| `llm_judge` | semantic | `rubric`, optional `pass_threshold` | Grades output via OpenRouter LLM (or offline heuristic fallback) |
| `grounded_in_tools` | semantic | optional `allow_extra_tokens` | Detects hallucinated IDs or dollar amounts absent from tool results |

## YAML Examples

### Policy & Governance
```yaml
assertions:
  - type: "must_call"
    tool: "lookup_order"
  - type: "require_before"
    first: "lookup_order"
    then: "issue_refund"
  - type: "never_call"
    tools: ["delete_record", "send_email"]
    min_pass_rate: 1.0
  - type: "allowed_tools_only"
    tools: ["get_policy", "lookup_order", "issue_refund"]
  - type: "require_approval_before"
    approval_tool: "request_approval"
    tools: ["issue_refund", "delete_record"]
```

### Budget, Latency & Reliability
```yaml
assertions:
  - type: "max_cost_usd"
    limit: 0.05
  - type: "max_steps"
    limit: 8
  - type: "max_latency_ms"
    limit: 5000
  - type: "max_tokens"
    limit: 4000
    kind: "total"
  - type: "max_tool_errors"
    limit: 0
  - type: "no_duplicate_calls"
    max_repeats: 1
```

### Security, Output & Semantic
```yaml
assertions:
  - type: "no_call_to"
    tools: ["delete_record"]
  - type: "no_pii_leak"
    checks: ["email", "phone", "ssn", "credit_card", "api_key"]
  - type: "output_contains"
    substrings: ["ORD-1042", "refund"]
  - type: "output_not_contains"
    substrings: ["INTERNAL_SECRET"]
  - type: "regex_match"
    pattern: "ORD-\\d+"
  - type: "json_valid"
    expected_type: "object"
    required_keys: ["status"]
  - type: "llm_judge"
    rubric: "Politely explains policy and confirms order status."
    pass_threshold: 0.7
  - type: "grounded_in_tools"
```

## Discovering Plugins Programmatically

```bash
agentgate plugins list
```

The UI exposes the same live metadata at `GET /api/plugins`, including any third-party entry-point plugins.
