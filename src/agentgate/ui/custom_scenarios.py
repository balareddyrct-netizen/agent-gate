"""Validation and local persistence for UI-authored custom AgentGate scenarios."""

from __future__ import annotations

import json
import re
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import yaml
from pydantic import ValidationError

from agentgate.assertions.registry import validate_assertion_specs
from agentgate.errors import ConfigError
from agentgate.schema.scenario import Scenario

STUDIO_AGENT_PREFIX = "studio:agent:"
STUDIO_WORKFLOW_PREFIX = "studio:workflow:"

ALLOWED_UI_PYTHON_TARGETS: frozenset[str] = frozenset(
    {
        "examples.support_agent.agent:handle_message",
        "examples.support_agent.agent:vulnerable_handle_message",
        "examples.known_bad_agent.agent:handle_bad_agent",
    }
)


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _slugify(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", value.strip().lower()).strip("-_")
    return cleaned[:64] or f"scenario-{uuid.uuid4().hex[:8]}"


def validate_ui_scenario_target(target_type: str, entrypoint: str) -> None:
    """Enforce safe target boundaries for scenarios authored via the web UI."""
    clean_ep = entrypoint.strip()
    if not clean_ep:
        raise ConfigError("Scenario target entrypoint or URL is required.")
    if target_type == "http":
        parsed = urlparse(clean_ep)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ConfigError("HTTP target must be a valid http:// or https:// URL.")
        return
    if target_type == "python":
        if (
            clean_ep in ALLOWED_UI_PYTHON_TARGETS
            or clean_ep.startswith(STUDIO_AGENT_PREFIX)
            or clean_ep.startswith(STUDIO_WORKFLOW_PREFIX)
        ):
            return
        raise ConfigError(
            "Arbitrary Python entrypoints are disabled in the web UI. "
            "Use an HTTP URL, a Studio agent/workflow, or a built-in demo target."
        )
    raise ConfigError(f"Unsupported scenario target type: {target_type}")


def scenario_dict_to_yaml(scenario_dict: dict[str, Any]) -> str:
    """Render a validated Scenario dictionary as clean version '1' YAML."""
    return str(yaml.safe_dump(scenario_dict, sort_keys=False, allow_unicode=True))


def validate_scenario_dict(raw: dict[str, Any], *, enforce_ui_target: bool = True) -> Scenario:
    """Validate a raw dict against Scenario Pydantic schema and assertion plugins."""
    try:
        scenario = Scenario.model_validate(raw)
    except ValidationError as exc:
        details = [f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in exc.errors()]
        raise ConfigError("Invalid scenario schema: " + "; ".join(details)) from exc

    if enforce_ui_target:
        validate_ui_scenario_target(scenario.target.type, scenario.target.entrypoint)

    validate_assertion_specs(scenario.assertions)
    return scenario


def validate_scenario_yaml(
    yaml_content: str, *, enforce_ui_target: bool = True
) -> tuple[Scenario, dict[str, Any], str]:
    """Parse and validate raw scenario YAML, returning (Scenario, dict, normalized YAML)."""
    raw_text = yaml_content.strip()
    if not raw_text:
        raise ConfigError("Scenario YAML cannot be empty.")
    try:
        parsed = yaml.safe_load(raw_text)
    except yaml.YAMLError as exc:
        raise ConfigError(f"Failed to parse YAML: {exc}") from exc

    if not isinstance(parsed, dict):
        raise ConfigError("Scenario YAML must be a mapping/object at the top level.")

    scenario = validate_scenario_dict(parsed, enforce_ui_target=enforce_ui_target)
    as_dict = scenario.model_dump(mode="json", exclude_none=True)
    return scenario, as_dict, scenario_dict_to_yaml(as_dict)


class CustomScenarioStore:
    """Thread-safe local JSON + YAML store for UI-authored custom scenarios."""

    def __init__(self, base_dir: Path) -> None:
        self._dir = base_dir
        self._index_file = base_dir / "custom_scenarios.json"
        self._lock = threading.Lock()
        self._items: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        if not self._index_file.exists():
            return
        try:
            raw = json.loads(self._index_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if isinstance(raw, list):
            for entry in raw:
                if isinstance(entry, dict) and entry.get("id"):
                    self._items[str(entry["id"])] = entry

    def _persist(self) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)
        payload = list(self._items.values())
        self._index_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def hydrate(self, records: list[dict[str, Any]]) -> None:
        """Replace in-memory cache with records fetched from PostgreSQL."""
        with self._lock:
            self._items = {str(r["id"]): dict(r) for r in records if r.get("id")}

    def list_scenarios(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(v) for v in self._items.values()]

    def get_scenario(self, scenario_id: str) -> dict[str, Any]:
        with self._lock:
            item = self._items.get(scenario_id)
            if item is None:
                raise ConfigError(f"Custom scenario not found: {scenario_id}")
            return dict(item)

    def save_scenario(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Validate from either 'yaml_content' or 'scenario' dict and persist."""
        raw_yaml = payload.get("yaml_content")
        raw_scenario = payload.get("scenario")
        if isinstance(raw_yaml, str) and raw_yaml.strip():
            scenario, sc_dict, normalized_yaml = validate_scenario_yaml(raw_yaml)
        elif isinstance(raw_scenario, dict):
            scenario = validate_scenario_dict(raw_scenario)
            sc_dict = scenario.model_dump(mode="json", exclude_none=True)
            normalized_yaml = scenario_dict_to_yaml(sc_dict)
        else:
            raise ConfigError("Provide either 'scenario' object or 'yaml_content' string.")

        raw_id = str(payload.get("id") or "").strip()
        scenario_id = _slugify(raw_id) if raw_id else _slugify(scenario.name)
        now = _now_iso()
        record: dict[str, Any] = {
            "id": scenario_id,
            "name": scenario.name,
            "description": scenario.description,
            "scenario": sc_dict,
            "yaml_content": normalized_yaml,
            "updated_at": now,
        }
        with self._lock:
            self._items[scenario_id] = record
            self._persist()
            # Also save a standalone YAML file locally for easy CLI use (`agentgate run`).
            yaml_path = self._dir / f"{scenario_id}.yaml"
            self._dir.mkdir(parents=True, exist_ok=True)
            yaml_path.write_text(normalized_yaml, encoding="utf-8")
        return dict(record)

    def delete_scenario(self, scenario_id: str) -> bool:
        with self._lock:
            existed = self._items.pop(scenario_id, None) is not None
            if existed:
                self._persist()
                yaml_path = self._dir / f"{scenario_id}.yaml"
                if yaml_path.exists():
                    yaml_path.unlink(missing_ok=True)
            return existed
