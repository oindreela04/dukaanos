"""End-to-end integration tests for the embedded Voice Intelligence Engine + DukaanOS SQLAlchemy DB."""
from tests.conftest import register_shop, req_id
from voice_engine.sarvam.client import STTResult


def test_bengali_voice_rahul_sale_confirm_and_cross_module_sync(env):
    """Exact end-to-end Bengali workflow:
    1. Audio: 'আজ রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি। সে ২০০ টাকা দিয়েছে।' -> needs_confirmation
    2. Confirm via /api/v1/confirm -> completed, saved to real DukaanOS SQLAlchemy DB
    3. Verify Rahul's ₹300 balance in /api/customers, /api/sales, /api/reports/dashboard
    4. Bengali voice query 'রাহুলের কাছে কত টাকা বাকি?' -> retrieves ₹300 from real DB
    5. Repeat confirm -> tool.duplicate=True (no second sale)
    """
    client, sarvam = env["client"], env["sarvam"]
    h = register_shop(client, "bn-voice@shop.in", "Maa Tara Store", "bn-IN")["headers"]

    # Turn 1: Bengali voice sale + partial payment
    sarvam.stt_result = STTResult(
        transcript="আজ রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি। সে ২০০ টাকা দিয়েছে।",
        language_code="bn-IN",
        language_probability=0.99,
    )
    sarvam.queue(
        "add_sale",
        language="bn-IN",
        customer_name="Rahul",
        total_amount="500",
        payment_received="200",
        payment_status="partial",
    )
    r1 = client.post(
        "/api/v1/voice/turn",
        data={"request_id": req_id(), "speak": "true"},
        files={"audio": ("turn.webm", b"\x1a\x45\xdf\xa3fake-webm", "audio/webm")},
        headers=h,
    )
    assert r1.status_code == 200, r1.text
    d1 = r1.json()
    assert d1["status"] == "needs_confirmation"
    assert d1["response_language"] == "bn-IN"
    assert d1["confirmation"] is not None
    assert d1["reply_audio_base64"] is not None
    # Nothing saved yet before confirmation!
    assert client.get("/api/sales", headers=h).json()["total_count"] == 0

    # Turn 2: Confirm via /api/v1/confirm
    cfm_id = d1["confirmation"]["id"]
    conv_id = d1["conversation_id"]
    r2 = client.post(
        "/api/v1/confirm",
        json={"conversation_id": conv_id, "confirmation_id": cfm_id, "decision": "confirm", "speak": True},
        headers=h,
    )
    assert r2.status_code == 200, r2.text
    d2 = r2.json()
    assert d2["status"] == "completed"
    assert d2["tool"]["ok"] is True
    assert d2["tool"]["duplicate"] is False
    assert d2["tool"]["data"]["total_amount"] == "500.00"
    assert d2["tool"]["data"]["payment_received"] == "200.00"
    assert d2["tool"]["data"]["amount_due"] == "300.00"
    assert d2["tool"]["data"]["customer_balance_after"] == "300.00"
    assert d2["reply_audio_base64"] is not None

    # Verify real DukaanOS REST APIs immediately reflect the voice sale!
    dash = client.get("/api/reports/dashboard", headers=h).json()
    assert dash["today"]["revenue"] == "500.00"
    assert dash["today"]["cash_received"] == "200.00"
    assert dash["total_outstanding"] == "300.00"

    custs = client.get("/api/customers?q=Rahul", headers=h).json()
    assert len(custs) == 1
    assert custs[0]["outstanding"] == "300.00"

    # Repeat confirm with same confirmation_id -> idempotent duplicate=True, still only 1 sale
    r2_dup = client.post(
        "/api/v1/confirm",
        json={"conversation_id": conv_id, "confirmation_id": cfm_id, "decision": "confirm", "speak": False},
        headers=h,
    ).json()
    assert r2_dup["tool"]["duplicate"] is True
    assert client.get("/api/sales", headers=h).json()["total_count"] == 1

    # Turn 3: Bengali voice query for Rahul's balance
    sarvam.stt_result = STTResult(
        transcript="রাহুলের কাছে কত টাকা বাকি?",
        language_code="bn-IN",
        language_probability=0.99,
    )
    sarvam.queue("get_customer_balance", language="bn-IN", customer_name="Rahul")
    r3 = client.post(
        "/api/v1/voice/turn",
        data={"conversation_id": conv_id, "request_id": req_id(), "speak": "true"},
        files={"audio": ("q.webm", b"\x1a\x45\xdf\xa3fake-webm", "audio/webm")},
        headers=h,
    ).json()
    assert r3["status"] == "completed"
    assert r3["tool"]["data"]["balance"] == "300.00"
    assert "৩০০" in r3["reply_text"]


