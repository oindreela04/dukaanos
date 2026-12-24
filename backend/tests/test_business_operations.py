"""Tests for core business operations, financial calculations, isolation, idempotency, and persistence."""
from sqlalchemy.orm import sessionmaker

from app.database import make_engine
from app.models import Customer
from tests.conftest import register_shop, req_id


def test_rahul_partial_payment_and_balance_scenario(env):
    """Exact required scenario: Rahul ₹500 sale, ₹200 paid -> ₹300 outstanding; then query Rahul's balance."""
    client = env["client"]
    shop = register_shop(client, "rahul-test@shop.in")
    h = shop["headers"]

    # 1. Create customer Rahul
    c = client.post("/api/customers", json={"name": "Rahul", "phone": "9800011122"}, headers=h)
    assert c.status_code == 201
    rahul_id = c.json()["id"]
    assert c.json()["outstanding"] == "0.00"

    # 2. Record ₹500 sale with ₹200 received
    s = client.post(
        "/api/sales",
        json={
            "customer_id": rahul_id,
            "items": [{"name": "Groceries", "quantity": "1", "unit_price": "500"}],
            "amount_paid": "200",
            "payment_method": "cash",
        },
        headers={**h, "Idempotency-Key": req_id()},
    )
    assert s.status_code == 201, s.text
    sale = s.json()
    assert sale["total"] == "500.00"
    assert sale["amount_paid"] == "200.00"
    assert sale["due"] == "300.00"
    assert sale["customer_outstanding_after"] == "300.00"

    # 3. Query Rahul's outstanding balance from DB
    bal = client.get(f"/api/customers/{rahul_id}/balance", headers=h)
    assert bal.status_code == 200
    assert bal.json()["outstanding"] == "300.00"

    # 4. Customer detail history has running balance
    det = client.get(f"/api/customers/{rahul_id}", headers=h)
    assert det.status_code == 200
    assert det.json()["outstanding"] == "300.00"
    assert det.json()["total_purchases"] == "500.00"
    assert det.json()["total_paid"] == "200.00"

    # 5. Full payment of remaining ₹300 clears balance to ₹0.00
    p = client.post(
        "/api/payments",
        json={"customer_id": rahul_id, "amount": "300", "method": "upi"},
        headers={**h, "Idempotency-Key": req_id()},
    )
    assert p.status_code == 201
    assert p.json()["customer_outstanding_after"] == "0.00"

    bal2 = client.get(f"/api/customers/{rahul_id}/balance", headers=h)
    assert bal2.json()["outstanding"] == "0.00"


def test_inventory_deduction_low_stock_and_void(env):
    client = env["client"]
    h = register_shop(client, "inv@shop.in")["headers"]

    # Create product with cost ₹40, selling ₹50, stock 6, threshold 5
    pr = client.post(
        "/api/products",
        json={
            "name": "Basmati Rice 1kg",
            "sku": "RICE-1KG",
            "unit": "packet",
            "purchase_price": "40",
            "selling_price": "50",
            "stock_qty": "6",
            "low_stock_threshold": "5",
        },
        headers=h,
    )
    assert pr.status_code == 201
    pid = pr.json()["id"]
    assert pr.json()["is_low_stock"] is False

    # Sell 2 packets -> stock drops from 6 to 4 (<= threshold 5 -> low stock!)
    s = client.post(
        "/api/sales",
        json={"items": [{"product_id": pid, "quantity": "2"}], "payment_method": "cash"},
        headers=h,
    )
    assert s.status_code == 201
    sale_id = s.json()["id"]
    assert s.json()["total"] == "100.00"

    prod_after = client.get(f"/api/products/{pid}", headers=h).json()
    assert prod_after["stock_qty"] == "4"
    assert prod_after["is_low_stock"] is True

    # Low-stock alert endpoint includes restock suggestion
    low = client.get("/api/products/low-stock", headers=h).json()
    assert len(low) == 1
    assert low[0]["id"] == pid
    assert int(low[0]["suggested_restock_qty"]) > 0

    # Voiding the sale restores stock back to 6
    v = client.post(f"/api/sales/{sale_id}/void", headers=h)
    assert v.status_code == 200
    assert v.json()["status"] == "void"
    assert client.get(f"/api/products/{pid}", headers=h).json()["stock_qty"] == "6"

    # Receipt endpoint works
    rec = client.get(f"/api/sales/{sale_id}/receipt", headers=h)
    assert rec.status_code == 200
    assert rec.json()["sale"]["invoice_no"].startswith("INV-")


