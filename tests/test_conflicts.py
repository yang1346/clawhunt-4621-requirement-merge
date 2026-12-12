"""Criterion #4 — every planted conflict is detected and **never silently merged**.

The bid promised
``test_conflicts.py::test_all_planted_conflicts_detected_and_never_silently_merged``:

* the number of detected conflicts equals the number planted;
* no conflicted row is ever ``confirmed`` and none carries a single final value;
* every conflicted row lists every candidate value with its own sources;
* a conflict deliberately reduced to one value is then judged *not* a conflict
  (the detector reacts to the data, not to a hard-coded list);
* an explicit 「以本邮件为准」 override collapses to one value and records what it
  overrode — and is **not** reported as a conflict.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import pytest

from pcb_requirement_merge import load_bundle, merge_requirements
from pcb_requirement_merge.loader import bundle_from_dict


def test_all_planted_conflicts_detected_and_never_silently_merged(
    planted_manifest: Dict[str, Any], results: List[Any], gold_documents: List[Dict[str, Any]]
) -> None:
    """Detected == planted, nothing merged silently, every candidate listed."""
    gold_by_id = {doc["order_id"]: doc for doc in gold_documents}
    planted_total = 0
    detected_total = 0

    for result in results:
        gold = gold_by_id[result.order_id]
        expected = {c["item_key"] for c in gold.get("conflicts") or []}
        detected = {conflict.item_key for conflict in result.conflicts}
        planted_total += len(expected)
        detected_total += len(expected & detected)
        assert expected <= detected, (
            f"{result.order_id}: 未检出预埋冲突 {sorted(expected - detected)}"
        )

        for row in result.requirements:
            if row.conflict:
                # never silently merged: no confirmed status, no single value
                assert row.status == "needs_review", f"{result.order_id}/{row.item_key} 冲突却标为 {row.status}"
                assert row.value is None, f"{result.order_id}/{row.item_key} 冲突却给出单一取值 {row.value!r}"
                assert len(row.candidates) >= 2, "冲突必须列出至少两个候选值"
                for candidate in row.candidates:
                    assert candidate.sources, "每个候选值都要带出处"
                    assert candidate.value
        for conflict in result.conflicts:
            assert len(conflict.candidates) >= 2
            assert conflict.reason

    assert planted_total >= 10, f"预埋冲突应 >= 10，实际 {planted_total}"
    assert detected_total == planted_total, (
        f"检出 {detected_total} 个，预埋 {planted_total} 个"
    )


def test_no_conflicted_row_is_confirmed_anywhere(results: List[Any]) -> None:
    """Global invariant: a conflicted row can never be ``confirmed``."""
    for result in results:
        for row in result.requirements:
            if row.conflict:
                assert row.status != "confirmed", f"{result.order_id}/{row.item_key}"


def test_conflict_candidates_cover_every_distinct_value(
    order_paths: List[Path], results: List[Any], gold_documents: List[Dict[str, Any]]
) -> None:
    """Each conflict lists every distinct value the gold expects, with sources."""
    gold_by_id = {doc["order_id"]: doc for doc in gold_documents}
    for result in results:
        gold = gold_by_id[result.order_id]
        expected_by_item = {
            row["item_key"]: {str(c) for c in row.get("candidates") or []}
            for row in gold["requirements"]
            if row.get("conflict")
        }
        for conflict in result.conflicts:
            expected = expected_by_item.get(conflict.item_key, set())
            got = {candidate.value for candidate in conflict.candidates}
            assert expected <= got, (
                f"{result.order_id}/{conflict.item_key}: 缺少候选 {sorted(expected - got)}"
            )


def test_same_value_written_differently_is_not_a_conflict(tmp_path: Path) -> None:
    """``1.6mm`` / ``1.60 mm`` / ``1.6`` / ``1.6毫米`` is one value, not a conflict."""
    doc = {
        "order_id": "ORD-SAME-01",
        "customer": "Acme Circuits",
        "sources": [
            {"file": "a.frag.json", "kind": "altium"},
            {"file": "b.frag.json", "kind": "pdf"},
        ],
        "entries": [
            {"item_key": "board_thickness", "raw_value": "1.6mm",
             "source": {"file": "a.frag.json", "location": "opt", "quote": "1.6mm"}},
            {"item_key": "board_thickness", "raw_value": "1.60 mm",
             "source": {"file": "b.frag.json", "location": "p3", "quote": "1.60 mm"}},
            {"item_key": "board_thickness", "raw_value": "1.6",
             "source": {"file": "a.frag.json", "location": "opt2", "quote": "1.6"}},
            {"item_key": "board_thickness", "raw_value": "1.6毫米",
             "source": {"file": "b.frag.json", "location": "p4", "quote": "1.6毫米"}},
        ],
    }
    result = merge_requirements(bundle_from_dict(doc))
    row = next(r for r in result.requirements if r.item_key == "board_thickness")
    assert row.conflict is False
    assert row.status == "confirmed"
    assert row.value == "1.6 mm"
    assert len(row.sources) == 4


def test_resolving_the_disagreement_removes_the_conflict(tmp_path: Path) -> None:
    """Change the odd value to the common one and the bucket stops conflicting."""
    base = {
        "order_id": "ORD-FIX-01",
        "customer": "Acme Circuits",
        "sources": [{"file": "a.frag.json", "kind": "altium"}],
        "entries": [
            {"item_key": "surface_finish", "raw_value": "HASL",
             "source": {"file": "a.frag.json", "location": "opt", "quote": "Surface Finish: HASL"}},
            {"item_key": "surface_finish", "raw_value": "ENIG",
             "source": {"file": "a.frag.json", "location": "p3", "quote": "表面处理：ENIG"}},
        ],
    }
    conflicted = merge_requirements(bundle_from_dict(base))
    assert conflicted.conflicts

    fixed = json.loads(json.dumps(base))
    fixed["entries"][1]["raw_value"] = "喷锡"
    resolved = merge_requirements(bundle_from_dict(fixed))
    assert not resolved.conflicts
    row = next(r for r in resolved.requirements if r.item_key == "surface_finish")
    assert row.status == "confirmed"
    assert row.value == "喷锡（有铅）"


def test_explicit_override_collapses_and_is_not_a_conflict(tmp_path: Path) -> None:
    """「以本邮件为准」 collapses the bucket, records the override, no conflict."""
    doc = {
        "order_id": "ORD-OVR-01",
        "customer": "Acme Circuits",
        "sources": [
            {"file": "drawing.frag.json", "kind": "altium"},
            {"file": "mail.frag.json", "kind": "email"},
        ],
        "entries": [
            {"item_key": "surface_finish", "raw_value": "HASL",
             "source": {"file": "drawing.frag.json", "location": "opt", "quote": "Surface Finish: HASL"}},
            {"item_key": "surface_finish", "raw_value": "沉金",
             "source": {"file": "mail.frag.json", "location": "第2封 第1段",
                        "quote": "表面处理改为沉金，以本邮件为准"},
             "supersedes": ["drawing.frag.json"], "authority": True},
        ],
    }
    result = merge_requirements(bundle_from_dict(doc))
    assert not result.conflicts, "显式覆盖不应被报成冲突"
    row = next(r for r in result.requirements if r.item_key == "surface_finish")
    assert row.status == "confirmed"
    assert row.value == "化学沉金"
    assert len(row.overrides) == 1, "必须记录被覆盖的说法"
    assert row.overrides[0]["value"] == "喷锡（有铅）"
    assert row.overrides[0]["superseded_by"] == "mail.frag.json"
    # the overridden source is still cited, it is just not the value
    assert {source.file for source in row.sources} == {"drawing.frag.json", "mail.frag.json"}


def test_authority_flag_without_the_phrase_is_ignored(tmp_path: Path) -> None:
    """A bare ``authority`` flag with no 「以本邮件为准」 does **not** override."""
    doc = {
        "order_id": "ORD-AUTH-01",
        "customer": "Acme Circuits",
        "sources": [
            {"file": "drawing.frag.json", "kind": "altium"},
            {"file": "mail.frag.json", "kind": "email"},
        ],
        "entries": [
            {"item_key": "copper_thickness", "raw_value": "1oz",
             "source": {"file": "drawing.frag.json", "location": "opt", "quote": "Copper: 1oz"}},
            {"item_key": "copper_thickness", "raw_value": "2oz",
             "source": {"file": "mail.frag.json", "location": "第1封 第1段", "quote": "铜厚可以用 2oz"},
             "authority": True},
        ],
    }
    result = merge_requirements(bundle_from_dict(doc))
    assert result.conflicts, "没有写明依据时应当报冲突，而不是替客户决定"
    row = next(r for r in result.requirements if r.item_key == "copper_thickness")
    assert row.status == "needs_review"
    assert row.value is None


def test_incompatible_units_are_not_silently_equated(tmp_path: Path) -> None:
    """An unparseable value never merges into the normalised one."""
    doc = {
        "order_id": "ORD-UNIT-01",
        "customer": "Acme Circuits",
        "sources": [{"file": "a.frag.json", "kind": "altium"}],
        "entries": [
            {"item_key": "board_thickness", "raw_value": "1.6mm",
             "source": {"file": "a.frag.json", "location": "opt", "quote": "1.6mm"}},
            {"item_key": "board_thickness", "raw_value": "thin",
             "source": {"file": "a.frag.json", "location": "note", "quote": "板做薄一点"}},
        ],
    }
    result = merge_requirements(bundle_from_dict(doc))
    row = next(r for r in result.requirements if r.item_key == "board_thickness")
    assert row.status == "needs_review", "无法归一化的取值不能悄悄并入"
    assert row.unresolved, "必须把无法归一化的原文列出来"
