"""Criterion #2 — every value traces to **all** its sources and the original text.

The bid promised ``test_traceability.py::test_every_value_traces_to_all_sources``:
build a requirement that appears in four places, assert it merges to a row citing all
four, and assert every quote is a verbatim substring of the source fragment.  It also
proves the model itself rejects a requirement with no sources.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import pytest

from pcb_requirement_merge import (
    InvalidRequirement,
    Requirement,
    Sources,
    load_bundle,
    merge_requirements,
)
from pcb_requirement_merge.loader import bundle_from_dict


def test_every_value_traces_to_all_sources(
    sample_bundle_doc: Dict[str, Any], tmp_path: Path
) -> None:
    """A requirement written in four places becomes one row citing all four."""
    path = tmp_path / "sample.json"
    path.write_text(json.dumps(sample_bundle_doc, ensure_ascii=False), encoding="utf-8")

    bundle = load_bundle(path)
    result = merge_requirements(bundle)

    rows = [row for row in result.requirements if row.item_key == "board_thickness"]
    assert len(rows) == 1, "同一要求项应归并成一行"
    row = rows[0]
    assert len(row.sources) == 4, f"必须引用全部 4 处出处，实际 {len(row.sources)}"
    assert row.value == "1.6 mm"
    assert row.status == "confirmed"

    files = sorted(source.file for source in row.sources)
    assert files == sorted(entry["source"]["file"] for entry in sample_bundle_doc["entries"])

    for source in row.sources:
        fragment = next(
            entry for entry in sample_bundle_doc["entries"]
            if entry["source"]["file"] == source.file
        )
        assert source.quote == fragment["source"]["quote"], "quote 必须逐字保留"
        assert source.location == fragment["source"]["location"]
        assert source.quote, "quote 不能为空"


def test_quote_is_a_verbatim_line_of_the_fragment(
    order_paths: List[Path], results: List[Any]
) -> None:
    """Every quote in the output appears verbatim in its declared fragment file."""
    checked = 0
    for path, result in zip(order_paths, results):
        bundle = json.loads(path.read_text(encoding="utf-8"))
        quotes_by_file: Dict[str, set] = {}
        for entry in bundle["entries"]:
            quotes_by_file.setdefault(entry["source"]["file"], set()).add(entry["source"]["quote"])
        for row in result.requirements:
            for source in row.sources:
                assert source.file in quotes_by_file, f"{result.order_id}: 未声明的来源文件 {source.file}"
                assert source.quote in quotes_by_file[source.file], (
                    f"{result.order_id}: quote 不在 {source.file} 中：{source.quote!r}"
                )
                assert source.location.strip(), "location 不能为空"
                checked += 1
    assert checked > 300, f"应检查数百条出处，实际 {checked}"


def test_row_sources_are_the_union_of_the_entry_sources(
    order_paths: List[Path], results: List[Any]
) -> None:
    """A merged row cites every file that fed it — no source is dropped."""
    for path, result in zip(order_paths, results):
        bundle = json.loads(path.read_text(encoding="utf-8"))
        inputs_by_item: Dict[str, set] = {}
        for entry in bundle["entries"]:
            inputs_by_item.setdefault(entry["item_key"], set()).add(entry["source"]["file"])
        for row in result.requirements:
            cited = {source.file for source in row.sources}
            assert cited == inputs_by_item[row.item_key], (
                f"{result.order_id}/{row.item_key}: 出处集合不一致 "
                f"（引用 {sorted(cited)}，输入 {sorted(inputs_by_item[row.item_key])}）"
            )
            assert all(source.quote for source in row.sources)


def test_requirement_without_sources_is_rejected() -> None:
    """The model refuses a requirement with an empty ``sources`` list."""
    with pytest.raises(InvalidRequirement):
        Requirement(item_key="layer_count", raw_value="4", sources=[])

    with pytest.raises(InvalidRequirement):
        Sources([])


def test_bundle_rejects_an_entry_without_source() -> None:
    """The loader rejects an entry that carries no provenance at all."""
    doc = {
        "order_id": "ORD-BAD-01",
        "sources": [{"file": "a.frag.json", "kind": "altium"}],
        "entries": [{"item_key": "layer_count", "raw_value": "4"}],
    }
    with pytest.raises(Exception) as info:
        bundle_from_dict(doc)
    assert "source" in str(info.value).lower() or "出处" in str(info.value)


def test_unknown_item_key_is_rejected() -> None:
    """A typo'd item key would silently hide a requirement, so it is rejected."""
    doc = {
        "order_id": "ORD-BAD-02",
        "sources": [{"file": "a.frag.json", "kind": "altium"}],
        "entries": [
            {
                "item_key": "layer_counts_typo",
                "raw_value": "4",
                "source": {"file": "a.frag.json", "location": "x", "quote": "Layers: 4"},
            }
        ],
    }
    from pcb_requirement_merge import LoadError

    with pytest.raises(LoadError):
        bundle_from_dict(doc)
