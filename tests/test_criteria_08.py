"""Acceptance criterion #8 — the same rule-#4 acceptance on a foreign corpus.

"发单方如用另外的数据抽查，同样按第 4 条验收。"  This node builds a **new** corpus that
shares nothing with ours (different order ids, different file names, different values,
JSON gold instead of YAML) and checks that the merge engine plus the portable scorer
produce the same four numbers there.

Verification node: ``tests/test_criteria_08.py::test_criteria_08_foreign_corpus_reuse``
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from pcb_requirement_merge import load_bundle, merge_requirements
from pcb_requirement_merge.loader import bundle_from_dict
from pcb_requirement_merge.score import score

PROJECT = Path(__file__).resolve().parents[1]


def _foreign_corpus() -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Three invented orders with a conflict, an override and an omission."""
    bundles: List[Dict[str, Any]] = []

    # F-1: a contradiction between the drawing and a PDF
    bundles.append(
        {
            "order_id": "FOREIGN-ALPHA",
            "customer": "Wonder Widgets Ltd",
            "sources": [
                {"file": "alpha_dwg.txt", "kind": "cad"},
                {"file": "alpha_spec.txt", "kind": "pdf"},
                {"file": "alpha_note.txt", "kind": "handwritten"},
            ],
            "entries": [
                {"item_key": "impedance", "raw_value": "50 ohm",
                 "source": {"file": "alpha_dwg.txt", "location": "note 1", "quote": "Z=50 ohm"}},
                {"item_key": "impedance", "raw_value": "100Ω",
                 "source": {"file": "alpha_spec.txt", "location": "table row 4", "quote": "阻抗 100Ω"}},
                {"item_key": "layer_count", "raw_value": "6 层",
                 "source": {"file": "alpha_note.txt", "location": "右下角", "quote": "层数 6 层"}},
                {"item_key": "silk_color", "raw_value": "yellow",
                 "source": {"file": "alpha_dwg.txt", "location": "title block", "quote": "Silk: yellow"}},
                {"item_key": "material", "raw_value": "FR4",
                 "source": {"file": "alpha_spec.txt", "location": "row 2", "quote": "基材 FR4"}},
                {"item_key": "board_thickness", "raw_value": "0.8mm",
                 "source": {"file": "alpha_dwg.txt", "location": "title block", "quote": "0.8mm"}},
                {"item_key": "copper_thickness", "raw_value": "0.5oz",
                 "source": {"file": "alpha_spec.txt", "location": "row 3", "quote": "铜厚 0.5oz"}},
                {"item_key": "tolerance", "raw_value": "±0.15mm",
                 "source": {"file": "alpha_dwg.txt", "location": "dim", "quote": "±0.15mm"}},
            ],
        }
    )
    # F-2: explicit e-mail override + an absent item
    bundles.append(
        {
            "order_id": "FOREIGN-BETA",
            "customer": "Wonder Widgets Ltd",
            "sources": [
                {"file": "beta_dwg.txt", "kind": "cad"},
                {"file": "beta_mail.txt", "kind": "email"},
            ],
            "entries": [
                {"item_key": "surface_finish", "raw_value": "OSP",
                 "source": {"file": "beta_dwg.txt", "location": "title block", "quote": "Finish: OSP"}},
                {"item_key": "surface_finish", "raw_value": "化学沉银",
                 "source": {"file": "beta_mail.txt", "location": "第2封 第1段",
                            "quote": "表面处理改沉银，以本邮件为准"},
                 "supersedes": ["beta_dwg.txt"], "authority": True},
                {"item_key": "layer_count", "raw_value": "2L",
                 "source": {"file": "beta_dwg.txt", "location": "title block", "quote": "2 layers"}},
                {"item_key": "board_thickness", "raw_value": "1.6mm",
                 "source": {"file": "beta_dwg.txt", "location": "title block", "quote": "1.6mm"}},
                {"item_key": "copper_thickness", "raw_value": "1oz",
                 "source": {"file": "beta_dwg.txt", "location": "title block", "quote": "1oz"}},
                {"item_key": "material", "raw_value": "铝基板",
                 "source": {"file": "beta_dwg.txt", "location": "title block", "quote": "铝基板"}},
                {"item_key": "solder_mask_color", "raw_value": "black",
                 "source": {"file": "beta_mail.txt", "location": "第1封 第2段", "quote": "阻焊黑色"}},
            ],
        }
    )
    # F-3: clean order, nothing wrong
    bundles.append(
        {
            "order_id": "FOREIGN-GAMMA",
            "customer": "Wonder Widgets Ltd",
            "sources": [
                {"file": "gamma_dwg.txt", "kind": "altium"},
                {"file": "gamma_pdf.txt", "kind": "pdf"},
                {"file": "gamma_mail.txt", "kind": "email"},
            ],
            "entries": [
                {"item_key": key, "raw_value": raw,
                 "source": {"file": file_name, "location": "opt", "quote": f"{key}={raw}"}}
                for key, raw, file_name in (
                    ("layer_count", "4L", "gamma_dwg.txt"),
                    ("layer_count", "Layers: 4", "gamma_pdf.txt"),
                    ("board_thickness", "1.6mm", "gamma_dwg.txt"),
                    ("board_thickness", "1.60 mm", "gamma_pdf.txt"),
                    ("copper_thickness", "2oz", "gamma_dwg.txt"),
                    ("material", "FR-4", "gamma_pdf.txt"),
                    ("surface_finish", "ENIG", "gamma_dwg.txt"),
                    ("solder_mask_color", "绿色", "gamma_dwg.txt"),
                    ("silk_color", "白色", "gamma_dwg.txt"),
                    ("impedance", "50Ω", "gamma_pdf.txt"),
                )
            ] + [
                {"item_key": "tolerance", "raw_value": "±0.1mm",
                 "source": {"file": "gamma_mail.txt", "location": "第1封 第1段", "quote": "公差±0.1mm"}},
            ],
        }
    )

    gold: List[Dict[str, Any]] = [
        {
            "order_id": "FOREIGN-ALPHA",
            "requirements": [
                {"item_key": "layer_count", "value": "6 层", "status": "confirmed", "conflict": False},
                {"item_key": "impedance", "value": None, "status": "needs_review", "conflict": True,
                 "kind": "contradiction", "candidates": ["50 Ω", "100 Ω"]},
                {"item_key": "material", "value": "FR-4 环氧玻纤", "status": "confirmed", "conflict": False},
                {"item_key": "board_thickness", "value": "0.8 mm", "status": "confirmed", "conflict": False},
                {"item_key": "copper_thickness", "value": "0.5 oz", "status": "confirmed", "conflict": False},
                {"item_key": "silk_color", "value": "黄色", "status": "confirmed", "conflict": False},
                {"item_key": "tolerance", "value": "±0.15 mm", "status": "confirmed", "conflict": False},
            ],
            "conflicts": [{"item_key": "impedance", "kind": "contradiction"}],
            "omissions": [{"item_key": "surface_finish"}, {"item_key": "solder_mask_color"}],
            "missing": [{"item_key": "surface_finish"}, {"item_key": "solder_mask_color"}],
        },
        {
            "order_id": "FOREIGN-BETA",
            "requirements": [
                {"item_key": "layer_count", "value": "2 层", "status": "confirmed", "conflict": False},
                {"item_key": "board_thickness", "value": "1.6 mm", "status": "confirmed", "conflict": False},
                {"item_key": "copper_thickness", "value": "1 oz", "status": "confirmed", "conflict": False},
                {"item_key": "material", "value": "铝基板", "status": "confirmed", "conflict": False},
                {"item_key": "surface_finish", "value": "化学沉银", "status": "confirmed", "conflict": False},
                {"item_key": "solder_mask_color", "value": "黑色", "status": "confirmed", "conflict": False},
            ],
            "conflicts": [],
            "omissions": [{"item_key": "silk_color"}, {"item_key": "impedance"}, {"item_key": "tolerance"}],
            "missing": [{"item_key": "silk_color"}, {"item_key": "impedance"}, {"item_key": "tolerance"}],
        },
        {
            "order_id": "FOREIGN-GAMMA",
            "requirements": [
                {"item_key": "layer_count", "value": "4 层", "status": "confirmed", "conflict": False},
                {"item_key": "board_thickness", "value": "1.6 mm", "status": "confirmed", "conflict": False},
                {"item_key": "copper_thickness", "value": "2 oz", "status": "confirmed", "conflict": False},
                {"item_key": "material", "value": "FR-4 环氧玻纤", "status": "confirmed", "conflict": False},
                {"item_key": "surface_finish", "value": "化学沉金", "status": "confirmed", "conflict": False},
                {"item_key": "solder_mask_color", "value": "绿色", "status": "confirmed", "conflict": False},
                {"item_key": "silk_color", "value": "白色", "status": "confirmed", "conflict": False},
                {"item_key": "impedance", "value": "50 Ω", "status": "confirmed", "conflict": False},
                {"item_key": "tolerance", "value": "±0.1 mm", "status": "confirmed", "conflict": False},
            ],
            "conflicts": [],
            "omissions": [],
            "missing": [],
        },
    ]
    return bundles, gold


