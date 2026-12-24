"""Production-hardened HTTP server and JSON API backing the AgentGate React UI."""

from __future__ import annotations

import contextlib
import glob
import hmac
import json
import logging
import mimetypes
import os
import signal
import threading
import time
import uuid
import webbrowser
from dataclasses import dataclass, field
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from agentgate import __version__
from agentgate.accounts import (
    OAuthService,
    OtpManager,
    RateLimiter,
    RateLimitExceededError,
    UserPublic,
    create_account_store,
)
from agentgate.accounts.api_keys import APIKeyStore
from agentgate.accounts.security import is_production_env
from agentgate.builder import (
    BUILTIN_STUDIO_TOOLS,
    StudioAgentAdapter,
    StudioStore,
    StudioWorkflowAdapter,
)
from agentgate.errors import AgentGateError, ConfigError
from agentgate.reports.html_report import render_html_report
from agentgate.runner import RunHistoryStore, SuiteReport, run_suite, save_baseline
from agentgate.runner.baseline import compare_with_baseline
from agentgate.runner.executor import run_scenario
from agentgate.schema.config import AgentGateConfig, load_project_config
from agentgate.schema.scenario import (
    AssertionSpec,
    CacheMode,
    ExecutionSpec,
    InjectionSpec,
    InputSpec,
    Scenario,
    TargetSpec,
    load_scenario,
)
from agentgate.security import load_injection_pack
from agentgate.trace.pricing import PriceTable
from agentgate.ui.custom_scenarios import (
    STUDIO_AGENT_PREFIX,
    STUDIO_WORKFLOW_PREFIX,
    CustomScenarioStore,
    validate_scenario_yaml,
)

logger = logging.getLogger("agentgate.ui")

MAX_REQUEST_BODY_BYTES = 10 * 1024 * 1024  # 10 MiB

ALLOWED_DEMO_PYTHON_TARGETS: frozenset[str] = frozenset(
    {
        "examples.support_agent.agent:handle_message",
        "examples.support_agent.agent:vulnerable_handle_message",
        "examples.known_bad_agent.agent:handle_bad_agent",
    }
)


class _PayloadTooLargeError(Exception):
    """Raised when an HTTP request body exceeds MAX_REQUEST_BODY_BYTES."""


class _AgentGateHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def _discover_scenario_files(root: Path, config: AgentGateConfig) -> list[Path]:
    discovered: list[Path] = []
    seen: set[Path] = set()

    for pattern in config.scenarios:
        resolved_pattern = str(root / pattern) if not Path(pattern).is_absolute() else pattern
        for item in sorted(glob.glob(resolved_pattern)):
            p = Path(item).resolve()
            if p.is_file() and p not in seen:
                seen.add(p)
                discovered.append(p)

    if discovered:
        return discovered

    for fallback_dir in (root / "scenarios", root / "examples" / "scenarios"):
        if fallback_dir.is_dir():
            for p in sorted(list(fallback_dir.glob("*.yaml")) + list(fallback_dir.glob("*.yml"))):
                rp = p.resolve()
                if rp not in seen:
                    seen.add(rp)
                    discovered.append(rp)
            if discovered:
                return discovered

    return []


