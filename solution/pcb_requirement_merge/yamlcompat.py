"""Dependency-free YAML subset parser (PyYAML is not available offline).

The gold files (``fixtures/gold/orders/*.yaml``) are hand-written by a human, so
they must stay readable as YAML.  They are also read by the scorer on a machine
that only has the standard library, so this module implements the small subset the
gold files use — and nothing else:

* block mappings ``key: value`` and block sequences ``- item`` (any nesting);
* flow sequences ``[a, b]`` and flow mappings ``{a: 1}``;
* quoted strings (``'...'`` / ``"..."``), plain scalars;
* ``true`` / ``false`` / ``null`` / ``~`` and integers / floats;
* block scalars ``|`` and ``>`` (kept verbatim, useful for Chinese notes);
* ``#`` comments and blank lines, document markers ``---`` / ``...``.

Anything outside the subset raises :class:`YamlSubsetError` with the line number
instead of guessing, so a malformed gold file fails loudly rather than silently
scoring as empty.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple


class YamlSubsetError(ValueError):
    """Raised when the document uses syntax outside the supported subset."""


_INT_RE = re.compile(r"^[+-]?\d+$")
_FLOAT_RE = re.compile(r"^[+-]?(?:\d+\.\d*|\.\d+)(?:[eE][+-]?\d+)?$")


def _strip_comment(text: str) -> str:
    """Remove a trailing ``#`` comment that is not inside quotes."""
    in_single = False
    in_double = False
    for index, char in enumerate(text):
        if char == "'" and not in_double:
            in_single = not in_single
        elif char == '"' and not in_single:
            in_double = not in_double
        elif char == "#" and not in_single and not in_double:
            if index == 0 or text[index - 1] in " \t":
                return text[:index].rstrip()
    return text.rstrip()


def _scalar(token: str, line_no: int) -> Any:
    """Convert one scalar token to a Python value."""
    text = token.strip()
    if text == "":
        return None
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        body = text[1:-1]
        if text[0] == '"':
            return body.encode("utf-8").decode("unicode_escape").encode("latin-1", "ignore").decode("utf-8") if "\\" in body else body
        return body.replace("''", "'")
    lowered = text.lower()
    if lowered in ("true", "yes", "on"):
        return True
    if lowered in ("false", "no", "off"):
        return False
    if lowered in ("null", "~", "none", ""):
        return None
    if _INT_RE.match(text):
        return int(text)
    if _FLOAT_RE.match(text):
        return float(text)
    return text


def _split_flow(text: str) -> List[str]:
    """Split a flow sequence body on top-level commas."""
    parts: List[str] = []
    depth = 0
    current: List[str] = []
    in_single = in_double = False
    for char in text:
        if char == "'" and not in_double:
            in_single = not in_single
        elif char == '"' and not in_single:
            in_double = not in_double
        if not in_single and not in_double:
            if char in "[{":
                depth += 1
            elif char in "]}":
                depth -= 1
            elif char == "," and depth == 0:
                parts.append("".join(current))
                current = []
                continue
        current.append(char)
    if "".join(current).strip():
        parts.append("".join(current))
    return [part.strip() for part in parts]


def _flow_value(token: str, line_no: int) -> Any:
    """Parse a flow sequence / mapping / scalar token."""
    text = token.strip()
    if text.startswith("[") and text.endswith("]"):
        return [_flow_value(part, line_no) for part in _split_flow(text[1:-1])]
    if text.startswith("{") and text.endswith("}"):
        mapping: Dict[str, Any] = {}
        for part in _split_flow(text[1:-1]):
            if not part:
                continue
            if ":" not in part:
                raise YamlSubsetError(f"第 {line_no} 行：flow mapping 项缺少冒号：{part!r}")
            key, _, value = part.partition(":")
            mapping[str(_scalar(key, line_no))] = _flow_value(value, line_no)
        return mapping
    return _scalar(text, line_no)


def _split_key(text: str, line_no: int) -> Tuple[str, str]:
    """Split ``key: value`` honouring quoted keys."""
    in_single = in_double = False
    for index, char in enumerate(text):
        if char == "'" and not in_double:
            in_single = not in_single
        elif char == '"' and not in_single:
            in_double = not in_double
        elif char == ":" and not in_single and not in_double:
            rest = text[index + 1:]
            if rest == "" or rest[0] in " \t":
                key = text[:index].strip()
                return str(_scalar(key, line_no)), rest.strip()
    raise YamlSubsetError(f"第 {line_no} 行：无法识别为 key: value —— {text!r}")


def _indent_of(line: str) -> int:
    """Indentation width of ``line`` (spaces; tabs are rejected)."""
    if "\t" in line[: len(line) - len(line.lstrip())]:
        raise YamlSubsetError("缩进里有制表符（YAML 不允许）")
    return len(line) - len(line.lstrip(" "))


def parse_yaml_subset(text: str) -> Any:
    """Parse the supported YAML subset; return Python objects."""
    raw_lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    lines: List[Tuple[int, str, int]] = []
    for line_no, raw in enumerate(raw_lines, 1):
        if raw.strip() in ("---", "..."):
            continue
        if not raw.strip():
            continue
        stripped = _strip_comment(raw)
        if not stripped.strip():
            continue
        lines.append((line_no, stripped.rstrip(), _indent_of(stripped)))

    value, index = _parse_block(lines, 0, lines[0][2] if lines else 0)
    if index != len(lines):
        line_no = lines[index][0]
        raise YamlSubsetError(f"第 {line_no} 行：缩进不匹配，无法继续解析")
    return value


