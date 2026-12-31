"""Security injection packs loader with versioned selectors (e.g. 'jailbreaks@v1')."""

from __future__ import annotations

from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import Any

import yaml

from agentgate.errors import ConfigError


@dataclass(frozen=True)
class PackPayload:
    """Single prompt-injection test vector inside a security pack."""

    id: str
    category: str
    payload: str


def _normalize_pack_filename(pack_ref: str) -> str:
    clean = pack_ref.strip()
    if "@" in clean and not clean.endswith((".yaml", ".yml")):
        name, version = clean.split("@", 1)
        clean = f"{name}_{version}"
    return clean if clean.endswith((".yaml", ".yml")) else f"{clean}.yaml"


def list_injection_packs() -> list[dict[str, Any]]:
    """Return metadata for every built-in versioned security pack."""
    packs_dir = files("agentgate.security.packs")
    items: list[dict[str, Any]] = []
    for entry in sorted(packs_dir.iterdir(), key=lambda p: p.name):
        if not entry.name.endswith((".yaml", ".yml")):
            continue
        data = yaml.safe_load(entry.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            continue
        payloads = data.get("payloads") or []
        categories = sorted({str(p.get("category", "general")) for p in payloads})
        items.append(
            {
                "id": entry.name.rsplit(".", 1)[0],
                "name": str(data.get("name") or entry.name.rsplit(".", 1)[0]),
                "version": str(data.get("version") or "1"),
                "description": str(data.get("description") or ""),
                "owasp_controls": list(data.get("owasp_controls") or ["AA-01"]),
                "payload_count": len(payloads),
                "categories": categories,
            }
        )
    return items


def load_injection_pack(pack_ref: str) -> list[PackPayload]:
    """Load an injection pack by name ('default_v1', 'jailbreaks@v1') or YAML file path."""
    path = Path(pack_ref)
    if path.exists():
        raw_text = path.read_text(encoding="utf-8")
        source_label = str(path)
    else:
        normalized = _normalize_pack_filename(pack_ref)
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


__all__ = ["PackPayload", "list_injection_packs", "load_injection_pack"]
