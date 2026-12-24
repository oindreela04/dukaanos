"""Deterministic business logic shared by REST routers and the Voice Agent.

Rules:
- Every query is scoped to `shop_id`.
- Every financial total is computed in Python / SQL using integer paise (never floats).
- Multi-step financial writes (sale + items + stock deduction + payment) commit atomically.
- Never claim a reminder was automatically sent; only generate approval + WhatsApp/SMS links.
"""
import calendar
import difflib
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, selectinload

from ..config import get_settings
from ..models import (
    AuditLog,
    Customer,
    Expense,
    InventoryMovement,
    Payment,
    Product,
    Reminder,
    Sale,
    SaleItem,
    Shop,
    utcnow,
)
from ..money import (
    MoneyError,
    fmt_rupees_human,
    line_total_paise,
    milli_to_str,
    normalize_name,
    paise_to_str,
    to_milli,
    to_paise,
)
from ..schemas import iso, serialize_shop


class BusinessError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _tz() -> ZoneInfo:
    try:
        return ZoneInfo(get_settings().timezone)
    except Exception:
        return ZoneInfo("UTC")


def shop_today() -> date:
    return datetime.now(_tz()).date()


def day_bounds_utc(d: date) -> tuple[datetime, datetime]:
    tz = _tz()
    start_local = datetime(d.year, d.month, d.day, 0, 0, 0, tzinfo=tz)
    end_local = start_local + timedelta(days=1)
    return (
        start_local.astimezone(timezone.utc).replace(tzinfo=None),
        end_local.astimezone(timezone.utc).replace(tzinfo=None),
    )


def month_bounds_utc(year: int, month: int) -> tuple[datetime, datetime, date, date]:
    last_day = calendar.monthrange(year, month)[1]
    d_start = date(year, month, 1)
    d_end = date(year, month, last_day)
    s_utc, _ = day_bounds_utc(d_start)
    _, e_utc = day_bounds_utc(d_end)
    return s_utc, e_utc, d_start, d_end


# ===========================================================================
# CUSTOMERS & UDHAAR
# ===========================================================================
def customer_outstanding_paise(db: Session, shop_id: int, customer_id: int) -> int:
    sales_total = db.scalar(
        select(func.coalesce(func.sum(Sale.total_paise), 0)).where(
            Sale.shop_id == shop_id, Sale.customer_id == customer_id, Sale.status == "completed"
        )
    ) or 0
    paid_total = db.scalar(
        select(func.coalesce(func.sum(Payment.amount_paise), 0)).where(
            Payment.shop_id == shop_id, Payment.customer_id == customer_id, Payment.status == "completed"
        )
    ) or 0
    return int(sales_total) - int(paid_total)


def _bulk_customer_stats(db: Session, shop_id: int) -> dict[int, dict]:
    sales_rows = db.execute(
        select(
            Sale.customer_id,
            func.coalesce(func.sum(Sale.total_paise), 0),
            func.max(Sale.created_at),
        )
        .where(Sale.shop_id == shop_id, Sale.customer_id.is_not(None), Sale.status == "completed")
        .group_by(Sale.customer_id)
    ).all()
    pay_rows = db.execute(
        select(
            Payment.customer_id,
            func.coalesce(func.sum(Payment.amount_paise), 0),
            func.max(Payment.created_at),
        )
        .where(Payment.shop_id == shop_id, Payment.customer_id.is_not(None), Payment.status == "completed")
        .group_by(Payment.customer_id)
    ).all()
    stats: dict[int, dict] = {}
    for cid, s_sum, s_max in sales_rows:
        stats[cid] = {"sales": int(s_sum), "paid": 0, "last": s_max}
    for cid, p_sum, p_max in pay_rows:
        st = stats.setdefault(cid, {"sales": 0, "paid": 0, "last": None})
        st["paid"] = int(p_sum)
        if p_max and (st["last"] is None or p_max > st["last"]):
            st["last"] = p_max
    return stats


def serialize_customer(c: Customer, outstanding_paise: int, last_activity: datetime | None = None) -> dict:
    return {
        "id": c.id,
        "name": c.name,
        "phone": c.phone,
        "preferred_language": c.preferred_language,
        "notes": c.notes,
        "outstanding": paise_to_str(outstanding_paise),
        "created_at": iso(c.created_at),
        "updated_at": iso(c.updated_at),
        "last_activity_at": iso(last_activity),
    }


def resolve_customer(db: Session, shop_id: int, name: str, name_en: str | None = None) -> dict:
    """Resolve a customer by exact normalized name, alias, or fuzzy match."""
    raw = (name or "").strip()
    norm = normalize_name(name_en or raw)
    raw_norm = normalize_name(raw)
    if not norm and not raw_norm:
        return {"status": "missing", "normalized": ""}

    customers = db.scalars(select(Customer).where(Customer.shop_id == shop_id)).all()
    # 1. Exact match on normalized_name or aliases
    for c in customers:
        alias_list = [a.strip() for a in (c.aliases or "").split("|") if a.strip()]
        if c.normalized_name in (norm, raw_norm) or norm in alias_list or raw_norm in alias_list or raw.lower() == c.name.lower():
            return {"status": "exact", "customer": c, "normalized": c.normalized_name}

    # 2. Fuzzy match
    cands = []
    for c in customers:
        s1 = difflib.SequenceMatcher(None, norm, c.normalized_name).ratio() if norm else 0.0
        s2 = difflib.SequenceMatcher(None, raw.lower(), c.name.lower()).ratio()
        score = max(s1, s2)
        first_in = norm.split(" ")[0] if norm else ""
        first_c = c.normalized_name.split(" ")[0] if c.normalized_name else ""
        if score >= 0.78 or (first_in and len(first_in) >= 3 and first_in == first_c):
            cands.append((score, c))
    cands.sort(key=lambda x: -x[0])
    if cands:
        return {"status": "similar", "candidates": [c for _, c in cands[:3]], "normalized": norm or raw_norm}
    return {"status": "new", "normalized": norm or raw_norm}


def create_customer(
    db: Session,
    shop_id: int,
    name: str,
    phone: str | None = None,
    preferred_language: str | None = None,
    notes: str | None = None,
    alias: str | None = None,
) -> dict:
    clean = name.strip()
    norm = normalize_name(alias or clean)
    if not clean or not norm:
        raise BusinessError("Customer name is required", 400)
    existing = db.scalar(
        select(Customer).where(Customer.shop_id == shop_id, Customer.normalized_name == norm)
    )
    if existing:
        raise BusinessError(f"Customer '{existing.name}' already exists", 409)
    aliases = None
    raw_norm = normalize_name(clean)
    if raw_norm and raw_norm != norm:
        aliases = raw_norm
    c = Customer(
        shop_id=shop_id,
        name=clean,
        normalized_name=norm,
        aliases=aliases,
        phone=(phone or "").strip() or None,
        preferred_language=preferred_language,
        notes=(notes or "").strip() or None,
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return serialize_customer(c, 0, None)


def list_customers(db: Session, shop_id: int, q: str | None = None, only_due: bool = False) -> list[dict]:
    stmt = select(Customer).where(Customer.shop_id == shop_id)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Customer.name.ilike(like),
                Customer.normalized_name.ilike(like),
                Customer.phone.ilike(like),
                Customer.aliases.ilike(like),
            )
        )
    rows = db.scalars(stmt).all()
    stats = _bulk_customer_stats(db, shop_id)
    out = []
    for c in rows:
        st = stats.get(c.id, {"sales": 0, "paid": 0, "last": None})
        bal = st["sales"] - st["paid"]
        if only_due and bal <= 0:
            continue
        out.append((bal, c.name.lower(), serialize_customer(c, bal, st["last"])))
    out.sort(key=lambda x: (-x[0], x[1]))
    return [item for _, _, item in out]


