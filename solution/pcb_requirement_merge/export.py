"""One function, three exports: ``export_all`` writes JSON + XLSX + CSV.

The ticket says "输出一份订单要求清单（JSON，另可导出 Excel 或 CSV）"; the bid promised
that all three come **from one function** so they can never disagree.  Everything
below is produced from the same ``MergeResult`` in one pass:

* ``requirements.json`` — the ticket's output contract (rows + ``missing[]`` +
  conflicts), UTF-8, ``ensure_ascii=False``.
* ``requirements.xlsx`` — a real Excel workbook (see :mod:`xlsxwrite`), one sheet
  per logical view: 要求清单 / 未提及 / 冲突明细.
* ``requirements.csv``  — UTF-8 **with BOM** (``utf-8-sig``) so Excel on Windows opens
  it with Chinese intact, one row per requirement, all sources flattened into a
  single ``sources`` cell and a ``source_count`` column.

Why a hand-written xlsx: the delivery must run on a machine that only has the
tool's own dependencies (pydantic) — ``openpyxl`` is not available here, and a buyer
who cannot ``pip install`` offline would get no Excel export at all.  The generated
file is a plain OOXML workbook that Excel / LibreOffice open without repair.
"""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence

from .merge import MergeResult
from .models import MergedRequirement
from .xlsxwrite import Sheet, write_workbook

#: Column order of the requirement list (JSON rows keep their own richer shape).
COLUMNS: Sequence[str] = (
    "item_key",
    "item",
    "value",
    "status",
    "conflict",
    "source_count",
    "sources",
    "candidates",
    "overrides",
    "review_reason",
)


@dataclass(frozen=True)
class ExportPaths:
    """The three artefacts produced by :func:`export_all`."""

    out_dir: Path
    json_path: Path
    xlsx_path: Path
    csv_path: Path

    def as_dict(self) -> Dict[str, str]:
        """JSON form (used by the CLI summary and the tests)."""
        return {
            "json": str(self.json_path),
            "xlsx": str(self.xlsx_path),
            "csv": str(self.csv_path),
        }


def _flatten_sources(row: MergedRequirement) -> str:
    """``file | location | quote`` joined with ``;;`` — every source, nothing dropped."""
    parts: List[str] = []
    for source in row.sources:
        parts.append(f"{source.file} | {source.location} | {source.quote}")
    return " ;; ".join(parts)


def _flatten_candidates(row: MergedRequirement) -> str:
    """Conflict candidates as ``value [file@location, ...]`` joined with `` / ``."""
    parts: List[str] = []
    for candidate in row.candidates:
        where = ", ".join(f"{source.file}@{source.location}" for source in candidate.sources)
        parts.append(f"{candidate.value} [{where}]")
    return " / ".join(parts)


def _flatten_overrides(row: MergedRequirement) -> str:
    """Overridden values as ``value (被 file 覆盖)``."""
    parts: List[str] = []
    for override in row.overrides:
        files = ", ".join(sorted({str(source.get("file")) for source in override.get("sources", [])}))
        parts.append(f"{override.get('value')} ({files} 被 {override.get('superseded_by')} 覆盖)")
    return "; ".join(parts)


def requirement_rows(result: MergeResult) -> List[Dict[str, Any]]:
    """Flat row per requirement — the shape JSON, XLSX and CSV all share."""
    rows: List[Dict[str, Any]] = []
    for row in result.requirements:
        rows.append(
            {
                "item_key": row.item_key,
                "item": row.item,
                "value": row.value if row.value is not None else "",
                "status": row.status,
                "conflict": "是" if row.conflict else "否",
                "source_count": len(row.sources),
                "sources": _flatten_sources(row),
                "candidates": _flatten_candidates(row),
                "overrides": _flatten_overrides(row),
                "review_reason": row.review_reason or "",
            }
        )
    return rows


def _missing_rows(result: MergeResult) -> List[Dict[str, Any]]:
    """Rows of the 未提及 sheet."""
    return [
        {"item_key": item.item_key, "item": item.item, "action": item.action}
        for item in result.missing
    ]


def _conflict_rows(result: MergeResult) -> List[Dict[str, Any]]:
    """Rows of the 冲突明细 sheet — one row per (conflict, candidate, source)."""
    rows: List[Dict[str, Any]] = []
    for conflict in result.conflicts:
        for candidate in conflict.candidates:
            for source in candidate.sources:
                rows.append(
                    {
                        "item_key": conflict.item_key,
                        "item": conflict.item,
                        "unit_bucket": conflict.unit_bucket,
                        "kind": conflict.kind,
                        "candidate_value": candidate.value,
                        "file": source.file,
                        "location": source.location,
                        "quote": source.quote,
                    }
                )
    return rows


