"""Business intelligence and dashboard report routes."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..auth import AuthContext, get_auth
from ..database import get_db
from ..services import business_tools as bt

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/dashboard")
def dashboard(auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    return bt.dashboard_report(db, auth.shop.id)


@router.get("/daily")
def daily(date: str | None = Query(default=None), auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    return bt.daily_report(db, auth.shop.id, target_date=date)


@router.get("/monthly")
def monthly(month: str | None = Query(default=None), auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    return bt.monthly_report(db, auth.shop.id, month_str=month)


@router.get("/trends")
def trends(days: int = Query(default=7, ge=1, le=90), auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    return bt.trends_report(db, auth.shop.id, days=days)


@router.get("/sales")
def sales_report(
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    auth: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
):
    return bt.sales_report(db, auth.shop.id, date_from=date_from, date_to=date_to)


@router.get("/expenses")
def expenses_report(
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    auth: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
):
    items = bt.list_expenses(db, auth.shop.id, date_from=date_from, date_to=date_to)
    from ..money import paise_to_str, to_paise
    by_cat: dict[str, list[int]] = {}
    total = 0
    for it in items:
        p = to_paise(it["amount"]) or 0
        total += p
        c = by_cat.setdefault(it["category"], [0, 0])
        c[0] += p
        c[1] += 1
    return {
        "total": paise_to_str(total),
        "count": len(items),
        "by_category": [
            {"category": k, "total": paise_to_str(v[0]), "count": v[1]}
            for k, v in sorted(by_cat.items(), key=lambda x: -x[1][0])
        ],
    }


@router.get("/outstanding")
def outstanding(auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    return bt.outstanding_report(db, auth.shop.id)


@router.get("/products")
def products_perf(
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=50),
    auth: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
):
    return bt.product_performance(db, auth.shop.id, date_from=date_from, date_to=date_to, limit=limit)


@router.get("/audit-logs")
def audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    auth: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
):
    return bt.list_audit_logs(db, auth.shop.id, limit=limit)