def get_customer_detail(db: Session, shop_id: int, customer_id: int) -> dict:
    c = db.scalar(select(Customer).where(Customer.shop_id == shop_id, Customer.id == customer_id))
    if not c:
        raise BusinessError("Customer not found", 404)
    sales = db.scalars(
        select(Sale)
        .where(Sale.shop_id == shop_id, Sale.customer_id == customer_id, Sale.status == "completed")
        .order_by(Sale.created_at.asc(), Sale.id.asc())
    ).all()
    payments = db.scalars(
        select(Payment)
        .where(Payment.shop_id == shop_id, Payment.customer_id == customer_id, Payment.status == "completed")
        .order_by(Payment.created_at.asc(), Payment.id.asc())
    ).all()

    events: list[tuple[datetime, int, dict]] = []
    total_purchases = 0
    for s in sales:
        total_purchases += s.total_paise
        events.append((
            s.created_at,
            0,
            {
                "type": "sale",
                "id": s.id,
                "amount_paise": s.total_paise,
                "amount": paise_to_str(s.total_paise),
                "date": iso(s.created_at),
                "note": s.note,
                "invoice_no": s.invoice_no,
                "sale_id": s.id,
                "method": s.payment_method,
            },
        ))
    total_paid = 0
    for p in payments:
        total_paid += p.amount_paise
        events.append((
            p.created_at,
            1,
            {
                "type": "payment",
                "id": p.id,
                "amount_paise": p.amount_paise,
                "amount": paise_to_str(p.amount_paise),
                "date": iso(p.created_at),
                "note": p.note or ("Paid at sale" if p.kind == "at_sale" else "Udhaar payment"),
                "invoice_no": None,
                "sale_id": p.sale_id,
                "method": p.method,
            },
        ))
    events.sort(key=lambda x: (x[0], x[1], x[2]["id"]))
    running = 0
    history = []
    last_dt = None
    for dt, _, ev in events:
        last_dt = dt
        if ev["type"] == "sale":
            running += ev["amount_paise"]
        else:
            running -= ev["amount_paise"]
        ev_clean = {k: v for k, v in ev.items() if k != "amount_paise"}
        ev_clean["running_balance"] = paise_to_str(running)
        history.append(ev_clean)
    history.reverse()  # newest first

    base = serialize_customer(c, total_purchases - total_paid, last_dt)
    base["total_purchases"] = paise_to_str(total_purchases)
    base["total_paid"] = paise_to_str(total_paid)
    base["history"] = history
    return base


def update_customer(db: Session, shop_id: int, customer_id: int, **fields) -> dict:
    c = db.scalar(select(Customer).where(Customer.shop_id == shop_id, Customer.id == customer_id))
    if not c:
        raise BusinessError("Customer not found", 404)
    if fields.get("name") is not None:
        clean = fields["name"].strip()
        norm = normalize_name(clean)
        if not clean or not norm:
            raise BusinessError("Customer name cannot be empty", 400)
        dup = db.scalar(
            select(Customer).where(
                Customer.shop_id == shop_id, Customer.normalized_name == norm, Customer.id != customer_id
            )
        )
        if dup:
            raise BusinessError(f"Another customer named '{dup.name}' already exists", 409)
        c.name = clean
        c.normalized_name = norm
    if "phone" in fields and fields["phone"] is not None:
        c.phone = fields["phone"].strip() or None
    if "preferred_language" in fields:
        c.preferred_language = fields["preferred_language"]
    if "notes" in fields and fields["notes"] is not None:
        c.notes = fields["notes"].strip() or None
    db.commit()
    db.refresh(c)
    bal = customer_outstanding_paise(db, shop_id, c.id)
    return serialize_customer(c, bal, None)


# ===========================================================================
# PRODUCTS & INVENTORY
# ===========================================================================
def serialize_product(p: Product) -> dict:
    return {
        "id": p.id,
        "name": p.name,
        "sku": p.sku,
        "unit": p.unit,
        "purchase_price": paise_to_str(p.purchase_price_paise),
        "selling_price": paise_to_str(p.selling_price_paise),
        "stock_qty": milli_to_str(p.stock_milli),
        "low_stock_threshold": milli_to_str(p.low_stock_threshold_milli),
        "is_low_stock": p.stock_milli <= p.low_stock_threshold_milli,
        "created_at": iso(p.created_at),
        "updated_at": iso(p.updated_at),
    }


def resolve_product(db: Session, shop_id: int, name: str, name_en: str | None = None) -> Product | None:
    raw = (name or "").strip()
    norm = normalize_name(name_en or raw)
    raw_norm = normalize_name(raw)
    if not norm and not raw_norm:
        return None
    products = db.scalars(select(Product).where(Product.shop_id == shop_id)).all()
    for p in products:
        aliases = [a.strip() for a in (p.aliases or "").split("|") if a.strip()]
        if p.normalized_name in (norm, raw_norm) or norm in aliases or raw_norm in aliases or raw.lower() == p.name.lower():
            return p
    best = None
    best_score = 0.0
    for p in products:
        score = max(
            difflib.SequenceMatcher(None, norm, p.normalized_name).ratio() if norm else 0.0,
            difflib.SequenceMatcher(None, raw.lower(), p.name.lower()).ratio(),
        )
        if score >= 0.82 and score > best_score:
            best_score = score
            best = p
    return best


def create_product(
    db: Session,
    shop_id: int,
    *,
    name: str,
    sku: str | None = None,
    unit: str = "pcs",
    purchase_price=None,
    selling_price=None,
    stock_qty="0",
    low_stock_threshold="5",
    alias: str | None = None,
) -> dict:
    clean = name.strip()
    norm = normalize_name(alias or clean)
    if not clean or not norm:
        raise BusinessError("Product name is required", 400)
    if db.scalar(select(Product).where(Product.shop_id == shop_id, Product.normalized_name == norm)):
        raise BusinessError(f"Product '{clean}' already exists", 409)
    clean_sku = (sku or "").strip() or None
    if clean_sku and db.scalar(select(Product).where(Product.shop_id == shop_id, Product.sku == clean_sku)):
        raise BusinessError(f"SKU '{clean_sku}' already exists", 409)
    try:
        pp = to_paise(purchase_price)
        sp = to_paise(selling_price)
        stock_m = to_milli(stock_qty, allow_zero=True) or 0
        thresh_m = to_milli(low_stock_threshold, allow_zero=True) or 0
    except MoneyError as e:
        raise BusinessError(str(e), 400) from e

    raw_norm = normalize_name(clean)
    aliases = raw_norm if raw_norm and raw_norm != norm else None
    p = Product(
        shop_id=shop_id,
        name=clean,
        normalized_name=norm,
        aliases=aliases,
        sku=clean_sku,
        unit=(unit or "pcs").strip()[:20],
        purchase_price_paise=pp,
        selling_price_paise=sp,
        stock_milli=stock_m,
        low_stock_threshold_milli=thresh_m,
    )
    db.add(p)
    db.flush()
    if stock_m != 0:
        db.add(
            InventoryMovement(
                shop_id=shop_id,
                product_id=p.id,
                delta_milli=stock_m,
                stock_after_milli=stock_m,
                reason="initial",
                note="Initial stock",
            )
        )
    db.commit()
    db.refresh(p)
    return serialize_product(p)


