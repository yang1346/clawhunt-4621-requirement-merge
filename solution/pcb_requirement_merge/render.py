"""Self-contained comparison page (对照页) — one HTML file, zero external requests.

The ticket asks for a page a browser can open where every requirement row carries its
原文摘录 (excerpt) or a screenshot.  This delivery uses **excerpts only**:

* no ``<img>``, no ``url(...)``, no ``http://`` / ``https://`` / ``//cdn`` reference —
  the page works on an air-gapped engineering PC and inside a file share;
* every style is inline in a single ``<style>`` block;
* every requirement row is followed by its sources, each with file, location and the
  verbatim quote;
* conflict rows are highlighted and carry ``data-conflict="true"`` plus one
  ``data-candidate`` block per candidate value, so a human sees exactly what
  disagrees and a test can assert it without parsing prose.

The renderer escapes every value it interpolates, so an excerpt containing ``<`` or
``&`` cannot break the page.
"""

from __future__ import annotations

from html import escape
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from .merge import CONFLICT_KIND_LABELS, MergeResult
from .models import MergedRequirement

_CSS = """
:root { --ink:#17212b; --muted:#5b6b7b; --line:#d5dde6; --ok:#0f7b3f; --warn:#a31515;
        --warn-bg:#fff4f2; --head:#1f4e79; --chip:#eef3f8; }
* { box-sizing: border-box; }
body { margin:0; padding:24px 32px 64px; color:var(--ink); background:#fbfcfd;
       font:14px/1.6 "Microsoft YaHei","PingFang SC","Noto Sans CJK SC",Segoe UI,sans-serif; }
h1 { font-size:22px; margin:0 0 4px; }
h2 { font-size:16px; margin:32px 0 10px; padding-bottom:6px; border-bottom:2px solid var(--line); }
.meta { color:var(--muted); font-size:13px; margin-bottom:18px; }
.cards { display:flex; flex-wrap:wrap; gap:10px; margin:14px 0 8px; }
.card { border:1px solid var(--line); border-radius:8px; background:#fff; padding:10px 14px; min-width:132px; }
.card .k { color:var(--muted); font-size:12px; }
.card .v { font-size:20px; font-weight:700; }
table.list { width:100%; border-collapse:collapse; background:#fff; }
table.list th, table.list td { border:1px solid var(--line); padding:8px 10px; vertical-align:top; text-align:left; }
table.list th { background:var(--head); color:#fff; font-weight:600; font-size:13px; }
tr.req.conflict { background:var(--warn-bg); }
tr.req.conflict td { border-left:3px solid var(--warn); }
.badge { display:inline-block; padding:1px 8px; border-radius:10px; font-size:12px; white-space:nowrap; }
.badge.ok { background:#e6f4ea; color:var(--ok); border:1px solid #b7dfc4; }
.badge.review { background:#fdeceb; color:var(--warn); border:1px solid #f3c0bc; }
.value { font-weight:700; }
.value.none { color:var(--warn); font-weight:600; }
.src { border-top:1px dashed var(--line); margin-top:6px; padding-top:6px; font-size:12.5px; }
.src:first-child { border-top:0; margin-top:0; padding-top:0; }
.src .where { color:var(--muted); }
.src .quote { display:block; margin-top:2px; padding:6px 9px; background:var(--chip);
              border-left:3px solid #9fb4c9; border-radius:0 4px 4px 0; white-space:pre-wrap;
              font-family:Consolas,"Courier New",monospace; font-size:12.5px; }
.cand { margin-top:8px; padding:8px 10px; background:#fff; border:1px solid #f0b7b2; border-radius:6px; }
.cand .cv { font-weight:700; color:var(--warn); }
.overrides { margin-top:6px; font-size:12.5px; color:var(--muted); }
.unresolved { margin-top:6px; font-size:12.5px; color:var(--muted); }
.empty { color:var(--muted); font-style:italic; }
footer { margin-top:36px; color:var(--muted); font-size:12px; }
"""


