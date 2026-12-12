"""Bundle loader — validates the agreed input JSON with pydantic v2.

Input contract (the 单子【输出约定】): one order = one bundle, containing the
entries that were already extracted from every source file::

    {
      "order_id": "ORD-4621-01",
      "customer": "Acme Circuits",           # fictional customer names only
      "sources": [                            # the files this order arrived as
        {"file": "order_01_altium.frag.json", "kind": "altium"},
        {"file": "order_01_email.frag.json",  "kind": "email"}
      ],
      "entries": [                            # one extracted item per entry
        {
          "item_key": "surface_finish",
          "raw_value": "ENIG",
          "source": {"file": "order_01_altium.frag.json",
                     "location": "Layer 1 / Board Options",
                     "quote": "Surface Finish: ENIG (Immersion Gold)",
                     "source_type": "altium",
                     "coordinates": "X=12.5mm,Y=30.0mm"},   # coordinates optional
          "supersedes": ["order_01_pdf.frag.json"],          # optional, see below
          "authority": true                                   # optional, see below
        }
      ],
      "conflict_points": [ ... ]                # optional, gold-only annotation
    }

**Override semantics** (two ways an explicit "以本邮件为准" is expressed):

* ``"supersedes": ["<file>", ...]`` on an entry — that entry states which earlier
  files it supersedes.
* ``"authority": true`` on an entry **whose source is an email** — the quote itself
  must carry the explicit phrase (``以本邮件为准`` / ``以本次邮件为准`` /
  ``以此邮件为准``).  A bare ``authority`` flag without the phrase is ignored, so a
  claim cannot be invented by the extractor.

Everything else that disagrees stays a conflict.  The loader never decides values;
it only guarantees that the JSON really has the shape the ticket promised, and
raises :class:`LoadError` with a readable Chinese message otherwise.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from .models import Source, sources_empty
from .items import is_known_item

#: The explicit in-mail precedence phrases the ticket names.
OVERRIDE_PHRASES = ("以本邮件为准", "以本次邮件为准", "以此邮件为准")

#: Recognised source kinds (informational: the merge never branches on it except
#: for the email-authority rule).
SOURCE_KINDS = ("altium", "cad", "pdf", "email", "handwritten", "other")


class LoadError(ValueError):
    """Raised when the input bundle cannot be trusted (bad JSON / missing fields)."""

    def __init__(self, message: str, *, path: Optional[Path] = None, details: Optional[Sequence[str]] = None) -> None:
        self.path = path
        self.details = list(details or [])
        full = message
        if path is not None:
            full = f"{path.name}: {message}"
        if self.details:
            full = f"{full}；" + "；".join(self.details[:6])
        super().__init__(full)


class SourceFile(BaseModel):
    """One source file the order arrived as (the ``sources`` array of a bundle)."""

    model_config = ConfigDict(extra="allow")

    file: str = Field(min_length=1)
    kind: str = Field(default="other")

    @field_validator("file", "kind", mode="before")
    @classmethod
    def _strip(cls, value: Any) -> Any:
        """Trim surrounding whitespace before validating."""
        if isinstance(value, str):
            return value.strip()
        return value

    @property
    def source_type(self) -> str:
        """``kind`` in the vocabulary the row output uses."""
        return self.kind if self.kind in SOURCE_KINDS else "other"


class Entry(BaseModel):
    """One extracted requirement entry (one place that mentions one item)."""

    model_config = ConfigDict(extra="forbid")

    item_key: str = Field(min_length=1)
    raw_value: str = Field(min_length=1)
    source: Source
    supersedes: List[str] = Field(default_factory=list)
    authority: bool = Field(default=False)
    note: Optional[str] = None

    @field_validator("raw_value", mode="before")
    @classmethod
    def _coerce_raw(cls, value: Any) -> Any:
        """Numbers arriving from a CAD fragment are acceptable; normalise to text."""
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return str(value)
        return value

    @field_validator("raw_value", mode="before")
    @classmethod
    def _strip_raw(cls, value: Any) -> Any:
        """Trim the raw value text."""
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("supersedes", mode="before")
    @classmethod
    def _normalise_supersedes(cls, value: Any) -> Any:
        """Accept a string or a list of strings."""
        if value is None:
            return []
        if isinstance(value, str):
            return [value]
        return value

    @property
    def has_override_phrase(self) -> bool:
        """True when the quote itself carries an explicit precedence phrase."""
        quote = self.source.quote
        return any(phrase in quote for phrase in OVERRIDE_PHRASES)

    @property
    def overrides(self) -> bool:
        """True when this entry legitimately overrides other files.

        Either it lists ``supersedes`` files, or it is an email whose quote carries
        the explicit phrase (``authority`` only asserts *that* the mail is decisive;
        without the phrase the extractor's flag is ignored).
        """
        if self.supersedes:
            return True
        return bool(self.authority and self.source.source_type == "email" and self.has_override_phrase)


class Bundle(BaseModel):
    """A whole order: its source files plus every extracted entry."""

    model_config = ConfigDict(extra="allow")

    order_id: str = Field(min_length=1)
    customer: str = Field(default="Acme Circuits")
    sources: List[SourceFile] = Field(min_length=1)
    entries: List[Entry] = Field(min_length=1)
    conflict_points: List[Dict[str, Any]] = Field(default_factory=list)
    notes: Optional[str] = None

    @field_validator("order_id", "customer", mode="before")
    @classmethod
    def _strip(cls, value: Any) -> Any:
        """Trim surrounding whitespace."""
        if isinstance(value, str):
            return value.strip()
        return value

    @model_validator(mode="after")
    def _entries_reference_declared_files(self) -> "Bundle":
        """Every entry must cite a declared source file (traceability from the root)."""
        declared = {source.file for source in self.sources}
        unknown = sorted({entry.source.file for entry in self.entries if entry.source.file not in declared})
        if unknown:
            raise ValueError(f"条目引用了未声明的来源文件：{unknown[:4]}（请同时写进 sources 数组）")
        return self

    @model_validator(mode="after")
    def _item_keys_are_known(self) -> "Bundle":
        """Reject item keys outside the agreed table (typos would hide a requirement)."""
        unknown = sorted({entry.item_key for entry in self.entries if not is_known_item(entry.item_key)})
        if unknown:
            raise ValueError(f"未知要求项 item_key：{unknown[:4]}（请先加入 REQUIREMENT_ITEMS 数据表）")
        return self

    @model_validator(mode="after")
    def _every_entry_is_traceable(self) -> "Bundle":
        """The traceability rule, restated at bundle level."""
        for index, entry in enumerate(self.entries):
            empty, reason = sources_empty([entry.source])
            if empty:  # pragma: no cover - Source already forbids it
                raise ValueError(f"第 {index + 1} 条条目缺少出处：{reason}")
        return self

    @property
    def source_files(self) -> List[str]:
        """Declared source file names, in bundle order."""
        return [source.file for source in self.sources]

    @property
    def kind_of(self) -> Dict[str, str]:
        """Mapping file name -> source kind."""
        return {source.file: source.source_type for source in self.sources}


def _format_validation_error(exc: ValidationError) -> List[str]:
    """Turn a pydantic error into short human lines (no absolute paths)."""
    lines: List[str] = []
    for error in exc.errors():
        location = ".".join(str(part) for part in error.get("loc", ())) or "<root>"
        message = str(error.get("msg", "invalid"))
        lines.append(f"{location}: {message}")
    return lines


def load_bundle(path: str | Path) -> Bundle:
    """Load and validate one bundle JSON file.

    Raises:
        LoadError: file missing / not JSON / schema violation (with readable detail).
    """
    target = Path(path)
    if not target.is_file():
        raise LoadError("找不到输入文件", path=target)
    try:
        raw_text = target.read_text(encoding="utf-8-sig")
    except OSError as exc:  # pragma: no cover - I/O edge
        raise LoadError(f"无法读取文件（{exc.__class__.__name__}）", path=target) from exc
    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise LoadError(f"不是合法 JSON（第 {exc.lineno} 行第 {exc.colno} 列：{exc.msg}）", path=target) from exc
    return bundle_from_dict(payload, path=target)


def bundle_from_dict(payload: Any, *, path: Optional[Path] = None) -> Bundle:
    """Validate an already-parsed mapping into a :class:`Bundle`."""
    if not isinstance(payload, dict):
        raise LoadError("顶层必须是一个 JSON 对象", path=path)
    if "entries" not in payload:
        raise LoadError("缺少 entries 数组（各来源已抽取的条目）", path=path)
    if "sources" not in payload:
        raise LoadError("缺少 sources 数组（本订单来自哪些文件）", path=path)
    entries = payload.get("entries")
    if isinstance(entries, list) and not entries:
        raise LoadError("entries 为空：没有任何可归并的条目", path=path)
    if isinstance(entries, list):
        for index, entry in enumerate(entries, 1):
            if isinstance(entry, dict):
                empty, reason = sources_empty(entry.get("source"))
                if empty and "source" not in entry:
                    raise LoadError(f"第 {index} 条条目缺少 source（出处必须三要素齐全）", path=path)
    try:
        return Bundle.model_validate(payload)
    except ValidationError as exc:
        raise LoadError("输入不符合约定结构", path=path, details=_format_validation_error(exc)) from exc


def load_bundles(directory: str | Path) -> List[Bundle]:
    """Load every bundle JSON in ``directory``, sorted by file name.

    Only files that really are bundles are loaded: a JSON document without ``entries``
    (the generator's ``manifest.json``, a ``score.json`` report, any other sidecar) is
    skipped rather than raising, so ``--in <dir>`` works on a real order drop folder.
    A directory with **no** bundle at all is still an error.
    """
    folder = Path(directory)
    if not folder.is_dir():
        raise LoadError("找不到订单目录", path=folder)
    bundles: List[Bundle] = []
    for child in sorted(folder.glob("*.json")):
        try:
            payload = json.loads(child.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict) or "entries" not in payload or "order_id" not in payload:
            continue  # a sidecar document, not an order bundle
        bundles.append(bundle_from_dict(payload, path=child))
    if not bundles:
        raise LoadError("订单目录里没有可识别的 bundle（缺少 entries / order_id 的 JSON 会被跳过）", path=folder)
    return bundles
