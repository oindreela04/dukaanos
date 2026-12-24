"""Decimal-safe money helpers and Indian number formatting.

Money is never stored or computed as float.  Values are quantised to paise
(2 decimals) and serialised as plain decimal strings ("500.00").
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

TWO = Decimal("0.01")
THREE = Decimal("0.001")
ZERO = Decimal("0.00")

# Sanity caps: a single kirana transaction above Rs 10 crore is treated as a
# mis-hearing, not a real entry.
MAX_AMOUNT = Decimal("100000000.00")
MAX_QTY = Decimal("1000000")

MONEY_WORD = {"bn-IN": "টাকা", "hi-IN": "रुपये", "en-IN": "rupees"}

_DIGITS = {
    "bn-IN": "০১২৩৪৫৬৭৮৯",
    "hi-IN": "०१२३४५६७८९",
    "en-IN": "0123456789",
}

_TRANSLATE = {
    lang: str.maketrans("0123456789", digits) for lang, digits in _DIGITS.items()
}


def to_decimal(value: Any) -> Decimal | None:
    """Best-effort conversion of a str/int/float/Decimal to Decimal."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        return None
    text = str(value).strip().replace(",", "").replace("₹", "").replace("Rs.", "").replace("Rs", "").strip()
    if not text:
        return None
    try:
        return Decimal(text)
    except (InvalidOperation, ValueError):
        return None


def q2(value: Any) -> Decimal:
    return to_decimal(value).quantize(TWO, rounding=ROUND_HALF_UP)  # type: ignore[union-attr]


def q3(value: Any) -> Decimal:
    return to_decimal(value).quantize(THREE, rounding=ROUND_HALF_UP)  # type: ignore[union-attr]


def parse_money(value: Any) -> Decimal | None:
    """Parse a money value, rounded to paise. Returns None if not numeric."""
    d = to_decimal(value)
    if d is None:
        return None
    return d.quantize(TWO, rounding=ROUND_HALF_UP)


def parse_qty(value: Any) -> Decimal | None:
    d = to_decimal(value)
    if d is None:
        return None
    return d.quantize(THREE, rounding=ROUND_HALF_UP)


def money_str(value: Any) -> str:
    """Canonical storage/transport representation: '500.00'."""
    return f"{q2(value):.2f}"


def qty_str(value: Any) -> str:
    """Canonical quantity string: '2', '2.5', '0.25' (up to 3 decimals)."""
    d = q3(value)
    s = format(d, "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s or "0"


def indian_group(integer_part: str) -> str:
    """Group digits the Indian way: 1234567 -> 12,34,567."""
    if len(integer_part) <= 3:
        return integer_part
    head, tail = integer_part[:-3], integer_part[-3:]
    groups: list[str] = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups + [tail])


def translate_digits(text: str, lang: str) -> str:
    return text.translate(_TRANSLATE.get(lang, _TRANSLATE["en-IN"]))


def format_number(value: Any, lang: str, *, decimals: int | None = None, grouping: bool = True) -> str:
    """Format a number for speech in the given language.

    decimals=None -> up to 2 decimals, trailing zeros stripped (500, 12.5).
    """
    d = to_decimal(value)
    if d is None:
        return ""
    if decimals is None:
        d = d.quantize(TWO, rounding=ROUND_HALF_UP)
        s = format(d, "f")
        if "." in s:
            s = s.rstrip("0").rstrip(".")
    else:
        quantum = Decimal(1).scaleb(-decimals)
        s = format(d.quantize(quantum, rounding=ROUND_HALF_UP), "f")
    negative = s.startswith("-")
    s = s.lstrip("-")
    if "." in s:
        ip, fp = s.split(".", 1)
    else:
        ip, fp = s, ""
    if grouping:
        ip = indian_group(ip)
    out = ip + ("." + fp if fp else "")
    if negative:
        out = "-" + out
    return translate_digits(out, lang)


def format_qty(value: Any, lang: str) -> str:
    """Quantity for speech: up to 3 decimals, trailing zeros stripped."""
    d = q3(value)
    s = format(d, "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return translate_digits(s or "0", lang)


def format_money(value: Any, lang: str) -> str:
    """e.g. bn: '৫০০ টাকা', hi: '500 रुपये', en: '500 rupees'."""
    return f"{format_number(value, lang)} {MONEY_WORD.get(lang, 'rupees')}"


def format_money_amount(value: Any, lang: str) -> str:
    """Amount without the currency word (templates add 'টাকা'/'रुपये')."""
    return format_number(value, lang)
