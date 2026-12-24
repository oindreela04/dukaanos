"""Intent catalogue, JSON schema for structured extraction and the Pydantic model.

The JSON schema is sent to Sarvam's Chat Completions API as a strict
``response_format`` (json_schema) so the model returns exactly these keys.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from voice_engine.core.language import SUPPORTED_LANGUAGES

INTENTS: tuple[str, ...] = (
    # Sales
    "add_sale",
    "get_sales",
    "get_daily_report",
    # Customers and udhaar
    "add_customer",
    "get_customer_balance",
    "record_payment",
    "get_customer_history",
    "get_total_outstanding",
    # Inventory
    "add_product",
    "update_inventory",
    "check_inventory",
    "get_low_stock_products",
    # Expenses
    "record_expense",
    "get_expenses",
    # Business intelligence
    "get_monthly_report",
    "get_product_performance",
    "get_estimated_profit",
    # General
    "help",
    "clarify",
    "unknown_intent",
)

INTENT_TO_TOOL: dict[str, str | None] = {
    "add_sale": "add_sale",
    "get_sales": "get_sales",
    "get_daily_report": "get_daily_report",
    "add_customer": "add_customer",
    "get_customer_balance": "get_customer_balance",
    "record_payment": "record_payment",
    "get_customer_history": "get_customer_history",
    "get_total_outstanding": "get_total_outstanding",
    "add_product": "add_product",
    "update_inventory": "update_inventory",
    "check_inventory": "check_inventory",
    "get_low_stock_products": "get_low_stock_products",
    "record_expense": "record_expense",
    "get_expenses": "get_expenses",
    "get_monthly_report": "get_monthly_report",
    "get_product_performance": "get_product_performance",
    "get_estimated_profit": "get_estimated_profit",
    "help": None,
    "clarify": None,
    "unknown_intent": None,
}

# Tools that change the shop's records: always need explicit confirmation.
WRITE_TOOLS: frozenset[str] = frozenset(
    {"add_sale", "record_payment", "add_customer", "add_product", "update_inventory", "record_expense"}
)
READ_TOOLS: frozenset[str] = frozenset(t for t in INTENT_TO_TOOL.values() if t) - WRITE_TOOLS

UNITS: tuple[str, ...] = ("kg", "gram", "litre", "ml", "piece", "packet", "dozen", "box", "bottle", "other")
PAYMENT_STATUSES: tuple[str, ...] = ("full", "partial", "none", "unspecified")
PAYMENT_MODES: tuple[str, ...] = ("cash", "upi", "card", "other")
STOCK_MODES: tuple[str, ...] = ("set", "add", "subtract")
PERIODS: tuple[str, ...] = ("today", "yesterday", "this_week", "last_week", "this_month", "last_month", "all", "custom")


def _nullable(type_name: str, description: str | None = None) -> dict[str, Any]:
    node: dict[str, Any] = {"anyOf": [{"type": type_name}, {"type": "null"}]}
    if description:
        node["description"] = description
    return node


def _nullable_enum(values: tuple[str, ...], description: str | None = None) -> dict[str, Any]:
    node: dict[str, Any] = {"anyOf": [{"type": "string", "enum": list(values)}, {"type": "null"}]}
    if description:
        node["description"] = description
    return node


_ITEM_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "product_name": _nullable("string", "Product name, Latin transliteration."),
        "quantity": _nullable("string", "Quantity as a decimal string, e.g. '2' or '1.5'."),
        "unit": _nullable_enum(UNITS),
        "unit_price": _nullable("string", "Price per unit if stated, decimal string."),
        "line_total": _nullable("string", "Line total only if stated, decimal string."),
    },
    "required": ["product_name", "quantity", "unit", "unit_price", "line_total"],
    "additionalProperties": False,
}

EXTRACTION_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": list(INTENTS), "description": "The single business action."},
        "language": {"type": "string", "enum": list(SUPPORTED_LANGUAGES)},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "customer_name": _nullable("string", "Customer name in Latin letters, or null."),
        "customer_phone": _nullable("string", "Phone digits, or null."),
        "total_amount": _nullable("string", "Total sale value as decimal string (add_sale only)."),
        "amount": _nullable("string", "Money amount for record_payment / record_expense."),
        "payment_received": _nullable("string", "Amount paid now for this sale, as decimal string."),
        "payment_status": _nullable_enum(PAYMENT_STATUSES),
        "payment_mode": _nullable_enum(PAYMENT_MODES),
        "product_name": _nullable("string", "Product name in Latin letters."),
        "quantity": _nullable("string", "Quantity as decimal string."),
        "unit": _nullable_enum(UNITS),
        "unit_price": _nullable("string", "Unit price as decimal string."),
        "stock_mode": _nullable_enum(STOCK_MODES),
        "low_stock_threshold": _nullable("string", "Low-stock alert level as decimal string."),
        "items": {"type": "array", "maxItems": 20, "items": _ITEM_SCHEMA},
        "category": _nullable("string", "Expense category, lowercase English."),
        "description": _nullable("string", "Short note said with the request."),
        "period": _nullable_enum(PERIODS),
        "date": _nullable("string", "Specific date YYYY-MM-DD, or null."),
        "limit": {"anyOf": [{"type": "integer", "minimum": 1, "maximum": 100}, {"type": "null"}]},
        "missing_fields": {"type": "array", "maxItems": 20, "items": {"type": "string"}},
        "clarification_needed": {"type": "boolean"},
        "notes": _nullable("string", "Anything else useful for the dialogue layer."),
    },
    "required": [
        "intent", "language", "confidence", "customer_name", "customer_phone", "total_amount",
        "amount", "payment_received", "payment_status", "payment_mode", "product_name",
        "quantity", "unit", "unit_price", "stock_mode", "low_stock_threshold", "items",
        "category", "description", "period", "date", "limit", "missing_fields",
        "clarification_needed", "notes",
    ],
    "additionalProperties": False,
}

EXTRACTION_RESPONSE_FORMAT: dict[str, Any] = {
    "type": "json_schema",
    "json_schema": {
        "name": "dukaan_intent",
        "description": "Structured business intent extracted from one shopkeeper utterance.",
        "strict": True,
        "schema": EXTRACTION_JSON_SCHEMA,
    },
}


class ExtractedItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    product_name: str | None = None
    quantity: str | None = None
    unit: str | None = None
    unit_price: str | None = None
    line_total: str | None = None


class ExtractedIntent(BaseModel):
    model_config = ConfigDict(extra="ignore")

    intent: str = "unknown_intent"
    language: str = "en-IN"
    confidence: float = 0.0
    customer_name: str | None = None
    customer_phone: str | None = None
    total_amount: str | None = None
    amount: str | None = None
    payment_received: str | None = None
    payment_status: str | None = None
    payment_mode: str | None = None
    product_name: str | None = None
    quantity: str | None = None
    unit: str | None = None
    unit_price: str | None = None
    stock_mode: str | None = None
    low_stock_threshold: str | None = None
    items: list[ExtractedItem] = Field(default_factory=list)
    category: str | None = None
    description: str | None = None
    period: str | None = None
    date: str | None = None
    limit: int | None = None
    missing_fields: list[str] = Field(default_factory=list)
    clarification_needed: bool = False
    notes: str | None = None

    @field_validator("confidence", mode="before")
    @classmethod
    def _clamp_confidence(cls, value: Any) -> float:
        try:
            number = float(value)
        except (TypeError, ValueError):
            return 0.0
        return max(0.0, min(1.0, number))

    @field_validator("intent", mode="before")
    @classmethod
    def _known_intent(cls, value: Any) -> str:
        text = str(value or "").strip()
        return text if text in INTENTS else "unknown_intent"

    @field_validator("items", mode="before")
    @classmethod
    def _items_list(cls, value: Any) -> Any:
        if not isinstance(value, list):
            return []
        return [item for item in value if isinstance(item, dict)]

    @field_validator("missing_fields", mode="before")
    @classmethod
    def _missing_list(cls, value: Any) -> Any:
        if not isinstance(value, list):
            return []
        return [str(item) for item in value if item is not None]

    @field_validator("limit", mode="before")
    @classmethod
    def _limit(cls, value: Any) -> Any:
        if value is None or value == "":
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None
