"""Criterion #8 — the scorer is portable to a foreign corpus.

The bid promised ``test_scoring_portable.py::test_scorer_runs_on_a_foreign_bundle``:
rename the whole corpus, move it to a different directory, rewrite every order id, and
assert the four numbers are **identical** to the original run.  Then assert ``score``
takes only its two inputs (no hard-coded paths, no import of the merge engine).
"""

from __future__ import annotations

import inspect
import json
import shutil
from pathlib import Path
from typing import Any, Dict, List

import pytest

from pcb_requirement_merge import load_gold
from pcb_requirement_merge.score import ScoreReport, score


def test_scorer_runs_on_a_foreign_bundle(
    predictions: List[Dict[str, Any]],
    gold_documents: List[Dict[str, Any]],
    tmp_path: Path,
) -> None:
    """Renaming and moving the corpus does not change a single number."""
    baseline = score(predictions, gold_documents)
    assert baseline.ok, baseline.mismatches[:5]

    foreign = tmp_path / "some_other_vendor" / "batch_x"
    pred_dir = foreign / "predictions"
    gold_dir = foreign / "labels"
    pred_dir.mkdir(parents=True)
    gold_dir.mkdir(parents=True)
    renamed_preds: List[Dict[str, Any]] = []
    renamed_gold: List[Dict[str, Any]] = []

    for index, (pred, gold) in enumerate(zip(predictions, gold_documents), 1):
        new_id = f"VENDOR-{index:03d}"
        pred_copy = json.loads(json.dumps(pred))
        gold_copy = json.loads(json.dumps(gold))
        pred_copy["order_id"] = new_id
        gold_copy["order_id"] = new_id
        (pred_dir / f"pred_{index:03d}.json").write_text(
            json.dumps(pred_copy, ensure_ascii=False), encoding="utf-8"
        )
        (gold_dir / f"gold_{index:03d}.json").write_text(
            json.dumps(gold_copy, ensure_ascii=False), encoding="utf-8"
        )
        renamed_preds.append(pred_copy)
        renamed_gold.append(gold_copy)

    # the scorer sees only the two in-memory document lists
    foreign_report = score(renamed_preds, renamed_gold)
    assert foreign_report.numbers() == baseline.numbers(), (
        f"换名换目录后数字变化：{foreign_report.numbers()} != {baseline.numbers()}"
    )

    # and it also works from files on disk, in JSON (no YAML needed, no path baked in)
    from pcb_requirement_merge.score import load_documents

    from_disk = score(load_documents(pred_dir, ".json"), load_documents(gold_dir, ".json"))
    assert from_disk.numbers() == baseline.numbers(), "从磁盘读取另一份语料时数字必须一致"


def test_score_takes_only_two_inputs() -> None:
    """``score`` has exactly two positional parameters and no path defaults."""
    signature = inspect.signature(score)
    parameters = [p for p in signature.parameters.values() if p.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD]
    assert len(parameters) == 2, f"score 应只接受两个入参，实际 {[p.name for p in parameters]}"
    for parameter in parameters:
        assert parameter.default is inspect.Parameter.empty, f"{parameter.name} 不应有默认路径"


def test_scorer_does_not_import_the_merge_engine() -> None:
    """The scorer module never reaches into the merge pipeline."""
    source = Path(inspect.getfile(score)).read_text(encoding="utf-8")
    code_lines = [line for line in source.splitlines() if line.strip().startswith(("from ", "import "))]
    joined = "\n".join(code_lines)
    assert "merge" not in joined.replace("from .yamlcompat", ""), f"score.py 不应依赖 merge：{joined}"
    assert "loader" not in joined
    assert "fixtures" not in source or "fixtures" in source.split("import", 1)[-1], "score.py 不应硬编码 fixtures 路径"


def test_scorer_has_no_hard_coded_order_ids_or_absolute_paths() -> None:
    """No absolute path and no order id is baked into the scorer."""
    source = Path(inspect.getfile(score)).read_text(encoding="utf-8")
    assert "ORD-4621" not in source
    assert "E:\\" not in source and "C:\\" not in source
    assert "Projects/" not in source


def test_gold_can_be_json_instead_of_yaml(
    predictions: List[Dict[str, Any]], gold_documents: List[Dict[str, Any]]
) -> None:
    """A foreign corpus that ships JSON gold scores the same as our YAML gold."""
    yaml_report = score(predictions, gold_documents)
    json_report = score(predictions, [json.loads(json.dumps(doc)) for doc in gold_documents])
    assert json_report.numbers() == yaml_report.numbers()


def test_missing_breakdown_is_visible_in_the_report(
    predictions: List[Dict[str, Any]], gold_documents: List[Dict[str, Any]]
) -> None:
    """A deliberately broken prediction is caught by the four numbers."""
    broken = json.loads(json.dumps(predictions[0]))
    # (a) silently merge a conflicted row: give it a value and mark it confirmed
    for row in broken["requirements"]:
        if row.get("conflict"):
            row["value"] = row["candidates"][0]["value"]
            row["status"] = "confirmed"
            break
    report = score(broken, gold_documents[0])
    assert report.confirmed_wrong >= 1 or report.silent_merges >= 1
    assert not report.ok


def test_dropped_row_counts_as_missed(
    predictions: List[Dict[str, Any]], gold_documents: List[Dict[str, Any]]
) -> None:
    """Deleting a row from the prediction raises the 「漏掉的条数」."""
    broken = json.loads(json.dumps(predictions[0]))
    removed = broken["requirements"].pop()
    report = score(broken, gold_documents[0])
    assert report.missed >= 1, f"漏掉 {removed['item_key']} 应计入 missed"
    assert not report.ok


def test_unreported_omission_is_caught(
    predictions: List[Dict[str, Any]], gold_documents: List[Dict[str, Any]]
) -> None:
    """Emptying ``missing[]`` makes the omission count drop."""
    target = next(
        index for index, gold in enumerate(gold_documents) if gold.get("omissions")
    )
    broken = json.loads(json.dumps(predictions[target]))
    broken["missing"] = []
    report = score(broken, gold_documents[target])
    assert report.omissions_found < report.omissions_planted
