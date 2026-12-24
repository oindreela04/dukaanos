"""Tool registry: names, purposes, schemas, validation rules and error contracts."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from voice_engine.core.intent_schema import INTENT_TO_TOOL, WRITE_TOOLS
from voice_engine.tools.schemas import (
    AddCustomerInput,
    AddProductInput,
    AddSaleInput,
    CheckInventoryInput,
    GetCustomerBalanceInput,
    GetCustomerHistoryInput,
    GetDailyReportInput,
    GetEstimatedProfitInput,
    GetExpensesInput,
    GetLowStockProductsInput,
    GetMonthlyReportInput,
    GetProductPerformanceInput,
    GetSalesInput,
    GetTotalOutstandingInput,
    RecordExpenseInput,
    RecordPaymentInput,
    UpdateInventoryInput,
)


def _resolve_refs(node: Any, defs: dict[str, Any]) -> Any:
    """Inline Pydantic's $defs so the exported schema is self-contained."""
    if isinstance(node, dict):
        if "$ref" in node and str(node["$ref"]).startswith("#/$defs/"):
            name = str(node["$ref"]).split("/")[-1]
            target = _resolve_refs(defs.get(name, {}), defs)
            merged = dict(target)
            merged.update({k: v for k, v in node.items() if k != "$ref"})
            return _resolve_refs(merged, defs)
        return {k: _resolve_refs(v, defs) for k, v in node.items() if k != "$defs"}
    if isinstance(node, list):
        return [_resolve_refs(item, defs) for item in node]
    return node


def input_json_schema(model: type[BaseModel]) -> dict[str, Any]:
    raw = model.model_json_schema()
    return _resolve_refs(raw, raw.get("$defs", {}))


@dataclass(frozen=True)
class ToolSpec:
    name: str
    intent: str
    description: str
    purpose: str
    input_model: type[BaseModel]
    validation_rules: tuple[str, ...]
    returns: str
    errors: tuple[str, ...]
    requires_confirmation: bool
    read_only: bool

    @property
    def input_schema(self) -> dict[str, Any]:
        return input_json_schema(self.input_model)

    @property
    def required_fields(self) -> tuple[str, ...]:
        return tuple(self.input_schema.get("required", []))

    @property
    def optional_fields(self) -> tuple[str, ...]:
        required = set(self.required_fields)
        return tuple(k for k in self.input_schema.get("properties", {}) if k not in required)

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "intent": self.intent,
            "description": self.description,
            "purpose": self.purpose,
            "input_schema": self.input_schema,
            "required_fields": list(self.required_fields),
            "optional_fields": list(self.optional_fields),
            "validation_rules": list(self.validation_rules),
            "returns": self.returns,
            "errors": list(self.errors),
            "requires_confirmation": self.requires_confirmation,
            "read_only": self.read_only,
        }

    def to_openai_tool(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.purpose,
                "parameters": self.input_schema,
            },
        }


