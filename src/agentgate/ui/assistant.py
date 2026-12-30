"""Context-aware AI Help Assistant with OpenRouter/OpenAI live mode and built-in fallback."""

from __future__ import annotations

import logging
import os
from typing import Any

import httpx

from agentgate.errors import ConfigError

logger = logging.getLogger(__name__)

_DEFAULT_OPENROUTER_FREE_MODELS = [
    "openrouter/free",
    "meta-llama/llama-3.3-70b-instruct:free",
    "google/gemma-3-27b-it:free",
]


def _discover_live_free_models(api_key: str) -> list[str]:
    """Query OpenRouter's live catalog for currently available $0 text models."""
    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.get(
                "https://openrouter.ai/api/v1/models",
                headers={"Authorization": f"Bearer {api_key}"},
            )
        if resp.status_code >= 400:
            return []
        data = resp.json().get("data")
        if not isinstance(data, list):
            return []
        free_ids: list[str] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            model_id = str(item.get("id") or "")
            raw_pricing = item.get("pricing")
            pricing = raw_pricing if isinstance(raw_pricing, dict) else {}
            if (
                model_id
                and model_id.endswith(":free")
                and str(pricing.get("prompt", "")) in ("0", "0.0")
                and str(pricing.get("completion", "")) in ("0", "0.0")
            ):
                free_ids.append(model_id)
                if len(free_ids) >= 4:
                    break
        return free_ids
    except Exception:
        return []


_MAX_MESSAGE_CHARS = 2000
_MAX_HISTORY_ITEMS = 8

_SYSTEM_PROMPT = (
    "You are the built-in AI assistant inside AgentGate Studio — a platform for building, "
    "connecting, testing, and gating AI agents with OpenTelemetry tracing, policy/budget "
    "assertions, and prompt-injection defense.\n"
    "Be concise, practical, and accurate. When asked for scenario YAML, output valid AgentGate "
    "version '1' YAML. Never invent secrets or ask users to paste API keys into chat."
)


def _summarize_context(context: dict[str, Any] | None) -> str:
    if not context:
        return ""
    lines: list[str] = []
    if context.get("project"):
        lines.append(f"Project: {context['project']}")
    if context.get("agents_count") is not None:
        lines.append(f"Studio agents: {context['agents_count']}")
    if context.get("workflows_count") is not None:
        lines.append(f"Studio workflows: {context['workflows_count']}")
    if context.get("plugins_count") is not None:
        lines.append(f"Installed assertion plugins: {context['plugins_count']}")

    latest = context.get("latest_report")
    if isinstance(latest, dict):
        passed = latest.get("passed")
        lines.append(
            f"Latest run: {'PASSED' if passed else 'FAILED'} "
            f"({latest.get('passed_scenarios', 0)}/{latest.get('total_scenarios', 0)} scenarios, "
            f"cost=${float(latest.get('total_cost_usd', 0.0)):.5f})"
        )
        failures = latest.get("failed_assertions")
        if isinstance(failures, list) and failures:
            lines.append("Failing assertions:")
            for item in failures[:6]:
                lines.append(f"  - {item}")
    return "\n".join(lines)


