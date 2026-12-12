"""Unit normalisation to **integer micro-units** — never float equality.

Why integers: a value like ``1.6 mm`` reaches us as the string ``"1.6"``.  Parsing
it to ``float`` and comparing two floats (or comparing ``"1.6" == "1.60"``) is
exactly the class of bug this tool must not have.  Every numeric value is instead
converted to a count of integer micro-units:

======================  =================================  =====================
item                    display unit                       micro-units
======================  =================================  =====================
层数 layer_count        层                                  1 000 000 / 层
板厚 board_thickness    mm  (also accepts mil)              1 000 000 / mm
铜厚 copper_thickness   oz  (also accepts µm / 盎司)        34 500 / oz = 1 µm
阻抗 impedance          Ω                                   1 000 000 / Ω
公差 tolerance          mm  (accepts ``±`` / ``+/-``)       1 000 000 / mm
======================  =================================  =====================

The conversion is exact for every unit in the table: ``1.6 mm -> 1_600_000``,
``62 mil -> 1_574_800``, ``4 oz -> 138_000`` (µm), ``35 um -> 35`` (µm).  Because
the target is an integer, the only rounding left is the deliberate one at the last
step (:func:`_to_micro` rounds half-up on the decimal string, not on a float).

:func:`canonical_value` returns ``None`` when the raw text does not match the
item's ``value_pattern`` or carries a unit the spec does not know.  A ``None`` is
**not** a value: the merge engine keeps the entry, puts it in its own unit bucket
and reports it for human review — it never guesses.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Dict, Optional, Tuple

from .items import COPPER_MICRO_PER_UM, MICRO, MICRO_PER_OZ, ItemSpec, item_spec

#: Millimetres per inch, exactly (international inch).
MM_PER_INCH = Decimal("25.4")
MILS_PER_INCH = Decimal("1000")

#: Recognised spellings of a display unit -> multiplier to the item's micro-unit.
_UNIT_FACTORS: Dict[str, Dict[str, Decimal]] = {
    "board_thickness": {
        # mm -> micro-units: 1 mm = 1 000 000 micro-units, so the factor is 1e6.
        "mm": Decimal(MICRO),
        "毫米": Decimal(MICRO),
        # 1 mil = 25.4 µm = 25 400 micro-units exactly
        "mil": MM_PER_INCH / MILS_PER_INCH * Decimal(MICRO),
        "mils": MM_PER_INCH / MILS_PER_INCH * Decimal(MICRO),
        "thou": MM_PER_INCH / MILS_PER_INCH * Decimal(MICRO),
    },
    "copper_thickness": {
        # copper micro-units are nanometres: 1 µm = COPPER_MICRO_PER_UM units.
        # 1 oz = 34.5 µm = 34 500 units exactly (MICRO_PER_OZ is already in those units).
        "oz": Decimal(MICRO_PER_OZ),
        "盎司": Decimal(MICRO_PER_OZ),
        "um": Decimal(COPPER_MICRO_PER_UM),
        "µm": Decimal(COPPER_MICRO_PER_UM),
        "μm": Decimal(COPPER_MICRO_PER_UM),
        "微米": Decimal(COPPER_MICRO_PER_UM),
    },
    "layer_count": {"层": Decimal(MICRO), "l": Decimal(MICRO), "layers": Decimal(MICRO), "layer": Decimal(MICRO), "": Decimal(MICRO)},
    "impedance": {"Ω": Decimal(MICRO), "ohm": Decimal(MICRO), "ohms": Decimal(MICRO), "欧姆": Decimal(MICRO), "欧": Decimal(MICRO), "r": Decimal(MICRO), "": Decimal(MICRO)},
    "tolerance": {"mm": Decimal(MICRO), "毫米": Decimal(MICRO), "": Decimal(MICRO)},
}

#: Enum spellings -> canonical token, per item.  ``items.ItemSpec.choices`` holds the
#: canonical tokens; this table only maps the *raw* spellings onto them.
_ENUM_ALIASES: Dict[str, Dict[str, str]] = {
    "material": {
        "fr4": "FR4",
        "fr-4": "FR4",
        "fr 4": "FR4",
        "fr4 tg170": "FR4_TG170",
        "fr-4 tg170": "FR4_TG170",
        "fr4tg170": "FR4_TG170",
        "高tg170": "FR4_TG170",
        "alu": "ALUMINUM",
        "aluminum": "ALUMINUM",
        "铝基板": "ALUMINUM",
        "rogers4350": "ROGERS4350",
        "rogers 4350": "ROGERS4350",
    },
    "surface_finish": {
        "hasl": "HASL",
        "halt": "HASL",
        "喷锡": "HASL",
        "有铅喷锡": "HASL",
        "无铅": "HASL_LEADFREE",
        "无铅喷锡": "HASL_LEADFREE",
        "hasl(lf)": "HASL_LEADFREE",
        "hasl (lf)": "HASL_LEADFREE",
        "lfhasl": "HASL_LEADFREE",
        "enig": "ENIG",
        "沉金": "ENIG",
        "化学沉金": "ENIG",
        "化金": "ENIG",
        "osp": "OSP",
        "抗氧化": "OSP",
        "化学银": "IMMERSION_SILVER",
        "化学沉银": "IMMERSION_SILVER",
        "沉银": "IMMERSION_SILVER",
        "immersion silver": "IMMERSION_SILVER",
        "化学锡": "IMMERSION_TIN",
        "化学沉锡": "IMMERSION_TIN",
        "沉锡": "IMMERSION_TIN",
        "immersion tin": "IMMERSION_TIN",
    },
    "solder_mask_color": {
        "绿": "green", "绿色": "green", "green": "green",
        "黑": "black", "黑色": "black", "black": "black",
        "蓝": "blue", "蓝色": "blue", "blue": "blue",
        "红": "red", "红色": "red", "red": "red",
        "白": "white", "白色": "white", "white": "white",
    },
    "silk_color": {
        "白": "white", "白色": "white", "white": "white",
        "黑": "black", "黑色": "black", "black": "black",
        "黄": "yellow", "黄色": "yellow", "yellow": "yellow",
    },
    "acceptance_standard": {
        "ipc-a-600 class 2": "IPC_A_600_CLASS2",
        "ipc-a-600 class2": "IPC_A_600_CLASS2",
        "ipc-a-600class 2": "IPC_A_600_CLASS2",
        "ipca600 class 2": "IPC_A_600_CLASS2",
        "ipc a 600 class 2": "IPC_A_600_CLASS2",
        "class 2": "IPC_A_600_CLASS2",
        "class2": "IPC_A_600_CLASS2",
        "ipc-a-600 class 3": "IPC_A_600_CLASS3",
        "ipc-a-600 class3": "IPC_A_600_CLASS3",
        "ipca600 class 3": "IPC_A_600_CLASS3",
        "ipc a 600 class 3": "IPC_A_600_CLASS3",
        "class 3": "IPC_A_600_CLASS3",
        "class3": "IPC_A_600_CLASS3",
        "ipc-6012 class 2": "IPC_6012_CLASS2",
        "ipc6012 class 2": "IPC_6012_CLASS2",
        "ipc-6012 class 3": "IPC_A_600_CLASS3",
    },
}


@dataclass(frozen=True)
class Canonical:
    """A raw value mapped onto either an exact integer or an enum token."""

    item_key: str
    #: integer micro-units, or -1 for enum items (where ``token`` carries the value)
    micro: int
    token: str
    display: str
    #: ``canonical:<item_key>`` when unit-normalised, ``raw:<item_key>:<unit>`` otherwise
    unit_bucket: str

    @property
    def sort_key(self) -> Tuple[int, str]:
        """Deterministic ordering key (integer first, token second)."""
        return (self.micro, self.token)

    def as_dict(self) -> Dict[str, object]:
        """JSON form used in conflicts / candidates."""
        return {
            "item_key": self.item_key,
            "micro": self.micro,
            "token": self.token,
            "display": self.display,
            "unit_bucket": self.unit_bucket,
        }


def _to_micro(number_text: str, factor: Decimal) -> int:
    """``Decimal(number_text) * factor`` rounded half-up to an integer micro-unit."""
    try:
        number = Decimal(number_text)
    except InvalidOperation as exc:  # pragma: no cover - guarded by value_pattern
        raise ValueError(f"无法解析数字：{number_text!r}") from exc
    return int((number * factor).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _normalise_unit_text(unit: str) -> str:
    """Lower-case a unit spelling and drop whitespace / trailing dots.

    Greek letters are case-folded too (``Ω`` -> ``ω``), so :data:`_UNIT_ALIASES`
    maps the folded forms back to the table keys above.
    """
    folded = unit.strip().rstrip(".").strip().lower()
    return _UNIT_ALIASES.get(folded, folded)


#: Folded spellings that ``str.lower()`` produces but the tables spell differently.
_UNIT_ALIASES: Dict[str, str] = {
    "ω": "Ω",      # GREEK CAPITAL OMEGA lower-cases to small omega
    "µ": "µm",     # MICRO SIGN (U+00B5) vs GREEK SMALL MU (U+03BC)
    "μm": "µm",
}

#: The unit an item's *bare number* means (the unit its drawing field is quoted in).
#: Only used when the raw text carries no unit at all; ``board_thickness`` implies mm
#: even though ``mil`` is also accepted, because a bare thickness field is mm in every
#: real order sheet we model.
_IMPLIED_UNIT: Dict[str, str] = {
    "board_thickness": "mm",
    "tolerance": "mm",
    "copper_thickness": "um",
    "impedance": "Ω",
    "layer_count": "层",
}


def _safe_key(text: str) -> str:
    """Bucket-safe form of an unrecognised unit (no colons / spaces)."""
    cleaned = re.sub(r"\s+", "_", text.strip())
    return cleaned or "none"


def canonical_value(item_key: str, raw: str) -> Optional[Canonical]:
    """Map ``raw`` (the原文 value string) onto a :class:`Canonical` for ``item_key``.

    Returns ``None`` when the text does not match the item's ``value_pattern`` or
    carries an unrecognised unit — the caller must treat that as "unresolved, ask a
    human", never as a value (see the module docstring).
    """
    spec: ItemSpec = item_spec(item_key)
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    match = spec.pattern.match(text)
    if not match:
        if spec.is_enum and not spec.choices:
            # free-form note item (特殊工艺): the text itself is the value
            return Canonical(
                item_key=item_key,
                micro=-1,
                token=re.sub(r"\s+", " ", text),
                display=text,
                unit_bucket=f"canonical:{item_key}",
            )
        return None

    if spec.is_enum:
        # group(1) is the value token; group(0) may carry a label prefix/suffix
        # ("绿色阻焊", "丝印：黑色"), which must not reach the alias table.
        token_source = match.group(1) if match.lastindex and match.lastindex >= 1 and match.group(1) else match.group(0)
        token = _enum_token(spec, token_source, text)
        if token is None:
            return None
        return Canonical(
            item_key=item_key,
            micro=-1,
            token=token,
            display=spec.choice_label(token) if spec.choices else token,
            unit_bucket=f"canonical:{item_key}",
        )

    number_text = match.group(1)
    unit_text = match.group(2) if match.lastindex and match.lastindex >= 2 else ""
    unit_text = unit_text or ""
    table = _UNIT_FACTORS.get(item_key, {})
    unit_key = _normalise_unit_text(unit_text)
    if unit_key == "":
        # The raw text carried no unit at all (e.g. a CAD field that says "1.6").
        # Accept it only when the item has exactly one length-like unit to mean,
        # which is true for mm / oz / Ω items below (never for a mixed table).
        implied = _IMPLIED_UNIT.get(item_key)
        if implied is not None and implied in table:
            unit_key = implied
    if unit_key == "" and len(table) == 1:
        unit_key = next(iter(table))
    if unit_key == "" and item_key in table:
        # prefer the item's display unit when the raw text carried none
        display_unit = _normalise_unit_text(spec.unit)
        if display_unit in table:
            unit_key = display_unit
    if unit_key not in table:
        return None
    micro = _to_micro(number_text, table[unit_key])
    if micro < 0:
        return None
    unit_bucket = f"canonical:{item_key}"
    return Canonical(
        item_key=item_key,
        micro=micro,
        token="",
        display=_format_micro(spec, micro),
        unit_bucket=unit_bucket,
    )


def _enum_token(spec: ItemSpec, matched: str, original: str) -> Optional[str]:
    """Resolve an enum spelling to its canonical token (``None`` when unknown)."""
    aliases = _ENUM_ALIASES.get(spec.item_key, {})
    for candidate in (matched, original):
        key = re.sub(r"\s+", " ", candidate.strip()).casefold()
        if key in aliases:
            return aliases[key]
        collapsed = key.replace(" ", "").replace("-", "")
        for alias, token in aliases.items():
            if alias.replace(" ", "").replace("-", "") == collapsed:
                return token
    if not spec.choices:
        return re.sub(r"\s+", " ", original.strip())
    return None


def _format_micro(spec: ItemSpec, micro: int) -> str:
    """Human display string for an integer micro-unit count (deterministic)."""
    if spec.item_key == "copper_thickness":
        # Copper is quoted in ounces by the industry, so show oz whenever the value is
        # an exact (finite, short) number of ounces — 0.5 oz, 1 oz, 2 oz — and show µm
        # otherwise (a value typed as "34.5 µm" stays µm rather than a long decimal).
        ounces = Decimal(micro) / Decimal(MICRO_PER_OZ)
        trimmed = _trim(ounces)
        if "." not in trimmed or len(trimmed.split(".")[1]) <= 2:
            return f"{trimmed} oz"
        microns = Decimal(micro) / Decimal(COPPER_MICRO_PER_UM)
        return f"{_trim(microns)} µm"
    if spec.item_key == "tolerance":
        value = Decimal(micro) / Decimal(MICRO)
        return f"±{_trim(value)} mm"
    value = Decimal(micro) / Decimal(MICRO)
    if spec.item_key == "board_thickness":
        return f"{_trim(value)} mm"
    if spec.item_key == "impedance":
        return f"{_trim(value)} Ω"
    if spec.item_key == "layer_count":
        return f"{_trim(value)} 层"
    return f"{_trim(value)} {spec.unit}"  # pragma: no cover - table is exhaustive


def _trim(value: Decimal) -> str:
    """Render a Decimal without trailing zeros (``1.600`` -> ``1.6``, ``2.000`` -> ``2``)."""
    text = format(value.normalize(), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def unit_bucket_for(item_key: str, raw: str) -> str:
    """The unit bucket a raw value belongs to.

    ``canonical:<item_key>`` when the value could be normalised; otherwise
    ``raw:<item_key>:<unit>`` so that an unrecognisable value forms its own bucket
    and can never be silently equated with a normalised one.
    """
    canonical = canonical_value(item_key, raw)
    if canonical is not None:
        return canonical.unit_bucket
    text = str(raw).strip()
    trailing = re.search(r"([^\d\s\.\-±+/]+)$", text)
    unit = _normalise_unit_text(trailing.group(1)) if trailing else "none"
    return f"raw:{item_key}:{_safe_key(unit)}"


def values_equal(left: Canonical, right: Canonical) -> bool:
    """Integer/token equality — the only equality this package uses for values."""
    if left.item_key != right.item_key:
        return False
    if left.unit_bucket != right.unit_bucket:
        return False
    if left.token and right.token:
        return left.token == right.token
    return left.micro == right.micro


def micro_to_display(item_key: str, micro: int) -> str:  # pragma: no cover - helper
    """Display string for an integer micro-unit count against the item's unit."""
    return _format_micro(item_spec(item_key), micro)


def unit_factor_table() -> Dict[str, Dict[str, str]]:
    """Exact conversion factors, for the generated item-table document."""
    return {
        item_key: {unit: format(factor, "f") for unit, factor in units.items()}
        for item_key, units in _UNIT_FACTORS.items()
    }