def test_expenses_and_reports_distinguish_revenue_cash_profit(env):
    client = env["client"]
    h = register_shop(client, "rep@shop.in")["headers"]

    # Product: cost ₹80, selling ₹100 -> gross profit ₹20/unit
    pid = client.post(
        "/api/products",
        json={"name": "Mustard Oil 1L", "purchase_price": "80", "selling_price": "100", "stock_qty": "20"},
        headers=h,
    ).json()["id"]

    # Customer buys 3 bottles (₹300 revenue, ₹240 cost -> ₹60 est. gross profit), pays ₹100 cash (₹200 credit)
    s = client.post(
        "/api/sales",
        json={"customer_name": "Suman", "items": [{"product_id": pid, "quantity": "3"}], "amount_paid": "100"},
        headers=h,
    )
    assert s.status_code == 201

    # Expense: ₹50 electricity
    e = client.post(
        "/api/expenses",
        json={"category": "electricity", "amount": "50", "description": "Shop bill"},
        headers=h,
    )
    assert e.status_code == 201

    daily = client.get("/api/reports/daily", headers=h).json()
    assert daily["revenue"] == "300.00"
    assert daily["cash_received"] == "100.00"
    assert daily["credit_given"] == "200.00"
    assert daily["expenses"] == "50.00"
    assert daily["estimated_gross_profit"] == "60.00"
    assert daily["cost_coverage_pct"] == 100.0

    dash = client.get("/api/reports/dashboard", headers=h).json()
    assert dash["total_outstanding"] == "200.00"
    assert dash["customers_with_dues"] == 1

    # Reminder workflow: draft -> approve -> mark-sent (never auto-sent)
    cid = s.json()["customer_id"]
    rem = client.post("/api/reminders/draft", json={"customer_id": cid, "language": "bn-IN"}, headers=h).json()
    assert rem["status"] == "draft"
    assert rem["whatsapp_url"] is None
    assert "200" in rem["message"]

    app_rem = client.post(f"/api/reminders/{rem['id']}/approve", headers=h).json()
    assert app_rem["status"] == "approved"
    assert app_rem["whatsapp_url"].startswith("https://wa.me/")

    sent_rem = client.post(f"/api/reminders/{rem['id']}/mark-sent", headers=h).json()
    assert sent_rem["status"] == "sent_manually"


def test_duplicate_idempotency_protection(env):
    client = env["client"]
    h = register_shop(client, "idem@shop.in")["headers"]
    key = req_id()

    r1 = client.post(
        "/api/sales",
        json={"items": [{"name": "Tea", "quantity": "1", "unit_price": "20"}]},
        headers={**h, "Idempotency-Key": key},
    )
    r2 = client.post(
        "/api/sales",
        json={"items": [{"name": "Tea", "quantity": "1", "unit_price": "20"}]},
        headers={**h, "Idempotency-Key": key},
    )
    assert r1.status_code == 201
    assert r2.status_code == 200
    assert r1.json()["id"] == r2.json()["id"]

    # Only ONE sale exists in DB
    sales = client.get("/api/sales", headers=h).json()
    assert sales["total_count"] == 1


def test_shop_data_isolation(env):
    client = env["client"]
    h_a = register_shop(client, "shop-a@in.com", "Shop A")["headers"]
    h_b = register_shop(client, "shop-b@in.com", "Shop B")["headers"]

    # Shop A creates customer, product, sale, expense
    c_a = client.post("/api/customers", json={"name": "Secret Customer"}, headers=h_a).json()
    p_a = client.post("/api/products", json={"name": "Secret Item", "selling_price": "100", "stock_qty": "10"}, headers=h_a).json()
    s_a = client.post(
        "/api/sales",
        json={"customer_id": c_a["id"], "items": [{"product_id": p_a["id"], "quantity": "1"}], "amount_paid": "40"},
        headers=h_a,
    ).json()

    # Shop B sees nothing from Shop A
    assert client.get("/api/customers", headers=h_b).json() == []
    assert client.get(f"/api/customers/{c_a['id']}", headers=h_b).status_code == 404
    assert client.get(f"/api/customers/{c_a['id']}/balance", headers=h_b).status_code == 404
    assert client.get(f"/api/products/{p_a['id']}", headers=h_b).status_code == 404
    assert client.get(f"/api/sales/{s_a['id']}", headers=h_b).status_code == 404
    assert client.post(f"/api/sales/{s_a['id']}/void", headers=h_b).status_code == 404
    assert client.get("/api/reports/dashboard", headers=h_b).json()["total_outstanding"] == "0.00"


def test_database_persistence_across_restart(env):
    client = env["client"]
    h = register_shop(client, "persist@shop.in")["headers"]
    client.post("/api/customers", json={"name": "Persistent Customer"}, headers=h)

    # Open a brand-new SQLAlchemy engine against the same SQLite file to verify persistence
    fresh_engine = make_engine(f"sqlite:///{env['db_file']}")
    FreshSession = sessionmaker(bind=fresh_engine)
    with FreshSession() as db:
        names = [c.name for c in db.query(Customer).all()]
        assert "Persistent Customer" in names
    fresh_engine.dispose()


def test_discount_negative_stock_guard_and_audit_logs(env):
    client = env["client"]
    h = register_shop(client, "audit@shop.in")["headers"]

    prod = client.post(
        "/api/products",
        json={"name": "Atta 5kg", "selling_price": "250", "purchase_price": "200", "stock_qty": "3"},
        headers=h,
    ).json()

    # Negative stock adjustment below 0 is rejected (400)
    bad = client.post(
        f"/api/products/{prod['id']}/stock",
        json={"change_type": "adjustment", "quantity": "-5"},
        headers=h,
    )
    assert bad.status_code == 400

    # Sale with ₹25 discount: 2 x ₹250 = ₹500 subtotal - ₹25 = ₹475 total
    sale = client.post(
        "/api/sales",
        json={"items": [{"product_id": prod["id"], "quantity": "2"}], "discount": "25", "amount_paid": "475"},
        headers=h,
    )
    assert sale.status_code == 201, sale.text
    s = sale.json()
    assert s["subtotal"] == "500.00"
    assert s["discount"] == "25.00"
    assert s["total"] == "475.00"

    dash = client.get("/api/reports/dashboard", headers=h).json()
    assert dash["total_products"] == 1
    assert dash["total_customers"] == 0

    logs = client.get("/api/reports/audit-logs", headers=h).json()
    assert any(l["action"] == "sale_created" for l in logs)
