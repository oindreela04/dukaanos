"""Inventory, products, stock updates, and movement history routes."""
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from ..auth import AuthContext, get_auth
from ..database import get_db
from ..schemas import ProductCreate, ProductUpdate, StockUpdateRequest
from ..services import business_tools as bt

router = APIRouter(tags=["inventory"])


@router.post("/products", status_code=status.HTTP_201_CREATED)
def create_product(body: ProductCreate, auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    return bt.create_product(db, auth.shop.id, **body.model_dump())


@router.get("/products")
def list_products(
    q: str | None = Query(default=None),
    low_stock: bool = Query(default=False),
    auth: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
):
    return bt.list_products(db, auth.shop.id, q=q, low_stock=low_stock)


@router.get("/products/low-stock")
def low_stock_products(auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    return bt.get_low_stock_products(db, auth.shop.id)


@router.get("/products/{product_id}")
def get_product(product_id: int, auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    return bt.get_product(db, auth.shop.id, product_id)


@router.patch("/products/{product_id}")
def update_product(
    product_id: int, body: ProductUpdate, auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)
):
    return bt.update_product(db, auth.shop.id, product_id, **body.model_dump(exclude_unset=True))


@router.post("/products/{product_id}/stock")
def update_stock(
    product_id: int, body: StockUpdateRequest, auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)
):
    return bt.update_stock(db, auth.shop.id, product_id, change_type=body.change_type, quantity=body.quantity, note=body.note)


@router.get("/inventory/movements")
def inventory_movements(
    product_id: int | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    auth: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
):
    return bt.list_inventory_movements(db, auth.shop.id, product_id=product_id, limit=limit)
