"""Acceptance criterion #2 — agreed JSON in, traceable requirement list out.

"输入为单子里约定的 JSON；输出一份订单要求清单（JSON，另可导出 Excel 或 CSV），
每个取值都能追到全部出处和原文。"

Verification node: ``tests/test_criteria_02.py::test_criteria_02_json_in_traceable_list_out``
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

import pytest

from pcb_requirement_merge import load_bundle, merge_requirements
from pcb_requirement_merge.export import export_all, read_csv_rows
from pcb_requirement_merge.xlsxwrite import read_workbook_rows

PROJECT = Path(__file__).resolve().parents[1]


def test_criteria_02_json_in_traceable_list_out(
    sample_bundle_doc: Dict[str, Any], tmp_path: Path
) -> None:
    """Agreed JSON in; JSON + XLSX + CSV out, each value tracing to all sources."""
    path = tmp_path / "sample.json"
    path.write_text(json.dumps(sample_bundle_doc, ensure_ascii=False), encoding="utf-8")

    result = merge_requirements(load_bundle(path))
    paths = export_all(result, tmp_path / "out")

    payload = json.loads(paths.json_path.read_text(encoding="utf-8"))
    assert payload["order_id"] == "ORD-SAMPLE-01"
    rows = payload["requirements"]
    assert rows, "输出清单必须有要求行"

    thickness = next(row for row in rows if row["item_key"] == "board_thickness")
    assert thickness["item"] == "板厚"
    assert thickness["value"] == "1.6 mm"
    assert thickness["status"] == "confirmed"
    assert len(thickness["sources"]) == 4
    for source in thickness["sources"]:
        assert source["file"] and source["location"] and source["quote"]

    # the same data really is reachable as Excel and CSV
    sheets = read_workbook_rows(paths.xlsx_path)
    assert any(len(rows) > 1 for rows in sheets.values())
    csv_rows = read_csv_rows(paths.csv_path)
    assert len(csv_rows) == len(rows)
    assert paths.csv_path.read_bytes().startswith(b"\xef\xbb\xbf")
