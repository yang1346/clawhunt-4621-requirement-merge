"""Acceptance criterion #6 — a browser-openable page with the original excerpt per row.

"生成浏览器可打开的对照页，每条要求旁边有原文摘录或截图。"  This delivery uses the
**excerpt** (never a screenshot: the pipeline reads, renders and ships no images).

Verification node: ``tests/test_criteria_06.py::test_criteria_06_browser_page_with_excerpts``
"""

from __future__ import annotations

from html import escape
from pathlib import Path
from typing import Any, List

import pytest

from pcb_requirement_merge import load_bundle, merge_requirements, render_compare_page
from pcb_requirement_merge.render import external_references

PROJECT = Path(__file__).resolve().parents[1]


def test_criteria_06_browser_page_with_excerpts(tmp_path: Path) -> None:
    """The generated page opens offline, is self-contained, and shows every excerpt."""
    bundle = load_bundle(PROJECT / "fixtures" / "orders" / "ord01.json")
    result = merge_requirements(bundle)
    target = tmp_path / "compare.html"
    render_compare_page(result, target)

    html = target.read_text(encoding="utf-8")
    assert html.lstrip().startswith("<!DOCTYPE html>")
    assert '<meta charset="utf-8">' in html
    assert not external_references(html), f"页面含外部引用：{external_references(html)[:5]}"
    assert "<img" not in html.lower() and "<script" not in html.lower()

    # every requirement row and each of its excerpts is on the page
    for row in result.requirements:
        assert f'data-item-key="{row.item_key}"' in html
        for source in row.sources:
            assert escape(source.quote) in html, f"缺少原文摘录：{source.quote!r}"
            assert escape(source.location) in html

    # conflicts are highlighted and expandable to their candidates
    for conflict in result.conflicts:
        assert 'data-conflict="true"' in html
        for candidate in conflict.candidates:
            assert escape(candidate.value) in html
    assert "tr.req.conflict" in html, "冲突行必须有高亮样式"


def test_criteria_06_no_image_files_are_shipped() -> None:
    """Evidence is text only: the delivery tree ships no image / video files."""
    project = PROJECT
    forbidden = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".svg", ".mp4", ".avi", ".pdf"}
    offenders: List[str] = []
    for directory in (project / "solution", project / "fixtures", project / "docs"):
        for path in directory.rglob("*"):
            if path.is_file() and path.suffix.lower() in forbidden and "__pycache__" not in path.parts:
                offenders.append(str(path.relative_to(project)))
    assert not offenders, f"交付树不应含图像/PDF 文件：{offenders[:5]}"
