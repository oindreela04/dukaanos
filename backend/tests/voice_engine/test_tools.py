"""Tool registry, validation and backend behaviour (no LLM involved)."""
from __future__ import annotations

import pytest

from voice_engine.tools.registry import REGISTRY, openai_tools
from tests.voice_engine.fakes import db_rows, make_env, seed_customer, seed_product

SHOP = "shop1"

REQUIRED_12 = {
    "add_sale", "record_payment", "add_customer", "get_customer_balance", "get_customer_history",
    "update_inventory", "check_inventory", "record_expense", "get_daily_report", "get_monthly_report",
    "get_product_performance", "get_total_outstanding",
}


@pytest.fixture
def env(tmp_path):
    return make_env(tmp_path)


def ex(env, tool, args, *, key=None, ctx=None, shop=SHOP):
    return env.agent.executor.execute(tool, args, shop_id=shop, idempotency_key=key, context=ctx)


def ok(env, tool, args, **kwargs):
    result = ex(env, tool, args, **kwargs)
    assert result.ok, result.error
    return result.data


def pre(env, tool, args, *, ctx=None, shop=SHOP):
    return env.agent.executor.preflight(tool, args, shop_id=shop, context=ctx)


# ------------------------------------------------------------------ registry
def test_registry_contains_required_and_supporting_tools():
    assert len(REGISTRY) == 17
    assert REQUIRED_12 <= set(REGISTRY)
    assert set(REGISTRY) == {
        "add_sale", "record_payment", "add_customer", "get_customer_balance", "get_customer_history",
        "update_inventory", "check_inventory", "record_expense", "get_daily_report", "get_monthly_report",
        "get_product_performance", "get_total_outstanding", "add_product", "get_sales", "get_expenses",
        "get_low_stock_products", "get_estimated_profit",
    }
    for spec in REGISTRY.values():
        assert spec.purpose and spec.returns and spec.errors and spec.validation_rules
        assert spec.requires_confirmation == (not spec.read_only)


def test_openai_tool_definitions_are_self_contained():
    tools = openai_tools()
    assert len(tools) == 17
    for tool in tools:
        assert tool["type"] == "function"
        fn = tool["function"]
        assert fn["name"] in REGISTRY and fn["description"]
        schema = fn["parameters"]
        assert schema["type"] == "object" and schema["additionalProperties"] is False
        assert "$defs" not in schema and "$ref" not in str(schema)
    sale = next(t for t in tools if t["function"]["name"] == "add_sale")["function"]["parameters"]
    assert set(sale["required"]) == {"total_amount", "payment_received"}
    assert "customer_name" in sale["properties"]


# ----------------------------------------------------------------- customers
def test_add_customer_and_duplicate(env):
    data = ok(env, "add_customer", {"name": "Rahul", "phone": "+91 98765 43210"})
    assert data["customer_name"] == "Rahul" and data["phone"] == "9876543210"
    dup = ex(env, "add_customer", {"name": "rahul"})
    assert not dup.ok and dup.error.code == "CUSTOMER_EXISTS"
    assert len(db_rows(env, "SELECT * FROM customers")) == 1


# ----------------------------------------------------------------- inventory
def test_add_product_and_check_inventory(env):
    data = ok(env, "add_product", {"name": "Chini", "unit": "kg", "sale_price": "40", "purchase_price": "30", "opening_stock": "25", "low_stock_threshold": "5"})
    assert data["stock_qty"] == "25" and data["unit"] == "kg"

    single = ok(env, "check_inventory", {"product_name": "chini"})
    assert single["count"] == 1
    assert single["product"]["quantity"] == "25"
    assert single["product"]["low_stock"] is False

    everything = ok(env, "check_inventory", {})
    assert everything["product"] is None and everything["count"] == 1

    dup = ex(env, "add_product", {"name": "Chini", "unit": "kg"})
    assert not dup.ok and dup.error.code == "PRODUCT_EXISTS"


def test_check_inventory_unknown_product_has_suggestions(env):
    seed_product(env, SHOP, "Chini", "kg", "5")
    res = ex(env, "check_inventory", {"product_name": "Sugar"})
    assert not res.ok and res.error.code == "PRODUCT_NOT_FOUND"
    assert "suggestions" in res.error.details