def list_products(db: Session, shop_id: int, q: str | None = None, low_stock: bool = False) -> list[dict]:
    stmt = select(Product).where(Product.shop_id == shop_id).order_by(Product.name.asc())
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(Product.name.ilike(like), Product.sku.ilike(like), Product.normalized_name.ilike(like))
        )
    if low_stock:
        stmt = stmt.where(Product.stock_milli <= Product.low_stock_threshold_milli)
    return [serialize_product(p) for p in db.scalars(stmt).all()]


def get_product(db: Session, shop_id: int, product_id: int) -> dict:
    p = db.scalar(select(Product).where(Product.shop_id == shop_id, Product.id == product_id))
    if not p:
        raise BusinessError("Product not found", 404)
    return serialize_product(p)


def update_product(db: Session, shop_id: int, product_id: int, **fields) -> dict:
    p = db.scalar(select(Product).where(Product.shop_id == shop_id, Product.id == product_id))
    if not p:
        raise BusinessError("Product not found", 404)
    if fields.get("name") is not None:
        clean = fields["name"].strip()
        norm = normalize_name(clean)
        if not clean or not norm:
            raise BusinessError("Product name cannot be empty", 400)
        dup = db.scalar(
            select(Product).where(Product.shop_id == shop_id, Product.normalized_name == norm, Product.id != product_id)
        )
        if dup:
            raise BusinessError(f"Another product named '{dup.name}' already exists", 409)
        p.name = clean
        p.normalized_name = norm
    if "sku" in fields and fields["sku"] is not None:
        s = fields["sku"].strip() or None
        if s and db.scalar(select(Product).where(Product.shop_id == shop_id, Product.sku == s, Product.id != product_id)):
            raise BusinessError(f"SKU '{s}' already exists", 409)
        p.sku = s
    if fields.get("unit") is not None:
        p.unit = fields["unit"].strip()[:20] or "pcs"
    try:
        if "purchase_price" in fields:
            p.purchase_price_paise = to_paise(fields["purchase_price"])
        if "selling_price" in fields:
            p.selling_price_paise = to_paise(fields["selling_price"])
        if fields.get("low_stock_threshold") is not None:
            p.low_stock_threshold_milli = to_milli(fields["low_stock_threshold"], allow_zero=True) or 0
    except MoneyError as e:
        raise BusinessError(str(e), 400) from e
    db.commit()
    db.refresh(p)
    return serialize_product(p)


def update_stock(
    db: Session, shop_id: int, product_id: int, *, change_type: str, quantity, note: str | None = None
) -> dict:
    p = db.scalar(select(Product).where(Product.shop_id == shop_id, Product.id == product_id))
    if not p:
        raise BusinessError("Product not found", 404)
    try:
        if change_type == "restock":
            delta = to_milli(quantity, allow_zero=False)
            new_stock = p.stock_milli + delta
        elif change_type == "adjustment":
            delta = to_milli(quantity, allow_zero=False, allow_negative=True)
            new_stock = p.stock_milli + delta
        elif change_type == "set":
            target = to_milli(quantity, allow_zero=True)
            delta = target - p.stock_milli
            new_stock = target
        else:
            raise BusinessError("change_type must be restock, adjustment, or set", 400)
    except MoneyError as e:
        raise BusinessError(str(e), 400) from e

    if new_stock < 0:
        raise BusinessError(
            f"Stock cannot go below zero (current: {milli_to_str(p.stock_milli)} {p.unit})", 400
        )
    p.stock_milli = new_stock
    db.add(
        InventoryMovement(
            shop_id=shop_id,
            product_id=p.id,
            delta_milli=delta,
            stock_after_milli=new_stock,
            reason="restock" if change_type == "restock" else "adjustment",
            note=(note or "").strip() or None,
        )
    )
    db.add(
        AuditLog(
            shop_id=shop_id,
            action="stock_updated",
            entity_type="product",
            entity_id=str(p.id),
            summary=f"{p.name}: {change_type} ({milli_to_str(delta)} -> {milli_to_str(new_stock)} {p.unit})",
        )
    )
    db.commit()
    db.refresh(p)
    return serialize_product(p)


def get_low_stock_products(db: Session, shop_id: int) -> list[dict]:
    products = db.scalars(
        select(Product)
        .where(Product.shop_id == shop_id, Product.stock_milli <= Product.low_stock_threshold_milli)
        .order_by((Product.stock_milli - Product.low_stock_threshold_milli).asc())
    ).all()
    if not products:
        return []
    since = utcnow() - timedelta(days=14)
    sold_rows = db.execute(
        select(SaleItem.product_id, func.coalesce(func.sum(SaleItem.quantity_milli), 0))
        .join(Sale, Sale.id == SaleItem.sale_id)
        .where(Sale.shop_id == shop_id, Sale.status == "completed", Sale.created_at >= since, SaleItem.product_id.is_not(None))
        .group_by(SaleItem.product_id)
    ).all()
    sold_map = {pid: int(q) for pid, q in sold_rows}

    out = []
    for p in products:
        sold14 = sold_map.get(p.id, 0)
        avg_daily_milli = sold14 // 14
        # Target = max(2 * threshold, 7 days of sales, 10 units)
        target_milli = max(p.low_stock_threshold_milli * 2, avg_daily_milli * 7, 10_000)
        suggested_milli = max(target_milli - p.stock_milli, 1000)
        # Round up to whole unit for clean restock suggestion
        suggested_units = (suggested_milli + 999) // 1000 * 1000
        d = serialize_product(p)
        d["suggested_restock_qty"] = milli_to_str(suggested_units)
        d["avg_daily_sales"] = milli_to_str(avg_daily_milli)
        out.append(d)
    return out


def list_inventory_movements(db: Session, shop_id: int, product_id: int | None = None, limit: int = 50) -> list[dict]:
    stmt = (
        select(InventoryMovement)
        .options(selectinload(InventoryMovement.product))
        .where(InventoryMovement.shop_id == shop_id)
        .order_by(InventoryMovement.created_at.desc(), InventoryMovement.id.desc())
        .limit(min(limit, 200))
    )
    if product_id:
        stmt = stmt.where(InventoryMovement.product_id == product_id)
    rows = db.scalars(stmt).all()
    return [
        {
            "id": m.id,
            "product_id": m.product_id,
            "product_name": m.product.name if m.product else "",
            "delta_qty": milli_to_str(m.delta_milli),
            "reason": m.reason,
            "sale_id": m.sale_id,
            "note": m.note,
            "stock_after": milli_to_str(m.stock_after_milli),
            "created_at": iso(m.created_at),
        }
        for m in rows
    ]


