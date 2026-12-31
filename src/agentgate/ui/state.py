"""Thread-safe workspace state held by the AgentGate FastAPI UI server."""

from __future__ import annotations

import contextlib
import glob
import hmac
import json
import threading
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from agentgate import __version__
from agentgate.accounts import (
    OAuthService,
    OtpManager,
    RateLimiter,
    UserPublic,
    create_account_store,
)
from agentgate.accounts.api_keys import APIKeyStore
from agentgate.accounts.audit import AuditLogStore
from agentgate.accounts.retention import RetentionPolicyStore
from agentgate.accounts.security import is_production_env
from agentgate.billing import UsageMeterStore
from agentgate.builder import (
    BUILTIN_STUDIO_TOOLS,
    StudioAgentAdapter,
    StudioStore,
    StudioWorkflowAdapter,
)
from agentgate.datasets import DatasetStore
from agentgate.errors import ConfigError
from agentgate.reports.alerts import AlertRuleStore
from agentgate.runner import RunHistoryStore, SuiteReport, run_suite, save_baseline
from agentgate.runner.baseline import compare_with_baseline
from agentgate.runner.executor import run_scenario
from agentgate.runner.history import detect_git_context
from agentgate.schema.config import AgentGateConfig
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
from agentgate.security import list_injection_packs, load_injection_pack
from agentgate.trace.pricing import PriceTable
from agentgate.ui.custom_scenarios import (
    STUDIO_AGENT_PREFIX,
    STUDIO_WORKFLOW_PREFIX,
    CustomScenarioStore,
)

MAX_REQUEST_BODY_BYTES = 10 * 1024 * 1024  # 10 MiB

ALLOWED_DEMO_PYTHON_TARGETS: frozenset[str] = frozenset(
    {
        "examples.support_agent.agent:handle_message",
        "examples.support_agent.agent:vulnerable_handle_message",
        "examples.known_bad_agent.agent:handle_bad_agent",
    }
)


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
        self._datasets = DatasetStore(hist_path.parent / "datasets")
        self._api_keys = APIKeyStore(hist_path.parent / "accounts" / "api_keys.json")
        self._audit = AuditLogStore(hist_path.parent / "audit" / "events.jsonl")
        self._retention = RetentionPolicyStore(hist_path.parent / "accounts" / "retention.json")
        self._alerts = AlertRuleStore(hist_path.parent / "accounts" / "alert_rules.json")
        self._billing = UsageMeterStore(hist_path.parent / "accounts" / "billing.json")
        self._accounts = create_account_store(hist_path.parent / "accounts")
        self._rate_limiter = RateLimiter()
        self._otp = OtpManager()
        self._oauth = OAuthService()
        self._local_members: dict[str, dict[str, dict[str, Any]]] = {}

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
        return {"ready": True, "scenarios_discovered": len(scenarios)}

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
        """Build JSON snapshot of scenarios, injection packs, history, and latest report."""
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
            "injection_packs": list_injection_packs(),
            "history": history_entries,
            "plugins": AssertionRegistry.default().list_plugins(),
            "studio_tools": list(BUILTIN_STUDIO_TOOLS),
            "studio_models": self._studio.list_models_with_status(),
            "studio_agents": [a.model_dump(mode="json") for a in self._studio.list_agents()],
            "studio_workflows": [w.model_dump(mode="json") for w in self._studio.list_workflows()],
            "custom_scenarios": custom_records,
            "latest_report": report_data,
        }

    def _persist_report(
        self, report: SuiteReport, *, git_meta: dict[str, Any] | None = None
    ) -> None:
        if not self.persist_history:
            return
        meta = git_meta if git_meta is not None else detect_git_context()
        summary = self._history.save_run(report, git_meta=meta)
        if getattr(self._accounts, "backend_name", "") == "postgres":
            with contextlib.suppress(Exception):
                self._accounts.save_run_history(summary, report.model_dump(mode="json"))
        with contextlib.suppress(Exception):
            self._alerts.evaluate(report)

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
        """Execute an interactive test against an HTTP agent, demo preset, or Studio item."""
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
            adapter_override = StudioAgentAdapter(agent_def, store=self._studio)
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
            description="Interactive test workbench run",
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
