"""Domain models (pydantic v2).

The traceability rule of ticket 4621 is enforced *by the model*, not by a test that
somebody could forget to update:

* :class:`Source` requires ``file``, ``location`` and ``quote`` — the three pieces
  of provenance the ticket asks for (「出处，写到文件名 + 页码或图层…」).
* :class:`Requirement` has a ``sources`` list that must be **non-empty**; its
  constructor raises :class:`InvalidRequirement` (a ``ValueError``) when it is
  empty.  A requirement that cannot be traced does not exist.
* :class:`MergedRequirement` adds the ticket-specific row fields ``item``,
  ``value``, ``sources`` and ``conflict``, and refuses to be ``confirmed`` while
  it carries conflicting candidates — that is the "never silently merge" invariant
  in the type system rather than in a comment.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

#: Status vocabulary of the ticket (输出约定): ``confirmed`` / ``needs_review``.
STATUS_CONFIRMED = "confirmed"
STATUS_NEEDS_REVIEW = "needs_review"
VALID_STATUSES = (STATUS_CONFIRMED, STATUS_NEEDS_REVIEW)

#: Why a merged row ended up in ``needs_review``.
REVIEW_CONFLICT = "conflict"
REVIEW_UNRESOLVED_VALUE = "unresolved_value"
REVIEW_UNSPECIFIED_ITEM = "unspecified_item"


class InvalidRequirement(ValueError):
    """Raised when a :class:`Requirement` is constructed without traceable sources."""


class TraceabilityError(InvalidRequirement):
    """Marker used inside pydantic validators (re-raised as :class:`InvalidRequirement`)."""


class Source(BaseModel):
    """One piece of provenance: which file, where in it, and the original text."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    file: str = Field(min_length=1, description="来源文件名，例如 order_01_altium.frag.json")
    location: str = Field(
        min_length=1,
        description="文件内的位置：PDF 写 p3 图层 Layer1；邮件写「第2封 第3段」；图纸写 DWG R12",
    )
    quote: str = Field(min_length=1, description="原文摘录（与文件内容逐字一致）")
    source_type: str = Field(
        default="unknown",
        description="altium / cad / pdf / email / handwritten / other",
    )
    coordinates: Optional[str] = Field(
        default=None, description="可选的位置坐标（有就给，例如 X=12.5mm,Y=30.0mm）"
    )

    @field_validator("file", "location", "quote", mode="before")
    @classmethod
    def _strip_text(cls, value: Any) -> Any:
        """Reject whitespace-only strings early (a blank quote is not a quote)."""
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                raise ValueError("出处字段不能为空（file / location / quote 三要素齐全）")
            return stripped
        return value

    def as_dict(self) -> Dict[str, Any]:
        """JSON form used in the exported requirement list."""
        payload: Dict[str, Any] = {
            "file": self.file,
            "location": self.location,
            "quote": self.quote,
            "source_type": self.source_type,
        }
        if self.coordinates:
            payload["coordinates"] = self.coordinates
        return payload


class Sources:
    """A list of :class:`Source` that refuses to be empty.

    A plain ``list`` cannot express "at least one"; this small wrapper can, and it
    keeps the pydantic model honest when the list arrives from JSON.
    """

    def __init__(self, items: Any) -> None:
        if isinstance(items, Sources):
            items = items.items
        if items is None:
            raise InvalidRequirement("requirement 必须至少有一个 sources（出处 + 原文摘录）")
        if isinstance(items, (str, bytes)) or not isinstance(items, (list, tuple)):
            items = [items]
        parsed = [item if isinstance(item, Source) else Source.model_validate(item) for item in items]
        if not parsed:
            raise InvalidRequirement("requirement 必须至少有一个 sources（出处 + 原文摘录）")
        self.items: List[Source] = parsed

    def __iter__(
        self,
    ):
        """Iterate the sources in input order."""
        return iter(self.items)

    def __len__(self) -> int:
        """Number of sources."""
        return len(self.items)

    def __getitem__(self, index: int) -> Source:
        """Index access."""
        return self.items[index]

    def __eq__(self, other: object) -> bool:
        """Structural equality against another Sources / list of Source."""
        if isinstance(other, Sources):
            return self.items == other.items
        if isinstance(other, (list, tuple)):
            return self.items == list(other)
        return NotImplemented

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Sources({self.items!r})"

    def as_list(self) -> List[Dict[str, Any]]:
        """JSON form (list of source dicts)."""
        return [source.as_dict() for source in self.items]

    @classmethod
    def __get_pydantic_core_schema__(cls, source_type: Any, handler: Any) -> Any:
        """Teach pydantic v2 to (de)serialise this wrapper like ``list[Source]``."""
        from pydantic_core import core_schema

        def _validate(value: Any) -> "Sources":
            return cls(value)

        list_schema = core_schema.list_schema(core_schema.is_instance_schema(Source))
        return core_schema.no_info_plain_validator_function(
            _validate,
            serialization=core_schema.plain_serializer_function_ser_schema(
                lambda value: value.as_list(),
                info_arg=False,
                return_schema=core_schema.list_schema(core_schema.dict_schema()),
            ),
            json_schema_input_schema=list_schema,
        )