def _source_html(source: Dict[str, object]) -> str:
    """One ``<div class="src">`` block: where + verbatim excerpt."""
    where = (
        f'<span class="where">{escape(str(source.get("file", "")))} · '
        f'{escape(str(source.get("location", "")))}'
        f'{(" · " + escape(str(source.get("coordinates")))) if source.get("coordinates") else ""}'
        f' · {escape(str(source.get("source_type", "")))}</span>'
    )
    quote = f'<span class="quote">{escape(str(source.get("quote", "")))}</span>'
    return f'<div class="src">{where}{quote}</div>'


def _sources_html(sources: Iterable[Dict[str, object]]) -> str:
    """All source blocks of one row."""
    blocks = [_source_html(source) for source in sources]
    return "".join(blocks) if blocks else '<div class="empty">（无出处）</div>'


def _row_html(row: MergedRequirement) -> str:
    """One ``<tr class="req">`` with its excerpts and, when conflicted, its candidates."""
    is_conflict = bool(row.conflict)
    classes = "req conflict" if is_conflict else "req"
    badge = (
        '<span class="badge review">needs_review · 冲突</span>'
        if is_conflict
        else (
            '<span class="badge review">needs_review</span>'
            if row.status == "needs_review"
            else '<span class="badge ok">confirmed</span>'
        )
    )
    value = (
        f'<span class="value">{escape(row.value)}</span>'
        if row.value is not None
        else '<span class="value none">（不取单一值，见候选）</span>'
    )
    details = _sources_html(source.as_dict() for source in row.sources)
    cand_html: List[str] = []
    for candidate in row.candidates if is_conflict else []:
        cand_html.append(
            f'<div class="cand" data-candidate="{escape(candidate.value)}">'
            f'<span class="cv">{escape(candidate.value)}</span>'
            f"{_sources_html(source.as_dict() for source in candidate.sources)}</div>"
        )
    override_html = ""
    if row.overrides:
        bits = []
        for override in row.overrides:
            files = "、".join(sorted({str(s.get("file")) for s in override.get("sources", [])}))
            bits.append(
                f'<div>「{escape(str(override.get("value")))}」被 '
                f'<strong>{escape(str(override.get("superseded_by")))}</strong> 覆盖'
                f'（依据：{escape(str(override.get("basis")))}；原出处 {escape(files)}）</div>'
            )
        override_html = '<div class="overrides">显式覆盖：' + "".join(bits) + "</div>"
    unresolved_html = ""
    if row.unresolved:
        bits = [
            f'<div>原文「{escape(str(item.get("raw_value")))}」：{escape(str(item.get("why")))}</div>'
            for item in row.unresolved
        ]
        unresolved_html = '<div class="unresolved">无法归一化：' + "".join(bits) + "</div>"
    return (
        f'<tr class="{classes}" data-conflict="{"true" if is_conflict else "false"}" '
        f'data-item-key="{escape(row.item_key)}">'
        f'<td>{escape(row.item)}<br><code>{escape(row.item_key)}</code></td>'
        f"<td>{value}</td>"
        f"<td>{badge}</td>"
        f"<td>{len(row.sources)}</td>"
        f"<td>{details}{override_html}{unresolved_html}{''.join(cand_html)}</td>"
        "</tr>"
    )


