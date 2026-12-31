"""Thread-safe atomic JSON store for versioned evaluation datasets."""

from __future__ import annotations

import json
import re
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agentgate.datasets.models import DatasetRow, EvalDataset
from agentgate.errors import ConfigError

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9._-]+$")


class DatasetStore:
    """Persist versioned golden datasets with automatic version increments on update."""

    def __init__(self, datasets_dir: Path) -> None:
        self.datasets_dir = datasets_dir
        self._lock = threading.Lock()
        self._file = datasets_dir / "datasets.json"
        self._items: dict[str, EvalDataset] = {}
        self._load()

    def _load(self) -> None:
        if not self._file.is_file():
            return
        try:
            raw = json.loads(self._file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(raw, list):
            return
        for item in raw:
            try:
                ds = EvalDataset.model_validate(item)
                self._items[ds.id] = ds
            except Exception:
                continue

    def _flush(self) -> None:
        self.datasets_dir.mkdir(parents=True, exist_ok=True)
        tmp = self._file.with_suffix(".json.tmp")
        payload = [d.model_dump(mode="json") for d in self._items.values()]
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(self._file)

    def list_datasets(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                d.model_dump(mode="json")
                for d in sorted(self._items.values(), key=lambda x: x.updated_at, reverse=True)
            ]

    def get_dataset(self, dataset_id: str) -> EvalDataset:
        if not _SAFE_ID_RE.match(dataset_id):
            raise ConfigError(f"Invalid dataset id '{dataset_id}'")
        with self._lock:
            ds = self._items.get(dataset_id)
            if ds is None:
                raise ConfigError(f"Dataset '{dataset_id}' not found.")
            return ds

    def save_dataset(self, data: dict[str, Any]) -> EvalDataset:
        raw_id = str(data.get("id") or "").strip()
        ds_id = raw_id if raw_id and _SAFE_ID_RE.match(raw_id) else f"ds-{uuid.uuid4().hex[:8]}"
        name = str(data.get("name") or "").strip()
        if not name:
            raise ConfigError("Dataset name is required.")
        raw_rows = data.get("rows") or []
        if not isinstance(raw_rows, list):
            raise ConfigError("'rows' must be a list.")
        rows: list[DatasetRow] = []
        for idx, r in enumerate(raw_rows):
            if not isinstance(r, dict):
                raise ConfigError(f"Dataset row #{idx + 1} must be an object.")
            rows.append(
                DatasetRow.model_validate(
                    {
                        **r,
                        "id": str(r.get("id") or f"row-{idx + 1}"),
                    }
                )
            )
        with self._lock:
            prev = self._items.get(ds_id)
            next_version = (prev.version + 1) if prev is not None else 1
            ds = EvalDataset(
                id=ds_id,
                name=name,
                version=next_version,
                description=str(data.get("description") or ""),
                rows=rows,
                updated_at=datetime.now(UTC).isoformat(),
            )
            self._items[ds_id] = ds
            self._flush()
            return ds

    def delete_dataset(self, dataset_id: str) -> bool:
        if not _SAFE_ID_RE.match(dataset_id):
            raise ConfigError(f"Invalid dataset id '{dataset_id}'")
        with self._lock:
            existed = self._items.pop(dataset_id, None) is not None
            if existed:
                self._flush()
            return existed