def test_update_inventory_set_add_subtract(env):
    seed_product(env, SHOP, "Chini", "kg", "20")
    assert ok(env, "update_inventory", {"product_name": "Chini", "delta": "5"})["new_qty"] == "25"
    assert ok(env, "update_inventory", {"product_name": "Chini", "new_quantity": "10"})["new_qty"] == "10"
    assert ok(env, "update_inventory", {"product_name": "Chini", "delta": "-3"})["new_qty"] == "7"
    bad = ex(env, "update_inventory", {"product_name": "Chini", "delta": "-100"})
    assert not bad.ok and bad.error.code == "INSUFFICIENT_STOCK"
    assert db_rows(env, "SELECT stock_qty FROM products")[0]["stock_qty"] == "7"
    assert len(db_rows(env, "SELECT * FROM inventory_movements")) == 4  # opening + 3 updates


def test_low_stock_products(env):
    seed_product(env, SHOP, "Chini", "kg", "2", threshold="5")
    seed_product(env, SHOP, "Dal", "kg", "10", threshold="0")
    seed_product(env, SHOP, "Atta", "kg", "1", threshold="2")
    data = ok(env, "get_low_stock_products", {})
    assert data["count"] == 2
    assert [p["product_name"] for p in data["products"]] == ["Atta", "Chini"]


# --------------------------------------------------------------------- sales
def test_add_sale_updates_stock_balance_and_history(env):
    seed_product(env, SHOP, "Chini", "kg", "10", sale_price="40", purchase_price="30")
    data = ok(
        env, "add_sale",
        {
            "customer_name": "Rahul", "total_amount": "80", "payment_received": "50",
            "items": [{"product_name": "Chini", "quantity": "2", "unit": "kg", "unit_price": "40"}],
        },
    )
    assert data["amount_due"] == "30.00"
    assert data["customer_balance_after"] == "30.00"
    assert data["customer_created"] is True
    assert data["stock_updated"] == ["Chini"] and data["unmatched_items"] == []
    assert db_rows(env, "SELECT stock_qty FROM products WHERE name = 'Chini'")[0]["stock_qty"] == "8"
    items = db_rows(env, "SELECT * FROM sale_items")
    assert len(items) == 1 and items[0]["line_total"] == "80.00" and items[0]["product_id"] is not None

    history = ok(env, "get_customer_history", {"customer_name": "Rahul"})
    assert history["balance"] == "30.00" and history["count"] == 1
    assert history["entries"][0]["type"] == "sale" and history["entries"][0]["amount_due"] == "30.00"


def test_add_sale_validation_errors(env):
    seed_product(env, SHOP, "Chini", "kg", "10")
    assert ex(env, "add_sale", {"customer_name": "Rahul", "total_amount": "500", "payment_received": "600"}).error.code == "INVALID_ARGUMENTS"
    credit_no_name = ex(env, "add_sale", {"total_amount": "500", "payment_received": "200"})
    assert credit_no_name.error.code == "INVALID_ARGUMENTS"
    mismatch = ex(
        env, "add_sale",
        {
            "customer_name": "Rahul", "total_amount": "500", "payment_received": "500",
            "items": [{"product_name": "Chini", "quantity": "2", "unit_price": "40"}],
        },
    )
    assert mismatch.error.code == "INVALID_ARGUMENTS"
    extra = ex(env, "add_sale", {"customer_name": "Rahul", "total_amount": "500", "payment_received": "500", "unknown": 1})
    assert extra.error.code == "INVALID_ARGUMENTS"
    negative = ex(env, "add_sale", {"customer_name": "Rahul", "total_amount": "-5", "payment_received": "0"})
    assert negative.error.code == "INVALID_ARGUMENTS"
    assert db_rows(env, "SELECT * FROM sales") == []


def test_add_sale_is_atomic_when_stock_is_insufficient(env):
    seed_product(env, SHOP, "Chini", "kg", "5")
    res = ex(
        env, "add_sale",
        {
            "customer_name": "Rahul", "total_amount": "400", "payment_received": "400",
            "items": [{"product_name": "Chini", "quantity": "10", "unit_price": "40"}],
        },
    )
    assert not res.ok and res.error.code == "INSUFFICIENT_STOCK"
    assert res.error.details["available"] == "5" and res.error.details["requested"] == "10"
    assert db_rows(env, "SELECT * FROM sales") == []
    assert db_rows(env, "SELECT * FROM customers") == []
    assert db_rows(env, "SELECT * FROM sale_items") == []
    assert db_rows(env, "SELECT stock_qty FROM products")[0]["stock_qty"] == "5"


def test_add_sale_without_items_and_walk_in(env):
    data = ok(env, "add_sale", {"total_amount": "120", "payment_received": "120"})
    assert data["customer_name"] is None and data["customer_balance_after"] is None
    assert data["amount_due"] == "0.00"
    assert len(db_rows(env, "SELECT * FROM sales")) == 1