def render_compare_page(result: MergeResult, path: str | Path) -> Path:
    """Write the self-contained comparison page and return its path."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    summary = result.summary
    rows = "".join(_row_html(row) for row in result.requirements)

    missing_rows = ""
    for item in result.missing:
        missing_rows += (
            f'<tr class="missing" data-missing="{escape(item.item_key)}">'
            f"<td>{escape(item.item)}<br><code>{escape(item.item_key)}</code></td>"
            f"<td>全部资料均未提及</td>"
            f"<td>{escape(item.action)}</td></tr>"
        )
    if not missing_rows:
        missing_rows = '<tr><td colspan="3" class="empty">本订单没有未提及的必确认要求项</td></tr>'

    conflict_rows = ""
    for conflict in result.conflicts:
        cands = "".join(
            f'<div class="cand" data-candidate="{escape(candidate.value)}">'
            f'<span class="cv">{escape(candidate.value)}</span>'
            f"{_sources_html(source.as_dict() for source in candidate.sources)}</div>"
            for candidate in conflict.candidates
        )
        conflict_rows += (
            f'<tr class="req conflict" data-conflict="true" data-item-key="{escape(conflict.item_key)}">'
            f"<td>{escape(conflict.item)}</td>"
            f"<td>{escape(CONFLICT_KIND_LABELS.get(conflict.kind, conflict.kind))}</td>"
            f"<td>{escape(conflict.reason)}</td>"
            f"<td>{cands}</td></tr>"
        )
    if not conflict_rows:
        conflict_rows = '<tr><td colspan="4" class="empty">本订单没有冲突</td></tr>'

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>订单要求清单对照页 · {escape(result.order_id)}</title>
<style>{_CSS}</style>
</head>
<body>
<h1>订单要求清单 · 对照页</h1>
<div class="meta">订单号 <strong>{escape(result.order_id)}</strong> · 客户 <strong>{escape(result.customer)}</strong>
 · 来源文件 {summary.source_count} 个 · 抽取条目 {summary.entry_count} 条
 · 生成工具 pcb_requirement_merge（单文件、无外部请求，可离线打开）</div>

<div class="cards">
  <div class="card"><div class="k">要求行</div><div class="v">{summary.requirement_count}</div></div>
  <div class="card"><div class="k">确定 confirmed</div><div class="v">{summary.confirmed_count}</div></div>
  <div class="card"><div class="k">需人工复核</div><div class="v">{summary.needs_review_count}</div></div>
  <div class="card"><div class="k">冲突</div><div class="v">{summary.conflict_count}</div></div>
  <div class="card"><div class="k">未提及</div><div class="v">{summary.missing_count}</div></div>
  <div class="card"><div class="k">复核占比</div><div class="v">{summary.review_ratio:.1%}</div></div>
</div>

<h2>一、要求清单（每条旁边是原文摘录）</h2>
<table class="list" id="requirements">
<thead><tr><th style="width:13%">要求项</th><th style="width:13%">最终取值</th>
<th style="width:10%">状态</th><th style="width:6%">出处数</th><th>原文摘录 / 候选值</th></tr></thead>
<tbody>
{rows}
</tbody>
</table>

<h2>二、未提及（全部资料均未提到的必确认项）</h2>
<table class="list" id="missing">
<thead><tr><th style="width:20%">要求项</th><th style="width:20%">情况</th><th>建议动作</th></tr></thead>
<tbody>
{missing_rows}
</tbody>
</table>

<h2>三、冲突明细（并排列出各处原文，交人工判断）</h2>
<table class="list" id="conflicts">
<thead><tr><th style="width:12%">要求项</th><th style="width:18%">类型</th>
<th style="width:22%">说明</th><th>各处的说法</th></tr></thead>
<tbody>
{conflict_rows}
</tbody>
</table>

<footer>本页由 pcb_requirement_merge.render 生成：全部样式内联，无任何外部资源请求；
证据形态为原文摘录（文本）。冲突行以 data-conflict="true" 标记并整行高亮。</footer>
</body>
</html>
"""
    target.write_text(html, encoding="utf-8")
    return target


def external_references(html_text: str) -> List[str]:
    """Return every external-reference token found in ``html_text`` (empty = clean).

    Used by ``tests/test_compare_page.py`` to prove the page is self-contained: it
    flags absolute URLs, protocol-relative URLs, ``<img>``/``<script src>``/``<link>``
    tags and CSS ``url(...)`` references.
    """
    import re

    patterns = [
        r"https?://[^\s\"'<>)]+",
        r"""["']//[a-z0-9.-]+\.[a-z]{2,}[^\s"'<>)]*""",
        r"<img\b[^>]*>",
        r"<script\b[^>]*\bsrc\s*=",
        r"<link\b[^>]*>",
        r"<iframe\b[^>]*>",
        r"@import\b",
        r"url\s*\(",
    ]
    hits: List[str] = []
    for pattern in patterns:
        hits.extend(match.group(0) for match in re.finditer(pattern, html_text, re.IGNORECASE))
    return hits