_SPECS: list[ToolSpec] = [
    ToolSpec(
        name="add_sale",
        intent="add_sale",
        description="Record a sale, with or without immediate payment.",
        purpose=(
            "Record goods sold to a customer (or a walk-in buyer). Stores the total, the amount paid now, "
            "the credit due, optional item lines, and reduces stock for item lines that match a product."
        ),
        input_model=AddSaleInput,
        validation_rules=(
            "total_amount > 0 and <= 10,00,00,000; payment_received between 0 and total_amount.",
            "customer_name is required when payment_received < total_amount (walk-in sales must be fully paid).",
            "Each item needs product_name and quantity > 0; unit is one of kg, gram, litre, ml, piece, packet, dozen, box, bottle, other.",
            "If every item has a line_total (or unit_price to compute it), their sum must equal total_amount within 0.01.",
            "If customer_name is new and create_customer_if_missing is true, the customer is created in the same transaction.",
            "Stock is reduced only for items that match an existing product; a sale that would make stock negative fails with INSUFFICIENT_STOCK.",
            "business_date defaults to today (Asia/Kolkata) and may not be in the future (enforced by the pipeline).",
        ),
        returns=(
            "sale_id, customer_name, customer_created, total_amount, payment_received, amount_due, "
            "customer_balance_after (computed by the backend), business_date, items_count, stock_updated[], unmatched_items[]."
        ),
        errors=("INVALID_ARGUMENTS", "CUSTOMER_NOT_FOUND", "CUSTOMER_REQUIRED", "INSUFFICIENT_STOCK", "BACKEND_ERROR"),
        requires_confirmation=True,
        read_only=False,
    ),
    ToolSpec(
        name="record_payment",
        intent="record_payment",
        description="Record money received from a customer against existing credit.",
        purpose=(
            "Record a payment from an existing customer against their outstanding balance. This is not a new sale; "
            "it reduces the customer's balance and may create an advance if the payment exceeds the balance."
        ),
        input_model=RecordPaymentInput,
        validation_rules=(
            "customer_name must match an existing customer (exact or close spelling); never auto-creates a customer.",
            "amount > 0 and <= 10,00,00,000.",
            "Overpayment is allowed and reported as advance_amount; the balance may become negative.",
            "business_date defaults to today (Asia/Kolkata).",
        ),
        returns="payment_id, customer_name, amount, payment_mode, business_date, customer_balance_after, advance_amount.",
        errors=("INVALID_ARGUMENTS", "CUSTOMER_NOT_FOUND", "BACKEND_ERROR"),
        requires_confirmation=True,
        read_only=False,
    ),
    ToolSpec(
        name="add_customer",
        intent="add_customer",
        description="Add a new customer without a sale.",
        purpose="Create a customer record for the shop so future sales and payments can be tracked against their name.",
        input_model=AddCustomerInput,
        validation_rules=(
            "name is required (1-80 chars).",
            "phone is optional; 6-15 digits after removing spaces, +, -; a leading 91 on a 12-digit number is dropped.",
            "A customer with the same normalised name in the shop raises CUSTOMER_EXISTS (no duplicate).",
        ),
        returns="customer_id, customer_name, phone.",
        errors=("INVALID_ARGUMENTS", "CUSTOMER_EXISTS", "BACKEND_ERROR"),
        requires_confirmation=True,
        read_only=False,
    ),
    ToolSpec(
        name="get_customer_balance",
        intent="get_customer_balance",
        description="Read how much one customer owes.",
        purpose="Return the customer's current outstanding balance, calculated by the backend from all sales and payments.",
        input_model=GetCustomerBalanceInput,
        validation_rules=(
            "customer_name must match an existing customer.",
            "balance = sum(sale total - sale payment_received) - sum(payments); positive = owes, negative = advance.",
        ),
        returns="customer_name, balance, advance_amount (0.00 unless the balance is negative).",
        errors=("INVALID_ARGUMENTS", "CUSTOMER_NOT_FOUND", "BACKEND_ERROR"),
        requires_confirmation=False,
        read_only=True,
    ),
    ToolSpec(
        name="get_customer_history",
        intent="get_customer_history",
        description="List a customer's recent sales and payments.",
        purpose="Return the customer's latest sale and payment entries, newest first, plus their current balance.",
        input_model=GetCustomerHistoryInput,
        validation_rules=(
            "customer_name must match an existing customer.",
            "limit is between 1 and 50 (default 10).",
        ),
        returns="customer_name, balance, entries[] (type sale|payment, id, date, amounts), count.",
        errors=("INVALID_ARGUMENTS", "CUSTOMER_NOT_FOUND", "BACKEND_ERROR"),
        requires_confirmation=False,
        read_only=True,
    ),
    ToolSpec(
        name="update_inventory",
        intent="update_inventory",
        description="Set, add to, or subtract from an existing product's stock.",
        purpose="Change the stock quantity of an existing product and write an inventory movement.",
        input_model=UpdateInventoryInput,
        validation_rules=(
            "product_name must match an existing product.",
            "Provide exactly one of new_quantity (absolute set) or delta (positive adds, negative subtracts).",
            "Resulting stock may not be negative; otherwise INSUFFICIENT_STOCK.",
            "low_stock is true when the new stock is at or below the product's low_stock_threshold (if a threshold is set).",
        ),
        returns="product_name, unit, previous_qty, new_qty, low_stock.",
        errors=("INVALID_ARGUMENTS", "PRODUCT_NOT_FOUND", "INSUFFICIENT_STOCK", "BACKEND_ERROR"),
        requires_confirmation=True,
        read_only=False,
    ),
    ToolSpec(
        name="check_inventory",
        intent="check_inventory",
        description="Read the stock of one product, or the full stock list.",
        purpose="Return the current stock quantity for a named product, or all products when no name is given.",
        input_model=CheckInventoryInput,
        validation_rules=(
            "product_name is optional; when given it must match an existing product.",
            "Quantities are returned as decimal strings with their unit.",
        ),
        returns="product (or null), products[] (product_id, product_name, quantity, unit, sale_price, purchase_price, low_stock_threshold, low_stock), count.",
        errors=("INVALID_ARGUMENTS", "PRODUCT_NOT_FOUND", "BACKEND_ERROR"),
        requires_confirmation=False,
        read_only=True,
    ),
    ToolSpec(
        name="get_low_stock_products",
        intent="get_low_stock_products",
        description="List products at or below their low-stock threshold.",
        purpose="Return every product whose stock is at or below the threshold set on it, lowest stock first.",
        input_model=GetLowStockProductsInput,
        validation_rules=(
            "Only products with low_stock_threshold > 0 can be low; threshold 0 means alerts are off.",
        ),
        returns="products[] (product_name, quantity, unit, low_stock_threshold), count.",
        errors=("INVALID_ARGUMENTS", "BACKEND_ERROR"),
        requires_confirmation=False,
        read_only=True,
    ),
    ToolSpec(
        name="record_expense",
        intent="record_expense",
        description="Record a shop expense.",
        purpose="Record money spent on the shop under a category (electricity, rent, transport, supplies, tea, salary, repair, other).",
        input_model=RecordExpenseInput,
        validation_rules=(
            "category is required (1-40 chars, stored lowercase).",
            "amount > 0 and <= 10,00,00,000.",
            "business_date defaults to today (Asia/Kolkata).",
        ),
        returns="expense_id, category, amount, payment_mode, business_date, note.",
        errors=("INVALID_ARGUMENTS", "BACKEND_ERROR"),
        requires_confirmation=True,
        read_only=False,
    ),
    ToolSpec(
        name="get_daily_report",
        intent="get_daily_report",
        description="Read a day's business summary.",
        purpose="Return sales, credit given, money collected, expenses and total outstanding for one day (default today, IST).",
        input_model=GetDailyReportInput,
        validation_rules=(
            "date defaults to today (Asia/Kolkata); format YYYY-MM-DD.",
            "All totals are computed by the backend from sales, payments and expenses for that business date.",
        ),
        returns=(
            "date, sales_count, sales_total, sale_payments_received, credit_given, payments_collected, total_collected, "
            "expenses_total, expenses_by_category[], outstanding_total, top_products[]."
        ),
        errors=("INVALID_ARGUMENTS", "BACKEND_ERROR"),
        requires_confirmation=False,
        read_only=True,
    ),
    ToolSpec(
        name="get_monthly_report",
        intent="get_monthly_report",
        description="Read a month's business summary.",
        purpose="Return sales, credit given, money collected, expenses, total outstanding and top products for a month.",
        input_model=GetMonthlyReportInput,
        validation_rules=(
            "month is YYYY-MM; defaults to the current month (Asia/Kolkata).",
            "All totals are computed by the backend from the records in that month.",
        ),
        returns=(
            "month, start_date, end_date, sales_count, sales_total, sale_payments_received, credit_given, "
            "payments_collected, total_collected, expenses_total, expenses_by_category[], outstanding_total, top_products[]."
        ),
        errors=("INVALID_ARGUMENTS", "INVALID_MONTH", "BACKEND_ERROR"),
        requires_confirmation=False,
        read_only=True,
    ),
    ToolSpec(
        name="get_product_performance",
        intent="get_product_performance",
        description="Rank products by quantity and revenue sold in a period.",
        purpose="Aggregate sale item lines by product for a period and return the best sellers first.",
        input_model=GetProductPerformanceInput,
        validation_rules=(
            "period is one of today, yesterday, this_week, last_week, this_month, last_month, all (default this_month); date overrides period with a single day.",
            "limit is between 1 and 20 (default 5).",
            "Only sales with item lines are counted; has_item_data is false when no item lines exist in the period.",
        ),
        returns="period, start_date, end_date, products[] (product_name, unit, quantity, revenue, lines), has_item_data, total_item_revenue.",
        errors=("INVALID_ARGUMENTS", "BACKEND_ERROR"),
        requires_confirmation=False,
        read_only=True,
    ),
    ToolSpec(
        name="get_total_outstanding",
        intent="get_total_outstanding",
        description="Read total udhaar across all customers.",
        purpose="Sum every customer's outstanding balance and return the count, total and the largest balances.",
        input_model=GetTotalOutstandingInput,
        validation_rules=(
            "Only positive balances are counted (advances are not netted off).",
            "Customers list is the top 5 by balance.",
        ),
        returns="count, total_outstanding, customers[] (customer_id, customer_name, balance).",
        errors=("INVALID_ARGUMENTS", "BACKEND_ERROR"),
        requires_confirmation=False,
        read_only=True,
    ),
    ToolSpec(
        name="add_product",
        intent="add_product",
        description="Create a new product with an optional opening stock.",
        purpose="Create a product record for stock tracking, optionally with sale price, purchase price and opening stock.",
        input_model=AddProductInput,
        validation_rules=(
            "name is required; a product with the same normalised name in the shop raises PRODUCT_EXISTS.",
            "unit defaults to piece; sale_price, purchase_price, opening_stock and low_stock_threshold are >= 0.",
            "opening_stock > 0 writes an opening_stock inventory movement.",
        ),
        returns="product_id, product_name, unit, sale_price, purchase_price, stock_qty, low_stock_threshold.",
        errors=("INVALID_ARGUMENTS", "PRODUCT_EXISTS", "BACKEND_ERROR"),
        requires_confirmation=True,
        read_only=False,
    ),
    ToolSpec(
        name="get_sales",
        intent="get_sales",
        description="List and total sales for a period, optionally for one customer.",
        purpose="Return the number of sales, total value, amount received and amount due, plus the latest sale rows.",
        input_model=GetSalesInput,
        validation_rules=(
            "period defaults to today; date overrides period with a single day.",
            "customer_name, when given, must match an existing customer.",
            "limit is between 1 and 100 (default 20).",
        ),
        returns="period, start_date, end_date, count, total_amount, payment_received, amount_due, sales[].",
        errors=("INVALID_ARGUMENTS", "CUSTOMER_NOT_FOUND", "BACKEND_ERROR"),
        requires_confirmation=False,
        read_only=True,
    ),
    ToolSpec(
        name="get_expenses",
        intent="get_expenses",
        description="List and total expenses for a period, optionally for one category.",
        purpose="Return the number of expense entries, total, totals by category, and the latest entries.",
        input_model=GetExpensesInput,
        validation_rules=(
            "period defaults to this_month; date overrides period with a single day.",
            "category filters by exact lowercase category name.",
            "limit is between 1 and 200 (default 50).",
        ),
        returns="period, start_date, end_date, count, total_amount, by_category[], expenses[].",
        errors=("INVALID_ARGUMENTS", "BACKEND_ERROR"),
        requires_confirmation=False,
        read_only=True,
    ),
    ToolSpec(
        name="get_estimated_profit",
        intent="get_estimated_profit",
        description="Estimate profit for a period from sales, cost of goods and expenses.",
        purpose=(
            "Compute sales minus cost of goods sold (from each product's purchase_price) minus shop expenses. "
            "Sales without cost data are excluded and reported as uncosted_revenue."
        ),
        input_model=GetEstimatedProfitInput,
        validation_rules=(
            "period defaults to this_month; date overrides period with a single day.",
            "estimated_profit = (sales_total - uncosted_revenue) - cogs - expenses_total.",
            "has_complete_cost_data is true only when uncosted_revenue is zero.",
        ),
        returns=(
            "period, start_date, end_date, sales_total, revenue_with_known_cost, cogs, expenses_total, "
            "estimated_profit, uncosted_revenue, has_complete_cost_data."
        ),
        errors=("INVALID_ARGUMENTS", "BACKEND_ERROR"),
        requires_confirmation=False,
        read_only=True,
    ),
]

REGISTRY: dict[str, ToolSpec] = {spec.name: spec for spec in _SPECS}


def get_tool(name: str) -> ToolSpec:
    spec = REGISTRY.get(name)
    if spec is None:
        raise KeyError(f"Unknown tool: {name}")
    return spec


def openai_tools() -> list[dict[str, Any]]:
    """Function-calling definitions for the 17 tools (OpenAI-compatible)."""
    return [spec.to_openai_tool() for spec in _SPECS]


def tool_names() -> list[str]:
    return [spec.name for spec in _SPECS]


# Sanity: the registry covers every intent that maps to a tool, and the write
# tools are exactly the tools that require confirmation.
assert set(REGISTRY) == {t for t in INTENT_TO_TOOL.values() if t}
assert {s.name for s in _SPECS if s.requires_confirmation} == set(WRITE_TOOLS)