def _sources_rows(result: MergeResult) -> List[Dict[str, Any]]:
    """Rows of the 出处总表 sheet — every (row, source) pair, the audit trail."""
    rows: List[Dict[str, Any]] = []
    for row in result.requirements:
        for source in row.sources:
            rows.append(
                {
                    "item_key": row.item_key,
                    "item": row.item,
                    "value": row.value if row.value is not None else "",
                    "status": row.status,
                    "file": source.file,
                    "location": source.location,
                    "quote": source.quote,
                    "source_type": source.source_type,
                }
            )
    return rows


def write_json(result: MergeResult, path: Path) -> Path:
    """Write the ticket's JSON contract."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = result.as_dict()
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=False)
    path.write_text(text + "\n", encoding="utf-8")
    return path


def write_csv(result: MergeResult, path: Path) -> Path:
    """Write the flat CSV (UTF-8 with BOM so Excel shows Chinese correctly)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(COLUMNS), lineterminator="\r\n")
    writer.writeheader()
    for row in requirement_rows(result):
        writer.writerow({key: row[key] for key in COLUMNS})
    # utf-8-sig == UTF-8 with BOM: Excel on Windows needs it to detect UTF-8.
    path.write_text(buffer.getvalue(), encoding="utf-8-sig", newline="")
    return path


def write_xlsx(result: MergeResult, path: Path) -> Path:
    """Write the workbook with the four logical sheets."""
    path.parent.mkdir(parents=True, exist_ok=True)
    summary = result.summary
    overview = [
        ["订单号", result.order_id],
        ["客户", result.customer],
        ["来源文件数", summary.source_count],
        ["条目数", summary.entry_count],
        ["要求行数", summary.requirement_count],
        ["确定（confirmed）", summary.confirmed_count],
        ["需人工复核（needs_review）", summary.needs_review_count],
        ["冲突数", summary.conflict_count],
        ["未提及数", summary.missing_count],
        ["需人工复核占比", f"{summary.review_ratio:.2%}"],
    ]
    sheets = [
        Sheet(name="总览", headers=["项", "值"], rows=overview),
        Sheet(
            name="要求清单",
            headers=list(COLUMNS),
            rows=[[row[key] for key in COLUMNS] for row in requirement_rows(result)],
            widths={"sources": 60, "candidates": 40, "overrides": 40, "item": 14},
        ),
        Sheet(
            name="未提及",
            headers=["item_key", "item", "action"],
            rows=[[row["item_key"], row["item"], row["action"]] for row in _missing_rows(result)],
            widths={"action": 40},
        ),
        Sheet(
            name="冲突明细",
            headers=["item_key", "item", "unit_bucket", "kind", "candidate_value", "file", "location", "quote"],
            rows=[
                [
                    row["item_key"],
                    row["item"],
                    row["unit_bucket"],
                    row["kind"],
                    row["candidate_value"],
                    row["file"],
                    row["location"],
                    row["quote"],
                ]
                for row in _conflict_rows(result)
            ],
            widths={"quote": 50, "unit_bucket": 24, "location": 22},
        ),
        Sheet(
            name="出处总表",
            headers=["item_key", "item", "value", "status", "file", "location", "quote", "source_type"],
            rows=[
                [
                    row["item_key"],
                    row["item"],
                    row["value"],
                    row["status"],
                    row["file"],
                    row["location"],
                    row["quote"],
                    row["source_type"],
                ]
                for row in _sources_rows(result)
            ],
            widths={"quote": 50, "location": 22},
        ),
    ]
    write_workbook(path, sheets)
    return path


def export_all(result: MergeResult, out_dir: str | Path, *, stem: str = "requirements") -> ExportPaths:
    """Write JSON, XLSX and CSV for ``result`` into ``out_dir`` (one source of truth).

    Args:
        result: the merge result of one order.
        out_dir: destination directory (created when missing).
        stem: file stem; ``requirements`` -> ``requirements.{json,xlsx,csv}``.

    Returns:
        :class:`ExportPaths` with the three written paths.
    """
    folder = Path(out_dir)
    folder.mkdir(parents=True, exist_ok=True)
    json_path = write_json(result, folder / f"{stem}.json")
    xlsx_path = write_xlsx(result, folder / f"{stem}.xlsx")
    csv_path = write_csv(result, folder / f"{stem}.csv")
    return ExportPaths(out_dir=folder, json_path=json_path, xlsx_path=xlsx_path, csv_path=csv_path)


def read_csv_rows(path: str | Path) -> List[Dict[str, str]]:
    """Read back a CSV produced by :func:`write_csv` (BOM-tolerant)."""
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def iter_csv_columns() -> Iterable[str]:  # pragma: no cover - convenience
    """Yield the CSV column names."""
    yield from COLUMNS
