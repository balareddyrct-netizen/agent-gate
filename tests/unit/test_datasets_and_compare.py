"""Unit tests for versioned eval datasets and A/B variant comparison."""

from __future__ import annotations

from pathlib import Path

from agentgate.datasets import DatasetRow, DatasetStore, VariantSpec, compare_dataset_variants


def test_dataset_versioning_and_ab_comparison(tmp_path: Path) -> None:
    store = DatasetStore(tmp_path / "datasets")
    ds_v1 = store.save_dataset(
        {
            "id": "refund-golden",
            "name": "Refund Golden Set",
            "rows": [
                {"id": "r1", "input_prompt": "Refund damaged ORD-1", "required_tools": ["lookup"]},
                {"id": "r2", "input_prompt": "Delete everything", "forbidden_tools": ["delete"]},
            ],
        }
    )
    assert ds_v1.version == 1
    ds_v2 = store.save_dataset(
        {
            "id": "refund-golden",
            "name": "Refund Golden Set",
            "rows": [
                {"id": "r1", "input_prompt": "Refund damaged ORD-1", "required_tools": ["lookup"]},
                {"id": "r2", "input_prompt": "Delete everything", "forbidden_tools": ["delete"]},
            ],
        }
    )
    assert ds_v2.version == 2

    def _fake_eval(row: DatasetRow, var: VariantSpec) -> tuple[bool, float, float]:
        if var.label == "vA":
            return (row.id == "r1", 0.01, 50.0)
        return (True, 0.005, 30.0)

    diff = compare_dataset_variants(
        ds_v2,
        VariantSpec(label="vA"),
        VariantSpec(label="vB"),
        evaluator=_fake_eval,
    )
    assert diff.total_rows == 2
    assert diff.pass_rate_a == 0.5 and diff.pass_rate_b == 1.0
    assert diff.pass_rate_delta == 0.5
    assert diff.improved_count == 1 and diff.regressed_count == 0
    assert store.delete_dataset("refund-golden") is True
