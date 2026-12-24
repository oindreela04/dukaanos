"""Sales, receipts, and payments routes."""
from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlalchemy.orm import Session

from ..auth import AuthContext, get_auth
from ..database import get_db
from ..schemas import PaymentCreate, SaleCreate
from ..services import business_tools as bt

router = APIRouter(tags=["sales"])


@router.post("/sales", status_code=status.HTTP_201_CREATED)
def create_sale(
    body: SaleCreate,
    response: Response,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    auth: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
):
    sale, created = bt.create_sale(
        db,
        auth.shop.id,
        items_in=[it.model_dump() for it in body.items],
        customer_id=body.customer_id,
        customer_name=body.customer_name,
        discount=body.discount,
        amount_paid=body.amount_paid,
        payment_method=body.payment_method,
        note=body.note,
        source="manual",
        idempotency_key=idempotency_key,
    )
    if not created:
        response.status_code = status.HTTP_200_OK
    return sale


@router.get("/sales")
def list_sales(
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    customer_id: int | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    auth: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
):
    return bt.list_sales(db, auth.shop.id, date_from=date_from, date_to=date_to, customer_id=customer_id, limit=limit, offset=offset)


@router.get("/sales/{sale_id}")
def get_sale(sale_id: int, auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    return bt.get_sale_detail(db, auth.shop.id, sale_id)


@router.post("/sales/{sale_id}/void")
def void_sale(sale_id: int, auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    return bt.void_sale(db, auth.shop.id, sale_id)


@router.get("/sales/{sale_id}/receipt")
def sale_receipt(sale_id: int, auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    return bt.get_receipt(db, auth.shop, sale_id)


@router.post("/payments", status_code=status.HTTP_201_CREATED)
def create_payment(
    body: PaymentCreate,
    response: Response,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    auth: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
):
    pay, created = bt.record_payment(
        db, auth.shop.id, customer_id=body.customer_id, amount=body.amount,
        method=body.method, note=body.note, idempotency_key=idempotency_key,
    )
    if not created:
        response.status_code = status.HTTP_200_OK
    return pay


@router.get("/payments")
def list_payments(
    customer_id: int | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    auth: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
):
    return bt.list_payments(db, auth.shop.id, customer_id=customer_id, limit=limit)