# ===========================================================================
# SALES & PAYMENTS
# ===========================================================================
def serialize_sale(s: Sale, *, include_items: bool = False, customer_outstanding: int | None = None) -> dict:
    disc = int(s.discount_paise or 0)
    d = {
        "id": s.id,
        "invoice_no": s.invoice_no,
        "customer_id": s.customer_id,
        "customer_name": s.customer.name if s.customer else None,
        "subtotal": paise_to_str(s.total_paise + disc),
        "discount": paise_to_str(disc),
        "total": paise_to_str(s.total_paise),
        "amount_paid": paise_to_str(s.paid_at_sale_paise),
        "due": paise_to_str(s.total_paise - s.paid_at_sale_paise),
        "payment_method": s.payment_method,
        "source": s.source,
        "status": s.status,
        "note": s.note,
        "created_at": iso(s.created_at),
        "item_count": len(s.items),
    }
    if include_items:
        d["items"] = [
            {
                "id": it.id,
                "product_id": it.product_id,
                "item_name": it.item_name,
                "quantity": milli_to_str(it.quantity_milli),
                "unit": it.unit,
                "unit_price": paise_to_str(it.unit_price_paise),
                "line_total": paise_to_str(it.line_total_paise),
            }
            for it in s.items
        ]
        d["customer_outstanding_after"] = paise_to_str(customer_outstanding)
    return d


