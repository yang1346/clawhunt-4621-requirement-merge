"""Criterion #6 — a self-contained comparison page showing the original excerpts.

The bid promised
``test_compare_page.py::test_page_is_self_contained_and_shows_excerpts``: assert the
page has no external URL / ``<img src>`` / ``<link>`` / CSS ``url()`` and every
requirement's quote appears in it, with conflict rows marked by ``data-conflict``.

The page is rendered **from the fixtures at test time** into ``tmp_path`` — a stale
checked-in HTML file could never satisfy this test.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, List

import pytest

from pcb_requirement_merge import merge_requirements, render_compare_page
from pcb_requirement_merge.render import external_references


@pytest.fixture(scope="module")
def page(tmp_path_factory: pytest.TempPathFactory) -> tuple[str, Path]:
    """Render the comparison page for order #1 from the shipped fixture."""
    project = Path(__file__).resolve().parents[1]
    from pcb_requirement_merge import load_bundle

    bundle = load_bundle(project / "fixtures" / "orders" / "ord01.json")
    result = merge_requirements(bundle)
    out = tmp_path_factory.mktemp("page") / "compare.html"
    render_compare_page(result, out)
    return out.read_text(encoding="utf-8"), out


def test_page_is_self_contained_and_shows_excerpts(page: tuple[str, Path]) -> None:
    """No external references; every quote is on the page."""
    html, path = page
    assert path.is_file()

    leaks = external_references(html)
    assert not leaks, f"对照页含外部引用：{leaks[:5]}"
    assert "http://" not in html
    assert "https://" not in html
    assert "<img" not in html.lower()
    assert "<script" not in html.lower()
    assert "<link" not in html.lower()

    # styles are inline only
    assert "<style>" in html
    assert 'rel="stylesheet"' not in html


def test_every_excerpt_appears_in_the_page(page: tuple[str, Path]) -> None:
    """Every source quote of every row appears verbatim in the page text."""
    from pcb_requirement_merge import load_bundle
    from html import escape

    project = Path(__file__).resolve().parents[1]
    html, _ = page
    result = merge_requirements(load_bundle(project / "fixtures" / "orders" / "ord01.json"))

    checked = 0
    for row in result.requirements:
        for source in row.sources:
            assert escape(source.quote) in html, f"原文摘录未出现在对照页：{source.quote!r}"
            assert escape(source.file) in html
            checked += 1
    assert checked >= 10
    for item in result.missing:
        assert escape(item.item_key) in html


def test_conflict_rows_are_marked(page: tuple[str, Path]) -> None:
    """Conflict rows carry ``data-conflict="true"`` and show all candidates."""
    from html import escape

    from pcb_requirement_merge import load_bundle

    project = Path(__file__).resolve().parents[1]
    html, _ = page
    result = merge_requirements(load_bundle(project / "fixtures" / "orders" / "ord01.json"))

    assert 'data-conflict="true"' in html
    for conflict in result.conflicts:
        assert f'data-item-key="{escape(conflict.item_key)}"' in html
        for candidate in conflict.candidates:
            assert f'data-candidate="{escape(candidate.value)}"' in html


def test_page_shows_the_counts(page: tuple[str, Path]) -> None:
    """The header cards report the same numbers as the merge result."""
    from pcb_requirement_merge import load_bundle

    project = Path(__file__).resolve().parents[1]
    html, _ = page
    result = merge_requirements(load_bundle(project / "fixtures" / "orders" / "ord01.json"))
    summary = result.summary
    assert f'<div class="v">{summary.requirement_count}</div>' in html
    assert f'<div class="v">{summary.conflict_count}</div>' in html
    assert f'<div class="v">{summary.missing_count}</div>' in html
    assert result.order_id in html


def test_page_renders_for_every_order(results: List[Any], tmp_path: Path) -> None:
    """All 20 orders render a clean, self-contained page."""
    for result in results:
        target = tmp_path / f"{result.order_id}.html"
        render_compare_page(result, target)
        html = target.read_text(encoding="utf-8")
        assert not external_references(html), f"{result.order_id} 页面含外部引用"
        assert html.startswith("<!DOCTYPE html>")
        for row in result.requirements:
            assert f'data-item-key="{row.item_key}"' in html


def test_excerpts_with_special_characters_are_escaped(tmp_path: Path) -> None:
    """An excerpt containing ``<`` / ``&`` cannot break the page."""
    from pcb_requirement_merge.loader import bundle_from_dict

    doc = {
        "order_id": "ORD-ESC-01",
        "customer": "Acme Circuits",
        "sources": [{"file": "a.frag.json", "kind": "pdf"}],
        "entries": [
            {"item_key": "layer_count", "raw_value": "4L",
             "source": {"file": "a.frag.json", "location": "p3", "quote": "Layers <4> & 4L"}},
        ],
    }
    result = merge_requirements(bundle_from_dict(doc))
    target = tmp_path / "esc.html"
    render_compare_page(result, target)
    html = target.read_text(encoding="utf-8")
    assert "Layers &lt;4&gt; &amp; 4L" in html
    assert "Layers <4>" not in html
