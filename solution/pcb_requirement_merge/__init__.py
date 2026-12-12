"""pcb_requirement_merge — merge scattered PCB order requirements and check conflicts.

The tool consumes the *already extracted* requirement items of one order (from
drawings, PDFs, handwriting annotations and e-mails — extraction itself is out of
scope for ticket 4621) and produces a traceable ``订单要求清单``:

* every requirement value carries **all** its sources (file + location + quote);
* entries that point at the same requirement item from the same unit bucket but
  disagree are reported as ``needs_review`` conflicts with every candidate — the
  tool never silently picks one;
* an explicit in-mail override (``supersedes`` / ``以本邮件为准``) collapses the
  bucket to a single value and records what it overrode;
* requirement items that no source mentions are listed in ``missing[]``.

Public API (stable, imported by the tests and by the CLI)::

    load_bundle(path)            -> Bundle            (pydantic v2 validation)
    canonical_value(key, raw)    -> Canonical | None  (integer micro-units)
    merge_requirements(bundle)   -> MergeResult
    export_all(result, out_dir)  -> ExportPaths      (json + xlsx + csv, one source)
    render_compare_page(result, path)                 (self-contained HTML)
    score(requirements, gold)    -> ScoreReport       (portable to a foreign corpus)
"""

from __future__ import annotations

from .export import ExportPaths, export_all
from .items import REQUIRED_ITEM_KEYS, REQUIREMENT_ITEMS, ItemSpec, item_spec
from .loader import Bundle, LoadError, load_bundle, load_bundles
from .merge import MergeResult, merge_many, merge_requirements
from .models import (
    Candidate,
    Conflict,
    InvalidRequirement,
    MergedRequirement,
    MissingItem,
    Requirement,
    Sources,
    Source,
)
from .render import render_compare_page
from .score import ScoreReport, load_gold, score
from .units import Canonical, canonical_value

__version__ = "1.0.0"

__all__ = [
    "Bundle",
    "Candidate",
    "Canonical",
    "Conflict",
    "ExportPaths",
    "InvalidRequirement",
    "ItemSpec",
    "LoadError",
    "MergeResult",
    "MergedRequirement",
    "MissingItem",
    "REQUIRED_ITEM_KEYS",
    "REQUIREMENT_ITEMS",
    "Requirement",
    "ScoreReport",
    "Source",
    "Sources",
    "canonical_value",
    "export_all",
    "item_spec",
    "load_bundle",
    "load_bundles",
    "load_gold",
    "merge_many",
    "merge_requirements",
    "render_compare_page",
    "score",
]
