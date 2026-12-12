"""Acceptance criterion #5 — the 「未提及」 list shows the items removed from the test set.

Verification node: ``tests/test_criteria_05.py::test_criteria_05_missing_list_matches_removed_items``
"""

from __future__ import annotations

from typing import Any, Dict, List

from pcb_requirement_merge.score import score


def test_criteria_05_missing_list_matches_removed_items(
    results: List[Any], gold_documents: List[Dict[str, Any]]
) -> None:
    """Every removed item is listed in ``missing[]``; nothing phantom is listed."""
    gold_by_id = {doc["order_id"]: doc for doc in gold_documents}
    planted = 0
    found = 0
    for result in results:
        expected = {item["item_key"] for item in gold_by_id[result.order_id].get("omissions") or []}
        reported = {item.item_key for item in result.missing}
        planted += len(expected)
        found += len(expected & reported)
        assert expected <= reported, f"{result.order_id}: 缺少 {sorted(expected - reported)}"
        assert reported == expected, f"{result.order_id}: 多出 {sorted(reported - expected)}"

    assert planted >= 4, f"语料至少预埋 4 处遗漏，实际 {planted}"
    assert found == planted

    report = score([result.as_dict() for result in results], gold_documents)
    assert report.numbers()["omissions_found"] == report.numbers()["omissions_planted"]
