"""Deterministic money (integer paise) and quantity (integer milli-units) helpers.
No floating-point arithmetic ever touches financial totals.
"""
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

MAX_PAISE = 10_00_00_000_00  # ₹1 crore ceiling for a single entry
MAX_MILLI = 10_00_000 * 1000

_BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_HI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


class MoneyError(ValueError):
    pass


def _clean_num_str(value) -> str:
    s = str(value).translate(_BN_DIGITS).translate(_HI_DIGITS)
    return re.sub(r"[₹,\s]|rs\.?|inr|টাকা|रुपये|रुपए|rupees?", "", s, flags=re.IGNORECASE).strip()


def to_paise(value, *, allow_zero: bool = True) -> int | None:
    """Convert a rupee amount ('100', '99.50', 100, '৫০০', '₹1,200') to integer paise."""
    if value is None or value == "":
        return None
    s = _clean_num_str(value)
    if not s:
        return None
    try:
        d = Decimal(s)
    except InvalidOperation as e:
        raise MoneyError(f"Not a valid amount: {value!r}") from e
    if not d.is_finite():
        raise MoneyError(f"Not a valid amount: {value!r}")
    paise = int((d * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if paise < 0 or (not allow_zero and paise == 0):
        raise MoneyError("Amount must be positive" if not allow_zero else "Amount cannot be negative")
    if paise > MAX_PAISE:
        raise MoneyError("Amount exceeds single-entry limit")
    return paise


def paise_to_str(paise: int | None) -> str | None:
    """Exact decimal string with 2 places, e.g. 50000 -> '500.00'."""
    if paise is None:
        return None
    sign = "-" if paise < 0 else ""
    r, p = divmod(abs(int(paise)), 100)
    return f"{sign}{r}.{p:02d}"


def fmt_rupees_human(paise: int) -> str:
    """Indian digit grouping for spoken/display text; drops .00."""
    r, p = divmod(abs(int(paise)), 100)
    s = str(r)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        s = f"{head},{tail}"
    out = s if p == 0 else f"{s}.{p:02d}"
    return ("-" if paise < 0 else "") + out


def to_milli(value, *, allow_zero: bool = False, allow_negative: bool = False) -> int | None:
    """Convert a quantity ('2', '0.5', '২') to integer milli-units (x1000)."""
    if value is None or value == "":
        return None
    s = str(value).translate(_BN_DIGITS).translate(_HI_DIGITS).strip()
    if not s:
        return None
    try:
        d = Decimal(s)
    except InvalidOperation as e:
        raise MoneyError(f"Not a valid quantity: {value!r}") from e
    if not d.is_finite():
        raise MoneyError(f"Not a valid quantity: {value!r}")
    milli = int((d * 1000).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if not allow_negative and milli < 0:
        raise MoneyError("Quantity cannot be negative")
    if not allow_zero and milli == 0:
        raise MoneyError("Quantity must be greater than zero")
    if abs(milli) > MAX_MILLI:
        raise MoneyError("Quantity exceeds single-entry limit")
    return milli


def milli_to_str(milli: int) -> str:
    """Format milli-units cleanly without trailing zeros: 2000 -> '2', 500 -> '0.5'."""
    d = Decimal(int(milli)) / Decimal(1000)
    s = format(d.normalize(), "f")
    return "0" if s in ("-0", "-0.0") else s


def line_total_paise(qty_milli: int, unit_price_paise: int) -> int:
    """Exact (qty_milli / 1000) * unit_price_paise rounded half-up to nearest paisa."""
    val = (Decimal(qty_milli) * Decimal(unit_price_paise)) / Decimal(1000)
    return int(val.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


_HONORIFICS = r"\b(babu|da|dada|di|didi|ji|bhai|bhaiya|sir|madam|mr|mrs|ms|uncle|aunty|kaka|kaku|mashi|mama)\b"


def normalize_name(name: str) -> str:
    """Normalize a person or product name for matching ('Rahul da' -> 'rahul')."""
    s = (name or "").strip().lower()
    s = re.sub(r"[^\w\s]", " ", s, flags=re.UNICODE)
    s = re.sub(_HONORIFICS, " ", s)
    return re.sub(r"\s+", " ", s).strip()