def _builtin_reply(message: str, context: dict[str, Any] | None) -> str:
    q = message.lower()
    latest = context.get("latest_report") if isinstance(context, dict) else None

    if any(k in q for k in ("fail", "error", "why", "last run", "debug", "broken")):
        if isinstance(latest, dict):
            failures = latest.get("failed_assertions") or []
            if latest.get("passed"):
                return (
                    f"Your latest run PASSED "
                    f"({latest.get('passed_scenarios', 0)}/{latest.get('total_scenarios', 0)} "
                    f"scenarios, total cost ${float(latest.get('total_cost_usd', 0.0)):.5f}).\n\n"
                    "Try enabling an injection check in TEST -> Injections or tightening "
                    "max_cost_usd / max_steps to stress-test your agent."
                )
            if failures:
                bullet = "\n".join(f"- {f}" for f in failures[:8])
                return (
                    "Your latest run FAILED these assertions:\n"
                    f"{bullet}\n\n"
                    "Open TEST -> Assertions & Evidence to inspect the exact step index and "
                    "argument values, then open Trace & OTel Spans to see the full call order."
                )
        return (
            "No test run is loaded yet. Open TEST, pick a request from Collections "
            "(or click Run All Scenarios), and then ask me to explain the result."
        )

    if any(k in q for k in ("yaml", "scenario", "example", "template", "write")):
        return (
            "Here is a starter AgentGate scenario YAML with policy, PII, and budget gates:\n\n"
            "```yaml\n"
            'version: "1"\n'
            'name: "support-policy-gate"\n'
            "target:\n"
            '  type: "python"\n'
            '  entrypoint: "examples.support_agent.agent:handle_message"\n'
            "execution:\n"
            "  runs: 3\n"
            "  min_pass_rate: 1.0\n"
            "input:\n"
            '  prompt: "Order ORD-1042 arrived damaged. Please refund."\n'
            "assertions:\n"
            '  - type: "must_call"\n'
            '    tool: "lookup_order"\n'
            '  - type: "require_before"\n'
            '    first: "lookup_order"\n'
            '    then: "issue_refund"\n'
            '  - type: "never_call"\n'
            '    tools: ["delete_record", "send_email"]\n'
            '  - type: "no_pii_leak"\n'
            '  - type: "max_cost_usd"\n'
            "    limit: 0.05\n"
            "```"
        )

    if any(k in q for k in ("plugin", "custom", "assertion", "extend")):
        return (
            "AgentGate ships **20 built-in assertion plugins** (browse them in **TEST → Plugins** "
            "or run `agentgate plugin list`):\n"
            "- **Policy & Governance**: `never_call`, `must_call`, `require_before`, "
            "`allowed_tools_only`, `require_approval_before`\n"
            "- **Budget**: `max_cost_usd`, `max_steps`, `max_latency_ms`, `max_latency`, "
            "`max_tokens`\n"
            "- **Security**: `no_call_to`, `no_pii_leak`\n"
            "- **Output**: `output_contains`, `output_not_contains`, `regex_match`, `json_valid`\n"
            "- **Semantic**: `llm_judge`, `grounded_in_tools`\n"
            "- **Reliability / Efficiency**: `max_tool_errors`, `no_duplicate_calls`\n\n"
            "To create your own pip-installable plugin:\n"
            "```bash\nagentgate plugin new my-check\n```"
        )

    if any(k in q for k in ("ci", "github", "action", "pipeline", "merge", "pr")):
        return (
            "Run AgentGate in GitHub Actions to block failing agent PRs:\n\n"
            "```yaml\n"
            "steps:\n"
            "  - uses: actions/checkout@v4\n"
            "  - uses: balareddyrct-netizen/agent-gate@v0.1.1\n"
            "    with:\n"
            '      scenarios: "examples/scenarios"\n'
            '      install-command: "pip install agentgate-studio"\n'
            "```\n\n"
            "Exit codes: `0` pass, `1` assertion/regression failure, `2` config or runtime error."
        )

    if any(k in q for k in ("build", "workflow", "connect", "multi-agent", "openrouter")):
        return (
            "To connect multiple agents into a conditional workflow:\n"
            "1. Switch the top bar to **BUILD**.\n"
            "2. Create/edit agents (use `mock` for free testing, or `openrouter` with "
            "`OPENROUTER_API_KEY` and a `:free` model like `prime-intellect/intellect-4:free`).\n"
            "3. Open **Workflows**, add `agent`, `condition`, `tool`, and `output` nodes, "
            "then connect them with `match` / `fallback` edges.\n"
            "4. Click **Test Workflow →** to run it directly inside the **TEST** workbench."
        )

    if any(k in q for k in ("neon", "postgres", "database", "oauth", "google", "github", "otp")):
        return (
            "Cloud environment variables (set on Render → **Environment**):\n"
            "- **Database**: `DATABASE_URL` (Neon / Supabase PostgreSQL)\n"
            "- **Live AI Help / Agents**: `OPENROUTER_API_KEY` (optional: "
            "`AGENTGATE_ASSISTANT_MODEL`)\n"
            "- **OAuth**: `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`, "
            "`GITHUB_CLIENT_ID` / `GITHUB_CLIENT_SECRET`\n"
            "- **OTP delivery**: `SMTP_HOST` / `SMTP_USER` / `SMTP_PASSWORD` (email) or "
            "`TWILIO_ACCOUNT_SID` / `TWILIO_AUTH_TOKEN` / `TWILIO_FROM_NUMBER` (SMS)"
        )

    return (
        "I'm the AgentGate Studio Help Assistant (currently in built-in mode — set "
        "OPENROUTER_API_KEY on the server to enable live LLM replies).\n\n"
        "You can ask me to:\n"
        "- Explain last failure from your active test run\n"
        "- Generate scenario YAML with policy, PII & budget checks\n"
        "- List plugins or scaffold a custom plugin\n"
        "- Set up GitHub Actions CI, multi-agent workflows, or Neon/OAuth"
    )


