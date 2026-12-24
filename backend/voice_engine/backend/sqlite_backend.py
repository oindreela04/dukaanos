"""SQLite reference backend for DukaanOS.

This is the source of truth for every business number the agent speaks.
It is deliberately small and dependency-free; the Antigravity FastAPI app can
replace it with its own database by implementing the same two methods:

    execute_tool(tool_name, shop_id, args, *, idempotency_key=None, context=None)
        -> {"data": dict, "duplicate": bool}
    preflight(tool_name, shop_id, args, *, context=None) -> dict

Both raise ``DomainError`` for business-rule failures.  Money is stored as
TEXT decimal strings and every calculation uses ``Decimal``.
"""
from __future__ import annotations

import difflib
import json
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Iterator
from zoneinfo import ZoneInfo

from voice_engine.backend.db import Database
from voice_engine.core.errors import DomainError
from voice_engine.core.money import (
    ZERO,
    money_str,
    q2,
    q3,
    qty_str,
)

_ONE_DAY = timedelta(days=1)


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _key(name: str) -> str:
    return re.sub(r"[\W_]+", "", (name or "").casefold(), flags=re.UNICODE)


def _d(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _month_bounds(month: str) -> tuple[date, date]:
    try:
        year_s, mon_s = month.split("-")[:2]
        start = date(int(year_s), int(mon_s), 1)
    except (ValueError, TypeError) as exc:
        raise DomainError("INVALID_MONTH", f"Month must be YYYY-MM, got {month!r}") from exc
    end = (start + timedelta(days=32)).replace(day=1) - _ONE_DAY
    return start, end


class SqliteBackend:
    def __init__(
        self,
        db: Database,
        *,
        timezone: str = "Asia/Kolkata",
        duplicate_window_seconds: int = 600,
    ) -> None:
        self.db = db
        self.tz = ZoneInfo(timezone)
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

    # ------------------------------------------------------------- plumbing
    @contextmanager
    def _write(self) -> Iterator[sqlite3.Connection]:
        conn = self.db.connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.execute("COMMIT")
        except BaseException:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
        finally:
            conn.close()

    @contextmanager
    def _read(self) -> Iterator[sqlite3.Connection]:
        conn = self.db.connect()
        try:
            yield conn
        finally:
            conn.close()

    def ensure_shop(self, shop_id: str, name: str | None = None) -> None:
        with self._write() as conn:
            row = conn.execute("SELECT id, name FROM shops WHERE id = ?", (shop_id,)).fetchone()
            if row is None:
                conn.execute(
                    "INSERT INTO shops (id, name, created_at) VALUES (?, ?, ?)",
                    (shop_id, (name or "My Shop").strip() or "My Shop", _utc_now()),
                )
            elif name and name.strip() and name.strip() != row["name"]:
                conn.execute("UPDATE shops SET name = ? WHERE id = ?", (name.strip(), shop_id))

    def get_shop_name(self, shop_id: str) -> str:
        with self._read() as conn:
            row = conn.execute("SELECT name FROM shops WHERE id = ?", (shop_id,)).fetchone()
        return row["name"] if row else "My Shop"

    # ------------------------------------------------------------- execution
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
        last_exc: Exception | None = None
        for attempt in range(2):
            try:
                with self._write() as conn:
                    if idempotency_key:
                        row = conn.execute(
                            "SELECT data_json FROM tool_executions WHERE idempotency_key = ?",
                            (idempotency_key,),
                        ).fetchone()
                        if row is not None:
                            return {"data": json.loads(row["data_json"]), "duplicate": True}
                    data = handler(conn, shop_id, args, context or {})
                    if idempotency_key:
                        conn.execute(
                            "INSERT INTO tool_executions (idempotency_key, tool_name, shop_id, data_json, created_at) "
                            "VALUES (?, ?, ?, ?, ?)",
                            (idempotency_key, tool_name, shop_id, json.dumps(data, ensure_ascii=False), _utc_now()),
                        )
                    return {"data": data, "duplicate": False}
            except sqlite3.OperationalError as exc:
                last_exc = exc
                text = str(exc).lower()
                if attempt == 0 and ("locked" in text or "busy" in text):
                    time.sleep(0.1)
                    continue
                raise
        raise last_exc or sqlite3.OperationalError("database error")

    def get_tool_execution(self, idempotency_key: str) -> dict[str, Any] | None:
        with self._read() as conn:
            row = conn.execute(
                "SELECT tool_name, data_json FROM tool_executions WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
        if row is None:
            return None
        return {"tool_name": row["tool_name"], "data": json.loads(row["data_json"])}

    def preflight(
        self,
        tool_name: str,
        shop_id: str,
        args: dict[str, Any],
        *,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        ctx = context or {}
        with self._read() as conn:
            if tool_name == "add_sale":
                return self._preflight_add_sale(conn, shop_id, args, ctx)
            if tool_name == "record_payment":
                return self._preflight_record_payment(conn, shop_id, args)
            if tool_name == "add_customer":
                return self._preflight_add_customer(conn, shop_id, args)
            if tool_name == "add_product":
                return self._preflight_add_product(conn, shop_id, args)
            if tool_name == "update_inventory":
                return self._preflight_update_inventory(conn, shop_id, args)
            if tool_name == "record_expense":
                return {}
        return {}

    # -------------------------------------------------------------- lookups
    def _find_customer(self, conn: sqlite3.Connection, shop_id: str, name: str, *, fuzzy: bool = True) -> sqlite3.Row | None:
        key = _key(name)
        if not key:
            return None
        row = conn.execute(
            "SELECT * FROM customers WHERE shop_id = ? AND name_key = ?", (shop_id, key)
        ).fetchone()
        if row is not None or not fuzzy:
            return row
        rows = conn.execute("SELECT * FROM customers WHERE shop_id = ?", (shop_id,)).fetchall()
        mapping = {r["name_key"]: r for r in rows}
        matches = difflib.get_close_matches(key, list(mapping.keys()), n=1, cutoff=0.84)
        return mapping[matches[0]] if matches else None

    def _customer_suggestions(self, conn: sqlite3.Connection, shop_id: str, name: str, n: int = 3) -> list[str]:
        rows = conn.execute("SELECT name, name_key FROM customers WHERE shop_id = ?", (shop_id,)).fetchall()
        mapping = {r["name_key"]: r["name"] for r in rows}
        matches = difflib.get_close_matches(_key(name), list(mapping.keys()), n=n, cutoff=0.5)
        return [mapping[m] for m in matches]

    def _customer_not_found(self, conn: sqlite3.Connection, shop_id: str, name: str) -> DomainError:
        return DomainError(
            "CUSTOMER_NOT_FOUND",
            f"No customer named {name}.",
            details={"customer_name": name, "suggestions": self._customer_suggestions(conn, shop_id, name)},
        )

    def _find_product(self, conn: sqlite3.Connection, shop_id: str, name: str, *, fuzzy: bool = True) -> sqlite3.Row | None:
        key = _key(name)
        if not key:
            return None
        row = conn.execute(
            "SELECT * FROM products WHERE shop_id = ? AND name_key = ?", (shop_id, key)
        ).fetchone()
        if row is not None or not fuzzy:
            return row
        rows = conn.execute("SELECT * FROM products WHERE shop_id = ?", (shop_id,)).fetchall()
        mapping = {r["name_key"]: r for r in rows}
        matches = difflib.get_close_matches(key, list(mapping.keys()), n=1, cutoff=0.84)
        return mapping[matches[0]] if matches else None

    def _product_suggestions(self, conn: sqlite3.Connection, shop_id: str, name: str, n: int = 3) -> list[str]:
        rows = conn.execute("SELECT name, name_key FROM products WHERE shop_id = ?", (shop_id,)).fetchall()
        mapping = {r["name_key"]: r["name"] for r in rows}
        matches = difflib.get_close_matches(_key(name), list(mapping.keys()), n=n, cutoff=0.5)
        return [mapping[m] for m in matches]

    def _product_not_found(self, conn: sqlite3.Connection, shop_id: str, name: str) -> DomainError:
        return DomainError(
            "PRODUCT_NOT_FOUND",
            f"No product named {name}.",
            details={"product_name": name, "suggestions": self._product_suggestions(conn, shop_id, name)},
        )

    def _balance(self, conn: sqlite3.Connection, shop_id: str, customer_id: str) -> Decimal:
        sales = conn.execute(
            "SELECT total_amount, payment_received FROM sales WHERE shop_id = ? AND customer_id = ?",
            (shop_id, customer_id),
        ).fetchall()
        payments = conn.execute(
            "SELECT amount FROM payments WHERE shop_id = ? AND customer_id = ?",
            (shop_id, customer_id),
        ).fetchall()
        total = sum((q2(r["total_amount"]) - q2(r["payment_received"]) for r in sales), ZERO)
        total -= sum((q2(r["amount"]) for r in payments), ZERO)
        return q2(total)

    def _outstanding(self, conn: sqlite3.Connection, shop_id: str) -> list[dict[str, Any]]:
        rows = conn.execute("SELECT id, name FROM customers WHERE shop_id = ?", (shop_id,)).fetchall()
        items: list[dict[str, Any]] = []
        for row in rows:
            bal = self._balance(conn, shop_id, row["id"])
            if bal > 0:
                items.append({"customer_id": row["id"], "customer_name": row["name"], "balance": money_str(bal)})
        items.sort(key=lambda x: Decimal(x["balance"]), reverse=True)
        return items

    def _range(self, period: str | None, date_str: str | None = None) -> tuple[date, date]:
        today = self.today()
        if date_str:
            return date.fromisoformat(date_str), date.fromisoformat(date_str)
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

    # ------------------------------------------------------------- products
    @staticmethod
    def _product_dict(row: sqlite3.Row) -> dict[str, Any]:
        stock = q3(row["stock_qty"])
        threshold = q3(row["low_stock_threshold"])
        return {
            "product_id": row["id"],
            "product_name": row["name"],
            "quantity": qty_str(stock),
            "unit": row["unit"],
            "sale_price": row["sale_price"],
            "purchase_price": row["purchase_price"],
            "low_stock_threshold": qty_str(threshold),
            "low_stock": bool(threshold > 0 and stock <= threshold),
        }

    def _aggregate_products(
        self, conn: sqlite3.Connection, shop_id: str, start: date, end: date, limit: int
    ) -> tuple[list[dict[str, Any]], bool]:
        rows = conn.execute(
            "SELECT si.product_name, si.unit, si.quantity, si.line_total "
            "FROM sale_items si JOIN sales s ON s.id = si.sale_id "
            "WHERE s.shop_id = ? AND s.business_date >= ? AND s.business_date <= ?",
            (shop_id, start.isoformat(), end.isoformat()),
        ).fetchall()
        agg: dict[tuple[str, str], dict[str, Any]] = {}
        for row in rows:
            unit = row["unit"] or "piece"
            key = (row["product_name"], unit)
            item = agg.setdefault(
                key,
                {
                    "product_name": row["product_name"],
                    "unit": unit,
                    "quantity": Decimal("0"),
                    "revenue": ZERO,
                    "lines": 0,
                },
            )
            item["quantity"] += q3(row["quantity"])
            item["lines"] += 1
            if row["line_total"] is not None:
                item["revenue"] += q2(row["line_total"])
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

    # ------------------------------------------------------------- reports
    def _report(self, conn: sqlite3.Connection, shop_id: str, start: date, end: date) -> dict[str, Any]:
        s, e = start.isoformat(), end.isoformat()
        sales = conn.execute(
            "SELECT total_amount, payment_received FROM sales WHERE shop_id = ? AND business_date >= ? AND business_date <= ?",
            (shop_id, s, e),
        ).fetchall()
        sales_total = sum((q2(r["total_amount"]) for r in sales), ZERO)
        sale_paid = sum((q2(r["payment_received"]) for r in sales), ZERO)

        pays = conn.execute(
            "SELECT amount FROM payments WHERE shop_id = ? AND business_date >= ? AND business_date <= ?",
            (shop_id, s, e),
        ).fetchall()
        payments_collected = sum((q2(r["amount"]) for r in pays), ZERO)

        exps = conn.execute(
            "SELECT category, amount FROM expenses WHERE shop_id = ? AND business_date >= ? AND business_date <= ?",
            (shop_id, s, e),
        ).fetchall()
        expenses_total = sum((q2(r["amount"]) for r in exps), ZERO)
        by_cat: dict[str, Decimal] = {}
        for r in exps:
            by_cat[r["category"]] = by_cat.get(r["category"], ZERO) + q2(r["amount"])
        by_category = [
            {"category": k, "amount": money_str(v)}
            for k, v in sorted(by_cat.items(), key=lambda kv: kv[1], reverse=True)
        ]

        outstanding = sum((Decimal(i["balance"]) for i in self._outstanding(conn, shop_id)), ZERO)
        top, _ = self._aggregate_products(conn, shop_id, start, end, 3)

        return {
            "start_date": s,
            "end_date": e,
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

    # ------------------------------------------------------------- handlers
    def _tool_add_sale(self, conn: sqlite3.Connection, shop_id: str, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        total = q2(a["total_amount"])
        paid = q2(a["payment_received"])
        bdate = a.get("business_date") or self.today().isoformat()
        customer: sqlite3.Row | None = None
        customer_created = False
        cname = (a.get("customer_name") or "").strip()

        if cname:
            customer = self._find_customer(conn, shop_id, cname)
            if customer is None:
                if not a.get("create_customer_if_missing", True):
                    raise self._customer_not_found(conn, shop_id, cname)
                cid = _new_id("cust")
                conn.execute(
                    "INSERT INTO customers (id, shop_id, name, name_key, phone, note, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (cid, shop_id, cname, _key(cname), None, None, _utc_now()),
                )
                customer = conn.execute("SELECT * FROM customers WHERE id = ?", (cid,)).fetchone()
                customer_created = True
        elif paid < total:
            raise DomainError("CUSTOMER_REQUIRED", "A customer name is required when payment is pending.")

        sale_id = _new_id("sale")
        conn.execute(
            "INSERT INTO sales (id, shop_id, customer_id, total_amount, payment_received, payment_mode, note, "
            "conversation_id, business_date, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                sale_id,
                shop_id,
                customer["id"] if customer is not None else None,
                money_str(total),
                money_str(paid),
                a.get("payment_mode"),
                a.get("note"),
                ctx.get("conversation_id"),
                bdate,
                _utc_now(),
            ),
        )

        stock_updated: list[str] = []
        unmatched: list[str] = []
        for item in a.get("items", []):
            pname = str(item["product_name"]).strip()
            qty = q3(item["quantity"])
            prod = self._find_product(conn, shop_id, pname)
            line_total = item.get("line_total")
            if line_total is None and item.get("unit_price") is not None:
                line_total = money_str(q2(qty * q2(item["unit_price"])))
            unit = item.get("unit") or (prod["unit"] if prod is not None else "piece")
            product_id = None
            if prod is not None:
                stock = q3(prod["stock_qty"])
                if stock < qty:
                    raise DomainError(
                        "INSUFFICIENT_STOCK",
                        f"Only {qty_str(stock)} {prod['unit']} of {prod['name']} in stock.",
                        details={
                            "product_name": prod["name"],
                            "available": qty_str(stock),
                            "requested": qty_str(qty),
                            "unit": prod["unit"],
                        },
                    )
                new_stock = q3(stock - qty)
                conn.execute("UPDATE products SET stock_qty = ? WHERE id = ?", (qty_str(new_stock), prod["id"]))
                conn.execute(
                    "INSERT INTO inventory_movements (id, shop_id, product_id, delta, reason, ref_id, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (_new_id("mov"), shop_id, prod["id"], qty_str(-qty), "sale", sale_id, _utc_now()),
                )
                stock_updated.append(prod["name"])
                product_id = prod["id"]
            else:
                unmatched.append(pname)
            conn.execute(
                "INSERT INTO sale_items (id, sale_id, shop_id, product_id, product_name, quantity, unit, unit_price, line_total) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    _new_id("sitem"),
                    sale_id,
                    shop_id,
                    product_id,
                    pname,
                    qty_str(qty),
                    unit,
                    money_str(item["unit_price"]) if item.get("unit_price") is not None else None,
                    money_str(line_total) if line_total is not None else None,
                ),
            )

        balance_after = self._balance(conn, shop_id, customer["id"]) if customer is not None else None
        return {
            "sale_id": sale_id,
            "customer_name": customer["name"] if customer is not None else None,
            "customer_created": customer_created,
            "total_amount": money_str(total),
            "payment_received": money_str(paid),
            "amount_due": money_str(total - paid),
            "customer_balance_after": money_str(balance_after) if balance_after is not None else None,
            "business_date": bdate,
            "items_count": len(a.get("items", [])),
            "stock_updated": stock_updated,
            "unmatched_items": unmatched,
        }

    def _preflight_add_sale(self, conn: sqlite3.Connection, shop_id: str, args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        cname = (args.get("customer_name") or "").strip()
        customer = self._find_customer(conn, shop_id, cname) if cname else None
        duplicate = False
        conversation_id = ctx.get("conversation_id")
        if conversation_id:
            cutoff = (datetime.now(timezone.utc) - timedelta(seconds=self.duplicate_window_seconds)).isoformat(timespec="seconds")
            row = conn.execute(
                "SELECT id FROM sales WHERE shop_id = ? AND conversation_id = ? AND COALESCE(customer_id, '') = ? "
                "AND total_amount = ? AND payment_received = ? AND created_at >= ? LIMIT 1",
                (
                    shop_id,
                    conversation_id,
                    customer["id"] if customer is not None else "",
                    money_str(args["total_amount"]),
                    money_str(args["payment_received"]),
                    cutoff,
                ),
            ).fetchone()
            duplicate = row is not None
        for item in args.get("items", []):
            prod = self._find_product(conn, shop_id, item["product_name"])
            if prod is not None and q3(prod["stock_qty"]) < q3(item["quantity"]):
                raise DomainError(
                    "INSUFFICIENT_STOCK",
                    f"Only {qty_str(prod['stock_qty'])} {prod['unit']} of {prod['name']} in stock.",
                    details={
                        "product_name": prod["name"],
                        "available": qty_str(prod["stock_qty"]),
                        "requested": qty_str(item["quantity"]),
                        "unit": prod["unit"],
                    },
                )
        return {
            "customer_exists": customer is not None,
            "new_customer": bool(cname) and customer is None,
            "duplicate": duplicate,
        }

    def _tool_record_payment(self, conn: sqlite3.Connection, shop_id: str, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        customer = self._find_customer(conn, shop_id, a["customer_name"])
        if customer is None:
            raise self._customer_not_found(conn, shop_id, a["customer_name"])
        amount = q2(a["amount"])
        bdate = a.get("business_date") or self.today().isoformat()
        payment_id = _new_id("pay")
        conn.execute(
            "INSERT INTO payments (id, shop_id, customer_id, amount, payment_mode, note, conversation_id, business_date, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                payment_id,
                shop_id,
                customer["id"],
                money_str(amount),
                a.get("payment_mode"),
                a.get("note"),
                ctx.get("conversation_id"),
                bdate,
                _utc_now(),
            ),
        )
        balance = self._balance(conn, shop_id, customer["id"])
        return {
            "payment_id": payment_id,
            "customer_name": customer["name"],
            "amount": money_str(amount),
            "payment_mode": a.get("payment_mode"),
            "business_date": bdate,
            "customer_balance_after": money_str(balance),
            "advance_amount": money_str(-balance) if balance < 0 else "0.00",
        }

    def _preflight_record_payment(self, conn: sqlite3.Connection, shop_id: str, args: dict[str, Any]) -> dict[str, Any]:
        customer = self._find_customer(conn, shop_id, args["customer_name"])
        if customer is None:
            raise self._customer_not_found(conn, shop_id, args["customer_name"])
        before = self._balance(conn, shop_id, customer["id"])
        after = q2(before - q2(args["amount"]))
        return {
            "customer_name": customer["name"],
            "balance_before": money_str(before),
            "balance_after": money_str(after),
        }

    def _tool_add_customer(self, conn: sqlite3.Connection, shop_id: str, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        name = a["name"].strip()
        existing = self._find_customer(conn, shop_id, name, fuzzy=False)
        if existing is not None:
            raise DomainError(
                "CUSTOMER_EXISTS",
                f"{existing['name']} already exists.",
                details={"customer_name": existing["name"]},
            )
        cid = _new_id("cust")
        conn.execute(
            "INSERT INTO customers (id, shop_id, name, name_key, phone, note, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (cid, shop_id, name, _key(name), a.get("phone"), a.get("note"), _utc_now()),
        )
        return {"customer_id": cid, "customer_name": name, "phone": a.get("phone")}

    def _preflight_add_customer(self, conn: sqlite3.Connection, shop_id: str, args: dict[str, Any]) -> dict[str, Any]:
        existing = self._find_customer(conn, shop_id, args["name"], fuzzy=False)
        if existing is not None:
            raise DomainError(
                "CUSTOMER_EXISTS",
                f"{existing['name']} already exists.",
                details={"customer_name": existing["name"]},
            )
        return {}

    def _tool_get_customer_balance(self, conn: sqlite3.Connection, shop_id: str, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        customer = self._find_customer(conn, shop_id, a["customer_name"])
        if customer is None:
            raise self._customer_not_found(conn, shop_id, a["customer_name"])
        balance = self._balance(conn, shop_id, customer["id"])
        return {
            "customer_name": customer["name"],
            "balance": money_str(balance),
            "advance_amount": money_str(-balance) if balance < 0 else "0.00",
        }

    def _tool_get_customer_history(self, conn: sqlite3.Connection, shop_id: str, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        customer = self._find_customer(conn, shop_id, a["customer_name"])
        if customer is None:
            raise self._customer_not_found(conn, shop_id, a["customer_name"])
        limit = int(a.get("limit") or 10)
        sales = conn.execute(
            "SELECT * FROM sales WHERE shop_id = ? AND customer_id = ? ORDER BY created_at DESC, id DESC LIMIT ?",
            (shop_id, customer["id"], limit),
        ).fetchall()
        payments = conn.execute(
            "SELECT * FROM payments WHERE shop_id = ? AND customer_id = ? ORDER BY created_at DESC, id DESC LIMIT ?",
            (shop_id, customer["id"], limit),
        ).fetchall()
        entries: list[dict[str, Any]] = []
        for row in sales:
            total = q2(row["total_amount"])
            paid = q2(row["payment_received"])
            entries.append(
                {
                    "type": "sale",
                    "id": row["id"],
                    "date": row["business_date"],
                    "created_at": row["created_at"],
                    "total_amount": money_str(total),
                    "payment_received": money_str(paid),
                    "amount_due": money_str(total - paid),
                }
            )
        for row in payments:
            entries.append(
                {
                    "type": "payment",
                    "id": row["id"],
                    "date": row["business_date"],
                    "created_at": row["created_at"],
                    "amount": money_str(row["amount"]),
                }
            )
        entries.sort(key=lambda e: e["created_at"], reverse=True)
        entries = entries[:limit]
        balance = self._balance(conn, shop_id, customer["id"])
        return {
            "customer_name": customer["name"],
            "balance": money_str(balance),
            "entries": entries,
            "count": len(entries),
        }

    def _tool_get_total_outstanding(self, conn: sqlite3.Connection, shop_id: str, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        items = self._outstanding(conn, shop_id)
        total = sum((Decimal(i["balance"]) for i in items), ZERO)
        return {
            "count": len(items),
            "total_outstanding": money_str(total),
            "customers": items[:5],
        }

    def _tool_add_product(self, conn: sqlite3.Connection, shop_id: str, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        name = a["name"].strip()
        existing = self._find_product(conn, shop_id, name, fuzzy=False)
        if existing is not None:
            raise DomainError(
                "PRODUCT_EXISTS",
                f"{existing['name']} already exists.",
                details={"product_name": existing["name"]},
            )
        unit = a.get("unit") or "piece"
        stock = q3(a.get("opening_stock") or 0)
        threshold = q3(a.get("low_stock_threshold") or 0)
        pid = _new_id("prod")
        conn.execute(
            "INSERT INTO products (id, shop_id, name, name_key, unit, sale_price, purchase_price, stock_qty, "
            "low_stock_threshold, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                pid,
                shop_id,
                name,
                _key(name),
                unit,
                money_str(a["sale_price"]) if a.get("sale_price") is not None else None,
                money_str(a["purchase_price"]) if a.get("purchase_price") is not None else None,
                qty_str(stock),
                qty_str(threshold),
                _utc_now(),
            ),
        )
        if stock > 0:
            conn.execute(
                "INSERT INTO inventory_movements (id, shop_id, product_id, delta, reason, ref_id, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (_new_id("mov"), shop_id, pid, qty_str(stock), "opening_stock", pid, _utc_now()),
            )
        return {
            "product_id": pid,
            "product_name": name,
            "unit": unit,
            "sale_price": money_str(a["sale_price"]) if a.get("sale_price") is not None else None,
            "purchase_price": money_str(a["purchase_price"]) if a.get("purchase_price") is not None else None,
            "stock_qty": qty_str(stock),
            "low_stock_threshold": qty_str(threshold),
        }

    def _preflight_add_product(self, conn: sqlite3.Connection, shop_id: str, args: dict[str, Any]) -> dict[str, Any]:
        existing = self._find_product(conn, shop_id, args["name"], fuzzy=False)
        if existing is not None:
            raise DomainError(
                "PRODUCT_EXISTS",
                f"{existing['name']} already exists.",
                details={"product_name": existing["name"]},
            )
        return {}

    def _tool_update_inventory(self, conn: sqlite3.Connection, shop_id: str, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        prod = self._find_product(conn, shop_id, a["product_name"])
        if prod is None:
            raise self._product_not_found(conn, shop_id, a["product_name"])
        prev = q3(prod["stock_qty"])
        if a.get("new_quantity") is not None:
            new = q3(a["new_quantity"])
            delta = new - prev
        else:
            delta = q3(a["delta"])
            new = q3(prev + delta)
        if new < 0:
            raise DomainError(
                "INSUFFICIENT_STOCK",
                f"Only {qty_str(prev)} {prod['unit']} of {prod['name']} in stock.",
                details={
                    "product_name": prod["name"],
                    "available": qty_str(prev),
                    "requested": qty_str(abs(delta)),
                    "unit": prod["unit"],
                },
            )
        conn.execute("UPDATE products SET stock_qty = ? WHERE id = ?", (qty_str(new), prod["id"]))
        conn.execute(
            "INSERT INTO inventory_movements (id, shop_id, product_id, delta, reason, ref_id, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (_new_id("mov"), shop_id, prod["id"], qty_str(delta), a.get("reason") or "manual", None, _utc_now()),
        )
        threshold = q3(prod["low_stock_threshold"])
        return {
            "product_name": prod["name"],
            "unit": prod["unit"],
            "previous_qty": qty_str(prev),
            "new_qty": qty_str(new),
            "low_stock": bool(threshold > 0 and new <= threshold),
        }

    def _preflight_update_inventory(self, conn: sqlite3.Connection, shop_id: str, args: dict[str, Any]) -> dict[str, Any]:
        prod = self._find_product(conn, shop_id, args["product_name"])
        if prod is None:
            raise self._product_not_found(conn, shop_id, args["product_name"])
        prev = q3(prod["stock_qty"])
        if args.get("new_quantity") is not None:
            new = q3(args["new_quantity"])
        else:
            new = q3(prev + q3(args["delta"]))
        if new < 0:
            raise DomainError(
                "INSUFFICIENT_STOCK",
                f"Only {qty_str(prev)} {prod['unit']} of {prod['name']} in stock.",
                details={
                    "product_name": prod["name"],
                    "available": qty_str(prev),
                    "requested": qty_str(abs(q3(args.get("delta") or 0))),
                    "unit": prod["unit"],
                },
            )
        return {
            "product_name": prod["name"],
            "unit": prod["unit"],
            "previous_qty": qty_str(prev),
            "new_qty": qty_str(new),
        }

    def _tool_check_inventory(self, conn: sqlite3.Connection, shop_id: str, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        name = (a.get("product_name") or "").strip()
        if name:
            prod = self._find_product(conn, shop_id, name)
            if prod is None:
                raise self._product_not_found(conn, shop_id, name)
            info = self._product_dict(prod)
            return {"product": info, "products": [info], "count": 1}
        rows = conn.execute("SELECT * FROM products WHERE shop_id = ? ORDER BY name_key", (shop_id,)).fetchall()
        products = [self._product_dict(r) for r in rows]
        return {"product": None, "products": products, "count": len(products)}

    def _tool_get_low_stock_products(self, conn: sqlite3.Connection, shop_id: str, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        rows = conn.execute("SELECT * FROM products WHERE shop_id = ?", (shop_id,)).fetchall()
        products = []
        for row in rows:
            threshold = q3(row["low_stock_threshold"])
            stock = q3(row["stock_qty"])
            if threshold > 0 and stock <= threshold:
                products.append(
                    {
                        "product_name": row["name"],
                        "quantity": qty_str(stock),
                        "unit": row["unit"],
                        "low_stock_threshold": qty_str(threshold),
                    }
                )
        products.sort(key=lambda p: Decimal(p["quantity"]))
        return {"products": products, "count": len(products)}

    def _tool_record_expense(self, conn: sqlite3.Connection, shop_id: str, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        amount = q2(a["amount"])
        bdate = a.get("business_date") or self.today().isoformat()
        expense_id = _new_id("exp")
        conn.execute(
            "INSERT INTO expenses (id, shop_id, category, amount, payment_mode, note, conversation_id, business_date, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                expense_id,
                shop_id,
                a["category"].strip().lower(),
                money_str(amount),
                a.get("payment_mode"),
                a.get("note"),
                ctx.get("conversation_id"),
                bdate,
                _utc_now(),
            ),
        )
        return {
            "expense_id": expense_id,
            "category": a["category"].strip().lower(),
            "amount": money_str(amount),
            "payment_mode": a.get("payment_mode"),
            "business_date": bdate,
            "note": a.get("note"),
        }

    def _tool_get_sales(self, conn: sqlite3.Connection, shop_id: str, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        start, end = self._range(a.get("period"), a.get("date"))
        params: list[Any] = [shop_id, start.isoformat(), end.isoformat()]
        customer_id: str | None = None
        if a.get("customer_name"):
            customer = self._find_customer(conn, shop_id, a["customer_name"])
            if customer is None:
                raise self._customer_not_found(conn, shop_id, a["customer_name"])
            customer_id = customer["id"]
        sql = (
            "SELECT s.*, c.name AS customer_name FROM sales s LEFT JOIN customers c ON c.id = s.customer_id "
            "WHERE s.shop_id = ? AND s.business_date >= ? AND s.business_date <= ?"
        )
        if customer_id:
            sql += " AND s.customer_id = ?"
            params.append(customer_id)
        sql += " ORDER BY s.created_at DESC, s.id DESC LIMIT ?"
        params.append(int(a.get("limit") or 20))
        rows = conn.execute(sql, params).fetchall()
        total = sum((q2(r["total_amount"]) for r in rows), ZERO)
        paid = sum((q2(r["payment_received"]) for r in rows), ZERO)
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
                    "sale_id": r["id"],
                    "date": r["business_date"],
                    "customer_name": r["customer_name"],
                    "total_amount": money_str(r["total_amount"]),
                    "payment_received": money_str(r["payment_received"]),
                    "amount_due": money_str(q2(r["total_amount"]) - q2(r["payment_received"])),
                }
                for r in rows
            ],
        }

    def _tool_get_daily_report(self, conn: sqlite3.Connection, shop_id: str, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        day = date.fromisoformat(a["date"]) if a.get("date") else self.today()
        data = self._report(conn, shop_id, day, day)
        data["date"] = day.isoformat()
        return data

    def _tool_get_monthly_report(self, conn: sqlite3.Connection, shop_id: str, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        month = a.get("month") or self.now().strftime("%Y-%m")
        start, end = _month_bounds(month)
        data = self._report(conn, shop_id, start, end)
        data["month"] = f"{start.year:04d}-{start.month:02d}"
        return data

    def _tool_get_product_performance(self, conn: sqlite3.Connection, shop_id: str, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        start, end = self._range(a.get("period") or "this_month", a.get("date"))
        limit = int(a.get("limit") or 5)
        products, has_data = self._aggregate_products(conn, shop_id, start, end, limit)
        total = sum((Decimal(p["revenue"]) for p in products), ZERO)
        return {
            "period": a.get("period") or ("custom" if a.get("date") else "this_month"),
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "products": products,
            "has_item_data": has_data,
            "total_item_revenue": money_str(total),
        }

    def _tool_get_estimated_profit(self, conn: sqlite3.Connection, shop_id: str, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        start, end = self._range(a.get("period") or "this_month", a.get("date"))
        s, e = start.isoformat(), end.isoformat()
        sales = conn.execute(
            "SELECT id, total_amount FROM sales WHERE shop_id = ? AND business_date >= ? AND business_date <= ?",
            (shop_id, s, e),
        ).fetchall()
        sales_total = ZERO
        cogs = ZERO
        uncosted = ZERO
        for sale in sales:
            total = q2(sale["total_amount"])
            sales_total += total
            items = conn.execute(
                "SELECT si.quantity, si.line_total, p.purchase_price FROM sale_items si "
                "LEFT JOIN products p ON p.id = si.product_id WHERE si.sale_id = ?",
                (sale["id"],),
            ).fetchall()
            items_total = sum((q2(i["line_total"]) for i in items if i["line_total"] is not None), ZERO)
            if total > items_total:
                uncosted += total - items_total
            for item in items:
                if item["line_total"] is None:
                    continue
                if item["purchase_price"] is not None:
                    cogs += q3(item["quantity"]) * q2(item["purchase_price"])
                else:
                    uncosted += q2(item["line_total"])
        exps = conn.execute(
            "SELECT amount FROM expenses WHERE shop_id = ? AND business_date >= ? AND business_date <= ?",
            (shop_id, s, e),
        ).fetchall()
        expenses_total = sum((q2(r["amount"]) for r in exps), ZERO)
        revenue_known = sales_total - uncosted
        profit = revenue_known - cogs - expenses_total
        return {
            "period": a.get("period") or ("custom" if a.get("date") else "this_month"),
            "start_date": s,
            "end_date": e,
            "sales_total": money_str(sales_total),
            "revenue_with_known_cost": money_str(revenue_known),
            "cogs": money_str(cogs),
            "expenses_total": money_str(expenses_total),
            "estimated_profit": money_str(profit),
            "uncosted_revenue": money_str(uncosted),
            "has_complete_cost_data": uncosted == 0,
        }

    def _tool_get_expenses(self, conn: sqlite3.Connection, shop_id: str, a: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        start, end = self._range(a.get("period") or "this_month", a.get("date"))
        params: list[Any] = [shop_id, start.isoformat(), end.isoformat()]
        sql = (
            "SELECT * FROM expenses WHERE shop_id = ? AND business_date >= ? AND business_date <= ?"
        )
        if a.get("category"):
            sql += " AND category = ?"
            params.append(str(a["category"]).strip().lower())
        sql += " ORDER BY created_at DESC, id DESC LIMIT ?"
        params.append(int(a.get("limit") or 50))
        rows = conn.execute(sql, params).fetchall()
        total = sum((q2(r["amount"]) for r in rows), ZERO)
        by_cat: dict[str, Decimal] = {}
        for r in rows:
            by_cat[r["category"]] = by_cat.get(r["category"], ZERO) + q2(r["amount"])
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
                    "expense_id": r["id"],
                    "date": r["business_date"],
                    "category": r["category"],
                    "amount": money_str(r["amount"]),
                    "note": r["note"],
                }
                for r in rows
            ],
        }