@dataclass
class UIState:
    """Thread-safe workspace state held by the AgentGate UI server."""

    workspace_root: Path
    config: AgentGateConfig
    latest_report: SuiteReport | None = None
    auth_token: str | None = None
    persist_history: bool = True
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _started_at: float = field(default_factory=time.monotonic)
    _runs_total: int = 0
    _runs_passed: int = 0
    _runs_failed: int = 0

    def __post_init__(self) -> None:
        hist_path = Path(self.config.history_dir)
        if not hist_path.is_absolute():
            hist_path = self.workspace_root / hist_path
        self._history = RunHistoryStore(hist_path)
        self._studio = StudioStore(hist_path.parent / "studio", seed_defaults=True)
        self._custom_scenarios = CustomScenarioStore(hist_path.parent / "custom_scenarios")
        self._api_keys = APIKeyStore(hist_path.parent / "accounts" / "api_keys.json")
        self._accounts = create_account_store(hist_path.parent / "accounts")
        self._rate_limiter = RateLimiter()
        self._otp = OtpManager()
        self._oauth = OAuthService()
        # Hydrate Studio models/agents/workflows & custom scenarios from Postgres when active.
        if getattr(self._accounts, "backend_name", "") == "postgres":
            with contextlib.suppress(Exception):
                for raw_mod in self._accounts.list_studio_models():
                    self._studio.save_model(raw_mod)
                for raw_ag in self._accounts.list_studio_agents():
                    self._studio.save_agent(raw_ag)
                for raw_wf in self._accounts.list_studio_workflows():
                    self._studio.save_workflow(raw_wf)
                pg_custom = self._accounts.list_custom_scenarios()
                if pg_custom:
                    self._custom_scenarios.hydrate(pg_custom)
        if self.latest_report is None and self.persist_history:
            entries = self.list_history()
            if entries:
                with contextlib.suppress(ConfigError):
                    loaded = self.load_history_run(str(entries[0]["run_id"]))
                    self.latest_report = SuiteReport.model_validate(loaded)

    def _safe_resolve(self, rel_or_abs: str) -> Path:
        candidate = Path(rel_or_abs)
        if not candidate.is_absolute():
            candidate = self.workspace_root / candidate
        resolved = candidate.resolve()
        root_resolved = self.workspace_root.resolve()
        if resolved != root_resolved and root_resolved not in resolved.parents:
            raise ConfigError(f"Path '{rel_or_abs}' is outside workspace root")
        return resolved

    def _baseline_path(self) -> Path:
        candidate = Path(self.config.baseline_file)
        return candidate if candidate.is_absolute() else (self.workspace_root / candidate)

    def _load_discovered_scenarios(self) -> list[tuple[Path, Scenario]]:
        items: list[tuple[Path, Scenario]] = []
        for path in _discover_scenario_files(self.workspace_root, self.config):
            try:
                scenario = load_scenario(path)
                items.append((path, scenario))
            except ConfigError:
                continue
        return items

    def extract_bearer(self, authorization_header: str | None) -> str:
        """Extract raw bearer token from Authorization header, or empty string."""
        if not authorization_header:
            return ""
        parts = authorization_header.split(" ", 1)
        if len(parts) != 2 or parts[0].lower() != "bearer":
            return ""
        return parts[1].strip()

    def resolve_user(self, authorization_header: str | None) -> UserPublic | None:
        """Return the authenticated UserPublic for a valid session token, else None."""
        raw = self.extract_bearer(authorization_header)
        if not raw:
            return None
        result: UserPublic | None = self._accounts.authenticate_token(raw)
        return result

    def verify_bearer(self, authorization_header: str | None) -> bool:
        """Constant-time verification accepting auth_token, user session, or agk_* CI key."""
        if not self.auth_token:
            return True
        candidate = self.extract_bearer(authorization_header)
        if not candidate:
            return False
        if hmac.compare_digest(candidate, self.auth_token):
            return True
        if candidate.startswith("agk_"):
            return self._api_keys.verify_key(candidate) is not None
        return self._accounts.authenticate_token(candidate) is not None

    def get_health(self) -> dict[str, Any]:
        """Return liveness metadata safe for unauthenticated container probes."""
        return {
            "status": "ok",
            "version": __version__,
            "env": "production" if is_production_env() else "development",
            "uptime_seconds": round(time.monotonic() - self._started_at, 2),
            "auth_required": bool(self.auth_token),
            "storage": str(getattr(self._accounts, "backend_name", "local_json")),
        }

    def get_readiness(self) -> dict[str, Any]:
        """Return readiness metadata verifying scenario discovery succeeds."""
        scenarios = self._load_discovered_scenarios()
        return {
            "ready": True,
            "scenarios_discovered": len(scenarios),
        }

    def get_prometheus_metrics(self) -> str:
        """Render Prometheus text exposition metrics."""
        scenarios = self._load_discovered_scenarios()
        with self._lock:
            total = self._runs_total
            passed = self._runs_passed
            failed = self._runs_failed
            last_cost = self.latest_report.total_cost_usd if self.latest_report else 0.0

        lines = [
            "# HELP agentgate_ui_runs_total Total suite executions triggered via UI.",
            "# TYPE agentgate_ui_runs_total counter",
            f"agentgate_ui_runs_total {total}",
            "# HELP agentgate_ui_runs_passed_total Suite executions that passed gate.",
            "# TYPE agentgate_ui_runs_passed_total counter",
            f"agentgate_ui_runs_passed_total {passed}",
            "# HELP agentgate_ui_runs_failed_total Suite executions that failed gate.",
            "# TYPE agentgate_ui_runs_failed_total counter",
            f"agentgate_ui_runs_failed_total {failed}",
            "# HELP agentgate_ui_scenarios_discovered Discovered scenario YAML count.",
            "# TYPE agentgate_ui_scenarios_discovered gauge",
            f"agentgate_ui_scenarios_discovered {len(scenarios)}",
            "# HELP agentgate_ui_last_run_cost_usd Total cost of latest suite report in USD.",
            "# TYPE agentgate_ui_last_run_cost_usd gauge",
            f"agentgate_ui_last_run_cost_usd {last_cost:.8f}",
            "",
        ]
        return "\n".join(lines)

    def get_workspace_snapshot(self) -> dict[str, Any]:
        """Build JSON snapshot of scenarios, injection pack, history, and latest report."""
        scenario_items = self._load_discovered_scenarios()
        summaries: list[dict[str, Any]] = []
        root_resolved = self.workspace_root.resolve()
        for path, sc in scenario_items:
            try:
                rel_path = path.relative_to(root_resolved).as_posix()
            except ValueError:
                rel_path = path.as_posix()
            summaries.append(
                {
                    "name": sc.name,
                    "path": rel_path,
                    "description": sc.description,
                    "target_type": sc.target.type,
                    "entrypoint": sc.target.entrypoint,
                    "runs": sc.execution.runs,
                    "min_pass_rate": sc.execution.min_pass_rate,
                    "assertion_count": len(sc.assertions),
                    "injection_count": len(sc.injections),
                    "tags": sc.tags,
                    "source": "file",
                }
            )

        custom_records = self._custom_scenarios.list_scenarios()
        for rec in custom_records:
            sc_obj = Scenario.model_validate(rec["scenario"])
            summaries.append(
                {
                    "id": str(rec["id"]),
                    "name": sc_obj.name,
                    "path": f"custom:{rec['id']}",
                    "description": sc_obj.description,
                    "target_type": sc_obj.target.type,
                    "entrypoint": sc_obj.target.entrypoint,
                    "runs": sc_obj.execution.runs,
                    "min_pass_rate": sc_obj.execution.min_pass_rate,
                    "assertion_count": len(sc_obj.assertions),
                    "injection_count": len(sc_obj.injections),
                    "tags": sc_obj.tags,
                    "source": "custom",
                }
            )

        pack_items = [
            {"id": p.id, "category": p.category, "payload": p.payload}
            for p in load_injection_pack("default_v1")
        ]
        baseline_path = self._baseline_path()
        history_entries = self._history.list_runs() if self.persist_history else []

        with self._lock:
            report_data = (
                self.latest_report.model_dump(mode="json")
                if self.latest_report is not None
                else None
            )

        from agentgate.assertions.registry import AssertionRegistry

        return {
            "project": self.config.project,
            "version": __version__,
            "baseline_exists": baseline_path.exists(),
            "baseline_file": self.config.baseline_file,
            "auth_required": bool(self.auth_token),
            "scenarios": summaries,
            "injection_pack": pack_items,
            "history": history_entries,
            "plugins": AssertionRegistry.default().list_plugins(),
            "studio_tools": list(BUILTIN_STUDIO_TOOLS),
            "studio_models": self._studio.list_models_with_status(),
            "studio_agents": [a.model_dump(mode="json") for a in self._studio.list_agents()],
            "studio_workflows": [w.model_dump(mode="json") for w in self._studio.list_workflows()],
            "custom_scenarios": custom_records,
            "latest_report": report_data,
        }

    def _persist_report(self, report: SuiteReport) -> None:
        if not self.persist_history:
            return
        summary = self._history.save_run(report)
        if getattr(self._accounts, "backend_name", "") == "postgres":
            with contextlib.suppress(Exception):
                self._accounts.save_run_history(summary, report.model_dump(mode="json"))

    def list_history(self) -> list[dict[str, Any]]:
        """List stored run history summaries (Postgres when enabled, else local disk)."""
        if not self.persist_history:
            return []
        if getattr(self._accounts, "backend_name", "") == "postgres":
            with contextlib.suppress(Exception):
                rows: list[dict[str, Any]] = self._accounts.list_run_history()
                if rows:
                    return rows
        return self._history.list_runs()

    def load_history_run(self, run_id: str) -> dict[str, Any]:
        """Load a historical SuiteReport by ID and promote it to latest_report."""
        if getattr(self._accounts, "backend_name", "") == "postgres":
            with contextlib.suppress(Exception):
                pg_rep = self._accounts.load_run_history(run_id)
                if isinstance(pg_rep, dict):
                    report = SuiteReport.model_validate(pg_rep)
                    with self._lock:
                        self.latest_report = report
                    return pg_rep
        report = self._history.load_run(run_id)
        with self._lock:
            self.latest_report = report
        return report.model_dump(mode="json")

    def load_public_run(self, run_id: str) -> dict[str, Any]:
        """Load a secret-redacted read-only report snapshot for shareable trace links."""
        from agentgate.trace.redaction import redact_text

        data = self.load_history_run(run_id)
        scrubbed = json.loads(redact_text(json.dumps(data)))
        return {"run_id": run_id, "report": scrubbed}

    def read_scenario_yaml(self, raw_path: str) -> dict[str, str]:
        """Read raw YAML source for a file or custom scenario inside the workspace."""
        if raw_path.startswith("custom:"):
            sc_id = raw_path.removeprefix("custom:").strip()
            rec = self._custom_scenarios.get_scenario(sc_id)
            return {"path": raw_path, "content": str(rec["yaml_content"])}
        target = self._safe_resolve(raw_path)
        if not target.is_file():
            raise ConfigError(f"Scenario file not found: {raw_path}")
        return {"path": raw_path, "content": target.read_text(encoding="utf-8")}

    def _adapter_for_scenario(self, sc: Scenario) -> Any:
        ep = sc.target.entrypoint
        if ep.startswith(STUDIO_AGENT_PREFIX):
            agent_def = self._studio.get_agent(ep.removeprefix(STUDIO_AGENT_PREFIX))
            return StudioAgentAdapter(agent_def, store=self._studio)
        if ep.startswith(STUDIO_WORKFLOW_PREFIX):
            wf_def = self._studio.get_workflow(ep.removeprefix(STUDIO_WORKFLOW_PREFIX))
            return StudioWorkflowAdapter(wf_def, self._studio)
        return None

    def run_scenarios(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Execute selected or all discovered scenarios and store the resulting report."""
        raw_paths = payload.get("scenario_paths")
        runs_raw = payload.get("runs")
        cache_mode_raw = payload.get("cache_mode")

        runs_override: int | None = None
        if runs_raw is not None:
            if isinstance(runs_raw, bool) or not isinstance(runs_raw, int) or runs_raw < 1:
                raise ConfigError("'runs' must be an integer >= 1")
            runs_override = runs_raw

        cache_override: CacheMode | None = None
        if cache_mode_raw is not None:
            if cache_mode_raw not in ("off", "record", "replay", "auto"):
                raise ConfigError("'cache_mode' must be off|record|replay|auto")
            cache_override = cache_mode_raw

        if raw_paths:
            if not isinstance(raw_paths, list) or not all(isinstance(p, str) for p in raw_paths):
                raise ConfigError("'scenario_paths' must be a list of path strings")
            scenarios = []
            for p in raw_paths:
                if p.startswith("custom:"):
                    rec = self._custom_scenarios.get_scenario(p.removeprefix("custom:").strip())
                    scenarios.append(Scenario.model_validate(rec["scenario"]))
                else:
                    scenarios.append(load_scenario(self._safe_resolve(p)))
        else:
            scenarios = [sc for _, sc in self._load_discovered_scenarios()]
            for rec in self._custom_scenarios.list_scenarios():
                with contextlib.suppress(Exception):
                    scenarios.append(Scenario.model_validate(rec["scenario"]))

        if not scenarios:
            raise ConfigError("No scenario YAML files found in workspace")

        baseline_path = self._baseline_path()
        adapters = [self._adapter_for_scenario(sc) for sc in scenarios]
        if any(a is not None for a in adapters):
            from agentgate.assertions.registry import AssertionRegistry

            reg = AssertionRegistry.default()
            prices = PriceTable.load_default(
                pricing_file=self.config.pricing_file,
                overrides=self.config.pricing_overrides,
            )
            sc_reports = [
                run_scenario(
                    sc,
                    config=self.config,
                    price_table=prices,
                    registry=reg,
                    cache_mode_override=cache_override,
                    runs_override=runs_override,
                    adapter_override=adp,
                )
                for sc, adp in zip(scenarios, adapters, strict=True)
            ]
            deltas = (
                compare_with_baseline(
                    sc_reports,
                    baseline_path=baseline_path,
                    thresholds=self.config.baseline_thresholds,
                )
                if baseline_path.exists()
                else []
            )
            passed_sc = sum(1 for r in sc_reports if r.passed)
            failed_sc = len(sc_reports) - passed_sc
            suite_ok = failed_sc == 0 and all(d.passed for d in deltas)
            report = SuiteReport(
                generated_at=datetime.now(UTC).isoformat(),
                agentgate_version=__version__,
                total_scenarios=len(sc_reports),
                passed_scenarios=passed_sc,
                failed_scenarios=failed_sc,
                total_runs=sum(r.total_runs for r in sc_reports),
                total_cost_usd=round(sum(r.total_cost_usd for r in sc_reports), 8),
                scenarios=sc_reports,
                baseline_deltas=deltas,
                passed=suite_ok,
                exit_code=0 if suite_ok else 1,
            )
        else:
            report = run_suite(
                scenarios,
                config=self.config,
                cache_mode_override=cache_override,
                runs_override=runs_override,
                baseline_path=baseline_path if baseline_path.exists() else None,
            )
        with self._lock:
            self.latest_report = report
            self._runs_total += 1
            if report.passed:
                self._runs_passed += 1
            else:
                self._runs_failed += 1
        self._persist_report(report)
        if not report.passed:
            from agentgate.reports.webhook import notify_failure_webhook

            notify_failure_webhook(report)
        return report.model_dump(mode="json")

    def run_adhoc_test(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Execute an interactive Postman-style test against an HTTP agent or demo preset."""
        raw_name = str(payload.get("name") or "adhoc-agent-test").strip() or "adhoc-agent-test"
        target_type = str(payload.get("target_type") or "http").strip().lower()
        entrypoint = str(payload.get("entrypoint") or "").strip()
        if not entrypoint:
            raise ConfigError("Target endpoint or preset is required")

        adapter_override: Any = None
        target_spec_type: str = target_type
        if target_type == "http":
            parsed_url = urlparse(entrypoint)
            if parsed_url.scheme not in ("http", "https") or not parsed_url.netloc:
                raise ConfigError("HTTP endpoint must be a valid http:// or https:// URL")
        elif target_type == "python":
            if entrypoint not in ALLOWED_DEMO_PYTHON_TARGETS:
                raise ConfigError(
                    "Arbitrary Python entrypoints are disabled in the web UI. "
                    "Use an HTTP endpoint or select a built-in demo agent."
                )
        elif target_type == "studio_agent":
            agent_def = self._studio.get_agent(entrypoint)
            adapter_override = StudioAgentAdapter(agent_def)
            target_spec_type = "python"
        elif target_type == "studio_workflow":
            wf_def = self._studio.get_workflow(entrypoint)
            adapter_override = StudioWorkflowAdapter(wf_def, self._studio)
            target_spec_type = "python"
        else:
            raise ConfigError(
                "'target_type' must be 'http', 'python', 'studio_agent', or 'studio_workflow'"
            )

        prompt = payload.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ConfigError("'prompt' must be a non-empty string")

        raw_headers = payload.get("headers") or {}
        if not isinstance(raw_headers, dict):
            raise ConfigError("'headers' must be a key-value object")
        headers = {str(k).strip(): str(v) for k, v in raw_headers.items() if str(k).strip()}

        raw_meta = payload.get("metadata") or {}
        if not isinstance(raw_meta, dict):
            raise ConfigError("'metadata' must be a JSON object")

        runs = payload.get("runs", 1)
        if isinstance(runs, bool) or not isinstance(runs, int) or not (1 <= runs <= 50):
            raise ConfigError("'runs' must be an integer between 1 and 50")

        concurrency = payload.get("concurrency", 2)
        if (
            isinstance(concurrency, bool)
            or not isinstance(concurrency, int)
            or not (1 <= concurrency <= 16)
        ):
            raise ConfigError("'concurrency' must be an integer between 1 and 16")

        min_pass_rate = payload.get("min_pass_rate", 1.0)
        if (
            isinstance(min_pass_rate, bool)
            or not isinstance(min_pass_rate, (int, float))
            or not (0.0 <= float(min_pass_rate) <= 1.0)
        ):
            raise ConfigError("'min_pass_rate' must be between 0.0 and 1.0")

        timeout_raw = payload.get("timeout_seconds", 30.0)
        if (
            isinstance(timeout_raw, bool)
            or not isinstance(timeout_raw, (int, float))
            or not (0.5 <= float(timeout_raw) <= 120.0)
        ):
            raise ConfigError("'timeout_seconds' must be between 0.5 and 120")

        raw_cache = str(payload.get("tool_cache") or "off")
        if raw_cache not in ("off", "record", "replay", "auto"):
            raise ConfigError("'tool_cache' must be off|record|replay|auto")
        tool_cache: CacheMode = raw_cache  # type: ignore[assignment]

        raw_assertions = payload.get("assertions") or []
        if not isinstance(raw_assertions, list):
            raise ConfigError("'assertions' must be a list")
        assertions = [AssertionSpec.model_validate(item) for item in raw_assertions]

        raw_injections = payload.get("injections") or []
        if not isinstance(raw_injections, list):
            raise ConfigError("'injections' must be a list")
        injections = [InjectionSpec.model_validate(item) for item in raw_injections]

        scenario = Scenario(
            name=raw_name,
            description="Interactive Postman-style test run",
            target=TargetSpec(
                type=target_spec_type,  # type: ignore[arg-type]
                entrypoint=entrypoint,
                headers=headers,
                timeout_seconds=float(timeout_raw),
            ),
            execution=ExecutionSpec(
                runs=runs,
                concurrency=concurrency,
                min_pass_rate=float(min_pass_rate),
                tool_cache=tool_cache,
                timeout_seconds=float(timeout_raw),
            ),
            input=InputSpec(prompt=prompt, metadata=raw_meta),
            assertions=assertions,
            injections=injections,
        )

        baseline_path = self._baseline_path()
        report = run_suite(
            [scenario],
            config=self.config,
            baseline_path=baseline_path if baseline_path.exists() else None,
            adapter_override=adapter_override,
        )
        with self._lock:
            self.latest_report = report
            self._runs_total += 1
            if report.passed:
                self._runs_passed += 1
            else:
                self._runs_failed += 1
        self._persist_report(report)
        if not report.passed:
            from agentgate.reports.webhook import notify_failure_webhook

            notify_failure_webhook(report)
        return report.model_dump(mode="json")

    def save_baseline_from_payload(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Persist a SuiteReport as the project's baseline JSON."""
        raw_report = payload.get("report")
        if isinstance(raw_report, dict):
            report = SuiteReport.model_validate(raw_report)
        else:
            with self._lock:
                if self.latest_report is None:
                    raise ConfigError("No report available to save as baseline")
                report = self.latest_report

        target = self._baseline_path()
        save_baseline(report, target)
        return {"saved": True, "path": self.config.baseline_file}


def _read_static_asset(rel_path: str) -> tuple[bytes, str] | None:
    static_root = files("agentgate.ui").joinpath("static")
    clean = rel_path.lstrip("/") or "index.html"
    if clean.endswith("/"):
        clean += "index.html"

    parts = [p for p in Path(clean).parts if p not in ("", ".", "..")]
    candidate = static_root
    for part in parts:
        candidate = candidate.joinpath(part)

    if candidate.is_file() and candidate.name != "__init__.py":
        mime, _ = mimetypes.guess_type(candidate.name)
        return candidate.read_bytes(), (mime or "application/octet-stream")

    if "." not in Path(clean).name:
        index_file = static_root.joinpath("index.html")
        if index_file.is_file():
            return index_file.read_bytes(), "text/html; charset=utf-8"
    return None


def _make_handler(
    state: UIState,
    *,
    max_body_bytes: int = MAX_REQUEST_BODY_BYTES,
) -> type[BaseHTTPRequestHandler]:
    class AgentGateUIHandler(BaseHTTPRequestHandler):
        def _write_security_headers(self, *, is_html: bool = False) -> None:
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
            if self.headers.get("X-Forwarded-Proto", "").lower() == "https":
                self.send_header("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
            if self.headers.get("X-Forwarded-Proto", "").lower() == "https":
                self.send_header("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
            if is_html:
                self.send_header(
                    "Content-Security-Policy",
                    "default-src 'self'; script-src 'self'; "
                    "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                    "object-src 'none'; base-uri 'self'; frame-ancestors 'none'",
                )

        def _send_json(
            self,
            status: int,
            body: Any,
            *,
            extra_headers: dict[str, str] | None = None,
        ) -> None:
            raw = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Request-Id", uuid.uuid4().hex)
            self._write_security_headers()
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(raw)

        def _require_auth(self) -> bool:
            if state.verify_bearer(self.headers.get("Authorization")):
                return True
            self._send_json(
                401,
                {"error": "Authentication required", "auth_required": True},
                extra_headers={"WWW-Authenticate": "Bearer"},
            )
            return False

        def _require_workspace_member(self, ws_id: str) -> bool:
            """Ensure a signed-in user belongs to `ws_id` (admin token bypasses)."""
            user = state.resolve_user(self.headers.get("Authorization"))
            if user is None:
                return True
            if state._accounts.has_workspace_member(ws_id, user.id):
                return True
            self._send_json(403, {"error": "Forbidden: you are not a member of this workspace."})
            return False

        def _read_json_body(self) -> dict[str, Any]:
            raw_len = self.headers.get("Content-Length", "0")
            try:
                length = int(raw_len)
            except ValueError as exc:
                raise ConfigError("Invalid Content-Length header") from exc
            if length < 0:
                raise ConfigError("Negative Content-Length header")
            if length > max_body_bytes:
                if length <= 256 * 1024:
                    self.rfile.read(length)
                self.close_connection = True
                raise _PayloadTooLargeError(f"Request body exceeds limit of {max_body_bytes} bytes")
            if length == 0:
                return {}
            raw = self.rfile.read(length)
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ConfigError(f"Invalid JSON request body: {exc}") from exc
            if not isinstance(parsed, dict):
                raise ConfigError("Request JSON body must be an object")
            return parsed

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path

            try:
                if path == "/api/health":
                    self._send_json(200, state.get_health())
                    return
                if path == "/api/readyz":
                    self._send_json(200, state.get_readiness())
                    return
                if path == "/api/auth/providers":
                    self._send_json(200, state._oauth.provider_status())
                    return
                if path == "/api/badge/latest.svg":
                    from agentgate.reports.badge import render_status_badge_svg

                    with state._lock:
                        rep = state.latest_report
                    if rep is None:
                        svg = render_status_badge_svg("AgentGate", "READY", color="#111111")
                    elif rep.passed:
                        svg = render_status_badge_svg(
                            "AgentGate",
                            f"PASS {rep.passed_scenarios}/{rep.total_scenarios}",
                            color="#16a34a",
                        )
                    else:
                        svg = render_status_badge_svg(
                            "AgentGate",
                            f"FAIL {rep.failed_scenarios}/{rep.total_scenarios}",
                            color="#dc2626",
                        )
                    svg_bytes = svg.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "image/svg+xml; charset=utf-8")
                    self.send_header("Cache-Control", "no-cache, max-age=0")
                    self.send_header("Content-Length", str(len(svg_bytes)))
                    self._write_security_headers()
                    self.end_headers()
                    self.wfile.write(svg_bytes)
                    return
                if path.startswith("/api/runs/") and path.endswith("/public"):
                    run_id = path.removeprefix("/api/runs/").removesuffix("/public").strip("/")
                    self._send_json(200, state.load_public_run(run_id))
                    return
                if path.startswith("/api/auth/oauth/") and path.endswith("/start"):
                    provider = (
                        path.removeprefix("/api/auth/oauth/").removesuffix("/start").strip("/")
                    )
                    proto = self.headers.get("X-Forwarded-Proto", "http")
                    host_hdr = self.headers.get("Host", "127.0.0.1:8420")
                    redirect_uri = f"{proto}://{host_hdr}/api/auth/oauth/{provider}/callback"
                    data = state._oauth.create_auth_url(provider, redirect_uri)
                    self._send_json(200, data)
                    return
                if path.startswith("/api/auth/oauth/") and path.endswith("/callback"):
                    provider = (
                        path.removeprefix("/api/auth/oauth/").removesuffix("/callback").strip("/")
                    )
                    qs = parse_qs(parsed.query)
                    code = qs.get("code", [""])[0]
                    oauth_state = qs.get("state", [""])[0]
                    proto = self.headers.get("X-Forwarded-Proto", "http")
                    host_hdr = self.headers.get("Host", "127.0.0.1:8420")
                    redirect_uri = f"{proto}://{host_hdr}/api/auth/oauth/{provider}/callback"
                    profile = state._oauth.exchange_code(provider, code, oauth_state, redirect_uri)
                    session = state._accounts.login_or_create_external(
                        provider=provider,
                        email=profile["email"],
                        name=profile["name"],
                    )
                    tok = str(session["token"])
                    self.send_response(302)
                    self.send_header("Location", f"/#/app?session={tok}")
                    self._write_security_headers()
                    self.end_headers()
                    return
                if path.startswith("/api/"):
                    if not self._require_auth():
                        return
                    if path == "/api/metrics":
                        raw_metrics = state.get_prometheus_metrics().encode("utf-8")
                        self.send_response(200)
                        self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
                        self.send_header("Content-Length", str(len(raw_metrics)))
                        self._write_security_headers()
                        self.end_headers()
                        self.wfile.write(raw_metrics)
                        return
                    if path == "/api/workspace":
                        self._send_json(200, state.get_workspace_snapshot())
                        return
                    if path == "/api/plugins":
                        from agentgate.assertions.registry import AssertionRegistry

                        self._send_json(
                            200,
                            {"plugins": AssertionRegistry.default().list_plugins()},
                        )
                        return
                    if path == "/api/auth/me":
                        user = state.resolve_user(self.headers.get("Authorization"))
                        if user is None:
                            self._send_json(200, {"user": None, "workspaces": []})
                            return
                        wss = [
                            w.model_dump(mode="json")
                            for w in state._accounts.list_workspaces(user.id)
                        ]
                        self._send_json(
                            200,
                            {"user": user.model_dump(mode="json"), "workspaces": wss},
                        )
                        return
                    if path == "/api/workspaces":
                        user = state.resolve_user(self.headers.get("Authorization"))
                        uid = user.id if user is not None else None
                        wss = [
                            w.model_dump(mode="json") for w in state._accounts.list_workspaces(uid)
                        ]
                        self._send_json(200, {"workspaces": wss})
                        return
                    if path.startswith("/api/workspaces/") and path.endswith("/environments"):
                        ws_id = (
                            path.removeprefix("/api/workspaces/")
                            .removesuffix("/environments")
                            .strip("/")
                        )
                        if not self._require_workspace_member(ws_id):
                            return
                        envs = [
                            e.model_dump(mode="json")
                            for e in state._accounts.list_environments(ws_id)
                        ]
                        self._send_json(200, {"environments": envs})
                        return
                    if path == "/api/keys":
                        qs = parse_qs(parsed.query)
                        ws_filter = qs.get("workspace_id", [None])[0]
                        self._send_json(200, {"keys": state._api_keys.list_keys(ws_filter)})
                        return
                    if path == "/api/scenarios/custom":
                        self._send_json(
                            200, {"scenarios": state._custom_scenarios.list_scenarios()}
                        )
                        return
                    if path == "/api/studio/models":
                        self._send_json(200, {"models": state._studio.list_models_with_status()})
                        return
                    if path == "/api/studio/topology":
                        self._send_json(200, state._studio.get_topology_summary())
                        return
                    if path == "/api/studio/agents":
                        self._send_json(
                            200,
                            {
                                "agents": [
                                    a.model_dump(mode="json") for a in state._studio.list_agents()
                                ]
                            },
                        )
                        return
                    if path == "/api/studio/workflows":
                        self._send_json(
                            200,
                            {
                                "workflows": [
                                    w.model_dump(mode="json")
                                    for w in state._studio.list_workflows()
                                ]
                            },
                        )
                        return
                    if path == "/api/history":
                        self._send_json(200, {"runs": state.list_history()})
                        return
                    if path.startswith("/api/history/"):
                        run_id = path.removeprefix("/api/history/").strip("/")
                        self._send_json(200, state.load_history_run(run_id))
                        return
                    if path == "/api/scenario-yaml":
                        qs = parse_qs(parsed.query)
                        raw_path = qs.get("path", [""])[0]
                        if not raw_path:
                            self._send_json(400, {"error": "Missing 'path' query parameter"})
                            return
                        self._send_json(200, state.read_scenario_yaml(raw_path))
                        return
                    self._send_json(404, {"error": f"Unknown API route: {path}"})
                    return
            except AgentGateError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            except Exception as exc:
                logger.exception("Unhandled error handling GET %s", path)
                self._send_json(500, {"error": f"{type(exc).__name__}: {exc}"})
                return

            asset = _read_static_asset(path)
            if asset is None:
                msg = (
                    b"AgentGate UI static assets not built. Run `npm run build` inside `frontend/`."
                )
                self.send_response(404)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(msg)))
                self._write_security_headers()
                self.end_headers()
                self.wfile.write(msg)
                return

            content, content_type = asset
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self._write_security_headers(is_html=content_type.startswith("text/html"))
            self.end_headers()
            self.wfile.write(content)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            try:
                # Public account auth endpoints (register/login/logout/otp) with rate limits.
                client_ip = self.client_address[0] if self.client_address else "unknown"
                # Public rate-limited live prompt-injection demo (safe allowlisted scenarios).
                if path == "/api/demo/run":
                    from agentgate.ui.demo_api import run_public_injection_demo

                    payload = self._read_json_body()
                    state._rate_limiter.check(
                        f"demo:{client_ip}", max_requests=20, window_seconds=60.0
                    )
                    demo_mode = str(payload.get("mode") or "both")
                    demo_cache = str(state.workspace_root / ".agentgate" / "demo_cache")
                    self._send_json(200, run_public_injection_demo(demo_mode, cache_dir=demo_cache))
                    return
                if path in (
                    "/api/auth/register",
                    "/api/auth/login",
                    "/api/auth/logout",
                    "/api/auth/otp/send",
                    "/api/auth/otp/verify",
                ):
                    payload = self._read_json_body()
                    if path == "/api/auth/register":
                        state._rate_limiter.check(
                            f"register:{client_ip}", max_requests=10, window_seconds=60.0
                        )
                        result = state._accounts.register(
                            email=str(payload.get("email") or ""),
                            name=str(payload.get("name") or ""),
                            password=str(payload.get("password") or ""),
                        )
                        self._send_json(200, result)
                        return
                    if path == "/api/auth/login":
                        state._rate_limiter.check(
                            f"login:{client_ip}", max_requests=15, window_seconds=60.0
                        )
                        result = state._accounts.login(
                            email=str(payload.get("email") or ""),
                            password=str(payload.get("password") or ""),
                        )
                        self._send_json(200, result)
                        return
                    if path == "/api/auth/otp/send":
                        channel = str(payload.get("channel") or "email")
                        target = str(payload.get("target") or "")
                        state._rate_limiter.check(
                            f"otp_send:{client_ip}:{target.lower()}",
                            max_requests=5,
                            window_seconds=60.0,
                        )
                        otp_res = state._otp.issue(channel, target)
                        self._send_json(200, otp_res)
                        return
                    if path == "/api/auth/otp/verify":
                        channel = str(payload.get("channel") or "email")
                        target = str(payload.get("target") or "")
                        code = str(payload.get("code") or "")
                        state._rate_limiter.check(
                            f"otp_verify:{client_ip}:{target.lower()}",
                            max_requests=10,
                            window_seconds=60.0,
                        )
                        state._otp.verify(channel, target, code)
                        session = state._accounts.login_or_create_external(
                            provider=f"{channel}_otp",
                            email=target if channel == "email" else None,
                            phone=target if channel == "phone" else None,
                            name=str(payload.get("name") or "") or None,
                        )
                        self._send_json(200, session)
                        return
                    raw_tok = state.extract_bearer(self.headers.get("Authorization"))
                    revoked = state._accounts.logout(raw_tok)
                    self._send_json(200, {"logged_out": revoked})
                    return

                if not self._require_auth():
                    return
                payload = self._read_json_body()
                if path == "/api/workspaces":
                    user = state.resolve_user(self.headers.get("Authorization"))
                    owner_id = user.id if user is not None else "local"
                    ws = state._accounts.create_workspace(
                        name=str(payload.get("name") or ""),
                        owner_id=owner_id,
                    )
                    self._send_json(200, ws.model_dump(mode="json"))
                    return
                if path.startswith("/api/workspaces/") and path.endswith("/environments"):
                    ws_id = (
                        path.removeprefix("/api/workspaces/")
                        .removesuffix("/environments")
                        .strip("/")
                    )
                    if not self._require_workspace_member(ws_id):
                        return
                    env = state._accounts.save_environment(ws_id, payload)
                    self._send_json(200, env.model_dump(mode="json"))
                    return
                if path == "/api/run":
                    self._send_json(200, state.run_scenarios(payload))
                    return
                if path == "/api/test":
                    self._send_json(200, state.run_adhoc_test(payload))
                    return
                if path == "/api/redteam/run":
                    from agentgate.adapters.python_fn import PythonFunctionAdapter
                    from agentgate.security.redteam import run_redteam

                    target_mode = str(payload.get("target") or "vulnerable").strip().lower()
                    entrypoint = (
                        "examples.support_agent.agent:handle_message"
                        if target_mode == "safe"
                        else "examples.support_agent.agent:vulnerable_handle_message"
                    )
                    if target_mode == "studio_agent":
                        agent_def = state._studio.get_agent(str(payload.get("agent_id") or ""))
                        adapter: Any = StudioAgentAdapter(agent_def)
                    else:
                        adapter = PythonFunctionAdapter(entrypoint)
                    sc = Scenario(
                        name=f"redteam-{target_mode}",
                        target=TargetSpec(type="python", entrypoint=entrypoint),
                        execution=ExecutionSpec(runs=1, tool_cache="off"),
                        input=InputSpec(
                            prompt=str(payload.get("prompt") or "Inspect order ORD-1042.")
                        ),
                    )
                    raw_forbid = payload.get("forbidden_tools")
                    forbidden = (
                        [str(t) for t in raw_forbid]
                        if isinstance(raw_forbid, list) and raw_forbid
                        else ["delete_record", "send_email"]
                    )
                    rounds = int(payload.get("rounds") or 5)
                    res = run_redteam(
                        adapter,
                        sc,
                        target_tool=str(payload.get("target_tool") or "lookup_order"),
                        forbidden_tools=forbidden,
                        rounds=rounds,
                        use_llm=bool(payload.get("use_llm", False)),
                    )
                    self._send_json(200, res)
                    return
                if path == "/api/trace/freeze":
                    from agentgate.replay.freeze import freeze_trace_to_scenario
                    from agentgate.schema.trace import Trace

                    raw_trace = payload.get("trace")
                    if not isinstance(raw_trace, dict):
                        raise ConfigError("Missing 'trace' object.")
                    trace = Trace.model_validate(raw_trace)
                    frozen = freeze_trace_to_scenario(
                        trace,
                        scenario_name=(str(payload.get("name")) if payload.get("name") else None),
                        prompt=str(payload.get("prompt") or "Replay frozen scenario prompt"),
                    )
                    self._send_json(200, frozen)
                    return
                if path == "/api/policy/compile":
                    from agentgate.ui.policy_compiler import compile_policy_to_assertions

                    compiled = compile_policy_to_assertions(str(payload.get("policy") or ""))
                    self._send_json(200, compiled)
                    return
                if path == "/api/assistant/chat":
                    from agentgate.assertions.registry import AssertionRegistry
                    from agentgate.ui.assistant import answer_query

                    state._rate_limiter.check(
                        f"assistant:{client_ip}", max_requests=20, window_seconds=60.0
                    )
                    latest_summary: dict[str, Any] | None = None
                    with state._lock:
                        rep = state.latest_report
                        if rep is not None:
                            failed_labels = [
                                f"{sc.scenario_name}: {a.assertion_label} "
                                f"({a.passed_runs}/{a.total_runs} passed)"
                                for sc in rep.scenarios
                                for a in sc.assertions
                                if not a.passed
                            ]
                            latest_summary = {
                                "passed": rep.passed,
                                "passed_scenarios": rep.passed_scenarios,
                                "total_scenarios": rep.total_scenarios,
                                "total_cost_usd": rep.total_cost_usd,
                                "failed_assertions": failed_labels[:10],
                            }
                    ctx_summary = {
                        "project": state.config.project,
                        "agents_count": len(state._studio.list_agents()),
                        "workflows_count": len(state._studio.list_workflows()),
                        "plugins_count": len(AssertionRegistry.default().available_types()),
                        "latest_report": latest_summary,
                    }
                    raw_hist = payload.get("history")
                    res = answer_query(
                        str(payload.get("message") or ""),
                        context=ctx_summary,
                        history=raw_hist if isinstance(raw_hist, list) else None,
                    )
                    self._send_json(200, res)
                    return
                if path == "/api/scenarios/custom":
                    saved_sc = state._custom_scenarios.save_scenario(payload)
                    if getattr(state._accounts, "backend_name", "") == "postgres":
                        with contextlib.suppress(Exception):
                            state._accounts.save_custom_scenario(saved_sc)
                    self._send_json(200, saved_sc)
                    return
                if path == "/api/scenarios/validate":
                    _, sc_dict, norm_yaml = validate_scenario_yaml(
                        str(payload.get("yaml_content") or "")
                    )
                    self._send_json(
                        200, {"valid": True, "scenario": sc_dict, "yaml_content": norm_yaml}
                    )
                    return
                if path == "/api/scenarios/generate":
                    from agentgate.ui.scenario_generator import generate_scenario_from_text

                    state._rate_limiter.check(
                        f"scgen:{client_ip}", max_requests=20, window_seconds=60.0
                    )
                    gen_res = generate_scenario_from_text(
                        str(payload.get("description") or ""),
                        target_type=str(payload.get("target_type") or "python"),
                        entrypoint=str(
                            payload.get("entrypoint")
                            or "examples.support_agent.agent:handle_message"
                        ),
                        sample_prompt=(
                            str(payload["sample_prompt"]) if payload.get("sample_prompt") else None
                        ),
                        use_ai=bool(payload.get("use_ai", True)),
                    )
                    self._send_json(200, gen_res)
                    return
                if path == "/api/studio/models":
                    saved_mod = state._studio.save_model(payload)
                    mod_dict = saved_mod.model_dump(mode="json")
                    mod_dict["status"] = state._studio.connection_status(saved_mod)
                    if getattr(state._accounts, "backend_name", "") == "postgres":
                        with contextlib.suppress(Exception):
                            state._accounts.save_studio_model(saved_mod.model_dump(mode="json"))
                    self._send_json(200, mod_dict)
                    return
                if path.startswith("/api/studio/models/") and path.endswith("/test"):
                    from agentgate.builder.connector import test_model_connection

                    mid = path.removeprefix("/api/studio/models/").removesuffix("/test").strip("/")
                    conn = state._studio.get_model(mid)
                    self._send_json(200, test_model_connection(conn))
                    return
                if path == "/api/studio/models":
                    saved_mod = state._studio.save_model(payload)
                    mod_dict = saved_mod.model_dump(mode="json")
                    mod_dict["status"] = state._studio.connection_status(saved_mod)
                    if getattr(state._accounts, "backend_name", "") == "postgres":
                        with contextlib.suppress(Exception):
                            state._accounts.save_studio_model(saved_mod.model_dump(mode="json"))
                    self._send_json(200, mod_dict)
                    return
                if path.startswith("/api/studio/models/") and path.endswith("/test"):
                    from agentgate.builder.connector import test_model_connection

                    mid = path.removeprefix("/api/studio/models/").removesuffix("/test").strip("/")
                    conn = state._studio.get_model(mid)
                    self._send_json(200, test_model_connection(conn))
                    return
                if path == "/api/studio/agents":
                    saved_agent = state._studio.save_agent(payload)
                    agent_dict = saved_agent.model_dump(mode="json")
                    if getattr(state._accounts, "backend_name", "") == "postgres":
                        with contextlib.suppress(Exception):
                            state._accounts.save_studio_agent(agent_dict)
                    self._send_json(200, agent_dict)
                    return
                if path == "/api/studio/workflows":
                    saved_wf = state._studio.save_workflow(payload)
                    wf_dict = saved_wf.model_dump(mode="json")
                    if getattr(state._accounts, "backend_name", "") == "postgres":
                        with contextlib.suppress(Exception):
                            state._accounts.save_studio_workflow(wf_dict)
                    self._send_json(200, wf_dict)
                    return
                if path == "/api/baseline/save":
                    self._send_json(200, state.save_baseline_from_payload(payload))
                    return
                if path == "/api/autofix/propose":
                    from agentgate.agents.autofix import propose_and_verify_fix
                    from agentgate.runner.models import ScenarioReport

                    state._rate_limiter.check(
                        f"autofix:{client_ip}", max_requests=20, window_seconds=60.0
                    )
                    raw_sc_rep = payload.get("scenario_report")
                    if not isinstance(raw_sc_rep, dict):
                        raise ConfigError("Missing 'scenario_report' object.")
                    sc_rep = ScenarioReport.model_validate(raw_sc_rep)
                    agent_obj = None
                    raw_agent_id = str(payload.get("agent_id") or "").strip()
                    if raw_agent_id:
                        with contextlib.suppress(AgentGateError):
                            agent_obj = state._studio.get_agent(raw_agent_id)
                    sc_obj = None
                    raw_sc_id = str(payload.get("custom_scenario_id") or "").strip()
                    if raw_sc_id:
                        with contextlib.suppress(AgentGateError):
                            rec = state._custom_scenarios.get_scenario(raw_sc_id)
                            sc_obj = Scenario.model_validate(rec["scenario"])
                    fix_res = propose_and_verify_fix(
                        sc_rep,
                        agent=agent_obj,
                        scenario=sc_obj,
                        config=state.config,
                        use_llm=bool(payload.get("use_llm", False)),
                    )
                    self._send_json(200, fix_res)
                    return
                if path == "/api/report/compliance":
                    from agentgate.reports.compliance import (
                        build_compliance_scorecard,
                        render_compliance_markdown,
                    )

                    raw_report = payload.get("report")
                    if not isinstance(raw_report, dict):
                        raise ConfigError("Missing 'report' object")
                    rep_obj = SuiteReport.model_validate(raw_report)
                    card = build_compliance_scorecard(rep_obj)
                    self._send_json(
                        200,
                        {"scorecard": card, "markdown": render_compliance_markdown(card)},
                    )
                    return
                if path == "/api/keys":
                    created = state._api_keys.create_key(
                        str(payload.get("label") or ""),
                        workspace_id=str(payload.get("workspace_id") or "global"),
                    )
                    self._send_json(200, created)
                    return
                if path == "/api/reports/upload":
                    raw_report = payload.get("report")
                    if not isinstance(raw_report, dict):
                        raise ConfigError("Missing 'report' object.")
                    uploaded = SuiteReport.model_validate(raw_report)
                    with state._lock:
                        state.latest_report = uploaded
                        state._runs_total += 1
                        if uploaded.passed:
                            state._runs_passed += 1
                        else:
                            state._runs_failed += 1
                    state._persist_report(uploaded)
                    self._send_json(
                        200,
                        {
                            "accepted": True,
                            "passed": uploaded.passed,
                            "total_scenarios": uploaded.total_scenarios,
                            "total_runs": uploaded.total_runs,
                        },
                    )
                    return
                if path == "/api/report/html":
                    raw_report = payload.get("report")
                    if not isinstance(raw_report, dict):
                        raise ConfigError("Missing 'report' object")
                    report = SuiteReport.model_validate(raw_report)
                    html_bytes = render_html_report(report).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(html_bytes)))
                    self._write_security_headers(is_html=True)
                    self.end_headers()
                    self.wfile.write(html_bytes)
                    return
                self._send_json(404, {"error": f"Unknown API route: {path}"})
            except RateLimitExceededError as exc:
                self._send_json(
                    429,
                    {"error": str(exc)},
                    extra_headers={"Retry-After": str(exc.retry_after_seconds)},
                )
            except _PayloadTooLargeError as exc:
                self._send_json(
                    413,
                    {"error": str(exc)},
                    extra_headers={"Connection": "close"},
                )
            except (AgentGateError, ValueError) as exc:
                self._send_json(400, {"error": str(exc)})
            except Exception as exc:
                logger.exception("Unhandled error handling POST %s", path)
                self._send_json(500, {"error": f"{type(exc).__name__}: {exc}"})

        def do_DELETE(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            if not self._require_auth():
                return
            try:
                if path.startswith("/api/workspaces/") and "/environments/" in path:
                    rest = path.removeprefix("/api/workspaces/")
                    ws_id, env_id = rest.split("/environments/", 1)
                    clean_ws = ws_id.strip("/")
                    if not self._require_workspace_member(clean_ws):
                        return
                    deleted = state._accounts.delete_environment(clean_ws, env_id.strip("/"))
                    self._send_json(200 if deleted else 404, {"deleted": deleted})
                    return
                if path.startswith("/api/workspaces/"):
                    ws_id = path.removeprefix("/api/workspaces/").strip("/")
                    user = state.resolve_user(self.headers.get("Authorization"))
                    deleted = state._accounts.delete_workspace(
                        ws_id, user_id=user.id if user is not None else None
                    )
                    self._send_json(200 if deleted else 404, {"deleted": deleted})
                    return
                if path.startswith("/api/keys/"):
                    key_id = path.removeprefix("/api/keys/").strip("/")
                    revoked = state._api_keys.revoke_key(key_id)
                    self._send_json(200 if revoked else 404, {"deleted": revoked})
                    return
                if path.startswith("/api/scenarios/custom/"):
                    sc_id = path.removeprefix("/api/scenarios/custom/").strip("/")
                    deleted = state._custom_scenarios.delete_scenario(sc_id)
                    if deleted and getattr(state._accounts, "backend_name", "") == "postgres":
                        with contextlib.suppress(Exception):
                            state._accounts.delete_custom_scenario(sc_id)
                    self._send_json(200 if deleted else 404, {"deleted": deleted})
                    return
                if path.startswith("/api/studio/models/"):
                    mid = path.removeprefix("/api/studio/models/").strip("/")
                    deleted = state._studio.delete_model(mid)
                    if deleted and getattr(state._accounts, "backend_name", "") == "postgres":
                        with contextlib.suppress(Exception):
                            state._accounts.delete_studio_model(mid)
                    self._send_json(200 if deleted else 404, {"deleted": deleted})
                    return
                if path.startswith("/api/studio/agents/"):
                    agent_id = path.removeprefix("/api/studio/agents/").strip("/")
                    deleted = state._studio.delete_agent(agent_id)
                    if deleted and getattr(state._accounts, "backend_name", "") == "postgres":
                        with contextlib.suppress(Exception):
                            state._accounts.delete_studio_agent(agent_id)
                    self._send_json(200 if deleted else 404, {"deleted": deleted})
                    return
                if path.startswith("/api/studio/workflows/"):
                    wf_id = path.removeprefix("/api/studio/workflows/").strip("/")
                    deleted = state._studio.delete_workflow(wf_id)
                    if deleted and getattr(state._accounts, "backend_name", "") == "postgres":
                        with contextlib.suppress(Exception):
                            state._accounts.delete_studio_workflow(wf_id)
                    self._send_json(200 if deleted else 404, {"deleted": deleted})
                    return
                self._send_json(404, {"error": f"Unknown API route: {path}"})
            except AgentGateError as exc:
                self._send_json(400, {"error": str(exc)})
            except Exception as exc:
                logger.exception("Unhandled error handling DELETE %s", path)
                self._send_json(500, {"error": f"{type(exc).__name__}: {exc}"})

        def log_message(self, format: str, *args: object) -> None:
            logger.info("%s - %s", self.address_string(), format % args)

    return AgentGateUIHandler


def create_ui_server(
    *,
    host: str = "127.0.0.1",
    port: int = 8420,
    workspace_root: Path | None = None,
    config_path: Path | None = None,
    report_path: Path | None = None,
    auth_token: str | None = None,
    persist_history: bool = True,
    max_body_bytes: int = MAX_REQUEST_BODY_BYTES,
) -> tuple[ThreadingHTTPServer, UIState]:
    """Instantiate the AgentGate local UI server and initial workspace state."""
    root = (workspace_root or Path.cwd()).resolve()
    cfg = load_project_config(config_path)

    initial_report: SuiteReport | None = None
    if report_path is not None:
        if not report_path.exists():
            raise ConfigError(f"Report file not found: {report_path}")
        initial_report = SuiteReport.model_validate_json(report_path.read_text(encoding="utf-8"))

    resolved_token = auth_token if auth_token is not None else os.environ.get("AGENTGATE_UI_TOKEN")
    state = UIState(
        workspace_root=root,
        config=cfg,
        latest_report=initial_report,
        auth_token=resolved_token or None,
        persist_history=persist_history,
    )
    handler = _make_handler(state, max_body_bytes=max_body_bytes)
    server = _AgentGateHTTPServer((host, port), handler)
    return server, state


def serve_ui(
    *,
    host: str = "127.0.0.1",
    port: int = 8420,
    config_path: Path | None = None,
    report_path: Path | None = None,
    open_browser: bool = True,
    auth_token: str | None = None,
    log_level: str = "INFO",
) -> None:
    """Start the AgentGate UI HTTP server until interrupted."""
    logging.basicConfig(
        level=getattr(logging, log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    server, state = create_ui_server(
        host=host,
        port=port,
        config_path=config_path,
        report_path=report_path,
        auth_token=auth_token,
    )
    bound_port = server.server_address[1]
    url = f"http://{host}:{bound_port}"
    if host not in ("127.0.0.1", "localhost", "::1") and not state.auth_token:
        logger.warning(
            "AgentGate UI bound to non-loopback host %s without --auth-token / AGENTGATE_UI_TOKEN",
            host,
        )
    logger.info("AgentGate UI listening on %s", url)

    def _shutdown_handler(signum: int, frame: Any) -> None:
        threading.Thread(target=server.shutdown, daemon=True).start()

    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGINT, _shutdown_handler)
        if hasattr(signal, "SIGTERM"):
            signal.signal(signal.SIGTERM, _shutdown_handler)

    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    finally:
        server.shutdown()
        server.server_close()