def create_sale(
    db: Session,
    shop_id: int,
    *,
    items_in: list[dict],
    customer_id: int | None = None,
    customer_name: str | None = None,
    customer_alias: str | None = None,
    discount="0",
    amount_paid=None,
    payment_method: str = "cash",
    note: str | None = None,
    source: str = "manual",
    idempotency_key: str | None = None,
    fingerprint: str | None = None,
) -> tuple[dict, bool]:
    """Create a sale atomically. Returns (sale_detail, created_bool)."""
    if idempotency_key:
        existing = db.scalar(
            select(Sale)
            .options(selectinload(Sale.items), selectinload(Sale.customer))
            .where(Sale.shop_id == shop_id, Sale.idempotency_key == idempotency_key)
        )
        if existing:
            bal = customer_outstanding_paise(db, shop_id, existing.customer_id) if existing.customer_id else None
            return serialize_sale(existing, include_items=True, customer_outstanding=bal), False

    if not items_in:
        raise BusinessError("At least one item is required", 400)

    # Resolve customer
    customer: Customer | None = None
    if customer_id is not None:
        customer = db.scalar(select(Customer).where(Customer.shop_id == shop_id, Customer.id == customer_id))
        if not customer:
            raise BusinessError("Customer not found", 404)
    elif customer_name and customer_name.strip():
        res = resolve_customer(db, shop_id, customer_name.strip(), customer_alias)
        if res["status"] == "exact":
            customer = res["customer"]
        else:
            norm = res["normalized"] or normalize_name(customer_name.strip())
            raw_norm = normalize_name(customer_name.strip())
            customer = Customer(
                shop_id=shop_id,
                name=customer_name.strip(),
                normalized_name=norm,
                aliases=raw_norm if raw_norm and raw_norm != norm else None,
            )
            db.add(customer)
            db.flush()

    # Validate & price line items deterministically
    prepared_items = []
    subtotal_paise = 0
    for it in items_in:
        prod: Product | None = None
        if it.get("product_id") is not None:
            prod = db.scalar(select(Product).where(Product.shop_id == shop_id, Product.id == it["product_id"]))
            if not prod:
                raise BusinessError(f"Product {it['product_id']} not found", 404)
        elif it.get("name"):
            prod = resolve_product(db, shop_id, it["name"], it.get("name_en"))

        item_name = (it.get("name") or (prod.name if prod else "")).strip()
        if not item_name:
            raise BusinessError("Each item must have a product or name", 400)
        try:
            qty_milli = to_milli(it.get("quantity", "1"), allow_zero=False)
            up = to_paise(it.get("unit_price"), allow_zero=True)
            lt = to_paise(it.get("line_total"), allow_zero=True)
        except MoneyError as e:
            raise BusinessError(str(e), 400) from e

        if up is None and lt is None:
            if prod and prod.selling_price_paise is not None:
                up = prod.selling_price_paise
            else:
                raise BusinessError(f"Price is required for '{item_name}'", 400)
        if lt is None:
            lt = line_total_paise(qty_milli, up)
        elif up is None:
            up = int((Decimal(lt) * Decimal(1000) / Decimal(qty_milli)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        if lt <= 0:
            raise BusinessError(f"Line total for '{item_name}' must be positive", 400)

        subtotal_paise += lt
        prepared_items.append({
            "product": prod,
            "item_name": item_name,
            "quantity_milli": qty_milli,
            "unit": (it.get("unit") or (prod.unit if prod else None)),
            "unit_price_paise": up,
            "line_total_paise": lt,
            "unit_cost_paise": prod.purchase_price_paise if prod else None,
        })

    try:
        discount_paise = to_paise(discount, allow_zero=True) or 0
    except MoneyError as e:
        raise BusinessError(str(e), 400) from e
    if discount_paise >= subtotal_paise:
        raise BusinessError("Discount must be less than subtotal", 400)
    total_paise = subtotal_paise - discount_paise
    if total_paise <= 0:
        raise BusinessError("Sale total must be positive", 400)

    try:
        paid_paise = total_paise if amount_paid is None else to_paise(amount_paid, allow_zero=True)
    except MoneyError as e:
        raise BusinessError(str(e), 400) from e
    if paid_paise > total_paise:
        raise BusinessError("Amount paid cannot exceed sale total", 400)
    if paid_paise < total_paise and customer is None:
        raise BusinessError("A customer is required for credit/partial-payment sales", 400)

    # Atomic invoice counter increment
    shop = db.get(Shop, shop_id)
    shop.invoice_counter += 1
    invoice_no = f"INV-{shop_today().strftime('%Y%m')}-{shop.invoice_counter:04d}"

    sale = Sale(
        shop_id=shop_id,
        customer_id=customer.id if customer else None,
        invoice_no=invoice_no,
        discount_paise=discount_paise,
        total_paise=total_paise,
        paid_at_sale_paise=paid_paise,
        payment_method=payment_method if payment_method in ("cash", "upi", "card", "other") else "cash",
        source=source,
        status="completed",
        note=(note or "").strip() or None,
        idempotency_key=idempotency_key,
        fingerprint=fingerprint,
    )
    db.add(sale)
    db.flush()
    db.add(
        AuditLog(
            shop_id=shop_id,
            action="sale_created",
            entity_type="sale",
            entity_id=str(sale.id),
            summary=f"{invoice_no}: ₹{paise_to_str(total_paise)} (paid ₹{paise_to_str(paid_paise)}, disc ₹{paise_to_str(discount_paise)})",
        )
    )

    for pi in prepared_items:
        prod = pi["product"]
        db.add(
            SaleItem(
                sale_id=sale.id,
                shop_id=shop_id,
                product_id=prod.id if prod else None,
                item_name=pi["item_name"],
                quantity_milli=pi["quantity_milli"],
                unit=pi["unit"],
                unit_price_paise=pi["unit_price_paise"],
                line_total_paise=pi["line_total_paise"],
                unit_cost_paise=pi["unit_cost_paise"],
            )
        )
        if prod:
            prod.stock_milli -= pi["quantity_milli"]
            db.add(
                InventoryMovement(
                    shop_id=shop_id,
                    product_id=prod.id,
                    delta_milli=-pi["quantity_milli"],
                    stock_after_milli=prod.stock_milli,
                    reason="sale",
                    sale_id=sale.id,
                    note=invoice_no,
                )
            )

    if paid_paise > 0:
        db.add(
            Payment(
                shop_id=shop_id,
                customer_id=customer.id if customer else None,
                sale_id=sale.id,
                amount_paise=paid_paise,
                method=sale.payment_method,
                kind="at_sale",
                status="completed",
                note=f"Paid on {invoice_no}",
            )
        )

    db.commit()
    loaded = db.scalar(
        select(Sale).options(selectinload(Sale.items), selectinload(Sale.customer)).where(Sale.id == sale.id)
    )
    bal = customer_outstanding_paise(db, shop_id, customer.id) if customer else None
    return serialize_sale(loaded, include_items=True, customer_outstanding=bal), True


def list_sales(
    db: Session,
    shop_id: int,
    *,
    date_from: str | None = None,
    date_to: str | None = None,
    customer_id: int | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict:
    filters = [Sale.shop_id == shop_id]
    if customer_id is not None:
        filters.append(Sale.customer_id == customer_id)
    if date_from:
        try:
            s_utc, _ = day_bounds_utc(date.fromisoformat(date_from))
            filters.append(Sale.created_at >= s_utc)
        except ValueError as e:
            raise BusinessError("Invalid date_from (use YYYY-MM-DD)", 400) from e
    if date_to:
        try:
            _, e_utc = day_bounds_utc(date.fromisoformat(date_to))
            filters.append(Sale.created_at < e_utc)
        except ValueError as e:
            raise BusinessError("Invalid date_to (use YYYY-MM-DD)", 400) from e

    total_count = db.scalar(select(func.count(Sale.id)).where(*filters)) or 0
    rows = db.scalars(
        select(Sale)
        .options(selectinload(Sale.items), selectinload(Sale.customer))
        .where(*filters)
        .order_by(Sale.created_at.desc(), Sale.id.desc())
        .offset(max(offset, 0))
        .limit(min(limit, 200))
    ).all()
    return {"items": [serialize_sale(s) for s in rows], "total_count": int(total_count)}


def get_sale_detail(db: Session, shop_id: int, sale_id: int) -> dict:
    s = db.scalar(
        select(Sale)
        .options(selectinload(Sale.items), selectinload(Sale.customer))
        .where(Sale.shop_id == shop_id, Sale.id == sale_id)
    )
    if not s:
        raise BusinessError("Sale not found", 404)
    bal = customer_outstanding_paise(db, shop_id, s.customer_id) if s.customer_id else None
    return serialize_sale(s, include_items=True, customer_outstanding=bal)


def void_sale(db: Session, shop_id: int, sale_id: int) -> dict:
    s = db.scalar(
        select(Sale)
        .options(selectinload(Sale.items), selectinload(Sale.customer))
        .where(Sale.shop_id == shop_id, Sale.id == sale_id)
    )
    if not s:
        raise BusinessError("Sale not found", 404)
    if s.status == "void":
        bal = customer_outstanding_paise(db, shop_id, s.customer_id) if s.customer_id else None
        return serialize_sale(s, include_items=True, customer_outstanding=bal)

    s.status = "void"
    s.voided_at = utcnow()
    # Restore stock
    for it in s.items:
        if it.product_id:
            prod = db.scalar(select(Product).where(Product.shop_id == shop_id, Product.id == it.product_id))
            if prod:
                prod.stock_milli += it.quantity_milli
                db.add(
                    InventoryMovement(
                        shop_id=shop_id,
                        product_id=prod.id,
                        delta_milli=it.quantity_milli,
                        stock_after_milli=prod.stock_milli,
                        reason="sale_void",
                        sale_id=s.id,
                        note=f"Voided {s.invoice_no}",
                    )
                )
    # Void any linked at-sale payments
    linked_payments = db.scalars(
        select(Payment).where(Payment.shop_id == shop_id, Payment.sale_id == s.id, Payment.status == "completed")
    ).all()
    for p in linked_payments:
        p.status = "void"
    db.commit()
    bal = customer_outstanding_paise(db, shop_id, s.customer_id) if s.customer_id else None
    return serialize_sale(s, include_items=True, customer_outstanding=bal)


def get_receipt(db: Session, shop: Shop, sale_id: int) -> dict:
    sale_detail = get_sale_detail(db, shop.id, sale_id)
    cust_data = None
    if sale_detail["customer_id"]:
        c = db.scalar(select(Customer).where(Customer.shop_id == shop.id, Customer.id == sale_detail["customer_id"]))
        if c:
            bal = customer_outstanding_paise(db, shop.id, c.id)
            cust_data = serialize_customer(c, bal, None)
    return {"shop": serialize_shop(shop), "sale": sale_detail, "customer": cust_data}


def serialize_payment(p: Payment, outstanding_after: int | None = None) -> dict:
    return {
        "id": p.id,
        "customer_id": p.customer_id,
        "customer_name": p.customer.name if p.customer else None,
        "sale_id": p.sale_id,
        "amount": paise_to_str(p.amount_paise),
        "method": p.method,
        "note": p.note,
        "created_at": iso(p.created_at),
        "customer_outstanding_after": paise_to_str(outstanding_after),
    }


def record_payment(
    db: Session,
    shop_id: int,
    *,
    customer_id: int,
    amount,
    method: str = "cash",
    note: str | None = None,
    idempotency_key: str | None = None,
    fingerprint: str | None = None,
) -> tuple[dict, bool]:
    if idempotency_key:
        existing = db.scalar(
            select(Payment)
            .options(selectinload(Payment.customer))
            .where(Payment.shop_id == shop_id, Payment.idempotency_key == idempotency_key)
        )
        if existing:
            bal = customer_outstanding_paise(db, shop_id, existing.customer_id) if existing.customer_id else None
            return serialize_payment(existing, bal), False

    c = db.scalar(select(Customer).where(Customer.shop_id == shop_id, Customer.id == customer_id))
    if not c:
        raise BusinessError("Customer not found", 404)
    try:
        amt = to_paise(amount, allow_zero=False)
    except MoneyError as e:
        raise BusinessError(str(e), 400) from e

    p = Payment(
        shop_id=shop_id,
        customer_id=c.id,
        amount_paise=amt,
        method=method if method in ("cash", "upi", "card", "other") else "cash",
        kind="collection",
        status="completed",
        note=(note or "").strip() or None,
        idempotency_key=idempotency_key,
        fingerprint=fingerprint,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    p.customer = c
    bal = customer_outstanding_paise(db, shop_id, c.id)
    return serialize_payment(p, bal), True


def list_payments(db: Session, shop_id: int, customer_id: int | None = None, limit: int = 50) -> list[dict]:
    stmt = (
        select(Payment)
        .options(selectinload(Payment.customer))
        .where(Payment.shop_id == shop_id, Payment.status == "completed")
        .order_by(Payment.created_at.desc(), Payment.id.desc())
        .limit(min(limit, 200))
    )
    if customer_id is not None:
        stmt = stmt.where(Payment.customer_id == customer_id)
    return [serialize_payment(p) for p in db.scalars(stmt).all()]


# ===========================================================================
# EXPENSES
# ===========================================================================
def serialize_expense(e: Expense) -> dict:
    return {
        "id": e.id,
        "category": e.category,
        "amount": paise_to_str(e.amount_paise),
        "expense_date": e.expense_date.isoformat(),
        "description": e.description,
        "created_at": iso(e.created_at),
    }


def create_expense(
    db: Session,
    shop_id: int,
    *,
    category: str,
    amount,
    expense_date: str | None = None,
    description: str | None = None,
    source: str = "manual",
    idempotency_key: str | None = None,
    fingerprint: str | None = None,
) -> tuple[dict, bool]:
    if idempotency_key:
        existing = db.scalar(
            select(Expense).where(Expense.shop_id == shop_id, Expense.idempotency_key == idempotency_key)
        )
        if existing:
            return serialize_expense(existing), False
    try:
        amt = to_paise(amount, allow_zero=False)
    except MoneyError as e:
        raise BusinessError(str(e), 400) from e
    try:
        exp_d = date.fromisoformat(expense_date) if expense_date else shop_today()
    except ValueError as e:
        raise BusinessError("Invalid expense_date (use YYYY-MM-DD)", 400) from e

    e = Expense(
        shop_id=shop_id,
        category=category.strip().lower()[:40] or "other",
        amount_paise=amt,
        expense_date=exp_d,
        description=(description or "").strip() or None,
        source=source,
        idempotency_key=idempotency_key,
        fingerprint=fingerprint,
    )
    db.add(e)
    db.commit()
    db.refresh(e)
    return serialize_expense(e), True


def list_expenses(
    db: Session, shop_id: int, *, date_from: str | None = None, date_to: str | None = None, category: str | None = None
) -> list[dict]:
    filters = [Expense.shop_id == shop_id]
    if date_from:
        try:
            filters.append(Expense.expense_date >= date.fromisoformat(date_from))
        except ValueError as e:
            raise BusinessError("Invalid date_from", 400) from e
    if date_to:
        try:
            filters.append(Expense.expense_date <= date.fromisoformat(date_to))
        except ValueError as e:
            raise BusinessError("Invalid date_to", 400) from e
    if category and category.strip():
        filters.append(Expense.category == category.strip().lower())
    rows = db.scalars(
        select(Expense).where(*filters).order_by(Expense.expense_date.desc(), Expense.id.desc())
    ).all()
    return [serialize_expense(e) for e in rows]


def delete_expense(db: Session, shop_id: int, expense_id: int) -> None:
    e = db.scalar(select(Expense).where(Expense.shop_id == shop_id, Expense.id == expense_id))
    if not e:
        raise BusinessError("Expense not found", 404)
    db.delete(e)
    db.commit()


def expense_summary(db: Session, shop_id: int, *, period: str = "month", target_date: str | None = None) -> dict:
    d = date.fromisoformat(target_date) if target_date else shop_today()
    if period == "day":
        d_start, d_end = d, d
    else:
        last_day = calendar.monthrange(d.year, d.month)[1]
        d_start, d_end = date(d.year, d.month, 1), date(d.year, d.month, last_day)
    rows = db.execute(
        select(Expense.category, func.coalesce(func.sum(Expense.amount_paise), 0), func.count(Expense.id))
        .where(Expense.shop_id == shop_id, Expense.expense_date >= d_start, Expense.expense_date <= d_end)
        .group_by(Expense.category)
        .order_by(func.sum(Expense.amount_paise).desc())
    ).all()
    total = sum(int(r[1]) for r in rows)
    count = sum(int(r[2]) for r in rows)
    return {
        "period": period,
        "start": d_start.isoformat(),
        "end": d_end.isoformat(),
        "total": paise_to_str(total),
        "count": count,
        "by_category": [{"category": r[0], "total": paise_to_str(int(r[1])), "count": int(r[2])} for r in rows],
    }


# ===========================================================================
# REPORTS & BUSINESS INTELLIGENCE (100% SQL + Python Decimal, never LLM math)
# ===========================================================================
def _period_metrics(
    db: Session, shop_id: int, s_utc: datetime, e_utc: datetime, d_start: date, d_end: date, label: str
) -> dict:
    sale_row = db.execute(
        select(
            func.coalesce(func.sum(Sale.total_paise), 0),
            func.coalesce(func.sum(Sale.paid_at_sale_paise), 0),
            func.count(Sale.id),
        ).where(Sale.shop_id == shop_id, Sale.status == "completed", Sale.created_at >= s_utc, Sale.created_at < e_utc)
    ).one()
    revenue = int(sale_row[0])
    paid_at_sale = int(sale_row[1])
    sales_count = int(sale_row[2])
    credit_given = revenue - paid_at_sale

    cash_received = int(
        db.scalar(
            select(func.coalesce(func.sum(Payment.amount_paise), 0)).where(
                Payment.shop_id == shop_id,
                Payment.status == "completed",
                Payment.created_at >= s_utc,
                Payment.created_at < e_utc,
            )
        )
        or 0
    )

    expenses = int(
        db.scalar(
            select(func.coalesce(func.sum(Expense.amount_paise), 0)).where(
                Expense.shop_id == shop_id, Expense.expense_date >= d_start, Expense.expense_date <= d_end
            )
        )
        or 0
    )

    # Estimated gross profit only where purchase cost was known at sale time
    items = db.execute(
        select(SaleItem.line_total_paise, SaleItem.quantity_milli, SaleItem.unit_cost_paise)
        .join(Sale, Sale.id == SaleItem.sale_id)
        .where(Sale.shop_id == shop_id, Sale.status == "completed", Sale.created_at >= s_utc, Sale.created_at < e_utc)
    ).all()
    gross_profit = 0
    covered_revenue = 0
    for lt, qm, uc in items:
        if uc is not None:
            cost = line_total_paise(int(qm), int(uc))
            gross_profit += int(lt) - cost
            covered_revenue += int(lt)
    cost_coverage_pct = round((covered_revenue / revenue) * 100, 1) if revenue > 0 else 0.0

    return {
        "date": label,
        "revenue": paise_to_str(revenue),
        "cash_received": paise_to_str(cash_received),
        "credit_given": paise_to_str(credit_given),
        "expenses": paise_to_str(expenses),
        "estimated_gross_profit": paise_to_str(gross_profit),
        "cost_coverage_pct": cost_coverage_pct,
        "sales_count": sales_count,
    }


def product_performance(
    db: Session, shop_id: int, *, date_from: str | None = None, date_to: str | None = None, limit: int = 10
) -> list[dict]:
    filters = [Sale.shop_id == shop_id, Sale.status == "completed"]
    if date_from:
        s_utc, _ = day_bounds_utc(date.fromisoformat(date_from))
        filters.append(Sale.created_at >= s_utc)
    if date_to:
        _, e_utc = day_bounds_utc(date.fromisoformat(date_to))
        filters.append(Sale.created_at < e_utc)

    rows = db.execute(
        select(
            SaleItem.product_id,
            SaleItem.item_name,
            SaleItem.quantity_milli,
            SaleItem.line_total_paise,
            SaleItem.unit_cost_paise,
        )
        .join(Sale, Sale.id == SaleItem.sale_id)
        .where(*filters)
    ).all()

    agg: dict[tuple, dict] = {}
    for pid, name, qm, lt, uc in rows:
        key = (pid, name.lower()) if pid is None else (pid, "")
        rec = agg.setdefault(key, {"product_id": pid, "name": name, "qty": 0, "rev": 0, "gp": 0, "has_cost": False})
        rec["qty"] += int(qm)
        rec["rev"] += int(lt)
        if uc is not None:
            rec["has_cost"] = True
            rec["gp"] += int(lt) - line_total_paise(int(qm), int(uc))

    ranked = sorted(agg.values(), key=lambda r: (-r["rev"], -r["qty"]))[: min(limit, 50)]
    return [
        {
            "product_id": r["product_id"],
            "name": r["name"],
            "qty_sold": milli_to_str(r["qty"]),
            "revenue": paise_to_str(r["rev"]),
            "estimated_gross_profit": paise_to_str(r["gp"]) if r["has_cost"] else None,
        }
        for r in ranked
    ]


def daily_report(db: Session, shop_id: int, target_date: str | None = None) -> dict:
    d = date.fromisoformat(target_date) if target_date else shop_today()
    s_utc, e_utc = day_bounds_utc(d)
    summary = _period_metrics(db, shop_id, s_utc, e_utc, d, d, d.isoformat())
    summary["top_products"] = product_performance(db, shop_id, date_from=d.isoformat(), date_to=d.isoformat(), limit=5)
    exp = expense_summary(db, shop_id, period="day", target_date=d.isoformat())
    summary["expense_by_category"] = [{"category": c["category"], "total": c["total"]} for c in exp["by_category"]]
    return summary


def trends_report(db: Session, shop_id: int, days: int = 7) -> list[dict]:
    days = max(1, min(days, 90))
    today = shop_today()
    out = []
    for offset in range(days - 1, -1, -1):
        d = today - timedelta(days=offset)
        s_utc, e_utc = day_bounds_utc(d)
        m = _period_metrics(db, shop_id, s_utc, e_utc, d, d, d.isoformat())
        out.append({
            "date": d.isoformat(),
            "revenue": m["revenue"],
            "expenses": m["expenses"],
            "cash_received": m["cash_received"],
            "estimated_gross_profit": m["estimated_gross_profit"],
        })
    return out


def monthly_report(db: Session, shop_id: int, month_str: str | None = None) -> dict:
    if month_str:
        try:
            y, m = map(int, month_str.split("-"))
        except Exception as e:
            raise BusinessError("Invalid month (use YYYY-MM)", 400) from e
    else:
        t = shop_today()
        y, m = t.year, t.month
    s_utc, e_utc, d_start, d_end = month_bounds_utc(y, m)
    label = f"{y:04d}-{m:02d}"
    summary = _period_metrics(db, shop_id, s_utc, e_utc, d_start, d_end, label)
    summary["month"] = label

    daily = []
    cur = d_start
    today = shop_today()
    cap = min(d_end, today)
    while cur <= cap:
        ds, de = day_bounds_utc(cur)
        dm = _period_metrics(db, shop_id, ds, de, cur, cur, cur.isoformat())
        daily.append({
            "date": cur.isoformat(),
            "revenue": dm["revenue"],
            "expenses": dm["expenses"],
            "cash_received": dm["cash_received"],
            "estimated_gross_profit": dm["estimated_gross_profit"],
        })
        cur += timedelta(days=1)
    summary["daily"] = daily
    summary["top_products"] = product_performance(db, shop_id, date_from=d_start.isoformat(), date_to=d_end.isoformat(), limit=10)
    exp = expense_summary(db, shop_id, period="month", target_date=d_start.isoformat())
    summary["expense_by_category"] = [{"category": c["category"], "total": c["total"]} for c in exp["by_category"]]
    return summary


def outstanding_report(db: Session, shop_id: int) -> dict:
    custs = list_customers(db, shop_id, only_due=True)
    total_paise = sum(to_paise(c["outstanding"]) or 0 for c in custs)
    return {
        "total": paise_to_str(total_paise),
        "customers": [
            {
                "id": c["id"],
                "name": c["name"],
                "phone": c["phone"],
                "outstanding": c["outstanding"],
                "last_activity_at": c["last_activity_at"],
            }
            for c in custs
        ],
    }


def sales_report(db: Session, shop_id: int, *, date_from: str | None = None, date_to: str | None = None) -> dict:
    d_to = date.fromisoformat(date_to) if date_to else shop_today()
    d_from = date.fromisoformat(date_from) if date_from else (d_to - timedelta(days=6))
    s_utc, _ = day_bounds_utc(d_from)
    _, e_utc = day_bounds_utc(d_to)
    m = _period_metrics(db, shop_id, s_utc, e_utc, d_from, d_to, f"{d_from.isoformat()}..{d_to.isoformat()}")
    series = []
    cur = d_from
    while cur <= d_to and len(series) < 92:
        ds, de = day_bounds_utc(cur)
        dm = _period_metrics(db, shop_id, ds, de, cur, cur, cur.isoformat())
        series.append({
            "date": cur.isoformat(),
            "revenue": dm["revenue"],
            "expenses": dm["expenses"],
            "cash_received": dm["cash_received"],
            "estimated_gross_profit": dm["estimated_gross_profit"],
        })
        cur += timedelta(days=1)
    return {
        "total_revenue": m["revenue"],
        "total_cash_received": m["cash_received"],
        "total_credit_given": m["credit_given"],
        "sales_count": m["sales_count"],
        "series": series,
    }


def dashboard_report(db: Session, shop_id: int) -> dict:
    today = shop_today()
    ts, te = day_bounds_utc(today)
    today_summary = _period_metrics(db, shop_id, ts, te, today, today, today.isoformat())

    ms, me, md_s, md_e = month_bounds_utc(today.year, today.month)
    month_summary = _period_metrics(db, shop_id, ms, me, md_s, md_e, f"{today.year:04d}-{today.month:02d}")

    out_rep = outstanding_report(db, shop_id)

    # Recent transactions (mix of sales, udhaar collections, expenses)
    recents = []
    for s in db.scalars(
        select(Sale).options(selectinload(Sale.customer)).where(Sale.shop_id == shop_id).order_by(Sale.created_at.desc()).limit(8)
    ).all():
        recents.append((
            s.created_at,
            {
                "kind": "sale",
                "id": s.id,
                "title": f"{s.invoice_no}" + (f" · {s.customer.name}" if s.customer else " · Walk-in"),
                "amount": paise_to_str(s.total_paise),
                "created_at": iso(s.created_at),
                "customer_name": s.customer.name if s.customer else None,
                "status": s.status,
            },
        ))
    for p in db.scalars(
        select(Payment)
        .options(selectinload(Payment.customer))
        .where(Payment.shop_id == shop_id, Payment.kind == "collection", Payment.status == "completed")
        .order_by(Payment.created_at.desc())
        .limit(6)
    ).all():
        recents.append((
            p.created_at,
            {
                "kind": "payment",
                "id": p.id,
                "title": f"Payment · {p.customer.name if p.customer else 'Customer'}",
                "amount": paise_to_str(p.amount_paise),
                "created_at": iso(p.created_at),
                "customer_name": p.customer.name if p.customer else None,
            },
        ))
    for e in db.scalars(
        select(Expense).where(Expense.shop_id == shop_id).order_by(Expense.created_at.desc()).limit(6)
    ).all():
        recents.append((
            e.created_at,
            {
                "kind": "expense",
                "id": e.id,
                "title": f"Expense · {e.category.replace('_', ' ').title()}",
                "amount": paise_to_str(e.amount_paise),
                "created_at": iso(e.created_at),
                "customer_name": None,
            },
        ))
    recents.sort(key=lambda x: x[0], reverse=True)

    total_customers = int(db.scalar(select(func.count(Customer.id)).where(Customer.shop_id == shop_id)) or 0)
    total_products = int(db.scalar(select(func.count(Product.id)).where(Product.shop_id == shop_id)) or 0)

    return {
        "today": today_summary,
        "month": month_summary,
        "total_outstanding": out_rep["total"],
        "customers_with_dues": len(out_rep["customers"]),
        "total_customers": total_customers,
        "total_products": total_products,
        "recent_transactions": [r for _, r in recents[:10]],
        "low_stock": get_low_stock_products(db, shop_id)[:8],
    }


def list_audit_logs(db: Session, shop_id: int, limit: int = 50) -> list[dict]:
    rows = db.scalars(
        select(AuditLog)
        .where(AuditLog.shop_id == shop_id)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(min(limit, 200))
    ).all()
    return [
        {
            "id": r.id,
            "action": r.action,
            "entity_type": r.entity_type,
            "entity_id": r.entity_id,
            "summary": r.summary,
            "created_at": iso(r.created_at),
        }
        for r in rows
    ]


# ===========================================================================
# PAYMENT REMINDERS (draft -> approve -> shopkeeper opens WhatsApp/SMS)
# ===========================================================================
_REMINDER_TEMPLATES = {
    "bn-IN": "নমস্কার {name}, {shop} থেকে বলছি। আপনার খাতায় ₹{amount} বাকি আছে। সুবিধামতো পরিশোধ করলে খুব ভালো হয়। ধন্যবাদ।",
    "hi-IN": "नमस्ते {name}, {shop} से बोल रहे हैं। आपके खाते में ₹{amount} बाकी हैं। कृपया सुविधा अनुसार भुगतान कर दें। धन्यवाद।",
    "en-IN": "Hello {name}, this is a gentle payment reminder from {shop}. Your current outstanding balance is ₹{amount}. Thank you!",
}


def _clean_phone_wa(phone: str | None) -> str | None:
    if not phone:
        return None
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) == 10:
        return "91" + digits
    return digits if len(digits) >= 10 else None


def serialize_reminder(r: Reminder) -> dict:
    phone = r.customer.phone if r.customer else None
    wa_url = None
    sms_url = None
    if r.status in ("approved", "sent_manually"):
        encoded = urllib.parse.quote(r.message)
        wa_num = _clean_phone_wa(phone)
        wa_url = f"https://wa.me/{wa_num}?text={encoded}" if wa_num else f"https://wa.me/?text={encoded}"
        sms_url = f"sms:{phone}?body={encoded}" if phone else f"sms:?body={encoded}"
    return {
        "id": r.id,
        "customer_id": r.customer_id,
        "customer_name": r.customer.name if r.customer else "",
        "customer_phone": phone,
        "language": r.language,
        "message": r.message,
        "amount": paise_to_str(r.amount_paise),
        "status": r.status,
        "whatsapp_url": wa_url,
        "sms_url": sms_url,
        "created_at": iso(r.created_at),
        "approved_at": iso(r.approved_at),
    }


def draft_reminder(db: Session, shop: Shop, customer_id: int, language: str | None = None) -> dict:
    c = db.scalar(select(Customer).where(Customer.shop_id == shop.id, Customer.id == customer_id))
    if not c:
        raise BusinessError("Customer not found", 404)
    bal = customer_outstanding_paise(db, shop.id, c.id)
    if bal <= 0:
        raise BusinessError(f"{c.name} has no outstanding balance", 400)
    lang = language or c.preferred_language or shop.preferred_language or "bn-IN"
    if lang not in _REMINDER_TEMPLATES:
        lang = "bn-IN"
    msg = _REMINDER_TEMPLATES[lang].format(name=c.name, shop=shop.name, amount=fmt_rupees_human(bal))
    r = Reminder(
        shop_id=shop.id,
        customer_id=c.id,
        language=lang,
        message=msg,
        amount_paise=bal,
        status="draft",
    )
    db.add(r)
    db.commit()
    db.refresh(r)
    r.customer = c
    return serialize_reminder(r)


def list_reminders(db: Session, shop_id: int, status_filter: str | None = None) -> list[dict]:
    stmt = (
        select(Reminder)
        .options(selectinload(Reminder.customer))
        .where(Reminder.shop_id == shop_id)
        .order_by(Reminder.created_at.desc())
    )
    if status_filter:
        stmt = stmt.where(Reminder.status == status_filter)
    return [serialize_reminder(r) for r in db.scalars(stmt).all()]


def update_reminder_draft(db: Session, shop_id: int, reminder_id: int, message: str) -> dict:
    r = db.scalar(
        select(Reminder).options(selectinload(Reminder.customer)).where(Reminder.shop_id == shop_id, Reminder.id == reminder_id)
    )
    if not r:
        raise BusinessError("Reminder not found", 404)
    if r.status != "draft":
        raise BusinessError("Only draft reminders can be edited", 400)
    r.message = message.strip()
    db.commit()
    return serialize_reminder(r)


def approve_reminder(db: Session, shop_id: int, reminder_id: int) -> dict:
    r = db.scalar(
        select(Reminder).options(selectinload(Reminder.customer)).where(Reminder.shop_id == shop_id, Reminder.id == reminder_id)
    )
    if not r:
        raise BusinessError("Reminder not found", 404)
    r.status = "approved"
    r.approved_at = utcnow()
    db.commit()
    return serialize_reminder(r)


def mark_reminder_sent(db: Session, shop_id: int, reminder_id: int) -> dict:
    r = db.scalar(
        select(Reminder).options(selectinload(Reminder.customer)).where(Reminder.shop_id == shop_id, Reminder.id == reminder_id)
    )
    if not r:
        raise BusinessError("Reminder not found", 404)
    if r.status == "draft":
        raise BusinessError("Approve the reminder before marking it sent", 400)
    r.status = "sent_manually"
    db.commit()
    return serialize_reminder(r)


def delete_reminder(db: Session, shop_id: int, reminder_id: int) -> None:
    r = db.scalar(select(Reminder).where(Reminder.shop_id == shop_id, Reminder.id == reminder_id))
    if not r:
        raise BusinessError("Reminder not found", 404)
    db.delete(r)
    db.commit()
