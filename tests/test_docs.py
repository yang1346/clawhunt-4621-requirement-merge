"""Criterion #7 — the item table and the merge rules ship with the delivery.

The bid promised
``test_docs.py::test_item_table_and_rules_are_generated_from_the_data_table``: generate
the Markdown for the item list and for the merge rules **from the code's data table**
and compare it with the documents in the delivery tree, line by line.  That makes
criterion #7 a real machine check instead of "someone wrote a document once".
"""

from __future__ import annotations

from pathlib import Path
from typing import List

import pytest

from pcb_requirement_merge import REQUIRED_ITEM_KEYS, REQUIREMENT_ITEMS, item_spec
from pcb_requirement_merge.items import items_document
from pcb_requirement_merge.merge import RULES_TEXT, RULE_CONFLICT, RULE_MISSING, RULE_OVERRIDE

PROJECT = Path(__file__).resolve().parents[1]
DOCS = PROJECT / "docs"


def test_item_table_and_rules_are_generated_from_the_data_table() -> None:
    """The shipped docs equal what the data table generates, line for line."""
    expected_items = items_document()
    shipped_items = (DOCS / "REQUIREMENT_ITEMS.md").read_text(encoding="utf-8")
    assert shipped_items == expected_items, (
        "docs/REQUIREMENT_ITEMS.md 与 REQUIREMENT_ITEMS 数据表不一致："
        "请运行 python -m pcb_requirement_merge.cli docs --out docs 重新生成"
    )

    shipped_rules = (DOCS / "MERGE_RULES.md").read_text(encoding="utf-8")
    assert shipped_rules == RULES_TEXT, "docs/MERGE_RULES.md 与 merge.RULES_TEXT 不一致"


def test_item_table_lists_every_requirement_item() -> None:
    """Every item in the table has a row in the document with all its columns."""
    document = items_document()
    for spec in REQUIREMENT_ITEMS:
        row = spec.as_row()
        assert f"`{row['item_key']}`" in document
        assert row["name_zh"] in document
        assert f"`{row['unit']}`" in document
        assert row["value_pattern"].replace("|", "\\|") in document


def test_rules_document_states_the_three_required_sentences() -> None:
    """The merge-rule document contains the conflict / override / missing rules."""
    shipped = (DOCS / "MERGE_RULES.md").read_text(encoding="utf-8")
    for sentence in (RULE_CONFLICT, RULE_OVERRIDE, RULE_MISSING):
        assert sentence in shipped, f"缺少规则句子：{sentence}"


def test_rules_document_defines_status_and_never_silently_merges() -> None:
    """The rules spell out what confirmed / needs_review mean."""
    shipped = (DOCS / "MERGE_RULES.md").read_text(encoding="utf-8")
    assert "`confirmed`" in shipped
    assert "`needs_review`" in shipped
    assert "冲突判定" in shipped
    assert "覆盖优先级" in shipped
    assert "未提及" in shipped


def test_every_item_declares_alias_unit_and_canonicalizer() -> None:
    """The table itself is complete: no item lacks aliases, unit or canonicaliser."""
    for spec in REQUIREMENT_ITEMS:
        assert spec.aliases, f"{spec.item_key} 缺少别名"
        assert spec.unit
        assert spec.canonicalizer in ("micro", "enum")
        assert spec.value_pattern
        if spec.dimension == "enum" and spec.choices:
            assert all(spec.choices.values()), f"{spec.item_key} 枚举缺中文标签"


def test_required_items_are_a_documented_subset() -> None:
    """Every required item is listed in the document's optional-item section rule."""
    document = items_document()
    for key in REQUIRED_ITEM_KEYS:
        assert item_spec(key).required is True
        assert f"`{key}`" in document
    assert "不做「未提及」判断的要求项" in document


def test_docs_cli_regenerates_the_same_files(tmp_path: Path) -> None:
    """The documented regenerate command produces byte-identical documents."""
    from pcb_requirement_merge.cli import main

    code = main(["docs", "--out", str(tmp_path)])
    assert code == 0
    assert (tmp_path / "REQUIREMENT_ITEMS.md").read_text(encoding="utf-8") == items_document()
    assert (tmp_path / "MERGE_RULES.md").read_text(encoding="utf-8") == RULES_TEXT