def test_money_precision_in_sale_and_balance(env):
    data = ok(env, "add_sale", {"customer_name": "Rahul", "total_amount": "100.10", "payment_received": "0.05"})
    assert data["amount_due"] == "100.05" and data["customer_balance_after"] == "100.05"
    bal = ok(env, "get_customer_balance", {"customer_name": "Rahul"})
    assert bal["balance"] == "100.05"
    ok(env, "record_payment", {"customer_name": "Rahul", "amount": "0.05"})
    assert ok(env, "get_customer_balance", {"customer_name": "Rahul"})["balance"] == "100.00"


def test_preflight_detects_duplicate_sale_in_same_conversation(env):
    args = {"customer_name": "Rahul", "total_amount": "500", "payment_received": "200", "items": []}
    ok(env, "add_sale", args, ctx={"conversation_id": "conv-A"})

    same = pre(env, "add_sale", args, ctx={"conversation_id": "conv-A"})
    assert same.ok and same.data["duplicate"] is True and same.data["customer_exists"] is True
    other = pre(env, "add_sale", args, ctx={"conversation_id": "conv-B"})
    assert other.ok and other.data["duplicate"] is False


def test_idempotency_key_executes_once(env):
    args = {"customer_name": "Rahul", "total_amount": "500", "payment_received": "200", "items": []}
    first = ex(env, "add_sale", args, key="cfm_1")
    second = ex(env, "add_sale", args, key="cfm_1")
    assert first.ok and second.ok
    assert first.duplicate is False and second.duplicate is True
    assert first.data == second.data
    assert len(db_rows(env, "SELECT * FROM sales")) == 1
    record = env.backend.get_tool_execution("cfm_1")
    assert record["tool_name"] == "add_sale" and record["data"]["sale_id"] == first.data["sale_id"]


def test_failed_execution_does_not_consume_idempotency_key(env):
    args = {"customer_name": "Rahul", "total_amount": "500", "payment_received": "200", "items": []}
    seed_customer(env, SHOP, "Rahul")
    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    env.backend._handlers["add_sale"] = boom  # type: ignore[assignment]
    failed = ex(env, "add_sale", args, key="cfm_retry")
    assert not failed.ok and failed.error.code == "BACKEND_ERROR"
    assert env.backend.get_tool_execution("cfm_retry") is None
    assert db_rows(env, "SELECT * FROM sales") == []


# ------------------------------------------------------------------- payments
def test_record_payment_balance_and_advance(env):
    ok(env, "add_customer", {"name": "Rahul"})
    ok(env, "add_sale", {"customer_name": "Rahul", "total_amount": "500", "payment_received": "200"})
    data = ok(env, "record_payment", {"customer_name": "Rahul", "amount": "150"})
    assert data["customer_balance_after"] == "150.00" and data["advance_amount"] == "0.00"
    assert ok(env, "get_customer_balance", {"customer_name": "Rahul"})["balance"] == "150.00"

    over = ok(env, "record_payment", {"customer_name": "Rahul", "amount": "200"})
    assert over["customer_balance_after"] == "-50.00" and over["advance_amount"] == "50.00"
    assert ok(env, "get_customer_balance", {"customer_name": "Rahul"})["advance_amount"] == "50.00"

    missing = ex(env, "record_payment", {"customer_name": "Nobody", "amount": "10"})
    assert not missing.ok and missing.error.code == "CUSTOMER_NOT_FOUND"


def test_fuzzy_customer_lookup_and_suggestions(env):
    seed_customer(env, SHOP, "Rahul")
    fuzzy = ok(env, "get_customer_balance", {"customer_name": "Rahull"})
    assert fuzzy["customer_name"] == "Rahul"

    missing = ex(env, "get_customer_balance", {"customer_name": "Rahul Kumar"})
    assert not missing.ok and missing.error.code == "CUSTOMER_NOT_FOUND"
    assert "Rahul" in missing.error.details["suggestions"]


