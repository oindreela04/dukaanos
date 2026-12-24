"""Expense tracking routes."""
from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlalchemy.orm import Session

from ..auth import AuthContext, get_auth
from ..database import get_db
from ..schemas import ExpenseCreate
from ..services import business_tools as bt

router = APIRouter(prefix="/expenses", tags=["expenses"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_expense(
    body: ExpenseCreate,
    response: Response,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    auth: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
):
    exp, created = bt.create_expense(
        db, auth.shop.id, category=body.category, amount=body.amount,
        expense_date=body.expense_date, description=body.description, idempotency_key=idempotency_key,
    )
    if not created:
        response.status_code = status.HTTP_200_OK
    return exp


@router.get("")
def list_expenses(
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    category: str | None = Query(default=None),
    auth: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
):
    return bt.list_expenses(db, auth.shop.id, date_from=date_from, date_to=date_to, category=category)


@router.get("/summary")
def expense_summary(
    period: str = Query(default="month", pattern="^(day|month)$"),
    date: str | None = Query(default=None),
    auth: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
):
    return bt.expense_summary(db, auth.shop.id, period=period, target_date=date)


@router.delete("/{expense_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_expense(expense_id: int, auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    bt.delete_expense(db, auth.shop.id, expense_id)