def test_criteria_08_foreign_corpus_reuse(tmp_path: Path) -> None:
    """The same rule-#4 numbers hold on a corpus that is not ours."""
    bundles, gold = _foreign_corpus()
    predictions: List[Dict[str, Any]] = []
    for doc in bundles:
        # also round-trip through the loader, the way a buyer's JSON would arrive
        written = tmp_path / f"{doc['order_id']}.json"
        written.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        predictions.append(merge_requirements(load_bundle(written)).as_dict())

    report = score(predictions, gold)
    numbers = report.numbers()
    assert numbers["orders"] == 3
    assert numbers["missed"] == 0, report.mismatches[:5]
    assert numbers["confirmed_wrong"] == 0, report.mismatches[:5]
    assert numbers["silent_merges"] == 0
    assert numbers["conflicts_planted"] == 1
    assert numbers["conflicts_detected"] == 1
    assert numbers["omissions_planted"] == 5
    assert numbers["omissions_found"] == 5
    assert report.ok


def test_criteria_08_override_and_missing_on_foreign_data() -> None:
    """The foreign override collapses and the foreign absences are listed."""
    bundles, _gold = _foreign_corpus()
    result = merge_requirements(bundle_from_dict(bundles[1]))
    finish = next(row for row in result.requirements if row.item_key == "surface_finish")
    assert finish.value == "化学沉银"
    assert finish.status == "confirmed"
    assert finish.overrides and finish.overrides[0]["value"] == "OSP 抗氧化"
    assert {item.item_key for item in result.missing} == {"silk_color", "impedance", "tolerance"}
