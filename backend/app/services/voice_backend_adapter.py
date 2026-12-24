"""SQLAlchemy BackendAdapter connecting DukaanOS Voice Intelligence Engine to DukaanOS's real database.

Implements the exact 5-method contract from docs/voice_engine/INTEGRATION_CONTRACT.md (Section 11):
- ensure_shop(shop_id, name=None)
- get_shop_name(shop_id)
- preflight(tool_name, shop_id, args, *, context=None) -> dict
- execute_tool(tool_name, shop_id, args, *, idempotency_key=None, context=None) -> {"data": dict, "duplicate": bool}
- get_tool_execution(idempotency_key) -> dict | None

Every business write happens atomically with `VoiceToolExecution` idempotency in the same SQLAlchemy transaction.
All money uses integer paise / Decimal; zero floating-point arithmetic.
"""
from __future__ import annotations

import difflib
import json
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import SessionLocal
from ..models import (
    Customer,
    Expense,
    InventoryMovement,
    Payment,
    Product,
    Sale,
    SaleItem,
    Shop,
    VoiceToolExecution,
    utcnow,
)
from ..money import (
    line_total_paise,
    milli_to_str,
    normalize_name,
    paise_to_str,
    to_milli,
    to_paise,
)
from . import business_tools as bt
from voice_engine.core.errors import DomainError
from voice_engine.core.money import ZERO, money_str, q2, q3, qty_str

_ONE_DAY = timedelta(days=1)


def _key(name: str) -> str:
    return re.sub(r"[\W_]+", "", (name or "").casefold(), flags=re.UNICODE)


def _month_bounds(month: str) -> tuple[date, date]:
    try:
        year_s, mon_s = month.split("-")[:2]
        start = date(int(year_s), int(mon_s), 1)
    except (ValueError, TypeError) as exc:
        raise DomainError("INVALID_MONTH", f"Month must be YYYY-MM, got {month!r}") from exc
    end = (start + timedelta(days=32)).replace(day=1) - _ONE_DAY
    return start, end


def _parse_shop_id(shop_id: str) -> int:
    try:
        return int(shop_id)
    except (ValueError, TypeError) as exc:
        raise DomainError("INVALID_SHOP", f"Invalid shop_id: {shop_id!r}") from exc


