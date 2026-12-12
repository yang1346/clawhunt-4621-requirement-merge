"""The merge engine — bucket, detect conflicts, apply explicit overrides, find gaps.

The rules, in the order they are applied:

1. **Bucket.**  Every entry goes into a bucket keyed by ``(item_key, unit_bucket)``
   where ``unit_bucket`` comes from :func:`pcb_requirement_merge.units.unit_bucket_for`
   (``canonical:<item_key>`` once the unit is understood).  Two entries are only
   ever compared when they are in the same bucket, so ``1.6 mm`` and ``62 mil``
   meet *after* normalisation, and an unparseable value never meets anything.

2. **Conflict = same bucket, different canonical value.**  A bucket holding two or
   more distinct canonical values is a conflict.  Its row goes out as
   ``status=needs_review`` with **every** candidate value and **every** source —
   the tool never picks one.  (``测试：test_all_planted_conflicts_detected_and_never_silently_merged``)

3. **Explicit override collapses a bucket.**  When one entry explicitly supersedes
   the others (``supersedes`` listing their files, or an e-mail whose quote says
   ``以本邮件为准``), the bucket collapses to the overriding value, becomes
   ``confirmed``, and every superseded spelling is recorded in ``overrides[]`` with
   its own sources — the evidence is kept, the decision is attributed.

4. **Unresolved values are never merged.**  An entry whose value cannot be
   normalised (unknown unit, OCR debris) cannot be compared with anything.  It
   never forms a value and never becomes ``confirmed``; it is listed in
   ``unresolved[]`` for a human.

5. **``missing[]``** = required item keys with no entry anywhere in the bundle.

Everything here is deterministic: the same bundle always yields byte-identical
output (RULES_TEXT below is the prose half of ``docs/MERGE_RULES.md``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from .items import REQUIRED_ITEM_KEYS, REQUIREMENT_ITEMS, ItemSpec, item_spec
from .loader import Bundle, Entry
from .models import (
    REVIEW_CONFLICT,
    REVIEW_UNRESOLVED_VALUE,
    STATUS_CONFIRMED,
    STATUS_NEEDS_REVIEW,
    Candidate,
    Conflict,
    MergedRequirement,
    MissingItem,
    Source,
    Sources,
)
from .units import Canonical, canonical_value, unit_bucket_for

#: The three sentences criterion #7 asks the merge-rule document to contain.
RULE_CONFLICT = "同一要求项、同一单位桶内出现不同归一化取值，即为冲突。"
RULE_OVERRIDE = "条目显式写明以哪个文件为准（supersedes 或邮件原文含「以本邮件为准」）时，按写明的处理，并记录被覆盖的说法。"
RULE_MISSING = "必确认的要求项在全部资料的任何一处都没有出现，即进入「未提及」清单。"

RULES_TEXT = (
    "# 归并规则（MERGE_RULES）\n"
    "\n"
    "本文件由 `pcb_requirement_merge.merge.RULES_TEXT` 生成（`items.items_document()` 同源），"
    "`tests/test_docs.py` 逐句比对，文档与实现不会脱节。\n"
    "\n"
    "## 1. 冲突判定\n"
    "\n"
    f"{RULE_CONFLICT}\n"
    "\n"
    "* 「归一化取值」指先把单位换算成整数微单位（`units.py`，见 REQUIREMENT_ITEMS.md 第 5 节），"
    "枚举型换算成统一的 token；**只比较整数 / token，不比较浮点数，也不比较原始字符串**。\n"
    "* 「同一单位桶」= 同一 `item_key` 且单位归一化成功；单位无法识别的条目自成桶"
    "（`raw:<item_key>:<单位>`），只进 `unresolved[]`，不参与取值比较。\n"
    "\n"
    "## 2. 覆盖优先级（显式为准）\n"
    "\n"
    f"{RULE_OVERRIDE}\n"
    "\n"
    "* 只有**显式**依据才算覆盖，没有依据的一律「冲突」。工具不会按来源类型自己排优先级"
    "（不会假设「邮件一定比图纸新」），理由：本单要求「不许自己挑一个」。\n"
    "* 覆盖发生后，被压掉的说法仍完整保留在 `overrides[]`（含各自出处与原文），"
    "只是不再作为取值参与冲突判定。\n"
    "\n"
    "## 3. 未提及\n"
    "\n"
    f"{RULE_MISSING}\n"
    "\n"
    "* 「必确认集合」见 REQUIREMENT_ITEMS.md 第 4 节（特殊工艺、验收标准不在其内）。\n"
    "\n"
    "## 4. 状态与「确定」的含义\n"
    "\n"
    "| status | 含义 | 触发条件 |\n"
    "| --- | --- | --- |\n"
    "| `confirmed` | 有把握，取值必须正确 | 桶内只有一个归一化取值（或显式覆盖后只剩一个），且出处齐全 |\n"
    "| `needs_review` | 需人工复核 | 冲突桶；或桶内存在无法归一化的原文 |\n"
    "\n"
    "标 `confirmed` 的条目**永远只有一个取值**；标 `needs_review` 的冲突条目**永远没有单一取值**，"
    "`candidates[]` 列出全部候选及各自出处。\n"
)

#: Explanatory text for each planted conflict kind (shown on the compare page).
CONFLICT_KIND_LABELS: Dict[str, str] = {
    "repeated": "同一要求在多处重复出现且写法不同",
    "handwritten": "手写注释划改覆盖了印刷值（无「以…为准」字样，仍需人工判断）",
    "email": "邮件与图纸说法不一致",
    "contradiction": "两处资料互相矛盾",
    "unspecified": "该项在所有资料中都没提",
    "override": "邮件原文明确写明以本邮件为准（显式覆盖，非冲突）",
}


@dataclass
class OrderSummary:
    """Aggregate counts for one order (reported verbatim in the README)."""

    order_id: str
    customer: str
    source_count: int
    entry_count: int
    requirement_count: int
    confirmed_count: int
    needs_review_count: int
    conflict_count: int
    missing_count: int

    @property
    def review_ratio(self) -> float:
        """``needs_review`` share of all requirement rows (0.0 when there are none)."""
        if not self.requirement_count:
            return 0.0
        return self.needs_review_count / self.requirement_count

    def as_dict(self) -> Dict[str, Any]:
        """JSON form."""
        return {
            "order_id": self.order_id,
            "customer": self.customer,
            "source_count": self.source_count,
            "entry_count": self.entry_count,
            "requirement_count": self.requirement_count,
            "confirmed_count": self.confirmed_count,
            "needs_review_count": self.needs_review_count,
            "conflict_count": self.conflict_count,
            "missing_count": self.missing_count,
            "review_ratio": round(self.review_ratio, 4),
        }


@dataclass
class MergeResult:
    """Everything the merge produced for one order."""

    order_id: str
    customer: str
    requirements: List[MergedRequirement]
    missing: List[MissingItem]
    conflicts: List[Conflict]
    source_files: List[str]
    entry_count: int
    conflict_points: List[Dict[str, Any]] = field(default_factory=list)
    #: entries whose value could not be normalised, per item key
    unresolved_total: int = 0

    @property
    def summary(self) -> OrderSummary:
        """Aggregate counts."""
        confirmed = sum(1 for row in self.requirements if row.status == STATUS_CONFIRMED)
        review = sum(1 for row in self.requirements if row.status == STATUS_NEEDS_REVIEW)
        return OrderSummary(
            order_id=self.order_id,
            customer=self.customer,
            source_count=len(self.source_files),
            entry_count=self.entry_count,
            requirement_count=len(self.requirements),
            confirmed_count=confirmed,
            needs_review_count=review,
            conflict_count=len(self.conflicts),
            missing_count=len(self.missing),
        )

    def confirmed_rows(self) -> List[MergedRequirement]:
        """Rows the tool asserts as correct."""
        return [row for row in self.requirements if row.status == STATUS_CONFIRMED]

    def review_rows(self) -> List[MergedRequirement]:
        """Rows a human must look at."""
        return [row for row in self.requirements if row.status == STATUS_NEEDS_REVIEW]

    def conflicts_by_item(self) -> Dict[str, Conflict]:
        """Conflict lookup by item key (one conflict per bucket in practice)."""
        return {conflict.item_key: conflict for conflict in self.conflicts}

    def as_dict(self) -> Dict[str, Any]:
        """The 订单要求清单 JSON (the ticket's output contract)."""
        summary = self.summary
        return {
            "order_id": self.order_id,
            "customer": self.customer,
            "source_files": list(self.source_files),
            "summary": summary.as_dict(),
            "requirements": [row.as_dict() for row in self.requirements],
            "missing": [item.as_dict() for item in self.missing],
            "conflicts": [conflict.as_dict() for conflict in self.conflicts],
            "conflict_points": list(self.conflict_points),
        }


@dataclass
class _Item:
    """One entry, resolved to its bucket and canonical value (internal)."""

    entry: Entry
    bucket: str
    canonical: Optional[Canonical]


def _resolve(entry: Entry) -> _Item:
    """Compute the bucket and canonical value of one entry."""
    canonical = canonical_value(entry.item_key, entry.raw_value)
    bucket = canonical.unit_bucket if canonical is not None else unit_bucket_for(entry.item_key, entry.raw_value)
    return _Item(entry=entry, bucket=bucket, canonical=canonical)


def _order_key(entry: Entry, index: int) -> Tuple[int, int]:
    """Stable ordering: an entry that overrides others comes after them."""
    return (1 if entry.overrides else 0, index)


def _same_value(left: Canonical, right: Canonical) -> bool:
    """Integer / token equality inside one bucket (never float equality)."""
    if left.unit_bucket != right.unit_bucket:
        return False
    if left.token or right.token:
        return left.token == right.token
    return left.micro == right.micro


def _sources_of(items: Iterable[_Item]) -> Sources:
    """Sources of a group of entries, de-duplicated by (file, location, quote)."""
    seen: Dict[Tuple[str, str, str], Source] = {}
    for item in sorted(items, key=lambda i: (i.entry.source.file, i.entry.source.location, i.entry.source.quote)):
        source = item.entry.source
        key = (source.file, source.location, source.quote)
        seen.setdefault(key, source)
    return Sources(list(seen.values()))


def _candidate(value_display: str, canonical: Canonical, items: Sequence[_Item]) -> Candidate:
    """Build one candidate value from the entries that carry it."""
    return Candidate(
        value=value_display,
        canonical_micro=canonical.micro,
        canonical_token=canonical.token,
        sources=_sources_of(items),
    )


def _kind_for(bundle: Bundle, entry: Entry) -> str:
    """Best-effort planted-conflict kind for a bucket (from bundle ``conflict_points``)."""
    for point in bundle.conflict_points:
        if str(point.get("item_key")) == entry.item_key:
            kind = str(point.get("kind") or "")
            if kind:
                return kind
    source_type = entry.source.source_type
    if source_type == "handwritten":
        return "handwritten"
    if source_type == "email":
        return "email"
    return "repeated"


def merge_requirements(bundle: Bundle) -> MergeResult:
    """Merge one bundle into the 订单要求清单.

    See the module docstring for the rules; the function is pure (no I/O).
    """
    resolved: List[_Item] = [_resolve(entry) for entry in bundle.entries]
    order_index = {id(item): index for index, item in enumerate(resolved)}

    by_item: Dict[str, List[_Item]] = {}
    for item in resolved:
        by_item.setdefault(item.entry.item_key, []).append(item)

    requirements: List[MergedRequirement] = []
    conflicts: List[Conflict] = []
    unresolved_total = 0

    for spec in REQUIREMENT_ITEMS:
        items = by_item.get(spec.item_key)
        if not items:
            continue
        row, item_conflicts, n_unresolved = _merge_item(bundle, spec, items, order_index)
        requirements.append(row)
        conflicts.extend(item_conflicts)
        unresolved_total += n_unresolved

    missing = _missing_items(bundle)
    return MergeResult(
        order_id=bundle.order_id,
        customer=bundle.customer,
        requirements=requirements,
        missing=missing,
        conflicts=conflicts,
        source_files=bundle.source_files,
        entry_count=len(bundle.entries),
        conflict_points=[dict(point) for point in bundle.conflict_points],
        unresolved_total=unresolved_total,
    )


def _merge_item(
    bundle: Bundle,
    spec: ItemSpec,
    items: Sequence[_Item],
    order_index: Mapping[int, int],
) -> Tuple[MergedRequirement, List[Conflict], int]:
    """Merge the entries of one item into a row (plus conflicts and unresolved)."""
    resolved_items = [item for item in items if item.canonical is not None]
    unresolved_items = [item for item in items if item.canonical is None]
    overriders = [item for item in resolved_items if item.entry.overrides]

    # ---- explicit override: the latest explicit overrider decides, evidence kept ---
    if overriders:
        overrider = max(overriders, key=lambda i: order_index[id(i)])
        assert overrider.canonical is not None
        superseded_files = set(overrider.entry.supersedes)
        subordinates = [
            item
            for item in resolved_items
            if item is not overrider
            and (
                item.entry.source.file in superseded_files
                or (overrider.entry.authority and item.entry.source.file != overrider.entry.source.file)
            )
        ]
        remaining_conflicts = [item for item in resolved_items if item is not overrider and item not in subordinates]

        overrides_block: List[Dict[str, Any]] = []
        groups: Dict[Tuple[int, str], List[_Item]] = {}
        for item in subordinates:
            assert item.canonical is not None
            groups.setdefault(item.canonical.sort_key, []).append(item)
        for (_micro, _token), group in sorted(groups.items()):
            canonical = group[0].canonical
            assert canonical is not None
            overrides_block.append(
                {
                    "value": canonical.display,
                    "sources": _sources_of(group).as_list(),
                    "superseded_by": overrider.entry.source.file,
                    "basis": (
                        "supersedes 列明被覆盖文件"
                        if item.entry.source.file in superseded_files
                        else "邮件原文明确「以本邮件为准」"
                    ),
                }
            )

        sources = _sources_of([overrider, *subordinates])
        row_conflicts: List[Conflict] = []
        row_value = overrider.canonical.display
        status = STATUS_CONFIRMED
        review_reason: Optional[str] = None
        candidates: List[Candidate] = []

        # A value that disagrees with the overriding one and was NOT covered by the
        # override stays a conflict (the override is explicit, but not total).
        if remaining_conflicts:
            distinct: Dict[Tuple[int, str], List[_Item]] = {(overrider.canonical.sort_key): [overrider]}
            for item in remaining_conflicts:
                assert item.canonical is not None
                distinct.setdefault(item.canonical.sort_key, []).append(item)
            candidates = [_candidate(group[0].canonical.display, group[0].canonical, group) for group in distinct.values() if group[0].canonical]  # type: ignore[union-attr]
            row_value = None
            status = STATUS_NEEDS_REVIEW
            review_reason = REVIEW_CONFLICT
            row_conflicts.append(
                Conflict(
                    item_key=spec.item_key,
                    item=spec.name_zh,
                    unit_bucket=overrider.bucket,
                    kind=_kind_for(bundle, overrider.entry),
                    candidates=candidates,
                    reason=f"{CONFLICT_KIND_LABELS.get('contradiction')}：显式覆盖之外仍有 {len(candidates)} 个不同取值",
                )
            )

        if unresolved_items:
            status = STATUS_NEEDS_REVIEW
            review_reason = review_reason or REVIEW_UNRESOLVED_VALUE

        row = MergedRequirement(
            item_key=spec.item_key,
            item=spec.name_zh,
            value=row_value if status == STATUS_CONFIRMED else None,
            status=status,
            conflict=bool(row_conflicts),
            sources=sources,
            candidates=candidates,
            overrides=overrides_block,
            review_reason=review_reason,
            unresolved=_unresolved_block(unresolved_items),
        )
        return row, row_conflicts, len(unresolved_items)

    # ---- no override: bucket by unit and compare ---------------------------------
    buckets: Dict[str, List[_Item]] = {}
    for item in resolved_items:
        buckets.setdefault(item.bucket, []).append(item)

    row_conflicts = []
    candidates: List[Candidate] = []
    only_bucket: Optional[Tuple[str, List[_Item]]] = None
    for bucket, group in buckets.items():
        distinct: Dict[Tuple[int, str], List[_Item]] = {}
        for item in group:
            assert item.canonical is not None
            distinct.setdefault(item.canonical.sort_key, []).append(item)
        if len(distinct) == 1:
            only_bucket = only_bucket or (bucket, group)
            continue
        bucket_candidates = [
            _candidate(members[0].canonical.display, members[0].canonical, members)  # type: ignore[union-attr]
            for members in distinct.values()
        ]
        candidates.extend(bucket_candidates)
        row_conflicts.append(
            Conflict(
                item_key=spec.item_key,
                item=spec.name_zh,
                unit_bucket=bucket,
                kind=_kind_for(bundle, group[0].entry),
                candidates=bucket_candidates,
                reason=(
                    f"同一单位桶内出现 {len(bucket_candidates)} 个不同归一化取值："
                    + " / ".join(candidate.value for candidate in bucket_candidates)
                ),
            )
        )

    sources = _sources_of(items)
    if row_conflicts:
        row = MergedRequirement(
            item_key=spec.item_key,
            item=spec.name_zh,
            value=None,
            status=STATUS_NEEDS_REVIEW,
            conflict=True,
            sources=sources,
            candidates=candidates,
            overrides=[],
            review_reason=REVIEW_CONFLICT,
            unresolved=_unresolved_block(unresolved_items),
        )
        return row, row_conflicts, len(unresolved_items)

    if only_bucket is not None:
        bucket, group = only_bucket
        first = group[0].canonical
        assert first is not None
        status = STATUS_NEEDS_REVIEW if unresolved_items else STATUS_CONFIRMED
        row = MergedRequirement(
            item_key=spec.item_key,
            item=spec.name_zh,
            value=first.display,
            status=status,
            conflict=False,
            sources=sources,
            candidates=[_candidate(first.display, first, group)],
            overrides=[],
            review_reason=REVIEW_UNRESOLVED_VALUE if unresolved_items else None,
            unresolved=_unresolved_block(unresolved_items),
        )
        return row, [], len(unresolved_items)

    # every entry was unparseable: nothing to merge, a human must read them
    row = MergedRequirement(
        item_key=spec.item_key,
        item=spec.name_zh,
        value=None,
        status=STATUS_NEEDS_REVIEW,
        conflict=False,
        sources=sources,
        candidates=[],
        overrides=[],
        review_reason=REVIEW_UNRESOLVED_VALUE,
        unresolved=_unresolved_block(unresolved_items),
    )
    return row, [], len(unresolved_items)


def _unresolved_block(items: Sequence[_Item]) -> List[Dict[str, Any]]:
    """The ``unresolved[]`` list: raw values a human has to interpret."""
    block: List[Dict[str, Any]] = []
    for item in items:
        block.append(
            {
                "raw_value": item.entry.raw_value,
                "unit_bucket": item.bucket,
                "sources": [item.entry.source.as_dict()],
                "why": "无法归一化（单位或写法不在要求项表内），不做取值，交人工判断",
            }
        )
    return block


def _missing_items(bundle: Bundle) -> List[MissingItem]:
    """Required item keys that no entry anywhere mentions."""
    mentioned = {entry.item_key for entry in bundle.entries}
    missing: List[MissingItem] = []
    for key in REQUIRED_ITEM_KEYS:
        if key in mentioned:
            continue
        spec = item_spec(key)
        missing.append(MissingItem(item_key=key, item=spec.name_zh, action=spec.confirm_action))
    return missing


def merge_many(bundles: Sequence[Bundle]) -> List[MergeResult]:
    """Merge several bundles (the test corpus), order preserved."""
    return [merge_requirements(bundle) for bundle in bundles]
