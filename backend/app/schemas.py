"""Pydantic request/response schemas matching docs/API_CONTRACT.md."""
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field

Lang = Literal["bn-IN", "hi-IN", "en-IN"]
PaymentMethod = Literal["cash", "upi", "card", "other"]


# ---------- Auth & Shop ----------
class RegisterRequest(BaseModel):
    shop_name: str = Field(min_length=1, max_length=120)
    owner_name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    phone: str | None = Field(default=None, max_length=20)
    preferred_language: Lang = "bn-IN"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ShopUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    owner_name: str | None = Field(default=None, min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=20)
    address: str | None = Field(default=None, max_length=300)
    preferred_language: Lang | None = None
    voice_confirm_mode: Literal["smart", "always"] | None = None


# ---------- Customers ----------
class CustomerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=20)
    preferred_language: Lang | None = None
    notes: str | None = Field(default=None, max_length=1000)


class CustomerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=20)
    preferred_language: Lang | None = None
    notes: str | None = Field(default=None, max_length=1000)


# ---------- Products & Inventory ----------
class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    sku: str | None = Field(default=None, max_length=64)
    unit: str = Field(default="pcs", max_length=20)
    purchase_price: str | int | float | None = None
    selling_price: str | int | float | None = None
    stock_qty: str | int | float = "0"
    low_stock_threshold: str | int | float = "5"


class ProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    sku: str | None = Field(default=None, max_length=64)
    unit: str | None = Field(default=None, max_length=20)
    purchase_price: str | int | float | None = None
    selling_price: str | int | float | None = None
    low_stock_threshold: str | int | float | None = None


class StockUpdateRequest(BaseModel):
    change_type: Literal["restock", "adjustment", "set"]
    quantity: str | int | float
    note: str | None = Field(default=None, max_length=300)


# ---------- Sales & Payments ----------
class SaleItemIn(BaseModel):
    product_id: int | None = None
    name: str | None = Field(default=None, max_length=120)
    quantity: str | int | float = "1"
    unit: str | None = Field(default=None, max_length=20)
    unit_price: str | int | float | None = None


class SaleCreate(BaseModel):
    customer_id: int | None = None
    customer_name: str | None = Field(default=None, max_length=120)
    items: list[SaleItemIn] = Field(min_length=1)
    discount: str | int | float | None = "0"
    amount_paid: str | int | float | None = None
    payment_method: PaymentMethod = "cash"
    note: str | None = Field(default=None, max_length=300)


class PaymentCreate(BaseModel):
    customer_id: int
    amount: str | int | float
    method: PaymentMethod = "cash"
    note: str | None = Field(default=None, max_length=300)


# ---------- Expenses ----------
class ExpenseCreate(BaseModel):
    category: str = Field(min_length=1, max_length=40)
    amount: str | int | float
    expense_date: str | None = None  # YYYY-MM-DD
    description: str | None = Field(default=None, max_length=300)


# ---------- Reminders ----------
class ReminderDraftRequest(BaseModel):
    customer_id: int
    language: Lang | None = None


class ReminderUpdateRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


# ---------- Voice ----------
class VoiceConfirmRequest(BaseModel):
    conversation_id: int
    decision: Literal["confirm", "cancel"]
    client_request_id: str = Field(min_length=1, max_length=64)
    speak: bool = True


class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2500)
    language: Lang = "bn-IN"


def iso(dt) -> str | None:
    if dt is None:
        return None
    return dt.isoformat() + "Z" if dt.tzinfo is None else dt.isoformat()


def serialize_shop(s) -> dict[str, Any]:
    return {
        "id": s.id,
        "name": s.name,
        "owner_name": s.owner_name,
        "phone": s.phone,
        "address": s.address,
        "preferred_language": s.preferred_language,
        "voice_confirm_mode": s.voice_confirm_mode,
        "created_at": iso(s.created_at),
    }


def serialize_user(u) -> dict[str, Any]:
    return {
        "id": u.id,
        "name": u.name,
        "email": u.email,
        "role": u.role,
        "shop_id": u.shop_id,
    }
