"""Criterion #1 / #7 — one command really produces every artefact.

The bid promised ``test_cli.py::test_one_command_produces_all_artifacts``: run the CLI
once and assert that ``requirements.json`` / ``.xlsx`` / ``.csv`` / ``compare.html``
all exist and are non-empty.  The artefacts are produced **by the delivery code from
the shipped fixtures** in a temporary directory — nothing is checked in as a stale
pre-generated file.
"""

from __future__ import annotations

import json
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest

from pcb_requirement_merge.xlsxwrite import read_workbook_rows

PROJECT = Path(__file__).resolve().parents[1]
SOLUTION = PROJECT / "solution"
CLI = SOLUTION / "pcb_requirement_merge" / "cli.py"


def _run_cli(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run the CLI as a subprocess with the delivered package importable."""
    env = {
        "PYTHONPATH": str(SOLUTION),
        "PYTHONIOENCODING": "utf-8",
        "PATH": "",
    }
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
    )


def test_one_command_produces_all_artifacts(tmp_path: Path, order_paths: list[Path]) -> None:
    """One ``merge`` invocation writes JSON, XLSX, CSV and the HTML page."""
    bundle = order_paths[0]
    out = tmp_path / "out"
    proc = _run_cli(["merge", "--in", str(bundle), "--out", str(out)], cwd=tmp_path)
    assert proc.returncode == 0, proc.stderr

    for name, minimum in (
        ("requirements.json", 200),
        ("requirements.xlsx", 1000),
        ("requirements.csv", 100),
        ("compare.html", 1000),
        ("summary.md", 50),
    ):
        target = out / name
        assert target.is_file(), f"缺少产物 {name}"
        size = target.stat().st_size
        assert size >= minimum, f"{name} 太小（{size} 字节），疑似空文件"

    printed = json.loads(proc.stdout.strip().splitlines()[-1])
    assert printed["ok"] is True
    assert printed["requirements"] >= 6


def test_json_output_follows_the_contract(tmp_path: Path, order_paths: list[Path]) -> None:
    """The JSON shape is the ticket's output contract, row by row."""
    out = tmp_path / "out"
    proc = _run_cli(["merge", "--in", str(order_paths[0]), "--out", str(out)], cwd=tmp_path)
    assert proc.returncode == 0, proc.stderr

    payload = json.loads((out / "requirements.json").read_text(encoding="utf-8"))
    for field in ("order_id", "customer", "requirements", "missing", "conflicts"):
        assert field in payload, f"缺少字段 {field}"
    for row in payload["requirements"]:
        for field in ("item", "value", "status", "sources", "conflict"):
            assert field in row, f"要求行缺少字段 {field}"
        assert row["status"] in ("confirmed", "needs_review")
        assert row["sources"], "每一行都必须有出处"


def test_xlsx_is_a_readable_workbook(tmp_path: Path, order_paths: list[Path]) -> None:
    """The Excel export is a real OOXML archive with the expected sheets."""
    out = tmp_path / "out"
    proc = _run_cli(["merge", "--in", str(order_paths[0]), "--out", str(out)], cwd=tmp_path)
    assert proc.returncode == 0, proc.stderr

    workbook = out / "requirements.xlsx"
    with zipfile.ZipFile(workbook) as archive:
        names = set(archive.namelist())
        assert "xl/workbook.xml" in names
        assert "[Content_Types].xml" in names
        # every XML part must parse (a corrupt workbook would not)
        for name in names:
            if name.endswith(".xml") or name.endswith(".rels"):
                ET.fromstring(archive.read(name))

    sheets = read_workbook_rows(workbook)
    assert "要求清单" in sheets and "未提及" in sheets and "冲突明细" in sheets
    header, first = sheets["要求清单"][0], sheets["要求清单"][1]
    assert "item" in header and "sources" in header
    assert len(first) == len(header)


def test_csv_is_utf8_bom_and_matches_json_rows(tmp_path: Path, order_paths: list[Path]) -> None:
    """The CSV opens in Excel (BOM) and lists exactly the JSON rows."""
    from pcb_requirement_merge.export import read_csv_rows

    out = tmp_path / "out"
    proc = _run_cli(["merge", "--in", str(order_paths[0]), "--out", str(out)], cwd=tmp_path)
    assert proc.returncode == 0, proc.stderr

    raw = (out / "requirements.csv").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf"), "CSV 必须是 UTF-8 with BOM，否则 Excel 中文乱码"

    rows = read_csv_rows(out / "requirements.csv")
    payload = json.loads((out / "requirements.json").read_text(encoding="utf-8"))
    assert len(rows) == len(payload["requirements"])
    assert [row["item_key"] for row in rows] == [row["item_key"] for row in payload["requirements"]]


def test_cli_reports_a_clear_error_for_bad_input(tmp_path: Path) -> None:
    """A broken bundle exits non-zero with a readable message (no traceback)."""
    bad = tmp_path / "bad.json"
    bad.write_text('{"order_id": "X"}', encoding="utf-8")
    proc = _run_cli(["merge", "--in", str(bad), "--out", str(tmp_path / "out")], cwd=tmp_path)
    assert proc.returncode == 1
    assert "输入错误" in proc.stderr
    assert "Traceback" not in proc.stderr


def test_directory_mode_merges_every_order(tmp_path: Path, orders_dir: Path) -> None:
    """Pointing ``--in`` at a directory merges every bundle in it."""
    out = tmp_path / "corpus"
    proc = _run_cli(["merge", "--in", str(orders_dir), "--out", str(out)], cwd=tmp_path)
    assert proc.returncode == 0, proc.stderr
    summary = json.loads(proc.stdout.strip().splitlines()[-1])
    assert summary["orders"] >= 20
    corpus = json.loads((out / "corpus.json").read_text(encoding="utf-8"))
    assert len(corpus["orders"]) == summary["orders"]
