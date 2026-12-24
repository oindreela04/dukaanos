"""Turn an ExtractedIntent into validated tool arguments, or a clarification.

Nothing here invents data: a missing or unparseable value becomes a
clarification code that the response composer turns into a short question.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from voice_engine.core.intent_schema import INTENT_TO_TOOL, PERIODS, WRITE_TOOLS, ExtractedIntent
from voice_engine.core.money import (
    MAX_AMOUNT,
    MAX_QTY,
    ZERO,
    money_str,
    parse_money,
    parse_qty,
    q2,
    q3,
    qty_str,
)


# Clarification code -> the extraction field the shopkeeper still needs to give.
CLARIFY_FIELD: dict[str, str] = {
    "MISSING_TOTAL_AMOUNT": "total_amount",
    "MISSING_PAYMENT_INFO": "payment_received",
    "MISSING_PAYMENT_AMOUNT": "payment_received",
    "MISSING_CUSTOMER_NAME": "customer_name",
    "MISSING_CUSTOMER_NAME_FOR_PAYMENT": "customer_name",
    "MISSING_CUSTOMER_NAME_FOR_BALANCE": "customer_name",
    "MISSING_EXPENSE_AMOUNT": "amount",
    "MISSING_EXPENSE_CATEGORY": "category",
    "MISSING_PRODUCT_NAME": "product_name",
    "MISSING_QUANTITY": "quantity",
    "MISSING_STOCK_MODE": "stock_mode",
    "MISSING_ITEM_QUANTITY": "quantity",
    "MISSING_CUSTOMER_FOR_ADD": "customer_name",
    "MISSING_PRODUCT_FOR_ADD": "product_name",
    "INVALID_AMOUNT": "amount",
    "PAYMENT_EXCEEDS_TOTAL": "payment_received",
    "ITEMS_TOTAL_MISMATCH": "total_amount",
    "INVALID_DATE": "date",
    "GENERIC": "request",
}


def clarify_field(code: str) -> str:
    """The field name reported in TurnResponse.missing_fields for a clarification code."""
    return CLARIFY_FIELD.get(code, "request")


@dataclass
class Clarify:
    code: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class Ready:
    intent: str
    tool: str
    arguments: dict[str, Any]
    requires_confirmation: bool


@dataclass
class ValidationOutcome:
    ready: Ready | None = None
    clarify: Clarify | None = None


_CATEGORY_SYNONYMS = {
    "bijli": "electricity", "vidyut": "electricity", "current": "electricity", "power": "electricity",
    "kiraya": "rent", "bhada": "rent", "shop rent": "rent",
    "petrol": "transport", "diesel": "transport", "travel": "transport", "delivery": "transport",
    "samagri": "supplies", "stationery": "supplies", "shop supplies": "supplies",
    "chai": "tea", "snacks": "tea", "food": "tea", "nashta": "tea",
    "wage": "salary", "wages": "salary", "pay": "salary",
    "maintenance": "repair",
}


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def normalize_category(value: Any) -> str | None:
    text = _clean(value)
    if not text:
        return None
    low = " ".join(text.lower().split())
    return _CATEGORY_SYNONYMS.get(low, low)


def _parse_date(value: Any, today: date) -> tuple[date | None, str | None]:
    """Return (date, error_code). Empty -> (None, None); future -> INVALID_DATE."""
    text = _clean(value)
    if not text:
        return None, None
    try:
        parsed = date.fromisoformat(text[:10])
    except ValueError:
        return None, "INVALID_DATE"
    if parsed > today:
        return None, "INVALID_DATE"
    return parsed, None


def _money_or_error(value: Any, *, allow_zero: bool = False) -> tuple[Decimal | None, str | None]:
    text = _clean(value)
    if text is None:
        return None, None
    parsed = parse_money(text)
    if parsed is None or parsed < 0 or parsed > MAX_AMOUNT or (parsed == 0 and not allow_zero):
        return None, "INVALID_AMOUNT"
    return parsed, None


def _qty_or_error(value: Any) -> tuple[Decimal | None, str | None]:
    text = _clean(value)
    if text is None:
        return None, None
    parsed = parse_qty(text)
    if parsed is None or parsed <= 0 or parsed > MAX_QTY:
        return None, "INVALID_AMOUNT"
    return parsed, None


def _period(value: Any, default: str | None) -> str | None:
    text = _clean(value)
    if text in PERIODS and text != "custom":
        return text
    return default


def _prev_month(today: date) -> str:
    last = today.replace(day=1) - timedelta(days=1)
    return f"{last.year:04d}-{last.month:02d}"


# --------------------------------------------------------------------- sales
def _validate_add_sale(ext: ExtractedIntent, today: date) -> ValidationOutcome:
    cname = _clean(ext.customer_name)
    description = _clean(ext.description)

    total, err = _money_or_error(ext.total_amount)
    if err:
        return ValidationOutcome(clarify=Clarify("INVALID_AMOUNT"))
    if total is not None and total <= 0:
        return ValidationOutcome(clarify=Clarify("INVALID_AMOUNT"))

    items: list[dict[str, Any]] = []
    items_total = ZERO
    items_total_known = True
    for raw in ext.items or []:
        pname = _clean(raw.product_name)
        if not pname:
            continue
        qty, qerr = _qty_or_error(raw.quantity)
        if qerr or qty is None:
            return ValidationOutcome(clarify=Clarify("MISSING_ITEM_QUANTITY", {"product_name": pname}))
        unit = _clean(raw.unit) or None
        unit_price, uerr = _money_or_error(raw.unit_price, allow_zero=True)
        if uerr:
            return ValidationOutcome(clarify=Clarify("INVALID_AMOUNT"))
        line_total, lerr = _money_or_error(raw.line_total, allow_zero=True)
        if lerr:
            return ValidationOutcome(clarify=Clarify("INVALID_AMOUNT"))
        if line_total is None and unit_price is not None:
            line_total = q2(qty * unit_price)
        if line_total is None:
            items_total_known = False
        else:
            items_total += line_total
        items.append(
            {
                "product_name": pname,
                "quantity": qty_str(qty),
                "unit": unit,
                "unit_price": money_str(unit_price) if unit_price is not None else None,
                "line_total": money_str(line_total) if line_total is not None else None,
            }
        )

    if total is None and items and items_total_known:
        total = q2(items_total)
    if total is None:
        return ValidationOutcome(clarify=Clarify("MISSING_TOTAL_AMOUNT", {"customer_name": cname}))
    if items and items_total_known and abs(items_total - total) > Decimal("0.01"):
        return ValidationOutcome(
            clarify=Clarify("ITEMS_TOTAL_MISMATCH", {"total_amount": money_str(total), "items_total": money_str(items_total)})
        )

    paid, perr = _money_or_error(ext.payment_received, allow_zero=True)
    if perr:
        return ValidationOutcome(clarify=Clarify("INVALID_AMOUNT"))
    status = _clean(ext.payment_status) or "unspecified"
    if paid is None:
        if status == "none":
            paid = ZERO
        elif status == "full":
            paid = total
        elif status == "partial":
            return ValidationOutcome(clarify=Clarify("MISSING_PAYMENT_AMOUNT", {"total_amount": money_str(total)}))
        else:
            return ValidationOutcome(
                clarify=Clarify(
                    "MISSING_PAYMENT_INFO",
                    {"total_amount": money_str(total), "customer_name": cname},
                )
            )
    if paid > total:
        return ValidationOutcome(
            clarify=Clarify(
                "PAYMENT_EXCEEDS_TOTAL",
                {"total_amount": money_str(total), "payment_received": money_str(paid)},
            )
        )
    if paid < total and not cname:
        return ValidationOutcome(
            clarify=Clarify(
                "MISSING_CUSTOMER_NAME",
                {"total_amount": money_str(total), "payment_received": money_str(paid), "amount_due": money_str(total - paid)},
            )
        )

    bdate, derr = _parse_date(ext.date, today)
    if derr:
        return ValidationOutcome(clarify=Clarify(derr))

    args = {
        "customer_name": cname,
        "total_amount": money_str(total),
        "payment_received": money_str(paid),
        "payment_mode": _clean(ext.payment_mode),
        "items": items,
        "note": description,
        "business_date": bdate.isoformat() if bdate else None,
        "create_customer_if_missing": True,
    }
    return ValidationOutcome(ready=Ready("add_sale", "add_sale", args, True))


# ----------------------------------------------------------------- customers
def _validate_record_payment(ext: ExtractedIntent, today: date) -> ValidationOutcome:
    cname = _clean(ext.customer_name)
    if not cname:
        return ValidationOutcome(clarify=Clarify("MISSING_CUSTOMER_NAME_FOR_PAYMENT"))
    amount, err = _money_or_error(ext.amount if _clean(ext.amount) is not None else ext.total_amount)
    if err:
        return ValidationOutcome(clarify=Clarify("INVALID_AMOUNT"))
    if amount is None:
        return ValidationOutcome(clarify=Clarify("MISSING_PAYMENT_AMOUNT", {"customer_name": cname}))
    bdate, derr = _parse_date(ext.date, today)
    if derr:
        return ValidationOutcome(clarify=Clarify(derr))
    args = {
        "customer_name": cname,
        "amount": money_str(amount),
        "payment_mode": _clean(ext.payment_mode),
        "note": _clean(ext.description),
        "business_date": bdate.isoformat() if bdate else None,
    }
    return ValidationOutcome(ready=Ready("record_payment", "record_payment", args, True))


def _validate_add_customer(ext: ExtractedIntent) -> ValidationOutcome:
    cname = _clean(ext.customer_name)
    if not cname:
        return ValidationOutcome(clarify=Clarify("MISSING_CUSTOMER_FOR_ADD"))
    args = {"name": cname, "phone": _clean(ext.customer_phone), "note": _clean(ext.description)}
    return ValidationOutcome(ready=Ready("add_customer", "add_customer", args, True))


# ----------------------------------------------------------------- inventory
def _validate_add_product(ext: ExtractedIntent, today: date) -> ValidationOutcome:
    pname = _clean(ext.product_name)
    if not pname:
        return ValidationOutcome(clarify=Clarify("MISSING_PRODUCT_FOR_ADD"))
    sale_price, serr = _money_or_error(ext.unit_price, allow_zero=True)
    if serr:
        return ValidationOutcome(clarify=Clarify("INVALID_AMOUNT"))
    opening, qerr = _qty_or_error(ext.quantity)
    if qerr:
        return ValidationOutcome(clarify=Clarify("INVALID_AMOUNT"))
    threshold, terr = _qty_or_error(ext.low_stock_threshold)
    if terr:
        return ValidationOutcome(clarify=Clarify("INVALID_AMOUNT"))
    args = {
        "name": pname,
        "unit": _clean(ext.unit) or "piece",
        "sale_price": money_str(sale_price) if sale_price is not None else None,
        "purchase_price": None,
        "opening_stock": qty_str(opening or 0),
        "low_stock_threshold": qty_str(threshold or 0),
    }
    return ValidationOutcome(ready=Ready("add_product", "add_product", args, True))


def _validate_update_inventory(ext: ExtractedIntent) -> ValidationOutcome:
    pname = _clean(ext.product_name)
    if not pname:
        return ValidationOutcome(clarify=Clarify("MISSING_PRODUCT_NAME"))
    qty, qerr = _qty_or_error(ext.quantity)
    if qerr:
        return ValidationOutcome(clarify=Clarify("INVALID_AMOUNT"))
    if qty is None:
        return ValidationOutcome(clarify=Clarify("MISSING_QUANTITY", {"product_name": pname}))
    mode = _clean(ext.stock_mode)
    unit = _clean(ext.unit) or "piece"
    if mode not in ("set", "add", "subtract"):
        return ValidationOutcome(
            clarify=Clarify("MISSING_STOCK_MODE", {"product_name": pname, "quantity": qty_str(qty), "unit": unit})
        )
    args: dict[str, Any] = {"product_name": pname, "new_quantity": None, "delta": None, "reason": _clean(ext.description)}
    if mode == "set":
        args["new_quantity"] = qty_str(qty)
    elif mode == "add":
        args["delta"] = qty_str(qty)
    else:
        args["delta"] = qty_str(-qty)
    return ValidationOutcome(ready=Ready("update_inventory", "update_inventory", args, True))


# ------------------------------------------------------------------ expenses
def _validate_record_expense(ext: ExtractedIntent, today: date) -> ValidationOutcome:
    category = normalize_category(ext.category)
    if not category:
        return ValidationOutcome(clarify=Clarify("MISSING_EXPENSE_CATEGORY"))
    amount, err = _money_or_error(ext.amount if _clean(ext.amount) is not None else ext.total_amount)
    if err:
        return ValidationOutcome(clarify=Clarify("INVALID_AMOUNT"))
    if amount is None:
        return ValidationOutcome(clarify=Clarify("MISSING_EXPENSE_AMOUNT", {"category": category}))
    bdate, derr = _parse_date(ext.date, today)
    if derr:
        return ValidationOutcome(clarify=Clarify(derr))
    args = {
        "category": category,
        "amount": money_str(amount),
        "payment_mode": _clean(ext.payment_mode),
        "note": _clean(ext.description),
        "business_date": bdate.isoformat() if bdate else None,
    }
    return ValidationOutcome(ready=Ready("record_expense", "record_expense", args, True))


# ------------------------------------------------------------------- reports
def _ready(intent: str, args: dict[str, Any]) -> ValidationOutcome:
    tool = INTENT_TO_TOOL[intent]
    assert tool is not None
    return ValidationOutcome(ready=Ready(intent, tool, args, tool in WRITE_TOOLS))


def validate_intent(ext: ExtractedIntent, *, today: date) -> ValidationOutcome:
    intent = ext.intent

    if intent == "add_sale":
        return _validate_add_sale(ext, today)
    if intent == "record_payment":
        return _validate_record_payment(ext, today)
    if intent == "add_customer":
        return _validate_add_customer(ext)
    if intent == "add_product":
        return _validate_add_product(ext, today)
    if intent == "update_inventory":
        return _validate_update_inventory(ext)
    if intent == "record_expense":
        return _validate_record_expense(ext, today)

    if intent == "get_customer_balance":
        cname = _clean(ext.customer_name)
        if not cname:
            return ValidationOutcome(clarify=Clarify("MISSING_CUSTOMER_NAME_FOR_BALANCE"))
        return _ready(intent, {"customer_name": cname})

    if intent == "get_customer_history":
        cname = _clean(ext.customer_name)
        if not cname:
            return ValidationOutcome(clarify=Clarify("MISSING_CUSTOMER_NAME_FOR_BALANCE"))
        limit = max(1, min(50, ext.limit or 10))
        return _ready(intent, {"customer_name": cname, "limit": limit})

    if intent == "get_total_outstanding":
        return _ready(intent, {})

    if intent == "check_inventory":
        return _ready(intent, {"product_name": _clean(ext.product_name)})

    if intent == "get_low_stock_products":
        return _ready(intent, {})

    if intent == "get_daily_report":
        bdate, derr = _parse_date(ext.date, today)
        if derr:
            return ValidationOutcome(clarify=Clarify(derr))
        return _ready(intent, {"date": bdate.isoformat() if bdate else None})

    if intent == "get_monthly_report":
        month: str | None = None
        if _clean(ext.date):
            bdate, derr = _parse_date(ext.date, today)
            if derr:
                return ValidationOutcome(clarify=Clarify(derr))
            if bdate:
                month = f"{bdate.year:04d}-{bdate.month:02d}"
        elif _clean(ext.period) == "last_month":
            month = _prev_month(today)
        else:
            month = f"{today.year:04d}-{today.month:02d}"
        return _ready(intent, {"month": month})

    if intent == "get_product_performance":
        bdate, derr = _parse_date(ext.date, today)
        if derr:
            return ValidationOutcome(clarify=Clarify(derr))
        limit = max(1, min(20, ext.limit or 5))
        return _ready(
            intent,
            {"period": _period(ext.period, "this_month"), "date": bdate.isoformat() if bdate else None, "limit": limit},
        )

    if intent == "get_estimated_profit":
        bdate, derr = _parse_date(ext.date, today)
        if derr:
            return ValidationOutcome(clarify=Clarify(derr))
        return _ready(
            intent,
            {"period": _period(ext.period, "this_month"), "date": bdate.isoformat() if bdate else None},
        )

    if intent == "get_sales":
        bdate, derr = _parse_date(ext.date, today)
        if derr:
            return ValidationOutcome(clarify=Clarify(derr))
        limit = max(1, min(100, ext.limit or 20))
        return _ready(
            intent,
            {
                "period": _period(ext.period, "today"),
                "date": bdate.isoformat() if bdate else None,
                "customer_name": _clean(ext.customer_name),
                "limit": limit,
            },
        )

    if intent == "get_expenses":
        bdate, derr = _parse_date(ext.date, today)
        if derr:
            return ValidationOutcome(clarify=Clarify(derr))
        limit = max(1, min(200, ext.limit or 50))
        return _ready(
            intent,
            {
                "period": _period(ext.period, "this_month"),
                "date": bdate.isoformat() if bdate else None,
                "category": normalize_category(ext.category),
                "limit": limit,
            },
        )

    return ValidationOutcome(clarify=Clarify("GENERIC"))