class VoiceBackendAdapter:
    def __init__(
        self,
        session_factory: Callable[[], Session] = SessionLocal,
        *,
        timezone_name: str = "Asia/Kolkata",
        duplicate_window_seconds: int = 600,
    ) -> None:
        self._session_factory = session_factory
        self.tz = ZoneInfo(timezone_name)
        self.duplicate_window_seconds = duplicate_window_seconds
        self._handlers = {
            "add_sale": self._tool_add_sale,
            "get_sales": self._tool_get_sales,
            "get_daily_report": self._tool_get_daily_report,
            "add_customer": self._tool_add_customer,
            "get_customer_balance": self._tool_get_customer_balance,
            "record_payment": self._tool_record_payment,
            "get_customer_history": self._tool_get_customer_history,
            "get_total_outstanding": self._tool_get_total_outstanding,
            "add_product": self._tool_add_product,
            "update_inventory": self._tool_update_inventory,
            "check_inventory": self._tool_check_inventory,
            "get_low_stock_products": self._tool_get_low_stock_products,
            "record_expense": self._tool_record_expense,
            "get_expenses": self._tool_get_expenses,
            "get_monthly_report": self._tool_get_monthly_report,
            "get_product_performance": self._tool_get_product_performance,
            "get_estimated_profit": self._tool_get_estimated_profit,
        }

    # ------------------------------------------------------------------ time
    def now(self) -> datetime:
        return datetime.now(self.tz)

    def today(self) -> date:
        return self.now().date()

    def _day_bounds_utc(self, d: date) -> tuple[datetime, datetime]:
        start_local = datetime(d.year, d.month, d.day, 0, 0, 0, tzinfo=self.tz)
        end_local = start_local + _ONE_DAY
        return (
            start_local.astimezone(timezone.utc).replace(tzinfo=None),
            end_local.astimezone(timezone.utc).replace(tzinfo=None),
        )

    def _range(self, period: str | None, date_str: str | None = None) -> tuple[date, date]:
        today = self.today()
        if date_str:
            d = date.fromisoformat(date_str)
            return d, d
        p = period or "today"
        if p == "today":
            return today, today
        if p == "yesterday":
            d = today - _ONE_DAY
            return d, d
        if p == "this_week":
            return today - timedelta(days=today.weekday()), today
        if p == "last_week":
            start = today - timedelta(days=today.weekday() + 7)
            return start, start + timedelta(days=6)
        if p == "this_month":
            return today.replace(day=1), today
        if p == "last_month":
            last = today.replace(day=1) - _ONE_DAY
            return last.replace(day=1), last
        if p == "all":
            return date(2000, 1, 1), today
        return today, today

    def _to_local_date_str(self, dt_utc: datetime) -> str:
        aware = dt_utc.replace(tzinfo=timezone.utc).astimezone(self.tz)
        return aware.date().isoformat()

    # ------------------------------------------------------------- contract
    def ensure_shop(self, shop_id: str, name: str | None = None) -> None:
        # Shops are owned by DukaanOS auth; do not overwrite shop metadata from voice turns.
        return None

    def get_shop_name(self, shop_id: str) -> str:
        sid = _parse_shop_id(shop_id)
        with self._session_factory() as db:
            shop = db.get(Shop, sid)
            return shop.name if shop else "My Shop"

    def get_tool_execution(self, idempotency_key: str) -> dict[str, Any] | None:
        with self._session_factory() as db:
            row = db.get(VoiceToolExecution, idempotency_key)
            if row is None:
                return None
            return {"tool_name": row.tool_name, "data": json.loads(row.data_json)}

    def execute_tool(
        self,
        tool_name: str,
        shop_id: str,
        args: dict[str, Any],
        *,
        idempotency_key: str | None = None,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        handler = self._handlers.get(tool_name)
        if handler is None:
            raise DomainError("UNKNOWN_TOOL", f"Unknown tool: {tool_name}")
        sid = _parse_shop_id(shop_id)
        with self._session_factory() as db:
            try:
                if idempotency_key:
                    existing = db.get(VoiceToolExecution, idempotency_key)
                    if existing is not None:
                        return {"data": json.loads(existing.data_json), "duplicate": True}
                data = handler(db, sid, args, context or {})
                if idempotency_key:
                    db.add(
                        VoiceToolExecution(
                            idempotency_key=idempotency_key,
                            tool_name=tool_name,
                            shop_id=sid,
                            data_json=json.dumps(data, ensure_ascii=False),
                        )
                    )
                db.commit()
                return {"data": data, "duplicate": False}
            except Exception:
                db.rollback()
                raise

    def preflight(
        self,
        tool_name: str,
        shop_id: str,
        args: dict[str, Any],
        *,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        sid = _parse_shop_id(shop_id)
        with self._session_factory() as db:
            if tool_name == "add_sale":
                return self._preflight_add_sale(db, sid, args)
            if tool_name == "record_payment":
                return self._preflight_record_payment(db, sid, args)
            if tool_name == "add_customer":
                return self._preflight_add_customer(db, sid, args)
            if tool_name == "add_product":
                return self._preflight_add_product(db, sid, args)
            if tool_name == "update_inventory":
                return self._preflight_update_inventory(db, sid, args)
            return {}

    # -------------------------------------------------------------- lookups
    def _find_customer(self, db: Session, shop_id: int, name: str, *, fuzzy: bool = True) -> Customer | None:
        key = _key(name)
        norm = normalize_name(name)
        if not key and not norm:
            return None
        rows = db.scalars(select(Customer).where(Customer.shop_id == shop_id)).all()
        for c in rows:
            aliases = [_key(a) for a in (c.aliases or "").split("|") if a.strip()]
            if _key(c.name) == key or _key(c.normalized_name) == key or c.normalized_name == norm or key in aliases:
                return c
        if not fuzzy:
            return None
        mapping = {_key(c.name): c for c in rows}
        matches = difflib.get_close_matches(key, list(mapping.keys()), n=1, cutoff=0.84)
        return mapping[matches[0]] if matches else None

    def _customer_suggestions(self, db: Session, shop_id: int, name: str, n: int = 3) -> list[str]:
        rows = db.scalars(select(Customer).where(Customer.shop_id == shop_id)).all()
        mapping = {_key(c.name): c.name for c in rows}
        matches = difflib.get_close_matches(_key(name), list(mapping.keys()), n=n, cutoff=0.5)
        return [mapping[m] for m in matches]

    def _customer_not_found(self, db: Session, shop_id: int, name: str) -> DomainError:
        return DomainError(
            "CUSTOMER_NOT_FOUND",
            f"No customer named {name}.",
            details={"customer_name": name, "suggestions": self._customer_suggestions(db, shop_id, name)},
        )

    def _find_product(self, db: Session, shop_id: int, name: str, *, fuzzy: bool = True) -> Product | None:
        key = _key(name)
        norm = normalize_name(name)
        if not key and not norm:
            return None
        rows = db.scalars(select(Product).where(Product.shop_id == shop_id)).all()
        for p in rows:
            aliases = [_key(a) for a in (p.aliases or "").split("|") if a.strip()]
            if _key(p.name) == key or _key(p.normalized_name) == key or p.normalized_name == norm or key in aliases:
                return p
        if not fuzzy:
            return None
        mapping = {_key(p.name): p for p in rows}
        matches = difflib.get_close_matches(key, list(mapping.keys()), n=1, cutoff=0.84)
        return mapping[matches[0]] if matches else None

    def _product_suggestions(self, db: Session, shop_id: int, name: str, n: int = 3) -> list[str]:
        rows = db.scalars(select(Product).where(Product.shop_id == shop_id)).all()
        mapping = {_key(p.name): p.name for p in rows}
        matches = difflib.get_close_matches(_key(name), list(mapping.keys()), n=n, cutoff=0.5)
        return [mapping[m] for m in matches]

    def _product_not_found(self, db: Session, shop_id: int, name: str) -> DomainError:
        return DomainError(
            "PRODUCT_NOT_FOUND",
            f"No product named {name}.",
            details={"product_name": name, "suggestions": self._product_suggestions(db, shop_id, name)},
        )

    def _balance_dec(self, db: Session, shop_id: int, customer_id: int) -> Decimal:
        paise = bt.customer_outstanding_paise(db, shop_id, customer_id)
        return q2(Decimal(paise) / Decimal(100))

    def _outstanding_list(self, db: Session, shop_id: int) -> list[dict[str, Any]]:
        custs = db.scalars(select(Customer).where(Customer.shop_id == shop_id)).all()
        items: list[dict[str, Any]] = []
        for c in custs:
            bal = self._balance_dec(db, shop_id, c.id)
            if bal > 0:
                items.append({"customer_id": str(c.id), "customer_name": c.name, "balance": money_str(bal)})
        items.sort(key=lambda x: Decimal(x["balance"]), reverse=True)
        return items

    @staticmethod
    def _product_dict(p: Product) -> dict[str, Any]:
        stock = q3(Decimal(p.stock_milli) / Decimal(1000))
        threshold = q3(Decimal(p.low_stock_threshold_milli) / Decimal(1000))
        return {
            "product_id": str(p.id),
            "product_name": p.name,
            "quantity": qty_str(stock),
            "unit": p.unit,
            "sale_price": paise_to_str(p.selling_price_paise),
            "purchase_price": paise_to_str(p.purchase_price_paise),
            "low_stock_threshold": qty_str(threshold),
            "low_stock": bool(threshold > 0 and stock <= threshold),
        }

    def _aggregate_products(
        self, db: Session, shop_id: int, start: date, end: date, limit: int
    ) -> tuple[list[dict[str, Any]], bool]:
        s_utc, _ = self._day_bounds_utc(start)
        _, e_utc = self._day_bounds_utc(end)
        rows = db.execute(
            select(SaleItem.item_name, SaleItem.unit, SaleItem.quantity_milli, SaleItem.line_total_paise)
            .join(Sale, Sale.id == SaleItem.sale_id)
            .where(Sale.shop_id == shop_id, Sale.status == "completed", Sale.created_at >= s_utc, Sale.created_at < e_utc)
        ).all()
        agg: dict[tuple[str, str], dict[str, Any]] = {}
        for name, unit, qm, lt in rows:
            u = unit or "piece"
            key = (name, u)
            rec = agg.setdefault(
                key, {"product_name": name, "unit": u, "quantity": Decimal("0"), "revenue": ZERO, "lines": 0}
            )
            rec["quantity"] += q3(Decimal(qm) / Decimal(1000))
            rec["lines"] += 1
            rec["revenue"] += q2(Decimal(lt) / Decimal(100))
        out = [
            {
                "product_name": v["product_name"],
                "unit": v["unit"],
                "quantity": qty_str(v["quantity"]),
                "revenue": money_str(v["revenue"]),
                "lines": v["lines"],
            }
            for v in agg.values()
        ]
        out.sort(key=lambda x: (Decimal(x["revenue"]), Decimal(x["quantity"])), reverse=True)
        return out[:limit], bool(rows)

    def _report(self, db: Session, shop_id: int, start: date, end: date) -> dict[str, Any]:
        s_utc, _ = self._day_bounds_utc(start)
        _, e_utc = self._day_bounds_utc(end)

        sales = db.scalars(
            select(Sale).where(
                Sale.shop_id == shop_id, Sale.status == "completed", Sale.created_at >= s_utc, Sale.created_at < e_utc
            )
        ).all()
        sales_total = sum((q2(Decimal(s.total_paise) / Decimal(100)) for s in sales), ZERO)
        sale_paid = sum((q2(Decimal(s.paid_at_sale_paise) / Decimal(100)) for s in sales), ZERO)

        col_pays = db.scalars(
            select(Payment).where(
                Payment.shop_id == shop_id,
                Payment.status == "completed",
                Payment.kind == "collection",
                Payment.created_at >= s_utc,
                Payment.created_at < e_utc,
            )
        ).all()
        payments_collected = sum((q2(Decimal(p.amount_paise) / Decimal(100)) for p in col_pays), ZERO)

        exps = db.scalars(
            select(Expense).where(Expense.shop_id == shop_id, Expense.expense_date >= start, Expense.expense_date <= end)
        ).all()
        expenses_total = sum((q2(Decimal(e.amount_paise) / Decimal(100)) for e in exps), ZERO)
        by_cat: dict[str, Decimal] = {}
        for e in exps:
            by_cat[e.category] = by_cat.get(e.category, ZERO) + q2(Decimal(e.amount_paise) / Decimal(100))
        by_category = [
            {"category": k, "amount": money_str(v)}
            for k, v in sorted(by_cat.items(), key=lambda kv: kv[1], reverse=True)
        ]

        outstanding = sum((Decimal(i["balance"]) for i in self._outstanding_list(db, shop_id)), ZERO)
        top, _ = self._aggregate_products(db, shop_id, start, end, 3)

        return {
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "sales_count": len(sales),
            "sales_total": money_str(sales_total),
            "sale_payments_received": money_str(sale_paid),
            "credit_given": money_str(sales_total - sale_paid),
            "payments_collected": money_str(payments_collected),
            "total_collected": money_str(sale_paid + payments_collected),
            "expenses_total": money_str(expenses_total),
            "expenses_by_category": by_category,
            "outstanding_total": money_str(outstanding),
            "top_products": top,
        }

    # ------------------------------------------------------------- preflights
    def _preflight_add_sale(self, db: Session, shop_id: int, args: dict[str, Any]) -> dict[str, Any]:
        cname = (args.get("customer_name") or "").strip()
        customer = self._find_customer(db, shop_id, cname) if cname else None
        duplicate = False
        cutoff = utcnow() - timedelta(seconds=self.duplicate_window_seconds)
        total_p = to_paise(args["total_amount"], allow_zero=False)
        paid_p = to_paise(args["payment_received"], allow_zero=True)
        dup_stmt = select(Sale.id).where(
            Sale.shop_id == shop_id,
            Sale.status == "completed",
            Sale.total_paise == total_p,
            Sale.paid_at_sale_paise == paid_p,
            Sale.created_at >= cutoff,
        )
        if customer is not None:
            dup_stmt = dup_stmt.where(Sale.customer_id == customer.id)
        else:
            dup_stmt = dup_stmt.where(Sale.customer_id.is_(None))
        duplicate = db.scalar(dup_stmt.limit(1)) is not None

        for item in args.get("items", []):
            prod = self._find_product(db, shop_id, item["product_name"])
            if prod is not None:
                req_m = to_milli(item["quantity"], allow_zero=False)
                if prod.stock_milli < req_m:
                    raise DomainError(
                        "INSUFFICIENT_STOCK",
                        f"Only {milli_to_str(prod.stock_milli)} {prod.unit} of {prod.name} in stock.",
                        details={
                            "product_name": prod.name,
                            "available": milli_to_str(prod.stock_milli),
                            "requested": milli_to_str(req_m),
                            "unit": prod.unit,
                        },
                    )
        return {
            "customer_exists": customer is not None,
            "new_customer": bool(cname) and customer is None,
            "duplicate": duplicate,
        }

    def _preflight_record_payment(self, db: Session, shop_id: int, args: dict[str, Any]) -> dict[str, Any]:
        customer = self._find_customer(db, shop_id, args["customer_name"])
        if customer is None:
            raise self._customer_not_found(db, shop_id, args["customer_name"])
        before = self._balance_dec(db, shop_id, customer.id)
        after = q2(before - q2(args["amount"]))
        return {
            "customer_name": customer.name,
            "balance_before": money_str(before),
            "balance_after": money_str(after),
        }

    def _preflight_add_customer(self, db: Session, shop_id: int, args: dict[str, Any]) -> dict[str, Any]:
        existing = self._find_customer(db, shop_id, args["name"], fuzzy=False)
        if existing is not None:
            raise DomainError(
                "CUSTOMER_EXISTS",
                f"{existing.name} already exists.",
                details={"customer_name": existing.name},
            )
        return {}

    def _preflight_add_product(self, db: Session, shop_id: int, args: dict[str, Any]) -> dict[str, Any]:
        existing = self._find_product(db, shop_id, args["name"], fuzzy=False)
        if existing is not None:
            raise DomainError(
                "PRODUCT_EXISTS",
                f"{existing.name} already exists.",
                details={"product_name": existing.name},
            )
        return {}

    def _preflight_update_inventory(self, db: Session, shop_id: int, args: dict[str, Any]) -> dict[str, Any]:
        prod = self._find_product(db, shop_id, args["product_name"])
        if prod is None:
            raise self._product_not_found(db, shop_id, args["product_name"])
        prev = q3(Decimal(prod.stock_milli) / Decimal(1000))
        if args.get("new_quantity") is not None:
            new = q3(args["new_quantity"])
        else:
            new = q3(prev + q3(args["delta"]))
        if new < 0:
            raise DomainError(
                "INSUFFICIENT_STOCK",
                f"Only {qty_str(prev)} {prod.unit} of {prod.name} in stock.",
                details={
                    "product_name": prod.name,
                    "available": qty_str(prev),
                    "requested": qty_str(abs(q3(args.get("delta") or 0))),
                    "unit": prod.unit,
                },
            )
        return {
            "product_name": prod.name,
            "unit": prod.unit,
            "previous_qty": qty_str(prev),
            "new_qty": qty_str(new),
        }

    # ------------------------------------------------------------- handlers
    def _tool_add_sale(self, db: Session, shop_id: int, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        total = q2(a["total_amount"])
        paid = q2(a["payment_received"])
        total_p = to_paise(total, allow_zero=False)
        paid_p = to_paise(paid, allow_zero=True)
        bdate = a.get("business_date") or self.today().isoformat()

        customer: Customer | None = None
        customer_created = False
        cname = (a.get("customer_name") or "").strip()
        if cname:
            customer = self._find_customer(db, shop_id, cname)
            if customer is None:
                if not a.get("create_customer_if_missing", True):
                    raise self._customer_not_found(db, shop_id, cname)
                norm = normalize_name(cname) or _key(cname)
                customer = Customer(shop_id=shop_id, name=cname, normalized_name=norm)
                db.add(customer)
                db.flush()
                customer_created = True
        elif paid_p < total_p:
            raise DomainError("CUSTOMER_REQUIRED", "A customer name is required when payment is pending.")

        shop = db.get(Shop, shop_id)
        shop.invoice_counter += 1
        invoice_no = f"INV-{self.today().strftime('%Y%m')}-{shop.invoice_counter:04d}"

        pmode = a.get("payment_mode") if a.get("payment_mode") in ("cash", "upi", "card", "other") else "cash"
        sale = Sale(
            shop_id=shop_id,
            customer_id=customer.id if customer is not None else None,
            invoice_no=invoice_no,
            total_paise=total_p,
            paid_at_sale_paise=paid_p,
            payment_method=pmode,
            source="voice",
            status="completed",
            note=(a.get("note") or "").strip() or None,
        )
        db.add(sale)
        db.flush()

        stock_updated: list[str] = []
        unmatched: list[str] = []
        raw_items = a.get("items") or []
        if not raw_items:
            # Ensure Sales UI & printable receipt always have a line item
            db.add(
                SaleItem(
                    sale_id=sale.id,
                    shop_id=shop_id,
                    product_id=None,
                    item_name="Goods",
                    quantity_milli=1000,
                    unit="lot",
                    unit_price_paise=total_p,
                    line_total_paise=total_p,
                    unit_cost_paise=None,
                )
            )
        else:
            for item in raw_items:
                pname = str(item["product_name"]).strip()
                qty_m = to_milli(item["quantity"], allow_zero=False)
                prod = self._find_product(db, shop_id, pname)
                up_p = to_paise(item.get("unit_price"), allow_zero=True)
                lt_p = to_paise(item.get("line_total"), allow_zero=True)
                if lt_p is None and up_p is not None:
                    lt_p = line_total_paise(qty_m, up_p)
                if lt_p is None and prod and prod.selling_price_paise is not None:
                    up_p = prod.selling_price_paise
                    lt_p = line_total_paise(qty_m, up_p)
                if lt_p is None:
                    lt_p = total_p if len(raw_items) == 1 else 0
                if up_p is None:
                    up_p = int((Decimal(lt_p) * Decimal(1000) / Decimal(qty_m)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
                unit = item.get("unit") or (prod.unit if prod is not None else "piece")
                product_id = None
                if prod is not None:
                    if prod.stock_milli < qty_m:
                        raise DomainError(
                            "INSUFFICIENT_STOCK",
                            f"Only {milli_to_str(prod.stock_milli)} {prod.unit} of {prod.name} in stock.",
                            details={
                                "product_name": prod.name,
                                "available": milli_to_str(prod.stock_milli),
                                "requested": milli_to_str(qty_m),
                                "unit": prod.unit,
                            },
                        )
                    prod.stock_milli -= qty_m
                    db.add(
                        InventoryMovement(
                            shop_id=shop_id,
                            product_id=prod.id,
                            delta_milli=-qty_m,
                            stock_after_milli=prod.stock_milli,
                            reason="sale",
                            sale_id=sale.id,
                            note=invoice_no,
                        )
                    )
                    stock_updated.append(prod.name)
                    product_id = prod.id
                else:
                    unmatched.append(pname)
                db.add(
                    SaleItem(
                        sale_id=sale.id,
                        shop_id=shop_id,
                        product_id=product_id,
                        item_name=prod.name if prod else pname,
                        quantity_milli=qty_m,
                        unit=unit,
                        unit_price_paise=up_p,
                        line_total_paise=lt_p,
                        unit_cost_paise=prod.purchase_price_paise if prod else None,
                    )
                )

        if paid_p > 0:
            db.add(
                Payment(
                    shop_id=shop_id,
                    customer_id=customer.id if customer is not None else None,
                    sale_id=sale.id,
                    amount_paise=paid_p,
                    method=pmode,
                    kind="at_sale",
                    status="completed",
                    note=f"Paid on {invoice_no}",
                )
            )
        db.flush()

        balance_after = self._balance_dec(db, shop_id, customer.id) if customer is not None else None
        return {
            "sale_id": str(sale.id),
            "invoice_no": invoice_no,
            "customer_id": customer.id if customer is not None else None,
            "customer_name": customer.name if customer is not None else None,
            "customer_created": customer_created,
            "total_amount": money_str(total),
            "payment_received": money_str(paid),
            "amount_due": money_str(total - paid),
            "customer_balance_after": money_str(balance_after) if balance_after is not None else None,
            "business_date": bdate,
            "items_count": len(raw_items),
            "stock_updated": stock_updated,
            "unmatched_items": unmatched,
        }

    def _tool_record_payment(self, db: Session, shop_id: int, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        customer = self._find_customer(db, shop_id, a["customer_name"])
        if customer is None:
            raise self._customer_not_found(db, shop_id, a["customer_name"])
        amount = q2(a["amount"])
        amt_p = to_paise(amount, allow_zero=False)
        bdate = a.get("business_date") or self.today().isoformat()
        pmode = a.get("payment_mode") if a.get("payment_mode") in ("cash", "upi", "card", "other") else "cash"
        pay = Payment(
            shop_id=shop_id,
            customer_id=customer.id,
            amount_paise=amt_p,
            method=pmode,
            kind="collection",
            status="completed",
            note=(a.get("note") or "").strip() or None,
        )
        db.add(pay)
        db.flush()
        balance = self._balance_dec(db, shop_id, customer.id)
        return {
            "payment_id": str(pay.id),
            "customer_id": customer.id,
            "customer_name": customer.name,
            "amount": money_str(amount),
            "payment_mode": a.get("payment_mode"),
            "business_date": bdate,
            "customer_balance_after": money_str(balance),
            "advance_amount": money_str(-balance) if balance < 0 else "0.00",
        }

    def _tool_add_customer(self, db: Session, shop_id: int, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        name = a["name"].strip()
        existing = self._find_customer(db, shop_id, name, fuzzy=False)
        if existing is not None:
            raise DomainError(
                "CUSTOMER_EXISTS",
                f"{existing.name} already exists.",
                details={"customer_name": existing.name},
            )
        norm = normalize_name(name) or _key(name)
        c = Customer(
            shop_id=shop_id,
            name=name,
            normalized_name=norm,
            phone=(a.get("phone") or "").strip() or None,
            notes=(a.get("note") or "").strip() or None,
        )
        db.add(c)
        db.flush()
        return {"customer_id": str(c.id), "customer_name": c.name, "phone": c.phone}

    def _tool_get_customer_balance(self, db: Session, shop_id: int, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        customer = self._find_customer(db, shop_id, a["customer_name"])
        if customer is None:
            raise self._customer_not_found(db, shop_id, a["customer_name"])
        balance = self._balance_dec(db, shop_id, customer.id)
        return {
            "customer_id": customer.id,
            "customer_name": customer.name,
            "balance": money_str(balance),
            "advance_amount": money_str(-balance) if balance < 0 else "0.00",
        }

    def _tool_get_customer_history(self, db: Session, shop_id: int, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        customer = self._find_customer(db, shop_id, a["customer_name"])
        if customer is None:
            raise self._customer_not_found(db, shop_id, a["customer_name"])
        limit = int(a.get("limit") or 10)
        sales = db.scalars(
            select(Sale)
            .where(Sale.shop_id == shop_id, Sale.customer_id == customer.id, Sale.status == "completed")
            .order_by(Sale.created_at.desc(), Sale.id.desc())
            .limit(limit)
        ).all()
        payments = db.scalars(
            select(Payment)
            .where(
                Payment.shop_id == shop_id,
                Payment.customer_id == customer.id,
                Payment.status == "completed",
                Payment.kind == "collection",
            )
            .order_by(Payment.created_at.desc(), Payment.id.desc())
            .limit(limit)
        ).all()
        entries: list[dict[str, Any]] = []
        for s in sales:
            tot = q2(Decimal(s.total_paise) / Decimal(100))
            paid = q2(Decimal(s.paid_at_sale_paise) / Decimal(100))
            entries.append({
                "type": "sale",
                "id": str(s.id),
                "date": self._to_local_date_str(s.created_at),
                "created_at": s.created_at.isoformat(),
                "total_amount": money_str(tot),
                "payment_received": money_str(paid),
                "amount_due": money_str(tot - paid),
            })
        for p in payments:
            entries.append({
                "type": "payment",
                "id": str(p.id),
                "date": self._to_local_date_str(p.created_at),
                "created_at": p.created_at.isoformat(),
                "amount": paise_to_str(p.amount_paise),
            })
        entries.sort(key=lambda e: e["created_at"], reverse=True)
        entries = entries[:limit]
        balance = self._balance_dec(db, shop_id, customer.id)
        return {
            "customer_name": customer.name,
            "balance": money_str(balance),
            "entries": entries,
            "count": len(entries),
        }

    def _tool_get_total_outstanding(self, db: Session, shop_id: int, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        items = self._outstanding_list(db, shop_id)
        total = sum((Decimal(i["balance"]) for i in items), ZERO)
        return {"count": len(items), "total_outstanding": money_str(total), "customers": items[:5]}

    def _tool_add_product(self, db: Session, shop_id: int, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        name = a["name"].strip()
        existing = self._find_product(db, shop_id, name, fuzzy=False)
        if existing is not None:
            raise DomainError(
                "PRODUCT_EXISTS",
                f"{existing.name} already exists.",
                details={"product_name": existing.name},
            )
        unit = a.get("unit") or "piece"
        stock_m = to_milli(a.get("opening_stock") or 0, allow_zero=True) or 0
        thresh_m = to_milli(a.get("low_stock_threshold") or 0, allow_zero=True) or 0
        sp = to_paise(a.get("sale_price"), allow_zero=True)
        pp = to_paise(a.get("purchase_price"), allow_zero=True)
        norm = normalize_name(name) or _key(name)
        p = Product(
            shop_id=shop_id,
            name=name,
            normalized_name=norm,
            unit=unit,
            selling_price_paise=sp,
            purchase_price_paise=pp,
            stock_milli=stock_m,
            low_stock_threshold_milli=thresh_m,
        )
        db.add(p)
        db.flush()
        if stock_m > 0:
            db.add(
                InventoryMovement(
                    shop_id=shop_id,
                    product_id=p.id,
                    delta_milli=stock_m,
                    stock_after_milli=stock_m,
                    reason="initial",
                    note="Opening stock via voice",
                )
            )
        return {
            "product_id": str(p.id),
            "product_name": p.name,
            "unit": p.unit,
            "sale_price": paise_to_str(sp),
            "purchase_price": paise_to_str(pp),
            "stock_qty": milli_to_str(stock_m),
            "low_stock_threshold": milli_to_str(thresh_m),
        }

    def _tool_update_inventory(self, db: Session, shop_id: int, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        prod = self._find_product(db, shop_id, a["product_name"])
        if prod is None:
            raise self._product_not_found(db, shop_id, a["product_name"])
        prev_m = prod.stock_milli
        if a.get("new_quantity") is not None:
            new_m = to_milli(a["new_quantity"], allow_zero=True)
            delta_m = new_m - prev_m
        else:
            delta_m = to_milli(a["delta"], allow_zero=True, allow_negative=True)
            new_m = prev_m + delta_m
        if new_m < 0:
            raise DomainError(
                "INSUFFICIENT_STOCK",
                f"Only {milli_to_str(prev_m)} {prod.unit} of {prod.name} in stock.",
                details={
                    "product_name": prod.name,
                    "available": milli_to_str(prev_m),
                    "requested": milli_to_str(abs(delta_m)),
                    "unit": prod.unit,
                },
            )
        prod.stock_milli = new_m
        db.add(
            InventoryMovement(
                shop_id=shop_id,
                product_id=prod.id,
                delta_milli=delta_m,
                stock_after_milli=new_m,
                reason="restock" if delta_m > 0 else "adjustment",
                note=(a.get("reason") or "voice update")[:300],
            )
        )
        return {
            "product_name": prod.name,
            "unit": prod.unit,
            "previous_qty": milli_to_str(prev_m),
            "new_qty": milli_to_str(new_m),
            "low_stock": bool(prod.low_stock_threshold_milli > 0 and new_m <= prod.low_stock_threshold_milli),
        }

    def _tool_check_inventory(self, db: Session, shop_id: int, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        name = (a.get("product_name") or "").strip()
        if name:
            prod = self._find_product(db, shop_id, name)
            if prod is None:
                raise self._product_not_found(db, shop_id, name)
            info = self._product_dict(prod)
            return {"product": info, "products": [info], "count": 1}
        rows = db.scalars(select(Product).where(Product.shop_id == shop_id).order_by(Product.name.asc())).all()
        products = [self._product_dict(r) for r in rows]
        return {"product": None, "products": products, "count": len(products)}

    def _tool_get_low_stock_products(self, db: Session, shop_id: int, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        rows = db.scalars(select(Product).where(Product.shop_id == shop_id)).all()
        products = []
        for p in rows:
            if p.low_stock_threshold_milli > 0 and p.stock_milli <= p.low_stock_threshold_milli:
                products.append({
                    "product_name": p.name,
                    "quantity": milli_to_str(p.stock_milli),
                    "unit": p.unit,
                    "low_stock_threshold": milli_to_str(p.low_stock_threshold_milli),
                })
        products.sort(key=lambda x: Decimal(x["quantity"]))
        return {"products": products, "count": len(products)}

    def _tool_record_expense(self, db: Session, shop_id: int, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        amount = q2(a["amount"])
        amt_p = to_paise(amount, allow_zero=False)
        bdate = a.get("business_date") or self.today().isoformat()
        cat = a["category"].strip().lower()[:40] or "other"
        exp = Expense(
            shop_id=shop_id,
            category=cat,
            amount_paise=amt_p,
            expense_date=date.fromisoformat(bdate),
            description=(a.get("note") or "").strip() or None,
            source="voice",
        )
        db.add(exp)
        db.flush()
        return {
            "expense_id": str(exp.id),
            "category": cat,
            "amount": money_str(amount),
            "payment_mode": a.get("payment_mode"),
            "business_date": bdate,
            "note": exp.description,
        }

    def _tool_get_sales(self, db: Session, shop_id: int, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        start, end = self._range(a.get("period"), a.get("date"))
        s_utc, _ = self._day_bounds_utc(start)
        _, e_utc = self._day_bounds_utc(end)
        stmt = select(Sale).where(
            Sale.shop_id == shop_id, Sale.status == "completed", Sale.created_at >= s_utc, Sale.created_at < e_utc
        )
        if a.get("customer_name"):
            customer = self._find_customer(db, shop_id, a["customer_name"])
            if customer is None:
                raise self._customer_not_found(db, shop_id, a["customer_name"])
            stmt = stmt.where(Sale.customer_id == customer.id)
        rows = db.scalars(stmt.order_by(Sale.created_at.desc(), Sale.id.desc()).limit(int(a.get("limit") or 20))).all()
        total = sum((q2(Decimal(r.total_paise) / Decimal(100)) for r in rows), ZERO)
        paid = sum((q2(Decimal(r.paid_at_sale_paise) / Decimal(100)) for r in rows), ZERO)
        return {
            "period": a.get("period") or ("custom" if a.get("date") else "today"),
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "count": len(rows),
            "total_amount": money_str(total),
            "payment_received": money_str(paid),
            "amount_due": money_str(total - paid),
            "sales": [
                {
                    "sale_id": str(r.id),
                    "date": self._to_local_date_str(r.created_at),
                    "customer_name": r.customer.name if r.customer else None,
                    "total_amount": paise_to_str(r.total_paise),
                    "payment_received": paise_to_str(r.paid_at_sale_paise),
                    "amount_due": paise_to_str(r.total_paise - r.paid_at_sale_paise),
                }
                for r in rows
            ],
        }

    def _tool_get_daily_report(self, db: Session, shop_id: int, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        day = date.fromisoformat(a["date"]) if a.get("date") else self.today()
        data = self._report(db, shop_id, day, day)
        data["date"] = day.isoformat()
        return data

    def _tool_get_monthly_report(self, db: Session, shop_id: int, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        month = a.get("month") or self.now().strftime("%Y-%m")
        start, end = _month_bounds(month)
        data = self._report(db, shop_id, start, end)
        data["month"] = f"{start.year:04d}-{start.month:02d}"
        return data

    def _tool_get_product_performance(self, db: Session, shop_id: int, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        start, end = self._range(a.get("period") or "this_month", a.get("date"))
        limit = int(a.get("limit") or 5)
        products, has_data = self._aggregate_products(db, shop_id, start, end, limit)
        total = sum((Decimal(p["revenue"]) for p in products), ZERO)
        return {
            "period": a.get("period") or ("custom" if a.get("date") else "this_month"),
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "products": products,
            "has_item_data": has_data,
            "total_item_revenue": money_str(total),
        }

    def _tool_get_estimated_profit(self, db: Session, shop_id: int, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        start, end = self._range(a.get("period") or "this_month", a.get("date"))
        s_utc, _ = self._day_bounds_utc(start)
        _, e_utc = self._day_bounds_utc(end)
        sales = db.scalars(
            select(Sale).where(
                Sale.shop_id == shop_id, Sale.status == "completed", Sale.created_at >= s_utc, Sale.created_at < e_utc
            )
        ).all()
        sales_total = ZERO
        cogs = ZERO
        uncosted = ZERO
        for s in sales:
            tot = q2(Decimal(s.total_paise) / Decimal(100))
            sales_total += tot
            items = db.scalars(select(SaleItem).where(SaleItem.sale_id == s.id)).all()
            items_total = sum((q2(Decimal(i.line_total_paise) / Decimal(100)) for i in items), ZERO)
            if tot > items_total:
                uncosted += tot - items_total
            for it in items:
                lt = q2(Decimal(it.line_total_paise) / Decimal(100))
                if it.unit_cost_paise is not None:
                    cogs += q2(Decimal(line_total_paise(it.quantity_milli, it.unit_cost_paise)) / Decimal(100))
                else:
                    uncosted += lt
        exps = db.scalars(
            select(Expense).where(Expense.shop_id == shop_id, Expense.expense_date >= start, Expense.expense_date <= end)
        ).all()
        expenses_total = sum((q2(Decimal(e.amount_paise) / Decimal(100)) for e in exps), ZERO)
        revenue_known = sales_total - uncosted
        profit = revenue_known - cogs - expenses_total
        return {
            "period": a.get("period") or ("custom" if a.get("date") else "this_month"),
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "sales_total": money_str(sales_total),
            "revenue_with_known_cost": money_str(revenue_known),
            "cogs": money_str(cogs),
            "expenses_total": money_str(expenses_total),
            "estimated_profit": money_str(profit),
            "uncosted_revenue": money_str(uncosted),
            "has_complete_cost_data": uncosted == 0,
        }

    def _tool_get_expenses(self, db: Session, shop_id: int, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        start, end = self._range(a.get("period") or "this_month", a.get("date"))
        stmt = select(Expense).where(Expense.shop_id == shop_id, Expense.expense_date >= start, Expense.expense_date <= end)
        if a.get("category"):
            stmt = stmt.where(Expense.category == str(a["category"]).strip().lower())
        rows = db.scalars(stmt.order_by(Expense.created_at.desc(), Expense.id.desc()).limit(int(a.get("limit") or 50))).all()
        total = sum((q2(Decimal(r.amount_paise) / Decimal(100)) for r in rows), ZERO)
        by_cat: dict[str, Decimal] = {}
        for r in rows:
            by_cat[r.category] = by_cat.get(r.category, ZERO) + q2(Decimal(r.amount_paise) / Decimal(100))
        return {
            "period": a.get("period") or ("custom" if a.get("date") else "this_month"),
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "count": len(rows),
            "total_amount": money_str(total),
            "by_category": [
                {"category": k, "amount": money_str(v)}
                for k, v in sorted(by_cat.items(), key=lambda kv: kv[1], reverse=True)
            ],
            "expenses": [
                {
                    "expense_id": str(r.id),
                    "date": r.expense_date.isoformat(),
                    "category": r.category,
                    "amount": paise_to_str(r.amount_paise),
                    "note": r.description,
                }
                for r in rows
            ],
        }
