"""Acceptance criterion #7 — the requirement-item table and the merge rules ship.

"提交要求项清单和归并规则说明。"  Both documents are generated from the code's data
table (see ``tests/test_docs.py``); this node proves they are present in the delivery,
complete, and consistent with the code.

Verification node: ``tests/test_criteria_07.py::test_criteria_07_item_table_and_rules_shipped``
"""

from __future__ import annotations

from pathlib import Path

from pcb_requirement_merge import REQUIRED_ITEM_KEYS, REQUIREMENT_ITEMS
from pcb_requirement_merge.items import items_document
from pcb_requirement_merge.merge import RULES_TEXT, RULE_CONFLICT, RULE_MISSING, RULE_OVERRIDE

PROJECT = Path(__file__).resolve().parents[1]
DOCS = PROJECT / "docs"
README = PROJECT / "solution" / "README.md"


def test_criteria_07_item_table_and_rules_shipped() -> None:
    """Both documents exist in the delivery and match the code that implements them."""
    items_doc = DOCS / "REQUIREMENT_ITEMS.md"
    rules_doc = DOCS / "MERGE_RULES.md"
    assert items_doc.is_file(), "缺少要求项清单 docs/REQUIREMENT_ITEMS.md"
    assert rules_doc.is_file(), "缺少归并规则说明 docs/MERGE_RULES.md"

    assert items_doc.read_text(encoding="utf-8") == items_document()
    assert rules_doc.read_text(encoding="utf-8") == RULES_TEXT

    # the item list really covers the agreed requirement items, with unit + pattern
    shipped = items_doc.read_text(encoding="utf-8")
    for spec in REQUIREMENT_ITEMS:
        assert f"`{spec.item_key}`" in shipped
        assert spec.name_zh in shipped
    assert len(REQUIRED_ITEM_KEYS) >= 5

    # the rules document carries all three rule statements
    rules = rules_doc.read_text(encoding="utf-8")
    for sentence in (RULE_CONFLICT, RULE_OVERRIDE, RULE_MISSING):
        assert sentence in rules

    # the buyer-facing README points at both documents
    readme = README.read_text(encoding="utf-8")
    assert "REQUIREMENT_ITEMS.md" in readme
    assert "MERGE_RULES.md" in readme
