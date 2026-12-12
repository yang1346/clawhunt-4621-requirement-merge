"""Shared pytest fixtures for ticket #4621.

The suite runs against the **on-disk** corpus (``fixtures/orders/*.json`` and the
hand-written gold in ``fixtures/gold/orders/*.yaml``), not against in-memory
copies, so a broken fixture fails the tests instead of passing silently.

Note the import path: the package lives at ``solution/pcb_requirement_merge`` and is
imported **as a namespace path** (``solution/`` on ``sys.path``), which is exactly
how the buyer runs it from the delivered tree.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import pytest

PROJECT = Path(__file__).resolve().parents[1]
SOLUTION = PROJECT / "solution"
if str(SOLUTION) not in sys.path:
    sys.path.insert(0, str(SOLUTION))

from pcb_requirement_merge import (  # noqa: E402
    MergeResult,
    load_bundle,
    load_gold,
    merge_requirements,
)

ORDERS_DIR = PROJECT / "fixtures" / "orders"
GOLD_DIR = PROJECT / "fixtures" / "gold" / "orders"
MANIFEST = ORDERS_DIR / "manifest.json"


@pytest.fixture(scope="session")
def project_root() -> Path:
    """Absolute path of the project root (``Projects/4621``)."""
    return PROJECT


@pytest.fixture(scope="session")
def solution_root() -> Path:
    """Absolute path of the deliverable ``solution/`` directory."""
    return SOLUTION


@pytest.fixture(scope="session")
def orders_dir() -> Path:
    """The generated 20-order corpus directory."""
    return ORDERS_DIR


@pytest.fixture(scope="session")
def gold_dir() -> Path:
    """The hand-written gold directory."""
    return GOLD_DIR


@pytest.fixture(scope="session")
def planted_manifest() -> Dict[str, Any]:
    """The generator's record of what it planted (not the gold answer)."""
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def order_paths() -> List[Path]:
    """Every bundle file, sorted."""
    return sorted(ORDERS_DIR.glob("ord*.json"))


@pytest.fixture(scope="session")
def bundles(order_paths: List[Path]) -> List[Any]:
    """Every bundle, validated by the loader."""
    return [load_bundle(path) for path in order_paths]


@pytest.fixture(scope="session")
def results(bundles: List[Any]) -> List[MergeResult]:
    """The merge result of every order, in file order."""
    return [merge_requirements(bundle) for bundle in bundles]


@pytest.fixture(scope="session")
def gold_documents() -> List[Dict[str, Any]]:
    """Every hand-written gold document, keyed order matches ``results`` order."""
    return [load_gold(path) for path in sorted(GOLD_DIR.glob("*.yaml"))]


@pytest.fixture(scope="session")
def predictions(results: List[MergeResult]) -> List[Dict[str, Any]]:
    """The JSON form of every merge result (what the CLI writes)."""
    return [result.as_dict() for result in results]


@pytest.fixture()
def sample_bundle_doc() -> Dict[str, Any]:
    """A small four-source bundle used by the traceability / model tests."""
    return {
        "order_id": "ORD-SAMPLE-01",
        "customer": "Acme Circuits",
        "sources": [
            {"file": "s_altium.frag.json", "kind": "altium"},
            {"file": "s_pdf.frag.json", "kind": "pdf"},
            {"file": "s_email.frag.json", "kind": "email"},
            {"file": "s_hand.frag.json", "kind": "handwritten"},
        ],
        "entries": [
            {
                "item_key": "board_thickness",
                "raw_value": "1.6mm",
                "source": {
                    "file": "s_altium.frag.json",
                    "location": "Board Options",
                    "quote": "Thickness 1.6mm",
                    "source_type": "altium",
                },
            },
            {
                "item_key": "board_thickness",
                "raw_value": "1.60 mm",
                "source": {
                    "file": "s_pdf.frag.json",
                    "location": "p3 · 技术要求表 第2行",
                    "quote": "板厚：1.60 mm",
                    "source_type": "pdf",
                },
            },
            {
                "item_key": "board_thickness",
                "raw_value": "1.6",
                "source": {
                    "file": "s_email.frag.json",
                    "location": "第1封 第2段",
                    "quote": "板厚 1.6 就可以",
                    "source_type": "email",
                },
            },
            {
                "item_key": "board_thickness",
                "raw_value": "1.6毫米",
                "source": {
                    "file": "s_hand.frag.json",
                    "location": "DWG R12 · 手写批注",
                    "quote": "板厚1.6毫米（手写）",
                    "source_type": "handwritten",
                    "coordinates": "X=12.5mm,Y=30.0mm",
                },
            },
        ],
    }
