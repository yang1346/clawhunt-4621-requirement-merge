"""Criterion #5 — planted omissions appear in the 「未提及」 list.

The bid promised
``test_missing_items.py::test_all_planted_omissions_appear_in_missing_list``: assert the
``missing[]`` count equals the planted omission count, item keys match one by one, an
order with nothing removed has an empty ``missing[]``, and the non-required items never
show up there.
"""

from __future__ import annotations

from typing import Any, Dict, List

import pytest

from pcb_requirement_merge import REQUIRED_ITEM_KEYS, load_bundle, merge_requirements
from pcb_requirement_merge.loader import bundle_from_dict


def test_all_planted_omissions_appear_in_missing_list(
    results: List[Any], gold_documents: List[Dict[str, Any]]
) -> None:
    """``missing[]`` matches the planted omissions for every order, item by item."""
    gold_by_id = {doc["order_id"]: doc for doc in gold_documents}
    planted_total = 0
    found_total = 0

    for result in results:
        gold = gold_by_id[result.order_id]
        expected = {o["item_key"] for o in gold.get("omissions") or []}
        reported = {item.item_key for item in result.missing}
        planted_total += len(expected)
        found_total += len(expected & reported)
        assert expected <= reported, (
            f"{result.order_id}: 预埋遗漏未出现在 missing[]：{sorted(expected - reported)}"
        )
        # no phantom entries either
        assert reported == expected, (
            f"{result.order_id}: missing[] 多出 {sorted(reported - expected)}"
        )

    assert planted_total >= 4, f"预埋遗漏应 >= 4，实际 {planted_total}"
    assert found_total == planted_total


def test_missing_entries_carry_item_name_and_action(results: List[Any]) -> None:
    """Each ``missing[]`` entry names the item and tells the engineer what to do."""
    for result in results:
        for item in result.missing:
            assert item.item_key in REQUIRED_ITEM_KEYS
            assert item.item, "未提及项必须有中文名"
            assert item.action, "未提及项必须给出人工确认动作"


def test_order_without_omissions_has_empty_missing(
    results: List[Any], gold_documents: List[Dict[str, Any]]
) -> None:
    """Orders with nothing removed report an empty ``missing[]``."""
    gold_by_id = {doc["order_id"]: doc for doc in gold_documents}
    checked = 0
    for result in results:
        if gold_by_id[result.order_id].get("omissions"):
            continue
        checked += 1
        assert result.missing == [], f"{result.order_id} 没有预埋遗漏却报了 {[m.item_key for m in result.missing]}"
    assert checked >= 1, "语料里应至少有一个不预埋遗漏的订单"


def test_non_required_items_never_enter_missing(results: List[Any]) -> None:
    """验收标准 / 特殊工艺 are optional items and never appear in ``missing[]``."""
    for result in results:
        for item in result.missing:
            assert item.item_key not in ("acceptance_standard", "special_process")


def test_every_absent_required_item_is_reported(tmp_path: Path) -> None:
    """A bundle mentioning a single item reports every other required item as missing."""
    doc = {
        "order_id": "ORD-GAP-01",
        "customer": "Northwind PCB",
        "sources": [{"file": "a.frag.json", "kind": "altium"}],
        "entries": [
            {"item_key": "layer_count", "raw_value": "4L",
             "source": {"file": "a.frag.json", "location": "opt", "quote": "Layers: 4"}},
        ],
    }
    result = merge_requirements(bundle_from_dict(doc))
    reported = {item.item_key for item in result.missing}
    assert reported == set(REQUIRED_ITEM_KEYS) - {"layer_count"}


def test_a_present_item_is_not_missing(tmp_path: Path) -> None:
    """Adding one mention removes that item from ``missing[]``."""
    doc = {
        "order_id": "ORD-GAP-02",
        "customer": "Northwind PCB",
        "sources": [{"file": "a.frag.json", "kind": "altium"}],
        "entries": [
            {"item_key": "layer_count", "raw_value": "4L",
             "source": {"file": "a.frag.json", "location": "opt", "quote": "Layers: 4"}},
            {"item_key": "silk_color", "raw_value": "白色",
             "source": {"file": "a.frag.json", "location": "silkscreen", "quote": "白色字符"}},
        ],
    }
    result = merge_requirements(bundle_from_dict(doc))
    reported = {item.item_key for item in result.missing}
    assert "silk_color" not in reported
    assert "layer_count" not in reported
    assert len(reported) == len(REQUIRED_ITEM_KEYS) - 2