# ------------------------------------------------------------------- expenses
def test_record_expense_and_expenses_summary(env):
    ok(env, "record_expense", {"category": "electricity", "amount": "250"})
    ok(env, "record_expense", {"category": "rent", "amount": "2000"})
    ok(env, "record_expense", {"category": "Electricity", "amount": "100", "note": "second bill"})
    data = ok(env, "get_expenses", {"period": "this_month"})
    assert data["count"] == 3 and data["total_amount"] == "2350.00"
    assert data["by_category"][0] == {"category": "rent", "amount": "2000.00"}
    assert data["by_category"][1] == {"category": "electricity", "amount": "350.00"}
    only_rent = ok(env, "get_expenses", {"period": "this_month", "category": "rent"})
    assert only_rent["count"] == 1 and only_rent["total_amount"] == "2000.00"
    bad = ex(env, "record_expense", {"category": "electricity", "amount": "0"})
    assert not bad.ok and bad.error.code == "INVALID_ARGUMENTS"


# -------------------------------------------------------------------- reports
def test_daily_and_monthly_reports(env):
    ok(env, "add_sale", {"customer_name": "Rahul", "total_amount": "500", "payment_received": "200"})
    ok(env, "record_payment", {"customer_name": "Rahul", "amount": "100"})
    ok(env, "record_expense", {"category": "electricity", "amount": "250"})

    daily = ok(env, "get_daily_report", {})
    assert daily["sales_count"] == 1
    assert daily["sales_total"] == "500.00"
    assert daily["sale_payments_received"] == "200.00"
    assert daily["credit_given"] == "300.00"
    assert daily["payments_collected"] == "100.00"
    assert daily["total_collected"] == "300.00"
    assert daily["expenses_total"] == "250.00"
    assert daily["outstanding_total"] == "200.00"

    monthly = ok(env, "get_monthly_report", {})
    assert monthly["sales_total"] == "500.00" and monthly["expenses_total"] == "250.00"
    assert monthly["month"] == daily["date"][:7]


def test_product_performance_and_estimated_profit(env):
    seed_product(env, SHOP, "Chini", "kg", "50", sale_price="40", purchase_price="30")
    seed_product(env, SHOP, "Dal", "kg", "50", sale_price="70", purchase_price="50")
    ok(
        env, "add_sale",
        {
            "customer_name": "Rahul", "total_amount": "150", "payment_received": "150",
            "items": [
                {"product_name": "Chini", "quantity": "2", "unit": "kg", "unit_price": "40"},
                {"product_name": "Dal", "quantity": "1", "unit": "kg", "unit_price": "70"},
            ],
        },
    )
    ok(env, "record_expense", {"category": "supplies", "amount": "20"})

    perf = ok(env, "get_product_performance", {"period": "this_month"})
    assert perf["has_item_data"] is True
    assert [p["product_name"] for p in perf["products"]] == ["Chini", "Dal"]
    assert perf["products"][0]["quantity"] == "2" and perf["products"][0]["revenue"] == "80.00"

    profit = ok(env, "get_estimated_profit", {"period": "this_month"})
    assert profit["sales_total"] == "150.00"
    assert profit["cogs"] == "110.00"
    assert profit["expenses_total"] == "20.00"
    assert profit["estimated_profit"] == "20.00"
    assert profit["has_complete_cost_data"] is True


def test_profit_marks_uncosted_sales(env):
    ok(env, "add_sale", {"customer_name": "Rahul", "total_amount": "500", "payment_received": "500"})
    profit = ok(env, "get_estimated_profit", {"period": "this_month"})
    assert profit["uncosted_revenue"] == "500.00"
    assert profit["estimated_profit"] == "0.00"
    assert profit["has_complete_cost_data"] is False


def test_total_outstanding_and_sales_list(env):
    ok(env, "add_sale", {"customer_name": "Rahul", "total_amount": "500", "payment_received": "200"})
    ok(env, "add_sale", {"customer_name": "Rahim", "total_amount": "100", "payment_received": "0"})
    out = ok(env, "get_total_outstanding", {})
    assert out["count"] == 2 and out["total_outstanding"] == "400.00"
    assert out["customers"][0]["customer_name"] == "Rahul"

    sales = ok(env, "get_sales", {"period": "today"})
    assert sales["count"] == 2 and sales["total_amount"] == "600.00"
    assert sales["payment_received"] == "200.00" and sales["amount_due"] == "400.00"

    rahul_sales = ok(env, "get_sales", {"period": "today", "customer_name": "Rahul"})
    assert rahul_sales["count"] == 1 and rahul_sales["total_amount"] == "500.00"
    missing = ex(env, "get_sales", {"period": "today", "customer_name": "Nobody"})
    assert not missing.ok and missing.error.code == "CUSTOMER_NOT_FOUND"


def test_invalid_month_is_rejected(env):
    res = ex(env, "get_monthly_report", {"month": "2026-13"})
    assert not res.ok and res.error.code == "INVALID_ARGUMENTS"