class Requirement(BaseModel):
    """One extracted requirement entry, as it arrived from one file.

    The constructor raises :class:`InvalidRequirement` when ``sources`` is empty or
    missing — provenance is not optional (criterion #2, and the bid's promise that
    "empty sources is rejected by the model").
    """

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    item_key: str = Field(min_length=1)
    raw_value: str = Field(min_length=1)
    sources: Sources

    @model_validator(mode="before")
    @classmethod
    def _coerce_sources(cls, data: Any) -> Any:
        """Wrap / validate ``sources`` before the field validator runs."""
        if isinstance(data, dict):
            payload = dict(data)
            if "sources" in payload:
                payload["sources"] = Sources(payload["sources"])
            return payload
        return data

    def __init__(self, **data: Any) -> None:
        """Build the requirement; an empty ``sources`` raises :class:`InvalidRequirement`.

        pydantic would report a ``ValidationError`` (a ``ValueError`` subclass, but not
        the documented type and full of schema URLs), so the traceability rule is
        checked here first and re-raised as the documented exception.
        """
        try:
            super().__init__(**data)
        except ValidationError as exc:
            if any(error.get("type") == "value_error" and "sources" in str(error.get("msg", "")) for error in exc.errors()):
                raise InvalidRequirement(
                    "requirement 必须至少有一个 sources（出处 + 原文摘录）；空出处的条目不可交付"
                ) from None
            raise

    @property
    def source_list(self) -> List[Source]:
        """The sources as a plain list."""
        return list(self.sources.items)

    def as_dict(self) -> Dict[str, Any]:
        """JSON form."""
        return {
            "item_key": self.item_key,
            "raw_value": self.raw_value,
            "sources": self.sources.as_list(),
        }


class Candidate(BaseModel):
    """One distinct value found inside a merge bucket, with every place it appears."""

    model_config = ConfigDict(extra="forbid")

    value: str = Field(description="归一化后的取值（display 形式）")
    canonical_micro: int = Field(default=-1, description="整数微单位；枚举型为 -1")
    canonical_token: str = Field(default="", description="枚举型取值 token；数值型为空")
    sources: Sources

    def as_dict(self) -> Dict[str, Any]:
        """JSON form."""
        return {
            "value": self.value,
            "canonical_micro": self.canonical_micro,
            "canonical_token": self.canonical_token,
            "sources": self.sources.as_list(),
        }


class Conflict(BaseModel):
    """A bucket whose entries disagree — the tool must never collapse them."""

    model_config = ConfigDict(extra="forbid")

    item_key: str
    item: str
    unit_bucket: str
    kind: str = Field(description="conflict_point 的埋点类型：repeated / handwritten / email / contradiction / unspecified")
    candidates: List[Candidate] = Field(min_length=2)
    reason: str = ""

    def as_dict(self) -> Dict[str, Any]:
        """JSON form."""
        return {
            "item_key": self.item_key,
            "item": self.item,
            "unit_bucket": self.unit_bucket,
            "kind": self.kind,
            "reason": self.reason,
            "candidates": [candidate.as_dict() for candidate in self.candidates],
        }


class MergedRequirement(BaseModel):
    """One row of the 订单要求清单 (the merged, traceable requirement list)."""

    model_config = ConfigDict(extra="forbid")

    item_key: str
    item: str = Field(description="要求项中文名")
    value: Optional[str] = Field(default=None, description="最终取值（带单位）；冲突时为 None")
    status: str = Field(description="confirmed / needs_review")
    conflict: bool = Field(default=False, description="是否冲突")
    sources: Sources = Field(description="全部出处（每处带各自原文摘录）")
    candidates: List[Candidate] = Field(default_factory=list)
    overrides: List[Dict[str, Any]] = Field(
        default_factory=list, description="被显式覆盖（以本邮件为准）压掉的其他说法"
    )
    review_reason: Optional[str] = None
    unresolved: List[Dict[str, Any]] = Field(
        default_factory=list, description="无法归一化的原文取值（单位无法识别等），交人工判断"
    )

    @field_validator("status")
    @classmethod
    def _status_in_vocabulary(cls, value: str) -> str:
        """Only the ticket's two statuses are allowed."""
        if value not in VALID_STATUSES:
            raise ValueError(f"status 必须是 {' / '.join(VALID_STATUSES)}，收到 {value!r}")
        return value

    @model_validator(mode="after")
    def _never_confirm_a_conflict(self) -> "MergedRequirement":
        """A row carrying conflicting candidates can never be ``confirmed``."""
        if self.conflict and self.status == STATUS_CONFIRMED:
            raise ValueError("冲突条目不允许标为 confirmed：工具不得替客户选一个值")
        if self.conflict and self.value is not None:
            raise ValueError("冲突条目不得带单一最终取值（必须列出全部候选值交人工判断）")
        return self

    @property
    def citations(self) -> int:
        """How many distinct sources this row cites."""
        return len(self.sources)

    def as_dict(self) -> Dict[str, Any]:
        """JSON form (the row the ticket prescribes)."""
        return {
            "item_key": self.item_key,
            "item": self.item,
            "value": self.value,
            "status": self.status,
            "conflict": self.conflict,
            "sources": self.sources.as_list(),
            "candidates": [candidate.as_dict() for candidate in self.candidates],
            "overrides": list(self.overrides),
            "review_reason": self.review_reason,
            "unresolved": list(self.unresolved),
        }


class MissingItem(BaseModel):
    """One requirement item that no source mentions anywhere (「未提及」)."""

    model_config = ConfigDict(extra="forbid")

    item_key: str
    item: str
    action: str

    def as_dict(self) -> Dict[str, Any]:
        """JSON form."""
        return {"item_key": self.item_key, "item": self.item, "action": self.action}


def validate_status(status: str) -> str:
    """Raise when ``status`` is outside the ticket's vocabulary; return it otherwise."""
    if status not in VALID_STATUSES:
        raise ValueError(f"status 必须是 {' / '.join(VALID_STATUSES)}，收到 {status!r}")
    return status


def sources_empty(sources: Any) -> Tuple[bool, str]:
    """``(is_empty, reason)`` helper used by the loader to word its error message."""
    if sources is None:
        return True, "缺少 sources 字段"
    if isinstance(sources, (list, tuple)) and len(sources) == 0:
        return True, "sources 为空列表"
    return False, ""
