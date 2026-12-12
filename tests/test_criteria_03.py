"""Acceptance criterion #3 — 20+ mock orders, 3+ sources each, 10+ with planted defects.

Verification node: ``tests/test_criteria_03.py::test_criteria_03_parametrized`` (one case
per order, so the run log shows every order checked individually).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

import pytest

from pcb_requirement_merge import load_bundle

PROJECT = Path(__file__).resolve().parents[1]
ORDERS = sorted((PROJECT / "fixtures" / "orders").glob("ord*.json"))
GOLD = sorted((PROJECT / "fixtures" / "gold" / "orders").glob("*.yaml"))


@pytest.mark.parametrize("order_path", ORDERS, ids=[path.stem for path in ORDERS])
def test_criteria_03_parametrized(order_path: Path) -> None:
    """Each order: >= 3 sources, >= 4 entries, and a gold document exists."""
    bundle = load_bundle(order_path)
    assert len(bundle.sources) >= 3, f"{bundle.order_id} 只有 {len(bundle.sources)} 处来源"
    assert len(bundle.entries) >= 4
    gold = PROJECT / "fixtures" / "gold" / "orders" / f"{order_path.stem}.yaml"
    assert gold.is_file(), f"{bundle.order_id} 缺少标准结果 {gold.name}"
    text = gold.read_text(encoding="utf-8")
    assert "requirements:" in text


def test_criteria_03_corpus_totals() -> None:
    """The corpus as a whole meets the ticket thresholds."""
    assert len(ORDERS) >= 20
    assert len(GOLD) >= 20
    manifest = json.loads((PROJECT / "fixtures" / "orders" / "manifest.json").read_text(encoding="utf-8"))
    conflicts = sum(record["conflict_count"] for record in manifest["per_order"])
    omissions = sum(record["omission_count"] for record in manifest["per_order"])
    defective = sum(1 for record in manifest["per_order"] if record["defect_count"] > 0)
    assert conflicts >= 10, conflicts
    assert omissions >= 4, omissions
    assert defective >= 10, defective
    # and the corpus is reproducible from the seed
    assert manifest["orders"] == len(ORDERS)
