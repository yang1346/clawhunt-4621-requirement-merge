"""Portable scorer — two inputs (prediction, gold), four numbers, no hard-coded paths.

Ticket【准确率 100% 的口径】measures exactly three things, plus the review share:

============================  ===========================================  ==========
metric                        meaning (ticket wording)                    must be
============================  ===========================================  ==========
``missed``                    漏掉的条数                                    0
``confirmed_wrong``           标了「确定」却错了的条数                      0
``review_ratio``              需人工复核的占比（如实报告）                  reported
``conflicts_missed``          预埋冲突未检出                                 0
``silent_merges``             冲突被悄悄合并成一个值（必须有 0）            0
============================  ===========================================  ==========

Portability (criterion #8): :func:`score` takes **only** a prediction document and
a gold document.  It never imports the merge engine, never reads a fixture path and
never assumes our order ids — so a buyer can point it at their own corpus by
replacing the gold file with their own annotation and get the same numbers.

``load_gold`` reads the hand-written YAML gold with a small dependency-free subset
parser (``fixtures/gold/orders/*.yaml``) and also accepts JSON, so a foreign corpus
that ships JSON works without conversion.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from .yamlcompat import parse_yaml_subset

#: Statuses in the output contract.
CONFIRMED = "confirmed"
NEEDS_REVIEW = "needs_review"


@dataclass
class OrderScore:
    """Per-order scoring result (one line of the score table)."""

    order_id: str
    rows: int
    confirmed: int
    needs_review: int
    missed: int = 0
    confirmed_wrong: int = 0
    conflicts_planted: int = 0
    conflicts_detected: int = 0
    conflicts_missed: int = 0
    silent_merges: int = 0
    omissions_planted: int = 0
    omissions_found: int = 0
    mismatches: List[str] = field(default_factory=list)

    @property
    def review_ratio(self) -> float:
        """Share of rows a human must review (0.0 when there are no rows)."""
        return (self.needs_review / self.rows) if self.rows else 0.0

    def as_dict(self) -> Dict[str, Any]:
        """JSON form."""
        return {
            "order_id": self.order_id,
            "rows": self.rows,
            "confirmed": self.confirmed,
            "needs_review": self.needs_review,
            "review_ratio": round(self.review_ratio, 4),
            "missed": self.missed,
            "confirmed_wrong": self.confirmed_wrong,
            "conflicts_planted": self.conflicts_planted,
            "conflicts_detected": self.conflicts_detected,
            "conflicts_missed": self.conflicts_missed,
            "silent_merges": self.silent_merges,
            "omissions_planted": self.omissions_planted,
            "omissions_found": self.omissions_found,
            "mismatches": list(self.mismatches),
        }


@dataclass
class ScoreReport:
    """Aggregate score over a corpus."""

    orders: List[OrderScore]
    missed: int = 0
    confirmed_wrong: int = 0
    conflicts_planted: int = 0
    conflicts_detected: int = 0
    conflicts_missed: int = 0
    silent_merges: int = 0
    omissions_planted: int = 0
    omissions_found: int = 0
    rows: int = 0
    confirmed: int = 0
    needs_review: int = 0
    mismatches: List[str] = field(default_factory=list)

    @property
    def review_ratio(self) -> float:
        """Aggregate needs_review share."""
        return (self.needs_review / self.rows) if self.rows else 0.0

    @property
    def ok(self) -> bool:
        """True when the three hard numbers are zero."""
        return self.missed == 0 and self.confirmed_wrong == 0 and self.conflicts_missed == 0 and self.silent_merges == 0

    def numbers(self) -> Dict[str, Any]:
        """The four numbers the ticket asks to report (plus the planted totals)."""
        return {
            "orders": len(self.orders),
            "rows": self.rows,
            "confirmed": self.confirmed,
            "needs_review": self.needs_review,
            "missed": self.missed,
            "confirmed_wrong": self.confirmed_wrong,
            "review_ratio": round(self.review_ratio, 4),
            "conflicts_planted": self.conflicts_planted,
            "conflicts_detected": self.conflicts_detected,
            "conflicts_missed": self.conflicts_missed,
            "silent_merges": self.silent_merges,
            "omissions_planted": self.omissions_planted,
            "omissions_found": self.omissions_found,
        }

    def as_dict(self) -> Dict[str, Any]:
        """JSON form (the score.json artefact)."""
        return {**self.numbers(), "ok": self.ok, "per_order": [order.as_dict() for order in self.orders]}


# --------------------------------------------------------------------------- #
# Gold loading
# --------------------------------------------------------------------------- #
def load_gold(path: str | Path) -> Dict[str, Any]:
    """Load one gold document (YAML subset or JSON)."""
    target = Path(path)
    text = target.read_text(encoding="utf-8-sig")
    if target.suffix.lower() == ".json" or text.lstrip().startswith("{"):
        return json.loads(text)
    return parse_yaml_subset(text)


def _value_key(value: Any) -> str:
    """Comparison key of a value: normalised text, empty for "no single value"."""
    if value is None:
        return ""
    return str(value).strip()


def _rows_by_item(document: Mapping[str, Any]) -> Dict[str, Mapping[str, Any]]:
    """Index the requirement rows of a prediction or gold document by item_key."""
    rows = document.get("requirements") or []
    out: Dict[str, Mapping[str, Any]] = {}
    for row in rows:
        key = str(row.get("item_key") or row.get("item") or "").strip()
        if key:
            out.setdefault(key, row)
    return out


def _missing_keys(document: Mapping[str, Any]) -> set:
    """item_keys listed in the ``missing`` array."""
    return {str(item.get("item_key")) for item in (document.get("missing") or []) if item.get("item_key")}


def _conflict_items(document: Mapping[str, Any]) -> set:
    """item_keys of rows whose ``conflict`` flag is true."""
    return {
        str(row.get("item_key"))
        for row in (document.get("requirements") or [])
        if bool(row.get("conflict"))
    }


def _gold_defects(gold: Mapping[str, Any]) -> Tuple[Dict[str, str], List[str]]:
    """``{item_key: kind}`` of planted conflicts (kind != unspecified) and planted gaps.

    Two gold shapes are accepted, so a foreign corpus can use either:

    * ``conflicts: [{item_key, kind}, ...]`` and ``omissions: [{item_key}, ...]``
    * ``requirements: [{item_key, conflict: true, kind: contradiction}, ...]`` plus a
      ``missing: [{item_key}]`` list.
    """
    planted: Dict[str, str] = {}
    for point in gold.get("conflicts") or []:
        key = str(point.get("item_key") or "").strip()
        kind = str(point.get("kind") or "contradiction").strip()
        if key and kind != "unspecified":
            planted[key] = kind
    omissions: List[str] = []
    for item in gold.get("omissions") or []:
        key = str(item.get("item_key") or item).strip()
        if key:
            omissions.append(key)
    for row in gold.get("requirements") or []:
        key = str(row.get("item_key") or "").strip()
        if not key:
            continue
        kind = str(row.get("kind") or "")
        if bool(row.get("conflict")) and key not in planted:
            if kind == "unspecified":
                continue
            planted[key] = kind or "contradiction"
    for item in gold.get("missing") or []:
        key = str(item.get("item_key") or item).strip()
        if key and key not in omissions:
            omissions.append(key)
    return planted, omissions


def _gold_conflict_candidates(gold_row: Mapping[str, Any]) -> List[str]:
    """Candidate values the gold expects (``candidates`` list of str or dicts)."""
    out: List[str] = []
    for candidate in gold_row.get("candidates") or []:
        if isinstance(candidate, Mapping):
            out.append(_value_key(candidate.get("value")))
        else:
            out.append(_value_key(candidate))
    return [value for value in out if value]


def score_order(prediction: Mapping[str, Any], gold: Mapping[str, Any]) -> OrderScore:
    """Score one order: prediction document vs gold document."""
    pred_rows = _rows_by_item(prediction)
    gold_rows = _rows_by_item(gold)
    planted, omissions = _gold_defects(gold)
    order_id = str(prediction.get("order_id") or gold.get("order_id") or "?")

    result = OrderScore(
        order_id=order_id,
        rows=len(pred_rows),
        confirmed=sum(1 for row in pred_rows.values() if row.get("status") == CONFIRMED),
        needs_review=sum(1 for row in pred_rows.values() if row.get("status") == NEEDS_REVIEW),
        conflicts_planted=len(planted),
        omissions_planted=len(omissions),
    )

    # (1) 漏掉的条数 — gold rows the prediction does not contain at all.
    for key, gold_row in gold_rows.items():
        if key not in pred_rows:
            result.missed += 1
            result.mismatches.append(f"{order_id}: 漏掉要求项 {key}")
            continue
        pred_row = pred_rows[key]
        gold_status = gold_row.get("status")
        gold_value = _value_key(gold_row.get("value"))
        pred_value = _value_key(pred_row.get("value"))
        if gold_status:
            # (2) 标了「确定」却错了 — a confirmed row whose value differs from gold.
            if pred_row.get("status") == CONFIRMED and (
                gold_status != CONFIRMED or pred_value != gold_value
            ):
                result.confirmed_wrong += 1
                result.mismatches.append(
                    f"{order_id}: {key} 标为 confirmed 但 gold={gold_value!r}（预测 {pred_value!r}）"
                )
        # Candidate completeness for conflicted rows.
        if gold_row.get("conflict"):
            expected = set(_gold_conflict_candidates(gold_row))
            got = {_value_key(candidate) for candidate in pred_row.get("candidates") or [] if isinstance(candidate, Mapping)}
            got_values = {_value_key(candidate.get("value")) for candidate in pred_row.get("candidates") or [] if isinstance(candidate, Mapping)}
            if expected and not expected.issubset(got_values or got):
                result.mismatches.append(
                    f"{order_id}: {key} 候选值不全（gold {sorted(expected)} vs 预测 {sorted(got_values)}）"
                )

    # (3) 预埋冲突全部检出 — every planted conflict item must be flagged as conflicted.
    detected = _conflict_items(prediction)
    for key in planted:
        if key in detected:
            result.conflicts_detected += 1
        else:
            result.conflicts_missed += 1
            result.mismatches.append(f"{order_id}: 预埋冲突未检出 {key}（{planted[key]}）")

    # (4) 没有把冲突悄悄合并 — a conflicted item must not ship a single confirmed value.
    for key in planted:
        row = pred_rows.get(key)
        if row is None:
            continue
        if row.get("status") == CONFIRMED or _value_key(row.get("value")):
            result.silent_merges += 1
            result.mismatches.append(f"{order_id}: {key} 是冲突却在输出里变成了单一取值 {row.get('value')!r}")

    # (5) 未提及清单 — every planted omission must appear in missing[].
    reported_missing = _missing_keys(prediction)
    for key in omissions:
        if key in reported_missing:
            result.omissions_found += 1
        else:
            result.mismatches.append(f"{order_id}: 预埋遗漏未出现在 missing[]：{key}")
    return result


def score(prediction: Mapping[str, Any] | Sequence[Mapping[str, Any]], gold: Mapping[str, Any] | Sequence[Mapping[str, Any]]) -> ScoreReport:
    """Score one order or a whole corpus (prediction / gold, nothing else).

    Accepts either a single document or a sequence of documents.  When sequences are
    given they are matched **by order_id**, never by file name or path, so renaming
    a corpus changes nothing.
    """
    pairs = _pair_documents(prediction, gold)
    report = ScoreReport(orders=[])
    for pred_doc, gold_doc in pairs:
        order = score_order(pred_doc, gold_doc)
        report.orders.append(order)
        report.rows += order.rows
        report.confirmed += order.confirmed
        report.needs_review += order.needs_review
        report.missed += order.missed
        report.confirmed_wrong += order.confirmed_wrong
        report.conflicts_planted += order.conflicts_planted
        report.conflicts_detected += order.conflicts_detected
        report.conflicts_missed += order.conflicts_missed
        report.silent_merges += order.silent_merges
        report.omissions_planted += order.omissions_planted
        report.omissions_found += order.omissions_found
        report.mismatches.extend(order.mismatches)
    return report


def _pair_documents(
    prediction: Mapping[str, Any] | Sequence[Mapping[str, Any]],
    gold: Mapping[str, Any] | Sequence[Mapping[str, Any]],
) -> List[Tuple[Mapping[str, Any], Mapping[str, Any]]]:
    """Pair prediction documents with gold documents by ``order_id``."""
    if isinstance(prediction, Mapping) and isinstance(gold, Mapping):
        return [(prediction, gold)]
    pred_list = list(prediction) if not isinstance(prediction, Mapping) else [prediction]
    gold_list = list(gold) if not isinstance(gold, Mapping) else [gold]
    gold_by_id: Dict[str, Mapping[str, Any]] = {}
    for doc in gold_list:
        gold_by_id[str(doc.get("order_id") or "").strip()] = doc
    pairs: List[Tuple[Mapping[str, Any], Mapping[str, Any]]] = []
    for doc in pred_list:
        key = str(doc.get("order_id") or "").strip()
        if key in gold_by_id:
            pairs.append((doc, gold_by_id[key]))
    return pairs


def load_documents(directory: str | Path, suffix: str = ".json") -> List[Dict[str, Any]]:
    """Load every document in ``directory`` (``.json``) or ``*.yaml`` gold files."""
    folder = Path(directory)
    docs: List[Dict[str, Any]] = []
    for child in sorted(folder.glob(f"*{suffix}")):
        text = child.read_text(encoding="utf-8-sig")
        if suffix == ".yaml":
            docs.append(parse_yaml_subset(text))
        else:
            docs.append(json.loads(text))
    return docs


def score_corpus(prediction_dir: str | Path, gold_dir: str | Path) -> ScoreReport:
    """Convenience: score a directory of predictions against a directory of gold."""
    return score(load_documents(prediction_dir, ".json"), load_documents(gold_dir, ".yaml"))


def render_score_md(report: ScoreReport) -> str:
    """Human-readable score table (used in the README and as a gate note)."""
    numbers = report.numbers()
    lines = [
        "# 测试集评分（score.py）",
        "",
        "| 指标 | 数值 | 口径 |",
        "| --- | ---: | --- |",
        f"| 订单数 | {numbers['orders']} | 本次评分的模拟订单数 |",
        f"| 要求行数 | {numbers['rows']} | 归并后输出行数 |",
        f"| 漏掉的条数 | {numbers['missed']} | 必须是 0 |",
        f"| 标了「确定」却错了 | {numbers['confirmed_wrong']} | 必须是 0 |",
        f"| 需人工复核占比 | {numbers['review_ratio']:.2%} | 如实报告 |",
        f"| 预埋冲突 / 检出 | {numbers['conflicts_planted']} / {numbers['conflicts_detected']} | 全部检出 |",
        f"| 冲突未检出 | {numbers['conflicts_missed']} | 必须是 0 |",
        f"| 冲突被悄悄合并 | {numbers['silent_merges']} | 必须是 0 |",
        f"| 预埋遗漏 / 出现在 missing[] | {numbers['omissions_planted']} / {numbers['omissions_found']} | 全部出现 |",
        "",
        "| 订单 | 行数 | confirmed | needs_review | 复核占比 | 冲突检出 | 遗漏检出 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for order in report.orders:
        lines.append(
            f"| {order.order_id} | {order.rows} | {order.confirmed} | {order.needs_review} | "
            f"{order.review_ratio:.1%} | {order.conflicts_detected}/{order.conflicts_planted} | "
            f"{order.omissions_found}/{order.omissions_planted} |"
        )
    if report.mismatches:
        lines += ["", "## 不一致明细", ""] + [f"- {item}" for item in report.mismatches]
    else:
        lines += ["", "全部订单与标准结果一致。"]
    return "\n".join(lines) + "\n"
