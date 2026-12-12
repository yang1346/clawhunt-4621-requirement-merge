"""Seeded generator for the 20-order mock corpus (``fixtures/orders/*.json``).

Ticket #4621 requires a test set of **at least 20 mock orders, each with requirements
scattered across 3+ places, at least 10 carrying pre-planted conflicts or omissions,
with the standard answers attached** (criterion #3).

This module makes that corpus reproducible: every order is produced from a fixed
seed, so ``python tools/make_orders.py`` regenerates the exact same bytes on any
machine.  Each order arrives as **five** source fragments standing in for the real
extraction pipeline of tickets 1–3 (Altium / CAD / PDF / e-mail / handwriting
annotation); each fragment contributes its own entries with file + location + quote.

Planted defects — the five kinds the ticket names, plus the explicit-override case
that must *not* be treated as a conflict:

===================  ==========================================================================
``repeated``         the same requirement written differently in several places (unit /
                     language / abbreviation) **and** one of them disagrees numerically
``handwritten``      a handwriting annotation that overwrites a printed value without
                     any "以…为准" wording → still a conflict, a human must decide
``email``            an e-mail that contradicts the drawing → conflict
``contradiction``    two sources state different values for the same item → conflict
``unspecified``      an item absent everywhere → must land in ``missing[]``
``override``         an e-mail that *does* say 「以本邮件为准」 → collapses to one value
                     and records the overridden spelling (never a conflict)
===================  ==========================================================================

Design rule: this generator **never writes the gold answer file**.  Gold YAML under
``fixtures/gold/orders/`` is hand-written (checked into the repo); the generator only
emits the input bundles plus a machine-readable ``manifest.json`` of *what it planted*,
which the corpus test cross-checks against the gold so the two cannot drift.

Usage::

    python tools/make_orders.py --out fixtures/orders --manifest fixtures/orders/manifest.json
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

# --------------------------------------------------------------------------- #
# Data pools (all fictional: Acme Circuits / Northwind PCB and made-up files)
# --------------------------------------------------------------------------- #
CUSTOMERS = ("Acme Circuits", "Northwind PCB", "Acme Circuits", "Northwind PCB")

#: Printed board values used as the "baseline" for the non-conflicted orders.
BASELINES: Dict[str, Tuple[str, str]] = {
    # item_key -> (raw value as the drawing writes it, display form expected after merge)
    "layer_count": ("4L", "4 层"),
    "board_thickness": ("1.6mm", "1.6 mm"),
    "copper_thickness": ("1oz", "1 oz"),
    "material": ("FR-4", "FR-4 环氧玻纤"),
    "surface_finish": ("HASL", "喷锡（有铅）"),
    "solder_mask_color": ("绿色", "绿色"),
    "silk_color": ("白色", "白色"),
    "impedance": ("50Ω", "50 Ω"),
    "tolerance": ("±0.1mm", "±0.1 mm"),
}

#: Alternative spellings of the *same* value (used for the "repeated" baseline noise).
#: Every entry here must canonicalise to exactly the same integer micro-units as the
#: baseline — e.g. 1 oz is 34.5 µm, so ``34.5um`` is an equivalent spelling and
#: ``35um`` is **not** (a half-micron difference is a real difference, and the merge
#: engine is expected to flag it rather than round it away).
SAME_VALUE_WRITINGS: Dict[str, Tuple[str, ...]] = {
    "layer_count": ("4L", "4 层", "Layers: 4", "4layer"),
    "board_thickness": ("1.6mm", "1.60 mm", "板厚1.6毫米", "1.6"),
    "copper_thickness": ("1oz", "1 OZ", "34.5um", "34.5 µm"),
    "material": ("FR-4", "FR4", "环氧玻纤FR4", "fr-4"),
    "surface_finish": ("HASL", "喷锡", "有铅喷锡", "halt"),
    "solder_mask_color": ("绿色", "绿", "green", "绿色阻焊"),
    "silk_color": ("白色", "白", "white", "白色字符"),
    "impedance": ("50Ω", "50 ohm", "50欧姆", "50"),
    "tolerance": ("±0.1mm", "±0.10 mm", "+/-0.1", "+-0.1mm"),
}

#: Alternative values for an item that **disagree** with the baseline (conflicts).
CONFLICT_WRITINGS: Dict[str, Tuple[str, str, str]] = {
    "layer_count": ("6L", "6 层", "6"),
    "board_thickness": ("2.0mm", "2 mm", "板厚2毫米"),
    "copper_thickness": ("2oz", "2 OZ", "69um"),
    "material": ("FR-4 Tg170", "高Tg170", "FR4 Tg170"),
    "surface_finish": ("ENIG", "沉金", "化学沉金"),
    "solder_mask_color": ("黑色", "黑", "black"),
    "silk_color": ("黑色", "黑", "black"),
    "impedance": ("100Ω", "100 ohm", "100欧"),
    "tolerance": ("±0.15mm", "±0.15 mm", "+/-0.15"),
}

#: Optional non-required items that appear in some orders (never in ``missing[]``).
OPTIONAL_ITEMS: Dict[str, Tuple[str, str]] = {
    "acceptance_standard": ("IPC-A-600 Class 2", "IPC-A-600 Class 2"),
    "special_process": ("沉头孔加工", "沉头孔加工"),
}

#: The five conflict/omission seed sets.  Each tuple is ``(item_key, kind)``.
SEED_SETS: Tuple[Tuple[Tuple[str, str], ...], ...] = (
    (("surface_finish", "email"), ("board_thickness", "handwritten"), ("layer_count", "repeated")),
    (("board_thickness", "contradiction"), ("solder_mask_color", "handwritten"), ("copper_thickness", "repeated")),
    (("copper_thickness", "email"), ("impedance", "contradiction"), ("material", "repeated")),
    (("layer_count", "email"), ("silk_color", "handwritten"), ("tolerance", "contradiction")),
    (("material", "contradiction"), ("surface_finish", "repeated"), ("impedance", "handwritten")),
    (("silk_color", "email"), ("board_thickness", "repeated"), ("solder_mask_color", "contradiction")),
    (("tolerance", "email"), ("layer_count", "handwritten"), ("copper_thickness", "contradiction")),
)

#: Orders that get an explicit-override (NOT a conflict) plus how many overrides.
OVERRIDE_ORDERS: Dict[int, int] = {1: 1, 2: 2, 3: 1, 5: 1, 6: 2, 7: 1}

#: Every order receives a different number of omissions from 0..2 (planted defects).
#: ``omissions`` are drawn from this pool, never from an item already conflicting.
OMISSION_POOL: Tuple[str, ...] = (
    "silk_color",
    "impedance",
    "tolerance",
    "material",
    "solder_mask_color",
    "copper_thickness",
    "board_thickness",
)

#: Order numbers (1-based) that must carry planted conflicts or omissions.
EXPECTED_DEFECT_ORDERS = tuple(range(1, 21))


@dataclass
class Planted:
    """What the generator planted in one order (machine-readable, not the gold)."""

    order_id: str
    sources: List[str] = field(default_factory=list)
    entry_count: int = 0
    conflicts: List[Dict[str, str]] = field(default_factory=list)
    omissions: List[str] = field(default_factory=list)
    overrides: List[Dict[str, str]] = field(default_factory=list)

    @property
    def defect_count(self) -> int:
        """Conflicts plus omissions (what criterion #3 counts)."""
        return len(self.conflicts) + len(self.omissions)

    def as_dict(self) -> Dict[str, Any]:
        """JSON form."""
        return {
            "order_id": self.order_id,
            "sources": list(self.sources),
            "source_count": len(self.sources),
            "entry_count": self.entry_count,
            "conflicts": list(self.conflicts),
            "omissions": list(self.omissions),
            "overrides": list(self.overrides),
            "conflict_count": len(self.conflicts),
            "omission_count": len(self.omissions),
            "defect_count": self.defect_count,
        }


# --------------------------------------------------------------------------- #
# Fragment builders — one function per source type
# --------------------------------------------------------------------------- #
def _altium(order_no: int, entries: List[Dict[str, Any]]) -> str:
    """File name of the Altium extract for order ``order_no``."""
    return f"ord{order_no:02d}_altium.frag.json"


def _cad(order_no: int) -> str:
    """File name of the CAD drawing extract."""
    return f"ord{order_no:02d}_cad.frag.json"


def _pdf(order_no: int) -> str:
    """File name of the PDF extract."""
    return f"ord{order_no:02d}_pdf.frag.json"


def _email(order_no: int) -> str:
    """File name of the e-mail extract."""
    return f"ord{order_no:02d}_email.frag.json"


def _hand(order_no: int) -> str:
    """File name of the handwriting extract."""
    return f"ord{order_no:02d}_handwriting.frag.json"


def _entry(
    item_key: str,
    raw_value: str,
    file_name: str,
    location: str,
    quote: str,
    source_type: str,
    coordinates: Optional[str] = None,
    **extra: Any,
) -> Dict[str, Any]:
    """Build one bundle entry with its provenance block."""
    source: Dict[str, Any] = {
        "file": file_name,
        "location": location,
        "quote": quote,
        "source_type": source_type,
    }
    if coordinates:
        source["coordinates"] = coordinates
    entry: Dict[str, Any] = {"item_key": item_key, "raw_value": raw_value, "source": source}
    entry.update(extra)
    return entry


#: Quote templates per source type.  ``{label}`` / ``{value}`` are filled in.
_QUOTE_TEMPLATES: Dict[str, Tuple[str, str]] = {
    # source_type -> (location template, quote template)
    "altium": ("Board Options / Layer Stack Manager", "{label}: {value}"),
    "cad": ("DWG R12 · 尺寸标注栏", "{label}={value}（图纸标注）"),
    "pdf": ("p3 · 技术要求表 第3行", "{label}：{value}"),
    "email": ("第{n}封 第{p}段", "另外{label}{value}，麻烦确认"),
    "handwritten": ("DWG R12 · 手写批注（右下角）", "{label} 改为 {value}（手写）"),
}

_LABELS_ZH: Dict[str, str] = {
    "layer_count": "层数",
    "board_thickness": "板厚",
    "copper_thickness": "铜厚",
    "material": "板材",
    "surface_finish": "表面处理",
    "solder_mask_color": "阻焊颜色",
    "silk_color": "字符颜色",
    "impedance": "阻抗",
    "tolerance": "公差",
    "acceptance_standard": "验收标准",
    "special_process": "特殊工艺",
}


def _make_entry(item_key: str, raw_value: str, file_name: str, source_type: str, rng: random.Random, **extra: Any) -> Dict[str, Any]:
    """Compose a plausible location + quote for ``item_key`` / ``raw_value``."""
    location_tpl, quote_tpl = _QUOTE_TEMPLATES[source_type]
    label = _LABELS_ZH[item_key]
    location = location_tpl.format(n=rng.randint(1, 3), p=rng.randint(1, 4))
    quote = quote_tpl.format(label=label, value=raw_value)
    coords = f"X={rng.randint(2, 40)}.{rng.randint(0, 9)}mm,Y={rng.randint(2, 60)}.{rng.randint(0, 9)}mm" if source_type in ("cad", "handwritten") else None
    return _entry(item_key, raw_value, file_name, location, quote, source_type, coords, **extra)


def _pick(items: Sequence[str], rng: random.Random) -> Optional[str]:
    """Pick one element, or None when the sequence is empty."""
    return rng.choice(list(items)) if items else None


# --------------------------------------------------------------------------- #
# One order
# --------------------------------------------------------------------------- #
def build_order(order_no: int) -> Tuple[Dict[str, Any], Planted]:
    """Generate bundle #``order_no`` (1-based) and the record of what was planted."""
    rng = random.Random(4621 * 1000 + order_no)
    order_id = f"ORD-4621-{order_no:02d}"
    customer = CUSTOMERS[(order_no - 1) % len(CUSTOMERS)]
    files = {
        "altium": _altium(order_no, []),
        "cad": _cad(order_no),
        "pdf": _pdf(order_no),
        "email": _email(order_no),
        "handwritten": _hand(order_no),
    }

    # --- decide this order's defect set -------------------------------------- #
    # Rule A: orders 1..7 each carry their own hard-coded seed set (all four conflict
    #         kinds appear, plus the explicit-override case).
    # Rule B: every later order carries at least one planted conflict, and every order
    #         not a multiple of 3 also carries 1–2 planted omissions.  So every one of
    #         the 20 orders carries a pre-planted defect (criterion #3 asks >= 10).
    conflict_set: List[Tuple[str, str]] = []
    if order_no <= len(SEED_SETS):
        conflict_set = list(SEED_SETS[order_no - 1])
    else:
        conflict_set = list(SEED_SETS[(order_no * 3) % len(SEED_SETS)][:1])
        if order_no % 2 == 0:
            conflict_set += list(SEED_SETS[(order_no * 5) % len(SEED_SETS)][1:2])
    conflicted_items = {item for item, _kind in conflict_set}

    omission_candidates = [item for item in OMISSION_POOL if item not in conflicted_items]
    n_omissions = 0 if order_no % 3 == 0 else 1 + (order_no % 2)
    n_omissions = min(n_omissions, len(omission_candidates))
    omissions = sorted(rng.sample(omission_candidates, n_omissions)) if n_omissions else []

    overridden_items: List[str] = []
    n_overrides = OVERRIDE_ORDERS.get(order_no, 0)
    if n_overrides:
        # Override the item this order already mentions the most often (the repeat
        # sources change with the rng), so the override demonstrably collapses a
        # multi-mention requirement into one attributed value.
        pool = [item for item in ("board_thickness", "surface_finish", "copper_thickness", "material") if item not in conflicted_items and item not in omissions]
        overridden_items = sorted(rng.sample(pool, min(n_overrides, len(pool))))

    entries: List[Dict[str, Any]] = []
    planted = Planted(order_id=order_id)

    # --- baseline values: every item present on the drawing (Altium) ------- #
    present_items = [item for item in BASELINES if item not in omissions]
    for item_key in present_items:
        base_raw = BASELINES[item_key][0]
        entries.append(_make_entry(item_key, base_raw, files["altium"], "altium", rng))

    # --- CAD drawing repeats a few items in its own spelling ---------------- #
    cad_items = rng.sample(present_items, k=min(3, len(present_items)))
    for item_key in cad_items:
        if item_key in conflicted_items and _kind_of(conflict_set, item_key) == "contradiction":
            continue
        spelling = rng.choice(SAME_VALUE_WRITINGS[item_key])
        entries.append(_make_entry(item_key, spelling, files["cad"], "cad", rng))

    # --- PDF technical requirements table repeats more --------------------- #
    pdf_items = rng.sample(present_items, k=min(4, len(present_items)))
    for item_key in pdf_items:
        if item_key in conflicted_items:
            continue
        spelling = rng.choice(SAME_VALUE_WRITINGS[item_key])
        entries.append(_make_entry(item_key, spelling, files["pdf"], "pdf", rng))

    # --- planted conflicts -------------------------------------------------- #
    for item_key, kind in conflict_set:
        alt_raw, alt_display = CONFLICT_WRITINGS[item_key][0], None
        base_raw = BASELINES[item_key][0]
        if kind == "handwritten":
            # printed value stays, handwriting overwrites it without any authority
            raw = rng.choice(CONFLICT_WRITINGS[item_key])
            entries.append(_make_entry(item_key, base_raw, files["altium"], "altium", rng))
            entries.append(_make_entry(item_key, raw, files["handwritten"], "handwritten", rng))
        elif kind == "email":
            # drawing says one thing, the e-mail says another
            raw = rng.choice(CONFLICT_WRITINGS[item_key])
            entries.append(_make_entry(item_key, raw, files["email"], "email", rng))
        elif kind == "contradiction":
            # two independent documents disagree; keep the baseline entry from Altium
            raw = rng.choice(CONFLICT_WRITINGS[item_key])
            entries.append(_make_entry(item_key, raw, files["pdf"], "pdf", rng))
        elif kind == "repeated":
            # same item, several spellings, one of which disagrees numerically
            wrong = rng.choice(CONFLICT_WRITINGS[item_key])
            entries.append(_make_entry(item_key, rng.choice(SAME_VALUE_WRITINGS[item_key]), files["pdf"], "pdf", rng))
            entries.append(_make_entry(item_key, wrong, files["cad"], "cad", rng))
        else:  # pragma: no cover - the seed sets only use the four kinds above
            raise ValueError(f"unknown conflict kind {kind}")
        planted.conflicts.append({"item_key": item_key, "kind": kind})

    # --- explicit override (a mail that says 以本邮件为准) -------------------- #
    for item_key in overridden_items:
        old_raw = BASELINES[item_key][0]
        new_raw = rng.choice(CONFLICT_WRITINGS[item_key])
        # The overridden value must exist somewhere first (a drawing or the PDF), so
        # the override visibly replaces a real, already-recorded requirement.
        named_files = [entry for entry in entries if entry["item_key"] == item_key]
        if named_files:
            target_file = named_files[0]["source"]["file"]
            target_type = named_files[0]["source"]["source_type"]
        else:  # pragma: no cover - every baseline item is on the Altium extract
            target_file, target_type = files["altium"], "altium"
            entries.append(_make_entry(item_key, old_raw, target_file, target_type, rng))
        overrider = _make_entry(
            item_key,
            new_raw,
            files["email"],
            "email",
            rng,
            supersedes=[target_file],
            authority=True,
        )
        # the quote must itself carry the precedence phrase
        overrider["source"]["quote"] = f"{_LABELS_ZH[item_key]}改为{new_raw}，以本邮件为准"
        entries.append(overrider)
        planted.overrides.append({"item_key": item_key, "superseded": target_file, "value_raw": new_raw})

    # --- optional items present in roughly half of the orders -------------- #
    if order_no % 2 == 1:
        for item_key, (raw, _display) in OPTIONAL_ITEMS.items():
            if rng.random() < 0.6:
                entries.append(_make_entry(item_key, raw, files["altium"], "altium", rng))

    # --- one harmless e-mail repeat so every order has 3+ source kinds ------ #
    email_items = [item for item in present_items if item not in conflicted_items and item not in overridden_items]
    if email_items:
        item_key = rng.choice(email_items[:3]) if rng.random() < 0.5 else email_items[0]
        entries.append(_make_entry(item_key, rng.choice(SAME_VALUE_WRITINGS[item_key]), files["email"], "email", rng))

    # --- shuffle entry order per order (determinism preserved by rng seed) -- #
    rng.shuffle(entries)

    used_files = sorted({entry["source"]["file"] for entry in entries})
    bundle = {
        "order_id": order_id,
        "customer": customer,
        "sources": [{"file": name, "kind": _kind_of_file(name)} for name in used_files],
        "entries": entries,
    }
    planted.sources = used_files
    planted.entry_count = len(entries)
    planted.omissions = omissions
    return bundle, planted


def _kind_of(conflict_set: Sequence[Tuple[str, str]], item_key: str) -> str:
    """The planted kind of ``item_key`` (``""`` when it is not planted)."""
    for key, kind in conflict_set:
        if key == item_key:
            return kind
    return ""


def _kind_of_file(name: str) -> str:
    """Source kind from the fragment file name."""
    for kind in ("altium", "cad", "pdf", "email", "handwriting"):
        if f"_{kind}." in name:
            return "handwritten" if kind == "handwriting" else kind
    return "other"  # pragma: no cover - file names are generated


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def generate(out_dir: Path, manifest_path: Optional[Path] = None, orders: int = 20) -> Dict[str, Any]:
    """Write ``orders`` bundles plus the planted-defect manifest; return the manifest."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for stale in sorted(out_dir.glob("ord*.json")):
        stale.unlink()
    records: List[Dict[str, Any]] = []
    for order_no in range(1, orders + 1):
        bundle, planted = build_order(order_no)
        target = out_dir / f"ord{order_no:02d}.json"
        target.write_text(json.dumps(bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        records.append(planted.as_dict())
    manifest = {
        "schema": "pcb_requirement_merge.planted_corpus/1",
        "seed": 4621,
        "generator": "tools/make_orders.py",
        "orders": len(records),
        "total_conflicts": sum(record["conflict_count"] for record in records),
        "total_omissions": sum(record["omission_count"] for record in records),
        "total_overrides": sum(len(record["overrides"]) for record in records),
        "min_sources": min(record["source_count"] for record in records),
        "orders_with_defects": sum(1 for record in records if record["defect_count"] > 0),
        "kinds": sorted({conflict["kind"] for record in records for conflict in record["conflicts"]}),
        "per_order": records,
    }
    if manifest_path is not None:
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def build_parser() -> argparse.ArgumentParser:
    """Argument parser for the generator."""
    parser = argparse.ArgumentParser(description="生成 20 个模拟订单（含预埋冲突与遗漏）与埋点清单")
    parser.add_argument("--out", default="fixtures/orders", help="订单 JSON 输出目录")
    parser.add_argument("--manifest", default=None, help="埋点清单输出路径（默认 <out>/manifest.json）")
    parser.add_argument("--orders", type=int, default=20, help="订单数量（默认 20）")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Regenerate the corpus; prints the planted totals as JSON."""
    args = build_parser().parse_args(argv)
    out_dir = Path(args.out)
    manifest_path = Path(args.manifest) if args.manifest else out_dir / "manifest.json"
    manifest = generate(out_dir, manifest_path, orders=args.orders)
    summary = {key: manifest[key] for key in ("orders", "total_conflicts", "total_omissions", "total_overrides", "min_sources", "orders_with_defects", "kinds")}
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
