"""Customer & Udhaar balance endpoints."""
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import AuthContext, get_auth
from ..database import get_db
from ..models import Customer
from ..money import paise_to_str
from ..schemas import CustomerCreate, CustomerUpdate
from ..services import business_tools as bt

router = APIRouter(prefix="/customers", tags=["customers"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_customer(body: CustomerCreate, auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    return bt.create_customer(
        db, auth.shop.id, name=body.name, phone=body.phone,
        preferred_language=body.preferred_language, notes=body.notes,
    )


@router.get("")
def list_customers(
    q: str | None = Query(default=None),
    only_due: bool = Query(default=False),
    auth: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
):
    return bt.list_customers(db, auth.shop.id, q=q, only_due=only_due)


@router.get("/{customer_id}")
def get_customer(customer_id: int, auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    return bt.get_customer_detail(db, auth.shop.id, customer_id)


@router.patch("/{customer_id}")
def update_customer(
    customer_id: int, body: CustomerUpdate, auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)
):
    return bt.update_customer(db, auth.shop.id, customer_id, **body.model_dump(exclude_unset=True))


@router.get("/{customer_id}/balance")
def get_balance(customer_id: int, auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    c = db.scalar(select(Customer).where(Customer.shop_id == auth.shop.id, Customer.id == customer_id))
    if not c:
        raise bt.BusinessError("Customer not found", 404)
    bal = bt.customer_outstanding_paise(db, auth.shop.id, c.id)
    return {"customer_id": c.id, "name": c.name, "outstanding": paise_to_str(bal)}
