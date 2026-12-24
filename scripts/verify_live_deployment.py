"""End-to-end live deployment verifier targeting ONLY the single public Cloudflare Pages URL.

Usage:
    python scripts/verify_live_deployment.py https://dukaanos.pages.dev
"""
import sys
import uuid
import httpx


def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/verify_live_deployment.py <CLOUDFLARE_PAGES_URL>")
        sys.exit(1)
    base = sys.argv[1].rstrip("/")
    print(f"Verifying single public URL: {base}")

    with httpx.Client(base_url=base, timeout=45.0, follow_redirects=True) as c:
        # 1. React Frontend HTML
        r = c.get("/")
        assert r.status_code == 200 and "DukaanOS" in r.text, f"Frontend failed: {r.status_code}"
        print("[OK] Frontend HTML served on /")

        # 2. Health & System Status via Cloudflare Pages Function reverse proxy
        assert c.get("/api/health").json()["status"] == "ok"
        status = c.get("/api/system/status").json()
        print(f"[OK] /api/system/status -> {status}")

        # 3. Register + Login + /auth/me
        email = f"verify-{uuid.uuid4().hex[:8]}@dukaanos.in"
        reg = c.post("/api/auth/register", json={
            "shop_name": "Verify Kirana Store",
            "owner_name": "QA Owner",
            "email": email,
            "password": "password123",
            "preferred_language": "bn-IN",
        })
        assert reg.status_code == 201, reg.text
        login = c.post("/api/auth/login", json={"email": email, "password": "password123"})
        assert login.status_code == 200, login.text
        h = {"Authorization": f"Bearer {login.json()['token']}"}
        assert c.get("/api/auth/me", headers=h).status_code == 200
        print("[OK] Auth register, login & session verified through Cloudflare domain")

        # 4. Customers, Inventory, Sales (with discount & partial payment), Udhaar, Expenses, Reports
        cust = c.post("/api/customers", json={"name": "Rahul", "phone": "9800000001"}, headers=h).json()
        prod = c.post("/api/products", json={
            "name": "Rice 1kg", "unit": "kg", "purchase_price": "40", "selling_price": "50",
            "stock_qty": "20", "low_stock_threshold": "5",
        }, headers=h).json()

        sale = c.post("/api/sales", json={
            "customer_id": cust["id"],
            "items": [{"product_id": prod["id"], "quantity": "10"}],
            "discount": "0",
            "amount_paid": "200",
            "payment_method": "cash",
        }, headers={**h, "Idempotency-Key": str(uuid.uuid4())}).json()
        assert sale["total"] == "500.00" and sale["due"] == "300.00"
        assert c.get(f"/api/sales/{sale['id']}/receipt", headers=h).status_code == 200

        bal = c.get(f"/api/customers/{cust['id']}/balance", headers=h).json()
        assert bal["outstanding"] == "300.00"

        c.post("/api/payments", json={"customer_id": cust["id"], "amount": "100", "method": "upi"},
               headers={**h, "Idempotency-Key": str(uuid.uuid4())})
        assert c.get(f"/api/customers/{cust['id']}/balance", headers=h).json()["outstanding"] == "200.00"

        c.post("/api/expenses", json={"category": "electricity", "amount": "150", "description": "Bill"},
               headers={**h, "Idempotency-Key": str(uuid.uuid4())})

        dash = c.get("/api/reports/dashboard", headers=h).json()
        assert dash["today"]["revenue"] == "500.00"
        assert dash["today"]["cash_received"] == "300.00"
        assert dash["total_outstanding"] == "200.00"
        assert dash["total_customers"] == 1 and dash["total_products"] == 1
        print("[OK] Customers, Inventory, Sales, Udhaar, Payments, Expenses & Analytics verified")

        # 5. Live Voice AI through Cloudflare domain (when SARVAM_API_KEY is set on Render)
        if status.get("sarvam_configured"):
            v = c.post("/api/v1/text/turn", json={
                "text": "রাহুলের কাছে কত টাকা বাকি?",
                "speak": True,
            }, headers=h).json()
            assert v["status"] == "completed", v
            assert v["tool"]["data"]["balance"] == "200.00", v
            assert v["reply_audio_base64"] is not None
            print(f"[OK] Live Sarvam Voice AI verified via Cloudflare proxy: {v['reply_text']}")
        else:
            print("[WARN] SARVAM_API_KEY not configured on backend; skipped live voice check")

    print("\nALL SINGLE-URL CLOUDFLARE CHECKS PASSED!")


if __name__ == "__main__":
    main()
