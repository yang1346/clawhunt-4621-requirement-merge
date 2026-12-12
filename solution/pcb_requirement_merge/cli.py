"""Command line interface — ``pcb_requirement_merge merge --in <bundle.json|dir> --out <dir>``.

One command produces every artefact of one order (the bid's promise, criterion #1):

* ``requirements.json``  — the 订单要求清单 JSON (ticket output contract)
* ``requirements.xlsx``  — Excel export
* ``requirements.csv``   — CSV (UTF-8 with BOM)
* ``compare.html``       — self-contained comparison page (原文摘录, no external requests)
* ``summary.md``         — a one-page human summary of the run

It also exposes ``score`` (prediction vs gold → the four numbers) and ``docs``
(regenerate the two Markdown documents from the data table) so the buyer can
reproduce every number in the README without reading the tests.

Exit codes: ``0`` success · ``1`` input/failed run · ``2`` usage error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional, Sequence

if __package__ in (None, ""):
    # `python solution/pcb_requirement_merge/cli.py ...` (no package context):
    # put the solution root on sys.path and import through the package so the
    # relative imports inside the package keep working.
    _ROOT = Path(__file__).resolve().parents[1]
    if str(_ROOT) not in sys.path:
        sys.path.insert(0, str(_ROOT))
    from pcb_requirement_merge.export import export_all as _export_all
    from pcb_requirement_merge.items import items_document as _items_document
    from pcb_requirement_merge.loader import LoadError, load_bundle, load_bundles
    from pcb_requirement_merge.merge import RULES_TEXT, MergeResult, merge_requirements
    from pcb_requirement_merge.render import render_compare_page
    from pcb_requirement_merge.score import ScoreReport, load_documents, render_score_md, score

    export_all = _export_all
    items_document = _items_document
    RULES_TEXT = RULES_TEXT
    merge_requirements = merge_requirements
    load_bundle = load_bundle
    load_bundles = load_bundles
    render_compare_page = render_compare_page
    MergeResult = MergeResult
    score = score
    load_documents = load_documents
    render_score_md = render_score_md
    ScoreReport = ScoreReport
else:
    from .export import export_all
    from .items import items_document
    from .loader import LoadError, load_bundle, load_bundles
    from .merge import RULES_TEXT, MergeResult, merge_requirements
    from .render import render_compare_page
    from .score import ScoreReport, load_documents, render_score_md, score


def _write_summary(result: MergeResult, path: Path) -> Path:
    """Write ``summary.md`` for one order."""
    summary = result.summary
    lines = [
        f"# 订单要求清单摘要 — {result.order_id}",
        "",
        f"- 客户：{result.customer}",
        f"- 来源文件：{summary.source_count} 个（{', '.join(result.source_files)}）",
        f"- 抽取条目：{summary.entry_count} 条 → 要求行 {summary.requirement_count} 行",
        f"- `confirmed`：{summary.confirmed_count} 行",
        f"- `needs_review`：{summary.needs_review_count} 行（占比 {summary.review_ratio:.2%}）",
        f"- 冲突：{summary.conflict_count} 个",
        f"- 未提及：{summary.missing_count} 项",
        "",
        "| 要求项 | 取值 | 状态 | 出处数 |",
        "| --- | --- | --- | ---: |",
    ]
    for row in result.requirements:
        value = row.value if row.value is not None else "（冲突，见候选）"
        lines.append(f"| {row.item} | {value} | {row.status} | {len(row.sources)} |")
    if result.missing:
        lines += ["", "## 未提及", ""]
        lines += [f"- {item.item}（`{item.item_key}`）：{item.action}" for item in result.missing]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def run_one(bundle_path: Path, out_dir: Path) -> MergeResult:
    """Merge one bundle and write all artefacts into ``out_dir``."""
    bundle = load_bundle(bundle_path)
    result = merge_requirements(bundle)
    out_dir.mkdir(parents=True, exist_ok=True)
    export_all(result, out_dir)
    render_compare_page(result, out_dir / "compare.html")
    _write_summary(result, out_dir / "summary.md")
    return result


def _cmd_merge(args: argparse.Namespace) -> int:
    """``merge`` subcommand."""
    source = Path(args.inp)
    out_dir = Path(args.out)
    if source.is_dir():
        results: List[MergeResult] = []
        for bundle in load_bundles(source):
            results.append(merge_requirements(bundle))
            order_dir = out_dir / "orders" / bundle.order_id
            order_dir.mkdir(parents=True, exist_ok=True)
            export_all(results[-1], order_dir)
            render_compare_page(results[-1], order_dir / "compare.html")
            _write_summary(results[-1], order_dir / "summary.md")
        payload = {
            "orders": [result.as_dict() for result in results],
            "summary": {
                "orders": len(results),
                "requirements": sum(len(result.requirements) for result in results),
                "confirmed": sum(len(result.confirmed_rows()) for result in results),
                "needs_review": sum(len(result.review_rows()) for result in results),
                "conflicts": sum(len(result.conflicts) for result in results),
                "missing": sum(len(result.missing) for result in results),
            },
        }
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "corpus.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(json.dumps(payload["summary"], ensure_ascii=False))
        return 0
    result = run_one(source, out_dir)
    print(
        json.dumps(
            {
                "ok": True,
                "order_id": result.order_id,
                "requirements": len(result.requirements),
                "confirmed": len(result.confirmed_rows()),
                "needs_review": len(result.review_rows()),
                "conflicts": len(result.conflicts),
                "missing": len(result.missing),
                "out": str(out_dir),
            },
            ensure_ascii=False,
        )
    )
    return 0


def _cmd_score(args: argparse.Namespace) -> int:
    """``score`` subcommand: predictions vs gold → four numbers."""
    predictions = load_documents(Path(args.pred))
    gold = load_documents(Path(args.gold), ".yaml")
    report: ScoreReport = score(predictions, gold)
    if args.out:
        target = Path(args.out)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(report.as_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report.numbers(), ensure_ascii=False))
    if args.md:
        Path(args.md).write_text(render_score_md(report), encoding="utf-8")
    return 0 if report.ok else 1


def _cmd_docs(args: argparse.Namespace) -> int:
    """``docs`` subcommand: regenerate the two Markdown documents from the data table."""
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    items_path = out / "REQUIREMENT_ITEMS.md"
    rules_path = out / "MERGE_RULES.md"
    items_path.write_text(items_document(), encoding="utf-8")
    rules_path.write_text(RULES_TEXT, encoding="utf-8")
    print(json.dumps({"items": str(items_path), "rules": str(rules_path)}, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    parser = argparse.ArgumentParser(
        prog="pcb_requirement_merge",
        description="PCB 订单要求归并 + 冲突检查：输出带全部出处与原文的订单要求清单、对照页与 Excel/CSV。",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    merge = sub.add_parser("merge", help="归并一个订单（或一个目录下的全部订单）并产出全部交付件")
    merge.add_argument("--in", dest="inp", required=True, help="输入 bundle JSON，或包含多个 bundle 的目录")
    merge.add_argument("--out", dest="out", required=True, help="输出目录（requirements.json/.xlsx/.csv、compare.html）")
    merge.set_defaults(func=_cmd_merge)

    score_cmd = sub.add_parser("score", help="用标准结果给预测打分（四个数：漏/错/复核占比/冲突）")
    score_cmd.add_argument("--pred", required=True, help="预测 JSON 目录（命令行 merge 的输出）")
    score_cmd.add_argument("--gold", required=True, help="标准结果 YAML 目录")
    score_cmd.add_argument("--out", default=None, help="可选：score.json 输出路径")
    score_cmd.add_argument("--md", default=None, help="可选：score 表格 Markdown 输出路径")
    score_cmd.set_defaults(func=_cmd_score)

    docs = sub.add_parser("docs", help="从要求项数据表重新生成 REQUIREMENT_ITEMS.md 与 MERGE_RULES.md")
    docs.add_argument("--out", required=True, help="输出目录")
    docs.set_defaults(func=_cmd_docs)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entry point; returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except LoadError as exc:
        print(f"输入错误：{exc}", file=sys.stderr)
        return 1
    except FileNotFoundError as exc:
        print(f"找不到文件：{exc.filename}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"处理失败：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
