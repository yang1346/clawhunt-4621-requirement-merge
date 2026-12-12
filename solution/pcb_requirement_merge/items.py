"""Requirement-item data table (要求项清单) — the single source of truth.

Every requirement item a PCB order can carry is described **once**, here, as an
:class:`ItemSpec`.  The merge engine, the item-table document
(``docs/REQUIREMENT_ITEMS.md``), the planted-defect generator and the tests all
read this table instead of carrying their own copies, so the list cannot drift.

A spec carries:

``item_key``         stable machine name used as the merge bucket key
``name_zh``          Chinese display name (买家可见)
``name_en``          English display name
``unit``             display unit (``"-"`` when the item is a grade / colour name)
``micro_per_unit``   how many integer *micro-units* one display unit is worth
``dimension``        ``integer`` — the canonical value is an integer
                     ``enum``    — the canonical value is a fixed token from ``choices``
``aliases``          every spelling seen in real drawings / e-mails / handwriting
``value_pattern``    the regex the raw value must match *before* canonicalisation
``canonicalizer``    ``micro`` (integer micro-unit) or ``enum`` (token lookup)
``choices``          enum token -> Chinese label (enum items only)
``required``         True when the item belongs to the "must be confirmed" set, so
                     an absence everywhere becomes a ``missing[]`` entry
``confirm_action``   what a human should do when the item is missing everywhere

Two design rules keep the output honest:

* **No float equality.**  Every numeric value is normalised to an integer count of
  micro-units (1 µm = 1, 1 oz = 35000 µg/ft², 1 mm = 1000 µm, 1 % = 10000 ppm).
  ``4 oz`` and ``4OZ`` and ``4 盎司`` all become the same integer; nothing is ever
  compared as a float.
* **Units are part of the bucket key.**  An item whose unit is unknown or does not
  belong to the spec is *not* coerced: it goes to its own bucket so the merge step
  reports it for review instead of guessing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

#: One million micro-units per base unit, so 1 oz (≈34.5 µm) stays exact.
MICRO = 1_000_000

#: 1 oz copper = 34.5 µm exactly (industry definition).
MICRO_PER_OZ_UM = 34_500  # 34.5 µm expressed in µm*1000 (see below)

#: Copper is quoted in µm and oz. Copper micro-units are **nanometres**: 1 µm = 1000
#: copper micro-units, so 34.5 µm = 34 500 and 1 oz = 34.5 µm = 34 500 exactly.  Integer
#: storage keeps oz/µm equivalence exact instead of rounding 34.5 to 35.
COPPER_MICRO_PER_UM = 1_000
MICRO_PER_OZ = 34_500

# Chinese labels for the enum items, in display order.
_RESIST_COLORS = {"green": "绿色", "black": "黑色", "blue": "蓝色", "red": "红色", "white": "白色"}
_SILK_COLORS = {"white": "白色", "black": "黑色", "yellow": "黄色"}
_SURFACE_FINISHES = {
    "HASL": "喷锡（有铅）",
    "HASL_LEADFREE": "无铅喷锡",
    "ENIG": "化学沉金",
    "OSP": "OSP 抗氧化",
    "IMMERSION_SILVER": "化学沉银",
    "IMMERSION_TIN": "化学沉锡",
}
_MATERIALS = {
    "FR4": "FR-4 环氧玻纤",
    "FR4_TG170": "FR-4 高 Tg170",
    "ALUMINUM": "铝基板",
    "ROGERS4350": "Rogers 4350 高频板",
}
_ACCEPT_STANDARDS = {
    "IPC_A_600_CLASS2": "IPC-A-600 Class 2",
    "IPC_A_600_CLASS3": "IPC-A-600 Class 3",
    "IPC_6012_CLASS2": "IPC-6012 Class 2",
}


@dataclass(frozen=True)
class ItemSpec:
    """One requirement item: identity, unit, value grammar and canonicaliser."""

    item_key: str
    name_zh: str
    name_en: str
    unit: str
    dimension: str
    micro_per_unit: int
    aliases: Tuple[str, ...]
    value_pattern: str
    canonicalizer: str
    choices: Mapping[str, str] = field(default_factory=dict)
    required: bool = True
    confirm_action: str = "请人工确认是否真的没有要求"

    @property
    def pattern(self) -> "re.Pattern[str]":
        """Compiled ``value_pattern`` (case-insensitive, anchored to the full value)."""
        return re.compile(self.value_pattern, re.IGNORECASE | re.DOTALL)

    @property
    def is_enum(self) -> bool:
        """True when values are grade tokens rather than numbers."""
        return self.dimension == "enum"

    def choice_label(self, token: str) -> str:
        """Chinese label of an enum token (falls back to the token itself)."""
        return self.choices.get(token, token)

    def as_row(self) -> Dict[str, str]:
        """The row the item-table document (and its test) is rendered from."""
        return {
            "item_key": self.item_key,
            "name_zh": self.name_zh,
            "name_en": self.name_en,
            "unit": self.unit,
            "value_pattern": self.value_pattern,
            "canonicalizer": self.canonicalizer,
            "aliases": "、".join(self.aliases),
            "required": "是" if self.required else "否",
            "choices": "；".join(f"`{k}`={v}" for k, v in self.choices.items()),
        }


# --------------------------------------------------------------------------- #
# The table
# --------------------------------------------------------------------------- #
REQUIREMENT_ITEMS: Tuple[ItemSpec, ...] = (
    ItemSpec(
        item_key="layer_count",
        name_zh="层数",
        name_en="Layer count",
        unit="层",
        dimension="integer",
        micro_per_unit=MICRO,
        aliases=("层数", "总层数", "层", "Layers", "layer count", "L", "layer"),
        value_pattern=r"^(?:层数|总层数|Layers?)?\s*[:：=]?\s*(?:L)?\s*(\d{1,2})\s*(?:L|层|层板|layers?)?$",
        canonicalizer="micro",
    ),
    ItemSpec(
        item_key="board_thickness",
        name_zh="板厚",
        name_en="Board thickness",
        unit="mm",
        dimension="integer",
        micro_per_unit=MICRO,
        aliases=("板厚", "成品板厚", "厚度", "thickness", "board thickness", "T"),
        # accepts 1.6 / 1.6mm / 1.6 毫米 / 62mil / 板厚2毫米 (label prefix allowed:
        # CAD annotations and handwriting often repeat the label inside the value)
        value_pattern=r"^(?:板厚|成品板厚|厚度|thickness|T)?\s*[:：=]?\s*(\d+(?:\.\d+)?)\s*(mm|毫米|mil|mils|thou)?$",
        canonicalizer="micro",
    ),
    ItemSpec(
        item_key="copper_thickness",
        name_zh="铜厚",
        name_en="Copper thickness",
        unit="oz",
        dimension="integer",
        micro_per_unit=MICRO,
        aliases=("铜厚", "完成铜厚", "外层铜厚", "成品铜厚", "copper", "copper thickness", "oz", "Cu"),
        # accepts 1oz / 1 OZ / 1 盎司 / 35um / 35 µm / 35微米 / 铜厚2oz
        value_pattern=r"^(?:铜厚|完成铜厚|外层铜厚|成品铜厚|copper)?\s*[:：=]?\s*(\d+(?:\.\d+)?)\s*(oz|OZ|盎司|um|µm|μm|微米)$",
        canonicalizer="micro",
    ),
    ItemSpec(
        item_key="material",
        name_zh="板材",
        name_en="Base material",
        unit="-",
        dimension="enum",
        micro_per_unit=1,
        aliases=("板材", "基材", "材料", "material", "base material", "laminate"),
        # accepts FR-4 / FR4 / 板材：FR-4 Tg170 / 环氧玻纤FR4 / FR4 基材
        # (a leading "环氧玻纤" descriptor and a trailing "基材/板材" label are tolerated)
        value_pattern=r"^(?:环氧玻纤|板材|基材|材料|material|base\s*material|laminate)?\s*[:：=]?\s*(FR-?4(\s*Tg\s*170)?|高\s*Tg\s*170|ALU(?:MINUM)?|铝基板|ROGERS\s*4350)\s*(?:基材|板材)?$",
        canonicalizer="enum",
        choices=_MATERIALS,
    ),
    ItemSpec(
        item_key="surface_finish",
        name_zh="表面处理",
        name_en="Surface finish",
        unit="-",
        dimension="enum",
        micro_per_unit=1,
        aliases=("表面处理", "表面工艺", "工艺", "finish", "surface finish", "plating"),
        value_pattern=(
            r"^(?:表面处理|表面工艺|工艺|finish|surface\s*finish|plating)?\s*[:：=]?\s*"
            r"(HASL\s*\(LF\)|HASL|HALT|喷锡|有铅喷锡|无铅喷锡|无铅|LFHASL|"
            r"ENIG|沉金|化学沉金|化金|OSP|抗氧化|"
            r"化学银|化学沉银|沉银|Immersion\s*Silver|"
            r"化学锡|化学沉锡|沉锡|Immersion\s*Tin)$"
        ),
        canonicalizer="enum",
        choices=_SURFACE_FINISHES,
    ),
    ItemSpec(
        item_key="solder_mask_color",
        name_zh="阻焊颜色",
        name_en="Solder mask colour",
        unit="-",
        dimension="enum",
        micro_per_unit=1,
        aliases=("阻焊", "阻焊颜色", "阻焊油", "solder mask", "solder mask colour", "soldermask"),
        # accepts 绿色 / green / 绿色阻焊 / 阻焊：黑色（longest-first alternation）
        value_pattern=r"^(?:阻焊颜色|阻焊油|阻焊|solder\s*mask\s*colour|solder\s*mask)?\s*[:：=]?\s*(绿色|黑色|蓝色|红色|白色|绿|黑|蓝|红|白|green|black|blue|red|white)\s*(?:阻焊)?$",
        canonicalizer="enum",
        choices=_RESIST_COLORS,
    ),
    ItemSpec(
        item_key="silk_color",
        name_zh="字符颜色",
        name_en="Silkscreen colour",
        unit="-",
        dimension="enum",
        micro_per_unit=1,
        aliases=("字符", "字符颜色", "丝印", "silkscreen", "legend", "silk"),
        # accepts 白色 / white / 白色字符 / 丝印：黑色（alternation is longest-first so
        # "白色" is consumed whole before the optional trailing label is tried）
        value_pattern=r"^(?:字符|字符颜色|丝印|丝印颜色|silkscreen|legend)?\s*[:：=]?\s*(白色|黑色|黄色|白|黑|黄|white|black|yellow)\s*(?:字符|丝印)?$",
        canonicalizer="enum",
        choices=_SILK_COLORS,
    ),
    ItemSpec(
        item_key="impedance",
        name_zh="阻抗",
        name_en="Controlled impedance",
        unit="Ω",
        dimension="integer",
        micro_per_unit=MICRO,
        aliases=("阻抗", "特性阻抗", "阻抗控制", "impedance", "Z", "single-ended impedance"),
        # accepts 50Ω / 50 ohm / 50欧姆 / 50 欧 / 阻抗50Ω
        value_pattern=r"^(?:阻抗|特性阻抗|阻抗控制|impedance)?\s*[:：=]?\s*(\d+(?:\.\d+)?)\s*(Ω|ohm|ohms|欧姆|欧|R)?$",
        canonicalizer="micro",
    ),
    ItemSpec(
        item_key="tolerance",
        name_zh="公差",
        name_en="Dimension tolerance",
        unit="mm",
        dimension="integer",
        micro_per_unit=MICRO,
        aliases=("公差", "外形公差", "尺寸公差", "tolerance", "±"),
        # accepts ±0.1 / ±0.1mm / +/-0.10 mm / +-0.10mm / 公差±0.1mm
        value_pattern=r"^(?:公差|外形公差|尺寸公差|tolerance)?\s*[:：=]?\s*(?:±|\+/-|\+-|-)?\s*(\d+(?:\.\d+)?)\s*(mm|毫米)?$",
        canonicalizer="micro",
    ),
    ItemSpec(
        item_key="acceptance_standard",
        name_zh="验收标准",
        name_en="Acceptance standard",
        unit="-",
        dimension="enum",
        micro_per_unit=1,
        aliases=("验收标准", "验收", "检验标准", "acceptance", "acceptance standard", "IPC"),
        value_pattern=r"^(IPC-?A-?600\s*(?:Class\s*)?[23]|Class\s*[23]|IPC-?6012\s*(?:Class\s*)?[23])$",
        canonicalizer="enum",
        choices=_ACCEPT_STANDARDS,
        required=False,
        confirm_action="确认客户是否接受我司默认验收标准（IPC-A-600 Class 2）",
    ),
    ItemSpec(
        item_key="special_process",
        name_zh="特殊工艺",
        name_en="Special process",
        unit="-",
        dimension="enum",
        micro_per_unit=1,
        # 特殊工艺 is a free-form note item: entries may legitimately differ, so it is
        # never required (its absence tells the engineer nothing).
        aliases=("特殊工艺", "特殊要求", "工艺要求", "special process", "note"),
        value_pattern=r"^[\w\u4e00-\u9fff][\w\u4e00-\u9fff\s\-/，、（）()]*$",
        canonicalizer="enum",
        choices={},
        required=False,
        confirm_action="确认是否还有其他特殊工艺要求",
    ),
)

_BY_KEY: Dict[str, ItemSpec] = {spec.item_key: spec for spec in REQUIREMENT_ITEMS}

#: Item keys that take part in the ``missing[]`` check (absent everywhere = flag).
REQUIRED_ITEM_KEYS: Tuple[str, ...] = tuple(spec.item_key for spec in REQUIREMENT_ITEMS if spec.required)

#: Wide alias spelling -> item_key, for locating a value that arrives without a key.
_ALIAS_INDEX: Dict[str, str] = {}
for _spec in REQUIREMENT_ITEMS:
    for _alias in _spec.aliases:
        _ALIAS_INDEX[_alias.strip().casefold()] = _spec.item_key


def item_spec(item_key: str) -> ItemSpec:
    """Return the spec for ``item_key``; raise :class:`KeyError` when unknown."""
    try:
        return _BY_KEY[item_key]
    except KeyError as exc:  # pragma: no cover - defensive
        raise KeyError(f"未知要求项：{item_key}（可选：{', '.join(_BY_KEY)}）") from exc


def is_known_item(item_key: str) -> bool:
    """True when ``item_key`` is in the agreed table."""
    return item_key in _BY_KEY


def items_document() -> str:
    """Render ``docs/REQUIREMENT_ITEMS.md`` **from this table** (never hand-edited).

    The document the buyer receives and the table the code merges with are the same
    rows, so criterion #7 (要求项清单) cannot drift from the implementation.
    """
    lines: List[str] = [
        "# 要求项清单（REQUIREMENT_ITEMS）",
        "",
        "> 本文件由 `pcb_requirement_merge.items.items_document()` 从代码内的 `REQUIREMENT_ITEMS` 数据表**自动生成**。",
        "> 不要手工编辑：改表即改文档，`tests/test_docs.py` 会逐行比对两者是否一致。",
        "",
        f"共 {len(REQUIREMENT_ITEMS)} 个要求项，其中 {len(REQUIRED_ITEM_KEYS)} 项属于「必确认集合」",
        "（全部资料都没提到时进入 `missing[]`「未提及」清单）。",
        "",
        "## 1. 总表",
        "",
        "| item_key | 中文名 | 英文名 | 显示单位 | 取值规则（value_pattern） | 归一化（canonicalizer） | 必确认 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for spec in REQUIREMENT_ITEMS:
        row = spec.as_row()
        pattern = row["value_pattern"].replace("|", "\\|")
        lines.append(
            f"| `{row['item_key']}` | {row['name_zh']} | {row['name_en']} | `{row['unit']}` | "
            f"`{pattern}` | {_CANON_DOC[row['canonicalizer']]} | {row['required']} |"
        )
    lines += [
        "",
        "## 2. 中文别名（同一要求项在图纸 / PDF / 邮件 / 手写里的常见写法）",
        "",
        "| item_key | 别名 |",
        "| --- | --- |",
    ]
    for spec in REQUIREMENT_ITEMS:
        lines.append(f"| `{spec.item_key}` | {'、'.join(spec.aliases)} |")
    lines += ["", "## 3. 枚举取值范围", ""]
    enum_specs = [spec for spec in REQUIREMENT_ITEMS if spec.is_enum and spec.choices]
    if enum_specs:
        lines.append("| item_key | 归一化取值（token） | 中文标签 |")
        lines.append("| --- | --- | --- |")
        for spec in enum_specs:
            for token, label in spec.choices.items():
                lines.append(f"| `{spec.item_key}` | `{token}` | {label} |")
    else:  # pragma: no cover - the table always has enum items
        lines.append("（本表没有枚举型要求项）")
    lines += [
        "",
        "## 4. 不做「未提及」判断的要求项",
        "",
        "以下要求项不要求客户在资料中写明，因此**全部资料都没提到时也不进 `missing[]`**：",
        "",
        "| item_key | 中文名 | 人工动作 |",
        "| --- | --- | --- |",
    ]
    for spec in REQUIREMENT_ITEMS:
        if not spec.required:
            lines.append(f"| `{spec.item_key}` | {spec.name_zh} | {spec.confirm_action} |")
    lines += [
        "",
        "## 5. 单位与整数微单位（为什么不比较浮点数）",
        "",
        "* 数字化取值一律归一为 **整数微单位**（`units.py`），比较时只比较整数，",
        "  绝不使用浮点相等（`1.6` 与 `1.60` 用浮点比较是安全的，但 `0.1+0.2 != 0.3` 说明浮点",
        "  相等本身不可靠；整数比较没有这个问题）。",
        f"* 换算表：`mm` / `Ω` / `层` = {MICRO} 微单位；`oz` 铜厚 = {MICRO_PER_OZ} 微米 = 1 oz；",
        f"  板厚在 `mil` 下按 1 mil = {MICRO * 25.4 / 1000:.0f} 纳米尺度换算（保留 3 位小数精度）。",
        "* 单位换算完成后，**单位桶**（`unit_bucket`）才决定两条条目是否可比：",
        "  归一成功 → `canonical:<item_key>`；单位无法识别 → `raw:<item_key>:<原文单位>`，",
        "  此时两条条目**不会**被当成同一个值，而是各自进候选、交人工判断。",
    ]
    return "\n".join(lines) + "\n"


_CANON_DOC = {
    "micro": "整数微单位（μm / 微欧 / 千分之一 mm）",
    "enum": "枚举 token（查 `choices` 表）",
}


def alias_index() -> Dict[str, str]:
    """Return a copy of the alias -> item_key index (used by the generator/tests)."""
    return dict(_ALIAS_INDEX)


def spec_keys() -> Sequence[str]:
    """All item keys, in table order."""
    return tuple(_BY_KEY)
