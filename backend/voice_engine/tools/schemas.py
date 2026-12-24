"""Pydantic input models for every DukaanOS business tool.

These models are the single source of truth for tool arguments: the executor
validates LLM-produced arguments against them, and the JSON Schema exported by
the registry is derived from them.
"""
from __future__ import annotations

import re
from datetime import date as Date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from voice_engine.core.money import MAX_AMOUNT, q2

PaymentMode = Literal["cash", "upi", "card", "other"]
Unit = Literal["kg", "gram", "litre", "ml", "piece", "packet", "dozen", "box", "bottle", "other"]
Period = Literal["today", "yesterday", "this_week", "last_week", "this_month", "last_month", "all", "custom"]

_NAME = Field(min_length=1, max_length=80)
_NOTE = Field(default=None, max_length=300)


class ToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class EmptyInput(ToolInput):
    pass


class SaleItemInput(ToolInput):
    product_name: str = Field(min_length=1, max_length=80, description="Product name (Latin transliteration).")
    quantity: Decimal = Field(gt=0, le=1_000_000, description="Quantity sold.")
    unit: Unit | None = Field(default=None, description="Unit of the quantity.")
    unit_price: Decimal | None = Field(default=None, ge=0, le=MAX_AMOUNT, description="Price per unit, if known.")
    line_total: Decimal | None = Field(default=None, ge=0, le=MAX_AMOUNT, description="Line total, if known.")

    @model_validator(mode="after")
    def _fill_line_total(self) -> "SaleItemInput":
        if self.line_total is None and self.unit_price is not None:
            self.line_total = q2(self.quantity * self.unit_price)
        return self


class AddSaleInput(ToolInput):
    customer_name: str | None = Field(default=None, max_length=80, description="Customer name; omit for a walk-in sale.")
    total_amount: Decimal = Field(gt=0, le=MAX_AMOUNT, description="Total sale value in rupees.")
    payment_received: Decimal = Field(ge=0, le=MAX_AMOUNT, description="Amount paid right now (0 for full credit).")
    payment_mode: PaymentMode | None = Field(default=None)
    items: list[SaleItemInput] = Field(default_factory=list, max_length=30)
    note: str | None = _NOTE
    business_date: Date | None = Field(default=None, description="Date of the sale; default today (IST).")
    create_customer_if_missing: bool = Field(default=True, description="Create the customer if the name is new.")

    @model_validator(mode="after")
    def _business_rules(self) -> "AddSaleInput":
        if self.payment_received > self.total_amount:
            raise ValueError("payment_received cannot be greater than total_amount")
        if self.payment_received < self.total_amount and not self.customer_name:
            raise ValueError("customer_name is required when payment_received is less than total_amount")
        totals = [i.line_total for i in self.items]
        if self.items and all(t is not None for t in totals):
            items_total = sum((t for t in totals if t is not None), Decimal("0.00"))
            if abs(items_total - self.total_amount) > Decimal("0.01"):
                raise ValueError("sum of item line_total must equal total_amount")
        return self


class RecordPaymentInput(ToolInput):
    customer_name: str = Field(min_length=1, max_length=80)
    amount: Decimal = Field(gt=0, le=MAX_AMOUNT)
    payment_mode: PaymentMode | None = None
    note: str | None = _NOTE
    business_date: Date | None = None


class AddCustomerInput(ToolInput):
    name: str = Field(min_length=1, max_length=80)
    phone: str | None = Field(default=None, max_length=20)
    note: str | None = _NOTE

    @field_validator("phone")
    @classmethod
    def _phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        digits = re.sub(r"\D", "", value)
        if digits.startswith("91") and len(digits) == 12:
            digits = digits[2:]
        if len(digits) < 6 or len(digits) > 15:
            raise ValueError("phone must contain 6 to 15 digits")
        return digits


class GetCustomerBalanceInput(ToolInput):
    customer_name: str = Field(min_length=1, max_length=80)


class GetCustomerHistoryInput(ToolInput):
    customer_name: str = Field(min_length=1, max_length=80)
    limit: int = Field(default=10, ge=1, le=50)


class AddProductInput(ToolInput):
    name: str = Field(min_length=1, max_length=80)
    unit: Unit = Field(default="piece")
    sale_price: Decimal | None = Field(default=None, ge=0, le=MAX_AMOUNT)
    purchase_price: Decimal | None = Field(default=None, ge=0, le=MAX_AMOUNT)
    opening_stock: Decimal = Field(default=Decimal("0"), ge=0, le=1_000_000)
    low_stock_threshold: Decimal = Field(default=Decimal("0"), ge=0, le=1_000_000)


class UpdateInventoryInput(ToolInput):
    product_name: str = Field(min_length=1, max_length=80)
    new_quantity: Decimal | None = Field(default=None, ge=0, le=1_000_000, description="Set stock to this absolute quantity.")
    delta: Decimal | None = Field(default=None, ge=-1_000_000, le=1_000_000, description="Add (positive) or remove (negative) this quantity.")
    reason: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def _exactly_one(self) -> "UpdateInventoryInput":
        if (self.new_quantity is None) == (self.delta is None):
            raise ValueError("provide exactly one of new_quantity or delta")
        return self


class CheckInventoryInput(ToolInput):
    product_name: str | None = Field(default=None, max_length=80)


class GetLowStockProductsInput(ToolInput):
    pass


class RecordExpenseInput(ToolInput):
    category: str = Field(min_length=1, max_length=40)
    amount: Decimal = Field(gt=0, le=MAX_AMOUNT)
    payment_mode: PaymentMode | None = None
    note: str | None = _NOTE
    business_date: Date | None = None


class GetDailyReportInput(ToolInput):
    date: Date | None = None


class GetMonthlyReportInput(ToolInput):
    month: str | None = Field(default=None, description="Month as YYYY-MM; default current month.")

    @field_validator("month")
    @classmethod
    def _month(cls, value: str | None) -> str | None:
        if value is None:
            return None
        m = re.fullmatch(r"(\d{4})-(\d{2})", value.strip())
        if not m or not (1 <= int(m.group(2)) <= 12):
            raise ValueError("month must be YYYY-MM")
        return value.strip()


class GetProductPerformanceInput(ToolInput):
    period: Period = "this_month"
    date: Date | None = None
    limit: int = Field(default=5, ge=1, le=20)


class GetTotalOutstandingInput(ToolInput):
    pass


class GetSalesInput(ToolInput):
    period: Period = "today"
    date: Date | None = None
    customer_name: str | None = Field(default=None, max_length=80)
    limit: int = Field(default=20, ge=1, le=100)


class GetExpensesInput(ToolInput):
    period: Period = "this_month"
    date: Date | None = None
    category: str | None = Field(default=None, max_length=40)
    limit: int = Field(default=50, ge=1, le=200)


class GetEstimatedProfitInput(ToolInput):
    period: Period = "this_month"
    date: Date | None = None