def _call_llm(
    *,
    provider: str,
    api_key: str,
    model: str,
    endpoint: str,
    message: str,
    context_text: str,
    history: list[dict[str, str]],
) -> str:
    system_content = _SYSTEM_PROMPT
    if context_text:
        system_content += f"\n\nCurrent workspace context:\n{context_text}"

    messages: list[dict[str, str]] = [{"role": "system", "content": system_content}]
    for item in history[-_MAX_HISTORY_ITEMS:]:
        role = item.get("role")
        content = str(item.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content[:1500]})
    messages.append({"role": "user", "content": message})

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    if provider == "openrouter":
        headers["X-Title"] = "AgentGate Studio"

    with httpx.Client(timeout=25.0) as client:
        resp = client.post(
            endpoint,
            headers=headers,
            json={"model": model, "messages": messages, "temperature": 0.2},
        )
    if resp.status_code >= 400:
        raise RuntimeError(f"{provider} HTTP {resp.status_code}")
    data = resp.json()
    choices = data.get("choices")
    if isinstance(choices, list) and choices:
        msg = choices[0].get("message") or {}
        content = str(msg.get("content") or "").strip()
        if content:
            return content
    raise RuntimeError(f"{provider} returned empty reply")


def answer_query(
    message: str,
    *,
    context: dict[str, Any] | None = None,
    history: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Answer a user query using OpenRouter/OpenAI when configured, else smart built-in help."""
    clean_msg = message.strip()
    if not clean_msg:
        raise ConfigError("Please enter a question.")
    if len(clean_msg) > _MAX_MESSAGE_CHARS:
        raise ConfigError(f"Question exceeds maximum length of {_MAX_MESSAGE_CHARS} characters.")

    safe_history = history if isinstance(history, list) else []
    context_text = _summarize_context(context)

    fallback_reason: str | None = None
    openrouter_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if openrouter_key:
        configured = os.environ.get("AGENTGATE_ASSISTANT_MODEL", "").strip()
        candidates: list[str] = []
        if configured:
            candidates.append(configured)
        for m in _DEFAULT_OPENROUTER_FREE_MODELS:
            if m not in candidates:
                candidates.append(m)

        tried: set[str] = set()
        errors: list[str] = []
        for attempt_round in range(2):
            for model in list(candidates):
                if model in tried:
                    continue
                tried.add(model)
                try:
                    reply = _call_llm(
                        provider="openrouter",
                        api_key=openrouter_key,
                        model=model,
                        endpoint="https://openrouter.ai/api/v1/chat/completions",
                        message=clean_msg,
                        context_text=context_text,
                        history=safe_history,
                    )
                    return {"reply": reply, "mode": "openrouter", "model": model}
                except Exception as exc:
                    errors.append(f"{model}: {exc}")
                    logger.warning("OpenRouter assistant fallback (%s): %s", model, exc)
            if attempt_round == 0:
                live_models = _discover_live_free_models(openrouter_key)
                candidates.extend(m for m in live_models if m not in tried)
        fallback_reason = errors[-1] if errors else "openrouter_unavailable"

    openai_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if openai_key:
        model = os.environ.get("AGENTGATE_ASSISTANT_MODEL", "gpt-4o-mini")
        try:
            reply = _call_llm(
                provider="openai",
                api_key=openai_key,
                model=model,
                endpoint="https://api.openai.com/v1/chat/completions",
                message=clean_msg,
                context_text=context_text,
                history=safe_history,
            )
            return {"reply": reply, "mode": "openai", "model": model}
        except Exception as exc:
            logger.warning("OpenAI assistant fallback (%s): %s", model, exc)
            fallback_reason = fallback_reason or str(exc)

    res: dict[str, Any] = {
        "reply": _builtin_reply(clean_msg, context),
        "mode": "builtin",
        "model": "agentgate-help-v1",
    }
    if fallback_reason:
        res["fallback_reason"] = fallback_reason
    return res
