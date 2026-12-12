"""Criterion #3 — 20 simulated orders, 3+ sources each, 10+ with planted defects.

The bid promised ``test_corpus.py::test_twenty_orders_with_planted_defects``: assert the
corpus has >= 20 orders, each order's requirements are spread over >= 3 places, at least
10 orders carry pre-planted conflicts or omissions, and — crucially — the gold standard
answers agree with the generator's record of what it planted (so the two cannot drift).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import pytest

from pcb_requirement_merge import load_bundle


def test_twenty_orders_with_planted_defects(
    order_paths: List[Path], planted_manifest: Dict[str, Any], results: List[Any]
) -> None:
    """Corpus size, source spread and planted-defect counts meet the ticket."""
    assert len(order_paths) >= 20, f"至少 20 个模拟订单，实际 {len(order_paths)}"

    for path in order_paths:
        bundle = load_bundle(path)
        assert len(bundle.sources) >= 3, f"{bundle.order_id} 只有 {len(bundle.sources)} 处来源"
        # requirements really are scattered: no single file carries everything
        files_per_item = {}
        for entry in bundle.entries:
            files_per_item.setdefault(entry.item_key, set()).add(entry.source.file)
        assert len(bundle.entries) >= 4
        assert any(len(files) >= 2 for files in files_per_item.values()), (
            f"{bundle.order_id}: 没有任何要求项分散在 2 处以上"
        )

    conflicts = sum(len(record["conflicts"]) for record in planted_manifest["per_order"])
    omissions = sum(len(record["omissions"]) for record in planted_manifest["per_order"])
    assert conflicts >= 10, f"预埋冲突至少 10 个，实际 {conflicts}"
    assert omissions >= 4, f"预埋遗漏至少 4 个，实际 {omissions}"

    defective = [r for r in planted_manifest["per_order"] if r["conflict_count"] + r["omission_count"] > 0]
    assert len(defective) >= 10, f"至少 10 个订单带预埋冲突或遗漏，实际 {len(defective)}"


def test_every_order_carries_a_planted_defect(planted_manifest: Dict[str, Any]) -> None:
    """Stronger than the ticket: every one of the 20 orders carries a defect."""
    clean = [r["order_id"] for r in planted_manifest["per_order"] if r["conflict_count"] + r["omission_count"] == 0]
    assert not clean, f"以下订单没有预埋冲突或遗漏：{clean}"


def test_all_five_named_kinds_are_planted(planted_manifest: Dict[str, Any]) -> None:
    """The four conflicting kinds the ticket names all appear in the corpus."""
    kinds = {c["kind"] for record in planted_manifest["per_order"] for c in record["conflicts"]}
    assert {"repeated", "handwritten", "email", "contradiction"} <= kinds, kinds
    # the fifth kind (unspecified) is the omissions list
    omissions = sum(len(record["omissions"]) for record in planted_manifest["per_order"])
    assert omissions > 0


def test_generator_is_reproducible(orders_dir: Path, tmp_path: Path) -> None:
    """Regenerating the corpus from the seed yields byte-identical bundles."""
    from pcb_requirement_merge.tools.make_orders import generate

    manifest = generate(tmp_path, tmp_path / "manifest.json", orders=20)
    assert manifest["orders"] == 20
    shipped = sorted(orders_dir.glob("ord*.json"))
    fresh = sorted(tmp_path.glob("ord*.json"))
    assert len(shipped) == len(fresh)
    for original, regenerated in zip(shipped, fresh):
        assert original.read_bytes() == regenerated.read_bytes(), f"{original.name} 不可复现"


def test_gold_covers_every_planted_defect(
    planted_manifest: Dict[str, Any], gold_documents: List[Dict[str, Any]]
) -> None:
    """The hand-written gold and the generator's planting record agree exactly."""
    gold_by_id = {doc["order_id"]: doc for doc in gold_documents}
    for record in planted_manifest["per_order"]:
        gold = gold_by_id[record["order_id"]]
        gold_conflicts = {c["item_key"] for c in gold.get("conflicts") or []}
        planted_conflicts = {c["item_key"] for c in record["conflicts"]}
        assert gold_conflicts == planted_conflicts, (
            f"{record['order_id']}: gold 冲突 {sorted(gold_conflicts)} != 埋点 {sorted(planted_conflicts)}"
        )
        gold_omissions = {o["item_key"] for o in gold.get("omissions") or []}
        assert gold_omissions == set(record["omissions"]), (
            f"{record['order_id']}: gold 遗漏 {sorted(gold_omissions)} != 埋点 {sorted(record['omissions'])}"
        )


def test_gold_has_one_file_per_order(order_paths: List[Path], gold_documents: List[Dict[str, Any]]) -> None:
    """Every order has a gold document, and no gold is orphaned."""
    bundle_ids = {json.loads(p.read_text(encoding="utf-8"))["order_id"] for p in order_paths}
    gold_ids = {doc["order_id"] for doc in gold_documents}
    assert bundle_ids == gold_ids, f"缺少 gold：{sorted(bundle_ids - gold_ids)}，多余：{sorted(gold_ids - bundle_ids)}"


def test_gold_is_not_derived_from_the_engine(gold_dir: Path) -> None:
    """Gold files must exist independently of any run (checked into fixtures/)."""
    files = sorted(gold_dir.glob("*.yaml"))
    assert len(files) >= 20
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert "标准结果" in text, f"{path.name} 不像人工编写的标准结果"
        assert "requirements:" in text


def test_corpus_data_is_fictional(order_paths: List[Path]) -> None:
    """All corpus data is fictional (Acme Circuits / Northwind PCB only)."""
    customers = set()
    for path in order_paths:
        bundle = json.loads(path.read_text(encoding="utf-8"))
        customers.add(bundle["customer"])
    assert customers <= {"Acme Circuits", "Northwind PCB"}, customers