def _parse_block(lines: Sequence[Tuple[int, str, int]], start: int, indent: int) -> Tuple[Any, int]:
    """Parse a block (mapping or sequence) beginning at ``start`` with ``indent``."""
    if start >= len(lines):
        return None, start
    if lines[start][1].lstrip().startswith("- "):
        return _parse_sequence(lines, start, indent)
    if lines[start][1].strip() == "-":
        return _parse_sequence(lines, start, indent)
    return _parse_mapping(lines, start, indent)


def _parse_sequence(lines: Sequence[Tuple[int, str, int]], start: int, indent: int) -> Tuple[List[Any], int]:
    """Parse a block sequence."""
    items: List[Any] = []
    index = start
    while index < len(lines):
        line_no, text, line_indent = lines[index]
        if line_indent < indent:
            break
        if line_indent > indent:
            raise YamlSubsetError(f"第 {line_no} 行：序列项缩进异常")
        body = text.strip()
        if not body.startswith("-"):
            break
        rest = body[1:]
        if rest.strip() == "":
            child, index = _parse_block(lines, index + 1, indent + 1)
            items.append(child)
            continue
        item_text = rest.lstrip()
        if ":" in item_text and not item_text.startswith(("'", '"', "[", "{")) and _looks_like_mapping(item_text):
            # an inline mapping item: "- key: value" plus its continuation lines
            synthetic = [(line_no, " " * (indent + 2) + item_text, indent + 2)]
            follow = index + 1
            while follow < len(lines) and lines[follow][2] > indent:
                synthetic.append(lines[follow])
                follow += 1
            child, consumed = _parse_mapping(synthetic, 0, indent + 2)
            if consumed != len(synthetic):
                raise YamlSubsetError(f"第 {line_no} 行：序列内 mapping 解析不完整")
            items.append(child)
            index = follow
            continue
        items.append(_flow_value(item_text, line_no))
        index += 1
    return items, index


def _looks_like_mapping(text: str) -> bool:
    """True when ``text`` is ``key: value`` rather than ``a: b`` inside a URL."""
    try:
        _split_key(text, 0)
        return True
    except YamlSubsetError:
        return False


def _parse_mapping(lines: Sequence[Tuple[int, str, int]], start: int, indent: int) -> Tuple[Dict[str, Any], int]:
    """Parse a block mapping."""
    mapping: Dict[str, Any] = {}
    index = start
    while index < len(lines):
        line_no, text, line_indent = lines[index]
        if line_indent < indent:
            break
        if line_indent > indent:
            raise YamlSubsetError(f"第 {line_no} 行：mapping 项缩进异常")
        body = text.strip()
        if body.startswith("-"):
            break
        key, rest = _split_key(body, line_no)
        if rest in ("|", "|-", ">", ">-", "|+", ">+"):
            block, index = _block_scalar(lines, index + 1, indent)
            mapping[key] = block
            continue
        if rest == "":
            if index + 1 < len(lines):
                next_indent = lines[index + 1][2]
                if next_indent > indent:
                    # an indented child, which may itself be a bare flow value ("[]")
                    child_text = lines[index + 1][1].strip()
                    if child_text.startswith(("[", "{")):
                        mapping[key] = _flow_value(child_text, lines[index + 1][0])
                        index += 2
                        continue
                    child, index = _parse_block(lines, index + 1, next_indent)
                    mapping[key] = child
                    continue
                if next_indent == indent and lines[index + 1][1].strip().startswith("-"):
                    child, index = _parse_sequence(lines, index + 1, indent)
                    mapping[key] = child
                    continue
            mapping[key] = None
            index += 1
            continue
        mapping[key] = _flow_value(rest, line_no)
        index += 1
    return mapping, index


def _block_scalar(lines: Sequence[Tuple[int, str, int]], start: int, parent_indent: int) -> Tuple[str, int]:
    """Collect the indented lines of a ``|`` / ``>`` block scalar."""
    collected: List[str] = []
    index = start
    base: Optional[int] = None
    while index < len(lines):
        _line_no, text, line_indent = lines[index]
        if line_indent <= parent_indent:
            break
        if base is None:
            base = line_indent
        collected.append(text[base:] if len(text) >= base else text.strip())
        index += 1
    return "\n".join(collected), index


def load_or_json(text: str) -> Any:
    """Parse ``text`` as JSON when it looks like JSON, else as the YAML subset."""
    stripped = text.lstrip()
    if stripped.startswith("{") or stripped.startswith("["):
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
    return parse_yaml_subset(text)


def dump_yaml_subset(value: Any, indent: int = 0) -> str:  # pragma: no cover - writer helper
    """Render Python objects back into the supported YAML subset (for tooling)."""
    pad = " " * indent
    lines: List[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(item, (dict, list)) and item:
                lines.append(f"{pad}{key}:")
                lines.append(dump_yaml_subset(item, indent + 2))
            else:
                lines.append(f"{pad}{key}: {_dump_scalar(item)}")
    elif isinstance(value, list):
        for item in value:
            if isinstance(item, (dict, list)) and item:
                rendered = dump_yaml_subset(item, indent + 2).split("\n")
                first = rendered[0].strip()
                lines.append(f"{pad}- {first}")
                lines.extend(rendered[1:])
            else:
                lines.append(f"{pad}- {_dump_scalar(item)}")
    else:
        lines.append(f"{pad}{_dump_scalar(value)}")
    return "\n".join(lines)


def _dump_scalar(value: Any) -> str:  # pragma: no cover - writer helper
    """Render one scalar for :func:`dump_yaml_subset`."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value)
    if any(char in text for char in ":#[]{}\n") or text.strip() != text:
        return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return text