def test_hindi_inventory_and_english_expense_and_shop_isolation(env):
    client, sarvam = env["client"], env["sarvam"]
    h_a = register_shop(client, "shop-a-v1@in.com", "Shop A", "hi-IN")["headers"]
    h_b = register_shop(client, "shop-b-v1@in.com", "Shop B", "en-IN")["headers"]

    # Add Sugar product to Shop A via REST API
    client.post(
        "/api/products",
        json={"name": "Chini", "unit": "kg", "purchase_price": "40", "selling_price": "48", "stock_qty": "12.5"},
        headers=h_a,
    )

    # Hindi text turn queries Shop A's real SQLAlchemy inventory
    sarvam.queue("check_inventory", language="hi-IN", product_name="Chini")
    r_inv = client.post(
        "/api/v1/text/turn",
        json={"text": "चीनी का स्टॉक कितना बचा है?", "speak": False},
        headers=h_a,
    ).json()
    assert r_inv["status"] == "completed"
    assert r_inv["tool"]["data"]["product"]["quantity"] == "12.5"
    conv_a = r_inv["conversation_id"]

    # Shop B CANNOT read Shop A's conversation snapshot (404)
    assert client.get(f"/api/v1/conversations/{conv_a}", headers=h_b).status_code == 404

    # English expense in Shop B -> confirm -> visible in Shop B's /api/expenses (and NOT Shop A)
    sarvam.queue("record_expense", language="en-IN", category="electricity", amount="1200", description="Electricity bill")
    r_exp = client.post(
        "/api/v1/text/turn",
        json={"text": "Paid 1200 rupees for electricity bill", "speak": False},
        headers=h_b,
    ).json()
    assert r_exp["status"] == "needs_confirmation"
    r_exp_ok = client.post(
        "/api/v1/confirm",
        json={
            "conversation_id": r_exp["conversation_id"],
            "confirmation_id": r_exp["confirmation"]["id"],
            "decision": "confirm",
            "speak": False,
        },
        headers=h_b,
    ).json()
    assert r_exp_ok["status"] == "completed"
    assert len(client.get("/api/expenses", headers=h_b).json()) == 1
    assert len(client.get("/api/expenses", headers=h_a).json()) == 0


def test_direct_transcribe_endpoint(env):
    client, sarvam = env["client"], env["sarvam"]
    h = register_shop(client, "stt@shop.in")["headers"]
    sarvam.stt_result = STTResult(
        transcript="Rahul ko 500 rupaye ka udhaar add karo",
        language_code="hi-IN",
        language_probability=0.96,
    )
    r = client.post(
        "/api/voice/transcribe",
        data={"language_code": "unknown"},
        files={"audio": ("clip.webm", b"\x1a\x45\xdf\xa3fake-webm", "audio/webm")},
        headers=h,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["transcript"] == "Rahul ko 500 rupaye ka udhaar add karo"
    assert body["language_code"] == "hi-IN"
    assert body["model"] == "saaras:v4"


def test_prism_triage_and_system_status(env):
    client, sarvam = env["client"], env["sarvam"]
    h = register_shop(client, "prism@shop.in", "Prism Kirana", "bn-IN")["headers"]

    status = client.get("/api/system/status").json()
    assert status["prism_model"] == "sarvam-prism"

    health = client.get("/api/v1/health").json()
    assert health["models"]["prism"] == "sarvam-prism"

    r = client.post(
        "/api/voice/triage",
        json={"text": "আজ রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি"},
        headers=h,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["model"] == "sarvam-prism"
    assert body["answers"]["is_shop_command"]["noul"] >= 0.9
    assert body["answers"]["category"]["choice"] == "sale_billing"
    assert len(sarvam.prism_calls) == 1

