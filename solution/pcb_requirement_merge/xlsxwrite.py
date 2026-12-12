"""Minimal OOXML (``.xlsx``) writer — standard library only.

The delivery must produce an Excel export on a machine where ``openpyxl`` is not
installed (the buyer's offline environment is the normal case for a PCB 工程部).
This module writes a valid SpreadsheetML workbook with ``zipfile``:

* one worksheet per :class:`Sheet`, strings stored inline (``t="inlineStr"``) so no
  shared-string table is needed and the file stays deterministic;
* numbers stay numbers where the column is numeric, everything else is text;
* a bold styled header row, frozen header pane and reasonable column widths;
* fixed timestamps, so two runs produce byte-identical files (the quality gate
  warns about volatile fields, and an xlsx should not be one).

It is deliberately small: no formulas, no charts, no images.  That is enough for
"另可导出 Excel", and it cannot silently corrupt a buyer's workbook because it
only ever writes a fresh file.
"""

from __future__ import annotations

import datetime as _dt
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence
from xml.sax.saxutils import escape

#: Fixed generation time embedded in docProps (deterministic output).
_FIXED_STAMP = "2026-12-12T00:00:00Z"

_DEFAULT_WIDTH = 16.0

_CONTENT_TYPES_HEAD = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
)

_ROOT_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
    '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
    '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
    "</Relationships>"
)


@dataclass
class Sheet:
    """One worksheet: a header row plus data rows."""

    name: str
    headers: Sequence[str]
    rows: Sequence[Sequence[Any]]
    #: column name -> width in characters (optional)
    widths: Mapping[str, float] = field(default_factory=dict)


def _col_letter(index: int) -> str:
    """1 -> A, 27 -> AA (worksheet column letters)."""
    letters: List[str] = []
    while index > 0:
        index, remainder = divmod(index - 1, 26)
        letters.append(chr(ord("A") + remainder))
    return "".join(reversed(letters))


def _cell(ref: str, value: Any, *, style: int = 0) -> str:
    """Render one ``<c>`` element; numbers keep their numeric type."""
    style_attr = f' s="{style}"' if style else ""
    if value is None or value == "":
        return f'<c r="{ref}"{style_attr}/>'
    if isinstance(value, bool):
        value = "是" if value else "否"
    if isinstance(value, (int, float)):
        return f'<c r="{ref}"{style_attr}><v>{value}</v></c>'
    text = str(value)
    space = ' xml:space="preserve"' if text != text.strip() else ""
    return f'<c r="{ref}"{style_attr} t="inlineStr"><is><t{space}>{escape(text)}</t></is></c>'


def _sheet_xml(sheet: Sheet) -> str:
    """Render one worksheet part."""
    all_rows: List[Sequence[Any]] = [list(sheet.headers), *[list(row) for row in sheet.rows]]
    row_xml: List[str] = []
    for r_index, row in enumerate(all_rows, 1):
        cells = [
            _cell(f"{_col_letter(c_index)}{r_index}", value, style=1 if r_index == 1 else 0)
            for c_index, value in enumerate(row, 1)
        ]
        row_xml.append(f'<row r="{r_index}">{"".join(cells)}</row>')
    header = list(sheet.headers)
    cols: List[str] = []
    for c_index, name in enumerate(header, 1):
        width = sheet.widths.get(name, max(_DEFAULT_WIDTH, min(60.0, len(str(name)) * 3.0)))
        cols.append(f'<col min="{c_index}" max="{c_index}" width="{width}" customWidth="1"/>')
    last_col = _col_letter(max(len(header), 1))
    dimension = f"A1:{last_col}{max(len(all_rows), 1)}"
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<dimension ref="{dimension}"/>'
        '<sheetViews><sheetView workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
        "</sheetView></sheetViews>"
        '<sheetFormatPr defaultRowHeight="15"/>'
        f"<cols>{''.join(cols)}</cols>"
        f'<sheetData>{"".join(row_xml)}</sheetData>'
        '<autoFilter ref="A1:' + last_col + '1"/>'
        "</worksheet>"
    )


def _workbook_xml(sheets: Sequence[Sheet]) -> str:
    """``xl/workbook.xml``."""
    parts: List[str] = []
    for index, sheet in enumerate(sheets, 1):
        parts.append(
            f'<sheet name="{escape(sheet.name)}" sheetId="{index}" r:id="rId{index}"/>'
        )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets>' + "".join(parts) + "</sheets>"
        "</workbook>"
    )


