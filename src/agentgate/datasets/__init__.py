"""Versioned golden evaluation datasets and side-by-side prompt/model comparison."""

from __future__ import annotations

from agentgate.datasets.compare import compare_dataset_variants
from agentgate.datasets.models import (
    DatasetComparisonResult,
    DatasetRow,
    EvalDataset,
    RowComparisonResult,
    VariantSpec,
)
from agentgate.datasets.store import DatasetStore

__all__ = [
    "DatasetComparisonResult",
    "DatasetRow",
    "DatasetStore",
    "EvalDataset",
    "RowComparisonResult",
    "VariantSpec",
    "compare_dataset_variants",
]
