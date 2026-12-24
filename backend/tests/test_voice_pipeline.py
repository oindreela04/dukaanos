"""Voice pipeline tests covering Bengali, Hindi, and English datasets, confirmation, duplicates, and error handling."""
from tests.conftest import register_shop, req_id


def test_bengali_voice_rahul_sale_and_balance_query(env):
    """Exact end-to-end Bengali scenario:
    1. Audio: 'আজ রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি। সে ২০০ টাকা দিয়েছে।'
       -> Saaras STT -> sarvam-105b -> DB saves ₹500 sale, ₹200 paid, ₹300 due -> Bulbul Bengali TTS
    2. Audio: 'রাহুলের কাছে কত টাকা বাকি?'
       -> Retrieves real ₹300 from DB -> Bengali spoken confirmation
    """
    client, sarvam = env["client"], env["sarvam"]
    h = register_shop(client, "bn-voice@shop.in", "Maa Tara Store", "bn-IN")["headers"]

    # Turn 1: Bengali voice sale + partial payment
    sarvam.stt_transcript = "আজ রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি। সে ২০০ টাকা দিয়েছে।"
    sarvam.stt_lang = "bn-IN"
    sarvam.queue_tool(
        "add_sale",
        {
            "customer_name": "রাহুল",
            "customer_name_en": "Rahul",
            "items": [{"name": "মাল", "name_en": "goods", "quantity": "1", "line_total": "500"}],
            "total_amount": "500",
            "amount_paid": "200",
            "payment_method": "cash",
        },
    )

    r1 = client.post(
        "/api/voice/turn",
        data={"client_request_id": req_id(), "language": "auto", "speak": "true"},
        files={"audio": ("bn_sale.webm", b"\x1a\x45\xdf\xa3fake-webm-audio", "audio/webm")},
        headers=h,
    )
    assert r1.status_code == 200, r1.text
    d1 = r1.json()
    assert d1["status"] == "completed"
    assert d1["language"] == "bn-IN"
    assert d1["intent"] == "add_sale"
    assert d1["result"]["sale"]["total"] == "500.00"
    assert d1["result"]["sale"]["amount_paid"] == "200.00"
    assert d1["result"]["sale"]["due"] == "300.00"
    assert d1["result"]["outstanding"] == "300.00"
    assert "300" in d1["reply_text"]
    assert d1["audio_base64"] is not None  # Bulbul TTS returned audio

    # Turn 2: Bengali voice query for Rahul's balance in the same conversation
    sarvam.stt_transcript = "রাহুলের কাছে কত টাকা বাকি?"
    sarvam.stt_lang = "bn-IN"
    sarvam.queue_tool("get_customer_balance", {"customer_name": "রাহুল", "customer_name_en": "Rahul"})

    r2 = client.post(
        "/api/voice/turn",
        data={
            "client_request_id": req_id(),
            "conversation_id": str(d1["conversation_id"]),
            "language": "auto",
            "speak": "true",
        },
        files={"audio": ("bn_query.webm", b"\x1a\x45\xdf\xa3fake-webm-audio", "audio/webm")},
        headers=h,
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["status"] == "answered"
    assert d2["intent"] == "get_customer_balance"
    assert d2["result"]["outstanding"] == "300.00"
    assert "300" in d2["reply_text"]
    assert d2["audio_base64"] is not None


def test_hindi_and_english_voice_dataset(env):
    """Test Hindi and English voice commands for sales, payments, expenses, and reports."""
    client, sarvam = env["client"], env["sarvam"]
    h = register_shop(client, "multi@shop.in", "Bharat Kirana", "hi-IN")["headers"]

    # English: Sell 2 packets of rice for 100 rupees
    sarvam.queue_tool(
        "add_sale",
        {"items": [{"name": "Rice", "name_en": "rice", "quantity": "2", "unit": "packet", "line_total": "100"}]},
    )
    r_en = client.post(
        "/api/voice/turn",
        data={"client_request_id": req_id(), "language": "en-IN", "text": "Sold 2 packets of rice for 100 rupees", "speak": "false"},
        headers=h,
    ).json()
    assert r_en["status"] == "completed"
    assert r_en["result"]["sale"]["total"] == "100.00"
    assert "100 rupees" in r_en["reply_text"]

    # Hindi: Record electricity expense of ₹1200
    sarvam.queue_tool("record_expense", {"category": "electricity", "amount": "1200", "description": "बिजली बिल"})
    r_hi = client.post(
        "/api/voice/turn",
        data={"client_request_id": req_id(), "language": "hi-IN", "text": "बिजली बिल 1200 रुपये खर्च हुए", "speak": "false"},
        headers=h,
    ).json()
    assert r_hi["status"] == "completed"
    assert r_hi["result"]["expense"]["amount"] == "1200.00"
    assert "1,200 रुपये" in r_hi["reply_text"]

    # Hindi: Daily report retrieves real DB numbers (₹100 revenue, ₹1200 expenses)
    sarvam.queue_tool("get_daily_report", {})
    r_rep = client.post(
        "/api/voice/turn",
        data={"client_request_id": req_id(), "language": "hi-IN", "text": "आज की बिक्री कितनी हुई?", "speak": "false"},
        headers=h,
    ).json()
    assert r_rep["status"] == "answered"
    assert r_rep["result"]["report"]["revenue"] == "100.00"
    assert r_rep["result"]["report"]["expenses"] == "1200.00"


def test_invalid_command_confirmation_and_duplicate_protection(env):
    client, sarvam = env["client"], env["sarvam"]
    h = register_shop(client, "guard@shop.in", "Safe Kirana", "en-IN")["headers"]

    # 1. Invalid/unknown command returns clarification and saves nothing
    sarvam.queue_tool("unknown_intent", {"clarification_question": "What would you like to record?"})
    r_unk = client.post(
        "/api/voice/turn",
        data={"client_request_id": req_id(), "language": "en-IN", "text": "Tell me a cricket joke", "speak": "false"},
        headers=h,
    ).json()
    assert r_unk["status"] == "clarification"
    assert client.get("/api/sales", headers=h).json()["total_count"] == 0

    # 2. Large amount (> ₹10,000) triggers confirmation gate before saving
    sarvam.queue_tool("add_sale", {"items": [{"name": "Bulk Sugar", "quantity": "10", "line_total": "15000"}]})
    r_big = client.post(
        "/api/voice/turn",
        data={"client_request_id": req_id(), "language": "en-IN", "text": "Sold bulk sugar for 15000", "speak": "false"},
        headers=h,
    ).json()
    assert r_big["status"] == "needs_confirmation"
    assert r_big["pending_action"] is not None
    assert client.get("/api/sales", headers=h).json()["total_count"] == 0  # NOT saved yet

    # Confirming via /api/voice/confirm executes and saves it
    r_conf = client.post(
        "/api/voice/confirm",
        json={
            "conversation_id": r_big["conversation_id"],
            "decision": "confirm",
            "client_request_id": req_id(),
            "speak": False,
        },
        headers=h,
    ).json()
    assert r_conf["status"] == "completed"
    assert client.get("/api/sales", headers=h).json()["total_count"] == 1

    # 3. Retrying with same client_request_id does NOT create a duplicate sale
    same_id = req_id()
    sarvam.queue_tool("add_sale", {"items": [{"name": "Soap", "quantity": "1", "line_total": "40"}]})
    a = client.post(
        "/api/voice/turn",
        data={"client_request_id": same_id, "language": "en-IN", "text": "Sold soap 40", "speak": "false"},
        headers=h,
    ).json()
    b = client.post(
        "/api/voice/turn",
        data={"client_request_id": same_id, "language": "en-IN", "text": "Sold soap 40", "speak": "false"},
        headers=h,
    ).json()
    assert a["result"]["sale"]["id"] == b["result"]["sale"]["id"]
    assert client.get("/api/sales", headers=h).json()["total_count"] == 2

    # 4. Unsupported audio format is cleanly rejected
    r_bad = client.post(
        "/api/voice/turn",
        data={"client_request_id": req_id(), "language": "en-IN", "speak": "false"},
        files={"audio": ("malware.exe", b"MZ...", "application/x-msdownload")},
        headers=h,
    ).json()
    assert r_bad["status"] == "error"
    assert r_bad["error"]["kind"] == "bad_audio"

    # 5. Sarvam 402 (credits exhausted) returns honest error without saving anything
    sarvam.fail_kind = 402
    r_402 = client.post(
        "/api/voice/turn",
        data={"client_request_id": req_id(), "language": "en-IN", "text": "Sold milk 50", "speak": "false"},
        headers=h,
    ).json()
    assert r_402["status"] == "error"
    assert r_402["error"]["kind"] == "credits"
    assert client.get("/api/sales", headers=h).json()["total_count"] == 2