def _workbook_rels(sheets: Sequence[Sheet]) -> str:
    """``xl/_rels/workbook.xml.rels``: styles + one sheet per part."""
    parts: List[str] = []
    for index in range(1, len(sheets) + 1):
        parts.append(
            f'<Relationship Id="rId{index}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            f'Target="worksheets/sheet{index}.xml"/>'
        )
    style_id = len(sheets) + 1
    parts.append(
        f'<Relationship Id="rId{style_id}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
        'Target="styles.xml"/>'
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + "".join(parts)
        + "</Relationships>"
    )


_STYLES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    '<fonts count="2">'
    '<font><sz val="11"/><name val="Calibri"/></font>'
    '<font><b/><sz val="11"/><name val="Calibri"/><color rgb="FFFFFFFF"/></font>'
    "</fonts>"
    '<fills count="3">'
    '<fill><patternFill patternType="none"/></fill>'
    '<fill><patternFill patternType="gray125"/></fill>'
    '<fill><patternFill patternType="solid"><fgColor rgb="FF1F4E79"/><bgColor indexed="64"/></patternFill></fill>'
    "</fills>"
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="2">'
    '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
    '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>'
    "</cellXfs>"
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
    "</styleSheet>"
)

_CORE = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
    'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
    'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
    "<dc:creator>pcb_requirement_merge</dc:creator>"
    "<cp:lastModifiedBy>pcb_requirement_merge</cp:lastModifiedBy>"
    f'<dcterms:created xsi:type="dcterms:W3CDTF">{_FIXED_STAMP}</dcterms:created>'
    f'<dcterms:modified xsi:type="dcterms:W3CDTF">{_FIXED_STAMP}</dcterms:modified>'
    "</cp:coreProperties>"
)

_APP = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
    'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
    "<Application>pcb_requirement_merge</Application>"
    "</Properties>"
)


def write_workbook(path: str | Path, sheets: Sequence[Sheet]) -> Path:
    """Write ``sheets`` into a ``.xlsx`` workbook at ``path``."""
    if not sheets:
        raise ValueError("至少需要一个工作表")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    content_types = [_CONTENT_TYPES_HEAD]
    for index in range(1, len(sheets) + 1):
        content_types.append(
            f'<Override PartName="/xl/worksheets/sheet{index}.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        )
    content_types.append(
        '<Override PartName="/xl/styles.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
    )
    content_types.append(
        '<Override PartName="/docProps/core.xml" '
        'ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
    )
    content_types.append(
        '<Override PartName="/docProps/app.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
    )
    content_types.append("</Types>")

    # Fixed timestamps keep the archive byte-identical across runs.
    stamp = (2026, 12, 12, 0, 0, 0)
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        def add(name: str, data: str) -> None:
            info = zipfile.ZipInfo(name, date_time=stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            archive.writestr(info, data.encode("utf-8"))

        add("[Content_Types].xml", "".join(content_types))
        add("_rels/.rels", _ROOT_RELS)
        add("docProps/core.xml", _CORE)
        add("docProps/app.xml", _APP)
        add("xl/workbook.xml", _workbook_xml(sheets))
        add("xl/_rels/workbook.xml.rels", _workbook_rels(sheets))
        add("xl/styles.xml", _STYLES)
        for index, sheet in enumerate(sheets, 1):
            add(f"xl/worksheets/sheet{index}.xml", _sheet_xml(sheet))
    return target


def read_workbook_rows(path: str | Path) -> Dict[str, List[List[str]]]:
    """Read back the ``inlineStr`` cells of every sheet (for tests / verification).

    Returns ``{sheet_name: [[cell, ...], ...]}`` including the header row.  Only the
    subset this module writes is understood, which is exactly what the tests need to
    prove the export is not empty and not truncated.
    """
    import xml.etree.ElementTree as ET

    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    out: Dict[str, List[List[str]]] = {}
    with zipfile.ZipFile(Path(path)) as archive:
        names = archive.namelist()
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        order = [el.get("name") or "" for el in workbook.findall(".//m:sheet", ns)]
        for index, sheet_name in enumerate(order, 1):
            part = f"xl/worksheets/sheet{index}.xml"
            if part not in names:  # pragma: no cover - defensive
                continue
            root = ET.fromstring(archive.read(part))
            rows: List[List[str]] = []
            for row in root.findall(".//m:row", ns):
                cells: List[str] = []
                for cell in row.findall("m:c", ns):
                    text = ""
                    inline = cell.find("m:is/m:t", ns)
                    if inline is not None and inline.text is not None:
                        text = inline.text
                    else:
                        value = cell.find("m:v", ns)
                        if value is not None and value.text is not None:
                            text = value.text
                    cells.append(text)
                rows.append(cells)
            out[sheet_name] = rows
    return out


def utc_stamp() -> str:  # pragma: no cover - helper for callers that want a stamp
    """Current UTC stamp in ISO form (not used by the writer itself)."""
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
