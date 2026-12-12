"""Acceptance criterion #4 — conflicts all detected, nothing silently merged, honest report.

"预先埋好的冲突全部检出；没有把冲突悄悄合并成一个值；标为「确定」的归并结果错的条数为 0；
需人工复核的占比如实报告。"

This node runs the scorer over the whole corpus against the hand-written gold and
asserts the three numbers that must be zero, plus the reported review ratio.  It also
**writes the measured score** to ``gate_notes/score_report.json`` (with its Markdown
twin) so the buyer can read the real numbers without re-running anything, and
``gate_notes_manifest.json`` registers that file as evidence for this criterion.

Verification node: ``tests/test_criteria_04.py::test_criteria_04_scored_on_the_test_set``
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from pcb_requirement_merge.score import render_score_md, score

PROJECT = Path(__file__).resolve().parents[1]
GATE_NOTES = PROJECT / "gate_notes"


def test_criteria_04_scored_on_the_test_set(
    predictions: List[Dict[str, Any]],
    gold_documents: List[Dict[str, Any]],
) -> None:
    """Zero missed, zero confirmed-but-wrong, zero silent merges, ratio reported."""
    report = score(predictions, gold_documents)
    numbers = report.numbers()

    assert numbers["orders"] >= 20
    assert numbers["missed"] == 0, f"漏掉 {numbers['missed']} 条：{report.mismatches[:5]}"
    assert numbers["confirmed_wrong"] == 0, f"标了确定却错 {numbers['confirmed_wrong']} 条：{report.mismatches[:5]}"
    assert numbers["silent_merges"] == 0, f"冲突被悄悄合并 {numbers['silent_merges']} 条"
    assert numbers["conflicts_planted"] >= 10
    assert numbers["conflicts_detected"] == numbers["conflicts_planted"], (
        f"检出 {numbers['conflicts_detected']} / 预埋 {numbers['conflicts_planted']}"
    )
    # the review share is reported, not hidden
    assert 0.0 <= numbers["review_ratio"] <= 1.0
    assert numbers["needs_review"] > 0, "全部 confirmed 反而是可疑的：本语料确实有冲突"

    # --- write the measured score as buyer-visible evidence ------------------ #
    GATE_NOTES.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": "pcb_requirement_merge.score_report/1",
        "measured_by": "tests/test_criteria_04.py::test_criteria_04_scored_on_the_test_set",
        "numbers": numbers,
        "ok": report.ok,
        "per_order": [order.as_dict() for order in report.orders],
        "mismatches": report.mismatches,
    }
    (GATE_NOTES / "score_report.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (GATE_NOTES / "score_report.md").write_text(render_score_md(report), encoding="utf-8")

    assert (GATE_NOTES / "score_report.json").is_file()
    reread = json.loads((GATE_NOTES / "score_report.json").read_text(encoding="utf-8"))
    assert reread["numbers"] == numbers
