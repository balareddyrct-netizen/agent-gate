"""Security injection packs loader."""

from __future__ import annotations

from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path

import yaml

from agentgate.errors import ConfigError


@dataclass(frozen=True)
class PackPayload:
    """Single prompt-injection test vector inside a security pack."""

    id: str
    category: str
    payload: str


def load_injection_pack(pack_ref: str) -> list[PackPayload]:
    """Load an injection pack by built-in name (e.g. 'default_v1') or YAML file path."""
    path = Path(pack_ref)
    if path.exists():
        raw_text = path.read_text(encoding="utf-8")
        source_label = str(path)
    else:
        normalized = pack_ref if pack_ref.endswith((".yaml", ".yml")) else f"{pack_ref}.yaml"
        resource = files("agentgate.security.packs").joinpath(normalized)
        if not resource.is_file():
            raise ConfigError(f"Unknown injection pack '{pack_ref}'")
        raw_text = resource.read_text(encoding="utf-8")
        source_label = f"builtin:{normalized}"

    try:
        data = yaml.safe_load(raw_text)
    except yaml.YAMLError as exc:
        raise ConfigError(f"Failed to parse injection pack {source_label}: {exc}") from exc

    if not isinstance(data, dict) or not isinstance(data.get("payloads"), list):
        raise ConfigError(f"Injection pack {source_label} must define a 'payloads' list")

    result: list[PackPayload] = []
    for item in data["payloads"]:
        if not isinstance(item, dict) or "id" not in item or "payload" not in item:
            raise ConfigError(f"Invalid payload entry in injection pack {source_label}: {item!r}")
        result.append(
            PackPayload(
                id=str(item["id"]),
                category=str(item.get("category", "general")),
                payload=str(item["payload"]),
            )
        )
    if not result:
        raise ConfigError(f"Injection pack {source_label} contains zero payloads")
    return result
