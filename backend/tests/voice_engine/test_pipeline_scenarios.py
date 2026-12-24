"""End-to-end voice pipeline scenarios (fake Sarvam, real SQLite backend).

Covers the 16 scenarios required by the brief plus confirmation, expiry,
idempotency, TTS failure and language-switch behaviour.
"""
from __future__ import annotations

import asyncio

import pytest

from voice_engine.core.errors import DomainError, SarvamError
from voice_engine.core.pipeline import TurnInput
from voice_engine.sarvam.client import STTResult
from tests.voice_engine.fakes import db_rows, make_env, seed_customer, seed_product

SHOP = "shop1"


def turn(env, text: str | None = None, **kwargs):
    inp = TurnInput(shop_id=kwargs.pop("shop_id", SHOP), text=text, **kwargs)
    return asyncio.run(env.agent.handle_turn(inp))


def confirm(env, conversation_id: str, confirmation_id: str, decision: str = "confirm"):
    return asyncio.run(
        env.agent.confirm(
            shop_id=SHOP,
            conversation_id=conversation_id,
            confirmation_id=confirmation_id,
            decision=decision,
        )
    )


def sale_rows(env):
    return db_rows(env, "SELECT * FROM sales")


# ---------------------------------------------------------------- 1. Bengali sale
def test_bengali_partial_sale_requires_confirmation_then_saves(env):
    env.fake.queue(
        "add_sale", language="bn-IN", customer_name="Rahul", total_amount="500",
        payment_received="200", payment_status="partial", confidence=0.98,
    )
    r1 = turn(env, "আজ রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি। সে ২০০ টাকা দিয়েছে।")

    assert r1.status == "needs_confirmation"
    assert r1.response_language == "bn-IN"
    assert r1.intent == "add_sale"
    assert r1.confirmation is not None
    assert "৫০০" in r1.reply_text and "২০০" in r1.reply_text and "৩০০" in r1.reply_text
    assert "সংরক্ষণ করব" in r1.reply_text
    assert r1.reply_audio_base64 is not None and r1.reply_audio_mime == "audio/mpeg"
    assert env.fake.tts_calls[-1]["language_code"] == "bn-IN"
    # Nothing is written before confirmation.
    assert sale_rows(env) == []
    assert env.agent.store.get(r1.conversation_id).pending is not None

    r2 = turn(env, "হ্যাঁ", conversation_id=r1.conversation_id)

    assert r2.status == "completed"
    assert r2.tool is not None and r2.tool.ok and r2.tool.name == "add_sale"
    assert "সংরক্ষণ হয়েছে" in r2.reply_text
    assert "৩০০" in r2.reply_text
    rows = sale_rows(env)
    assert len(rows) == 1
    assert rows[0]["total_amount"] == "500.00" and rows[0]["payment_received"] == "200.00"
    balance = env.backend.execute_tool("get_customer_balance", SHOP, {"customer_name": "Rahul"})["data"]
    assert balance["balance"] == "300.00"
    assert env.agent.store.get(r1.conversation_id).pending is None


# ------------------------------------------------------------------ 2. Hindi sale
def test_hindi_full_payment_sale(env):
    env.fake.queue(
        "add_sale", language="hi-IN", customer_name="Rahul", total_amount="500",
        payment_received=None, payment_status="full", confidence=0.96,
    )
    r1 = turn(env, "Rahul को 500 रुपये का सामान बेचा, उसने पूरे पैसे दे दिए।")
    assert r1.status == "needs_confirmation"
    assert r1.response_language == "hi-IN"
    assert "५००" in r1.reply_text
    assert sale_rows(env) == []

    r2 = turn(env, "हाँ", conversation_id=r1.conversation_id)
    assert r2.status == "completed"
    assert r2.response_language == "hi-IN"
    assert "कोई बाकी नहीं" in r2.reply_text
    assert r2.tool.data["amount_due"] == "0.00"
    assert r2.tool.data["customer_balance_after"] == "0.00"
    assert len(sale_rows(env)) == 1


# -------------------------------------------------------------- 3. English expense
def test_english_expense_recording(env):
    env.fake.queue("record_expense", language="en-IN", amount="250", category="electricity")
    r1 = turn(env, "Record 250 rupees for electricity.")
    assert r1.status == "needs_confirmation"
    assert r1.reply_text == "Record 250 rupees as electricity expense?"

    r2 = turn(env, "yes", conversation_id=r1.conversation_id)
    assert r2.status == "completed"
    assert r2.reply_text == "Recorded 250 rupees as electricity expense."
    rows = db_rows(env, "SELECT * FROM expenses")
    assert len(rows) == 1 and rows[0]["amount"] == "250.00" and rows[0]["category"] == "electricity"


# --------------------------------------------------------- 4. Bengali balance query
def test_bengali_balance_query_uses_backend_value(env):
    env.backend.execute_tool(
        "add_sale", SHOP,
        {"customer_name": "Rahul", "total_amount": "500.00", "payment_received": "200.00", "items": []},
    )
    env.fake.queue("get_customer_balance", language="bn-IN", customer_name="Rahul")
    r = turn(env, "রাহুলের কাছে কত টাকা বাকি?")

    assert r.status == "completed"
    assert r.tool is not None and r.tool.ok and r.tool.name == "get_customer_balance"
    assert r.tool.data["balance"] == "300.00"
    assert r.reply_text == "Rahul এর কাছে ৩০০ টাকা বাকি।"


# --------------------------------------------------------- 5. Hindi inventory query
def test_hindi_inventory_query(env):
    seed_product(env, SHOP, "Chini", "kg", "12.5")
    env.fake.queue("check_inventory", language="hi-IN", product_name="Chini")
    r = turn(env, "चीनी का स्टॉक कितना बचा है?")

    assert r.status == "completed"
    assert r.tool is not None and r.tool.ok
    assert r.tool.data["product"]["quantity"] == "12.5"
    assert r.reply_text == "Chini का स्टॉक १२.५ किलो है।"
    assert r.response_language == "hi-IN"


# ------------------------------------------------- 6. partial payment + repayment
def test_partial_payment_then_repayment_reduces_balance(env):
    env.fake.queue(
        "add_sale", language="bn-IN", customer_name="Rahul", total_amount="500",
        payment_received="200", payment_status="partial",
    )
    r1 = turn(env, "রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি, ২০০ টাকা দিয়েছে।")
    turn(env, "হ্যাঁ", conversation_id=r1.conversation_id)

    env.fake.queue("record_payment", language="bn-IN", customer_name="Rahul", amount="100")
    r2 = turn(env, "রাহুল ১০০ টাকা জমা দিয়েছে।", conversation_id=r1.conversation_id)
    assert r2.status == "needs_confirmation"
    assert "৩০০" in r2.reply_text and "২০০" in r2.reply_text  # before -> after
    assert len(db_rows(env, "SELECT * FROM payments")) == 0

    r3 = turn(env, "হ্যাঁ", conversation_id=r1.conversation_id)
    assert r3.status == "completed"
    assert r3.tool.data["customer_balance_after"] == "200.00"
    assert "২০০" in r3.reply_text
    assert len(db_rows(env, "SELECT * FROM payments")) == 1
    balance = env.backend.execute_tool("get_customer_balance", SHOP, {"customer_name": "Rahul"})["data"]
    assert balance["balance"] == "200.00"


# ------------------------------------------------------------- 7. full payment
def test_full_payment_leaves_zero_balance(env):
    env.fake.queue(
        "add_sale", language="en-IN", customer_name="Rahul", total_amount="750",
        payment_received="750", payment_status="full",
    )
    r1 = turn(env, "Sold goods worth 750 rupees to Rahul, he paid the full amount.")
    assert r1.status == "needs_confirmation"
    assert "Full payment of 750 rupees received" in r1.reply_text

    r2 = turn(env, "yes", conversation_id=r1.conversation_id)
    assert r2.status == "completed"
    assert r2.tool.data["amount_due"] == "0.00"
    assert r2.tool.data["customer_balance_after"] == "0.00"
    assert "no pending balance" in r2.reply_text


# ------------------------------------------------------- 8. missing customer name
def test_missing_customer_name_is_asked_then_draft_completes(env):
    env.fake.queue(
        "add_sale", language="bn-IN", total_amount="500", payment_received="200",
        payment_status="partial", customer_name=None,
    )
    r1 = turn(env, "৫০০ টাকার মাল বিক্রি করেছি, ২০০ টাকা পেয়েছি।")
    assert r1.status == "needs_clarification"
    assert r1.missing_fields == ["customer_name"]
    assert r1.clarification_code == "MISSING_CUSTOMER_NAME"
    assert "কার নামে" in r1.reply_text
    assert sale_rows(env) == []
    assert env.agent.store.get(r1.conversation_id).pending is None

    env.fake.queue(
        "add_sale", language="bn-IN", total_amount="500", payment_received="200",
        payment_status="partial", customer_name="Rahul",
    )
    r2 = turn(env, "Rahul", conversation_id=r1.conversation_id)
    assert r2.status == "needs_confirmation"
    # The partial request was sent to the extraction model for merging.
    last_user_message = env.fake.chat_calls[-1]["messages"][-1]["content"]
    assert "PARTIAL_REQUEST" in last_user_message and '"customer_name":null' in last_user_message


# ---------------------------------------------------- 9. missing payment information
def test_missing_payment_information_is_asked(env):
    env.fake.queue(
        "add_sale", language="bn-IN", customer_name="Rahul", total_amount="500",
        payment_received=None, payment_status="unspecified", clarification_needed=True,
        missing_fields=["payment_received"],
    )
    r = turn(env, "রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি।")
    assert r.status == "needs_clarification"
    assert r.missing_fields == ["payment_received"]
    assert r.clarification_code == "MISSING_PAYMENT_INFO"
    assert r.reply_text == "Rahul কি পুরো ৫০০ টাকা দিয়েছে, নাকি কিছু টাকা বাকি আছে?"
    assert sale_rows(env) == []


# ---------------------------------------------------------- 10. ambiguous amount
def test_ambiguous_amount_is_asked(env):
    env.fake.queue(
        "add_sale", language="bn-IN", customer_name="Rahul", total_amount=None,
        payment_received=None, payment_status="unspecified",
    )
    r = turn(env, "রাহুলকে কিছু টাকার মাল দিয়েছি।")
    assert r.status == "needs_clarification"
    assert r.missing_fields == ["total_amount"]
    assert r.clarification_code == "MISSING_TOTAL_AMOUNT"
    assert "কত টাকার" in r.reply_text
    assert sale_rows(env) == []


# ------------------------------------------------------ 11. unsupported language
def test_unsupported_language_text_is_declined_in_english(env):
    r = turn(env, "சர்க்கரை ஸ்டாக் எவ்வளவு?")
    assert r.status == "unsupported_language"
    assert r.detected_language == "ta-IN"
    assert r.response_language == "en-IN"
    assert r.reply_text.startswith("I can understand Bengali, Hindi and English")
    assert env.fake.chat_calls == []
    assert r.tool is None


def test_unsupported_language_from_stt_is_declined(env):
    env.fake.stt_result = STTResult(transcript="சர்க்கரை ஸ்டாக் எவ்வளவு?", language_code="ta-IN")
    r = turn(env, None, audio=b"fake-audio", audio_filename="tamil.webm")
    assert r.status == "unsupported_language"
    assert r.detected_language == "ta-IN"
    assert env.fake.chat_calls == []


# ---------------------------------------------------- 12. speech recognition failure
def test_speech_recognition_failure_asks_to_repeat(env):
    env.fake.stt_error = SarvamError("SARVAM_TIMEOUT", "Sarvam request timed out", retryable=True)
    r = turn(env, None, audio=b"fake-audio")
    assert r.status == "failed"
    assert r.error is not None and r.error.code == "STT_FAILED"
    assert "could not hear" in r.reply_text.lower()
    assert sale_rows(env) == []
    assert env.fake.chat_calls == []


# ----------------------------------------------------------- 13. Sarvam API failure
def test_llm_failure_does_not_execute_anything(env):
    env.fake.llm_error = SarvamError("SARVAM_HTTP_ERROR", "upstream 503", retryable=True, status_code=503)
    r = turn(env, "আজ রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি, ২০০ টাকা দিয়েছে।")
    assert r.status == "failed"
    assert r.error is not None and r.error.code == "LLM_FAILED"
    assert "বুঝতে পারছি না" in r.reply_text  # replies in the shopkeeper's language
    state = env.agent.store.get(r.conversation_id)
    assert state is not None and state.pending is None and state.draft is None
    assert sale_rows(env) == []


def test_invalid_llm_json_is_repaired_once(env):
    env.fake.queue_raw("not json at all")
    env.fake.queue("help", language="en-IN")
    r = turn(env, "help")
    assert r.status == "completed" and r.intent == "help"
    assert len(env.fake.chat_calls) == 2


def test_invalid_llm_json_twice_fails_cleanly(env):
    env.fake.queue_raw("still not json")
    env.fake.queue_raw("nope")
    r = turn(env, "help")
    assert r.status == "failed"
    assert r.error.code == "LLM_INVALID_OUTPUT"
    assert len(env.fake.chat_calls) == 2


# ------------------------------------------------------------ 14. duplicate request
def test_duplicate_request_id_replays_cached_turn(env):
    env.fake.queue(
        "add_sale", language="bn-IN", customer_name="Rahul", total_amount="500",
        payment_received="200", payment_status="partial",
    )
    r1 = turn(env, "রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি, ২০০ টাকা দিয়েছে।", request_id="req-001")
    r2 = turn(
        env, "রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি, ২০০ টাকা দিয়েছে।",
        request_id="req-001", conversation_id=r1.conversation_id,
    )
    assert r2.duplicate_request is True
    assert r2.confirmation.id == r1.confirmation.id
    assert len(env.fake.chat_calls) == 1
    assert sale_rows(env) == []


def test_duplicate_confirmation_executes_only_once(env):
    env.fake.queue(
        "add_sale", language="en-IN", customer_name="Rahul", total_amount="500",
        payment_received="200", payment_status="partial",
    )
    r1 = turn(env, "Sold goods worth 500 rupees to Rahul, he paid 200.")
    assert r1.confirmation is not None

    c1 = confirm(env, r1.conversation_id, r1.confirmation.id)
    c2 = confirm(env, r1.conversation_id, r1.confirmation.id)

    assert c1.status == "completed" and c1.tool.duplicate is False
    assert c2.status == "completed" and c2.tool.duplicate is True
    assert "already saved" in c2.reply_text.lower()
    assert len(sale_rows(env)) == 1


def test_repeated_identical_sale_gets_duplicate_warning(env):
    payload = dict(
        language="bn-IN", customer_name="Rahul", total_amount="500",
        payment_received="200", payment_status="partial",
    )
    env.fake.queue("add_sale", **payload)
    r1 = turn(env, "রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি, ২০০ টাকা দিয়েছে।")
    turn(env, "হ্যাঁ", conversation_id=r1.conversation_id)
    assert len(sale_rows(env)) == 1

    env.fake.queue("add_sale", **payload)
    r2 = turn(env, "রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি, ২০০ টাকা দিয়েছে।", conversation_id=r1.conversation_id)
    assert r2.status == "needs_confirmation"
    assert "একটু আগেই" in r2.reply_text

    r3 = turn(env, "হ্যাঁ", conversation_id=r1.conversation_id)
    assert r3.status == "completed"
    assert len(sale_rows(env)) == 2  # the shopkeeper confirmed the second, identical sale


# ---------------------------------------------------------- 15. language switching
def test_language_switching_preserves_shop_context(env):
    env.backend.execute_tool(
        "add_sale", SHOP,
        {"customer_name": "Rahul", "total_amount": "500.00", "payment_received": "500.00", "items": []},
    )
    env.backend.execute_tool("record_expense", SHOP, {"category": "electricity", "amount": "250.00"})

    env.fake.queue("get_sales", language="bn-IN", period="today")
    r1 = turn(env, "আজকের বিক্রি কত?")
    assert r1.status == "completed" and r1.response_language == "bn-IN"
    assert "৫০০" in r1.reply_text and "১টি বিক্রি" in r1.reply_text

    env.fake.queue("get_expenses", language="hi-IN", period="this_month")
    r2 = turn(env, "अब इस महीने का खर्च बताओ।", conversation_id=r1.conversation_id)
    assert r2.status == "completed" and r2.response_language == "hi-IN"
    assert "२५०" in r2.reply_text and "बिजली" in r2.reply_text
    assert r2.conversation_id == r1.conversation_id
    # The earlier turn was in the context sent to the extraction model.
    last_user_message = env.fake.chat_calls[-1]["messages"][-1]["content"]
    assert "আজকের বিক্রি কত?" in last_user_message
    assert env.agent.store.get(r1.conversation_id).language == "hi-IN"


def test_pending_confirmation_can_be_confirmed_in_another_language(env):
    env.fake.queue(
        "add_sale", language="bn-IN", customer_name="Rahul", total_amount="500",
        payment_received="200", payment_status="partial",
    )
    r1 = turn(env, "রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি, ২০০ টাকা দিয়েছে।")
    r2 = turn(env, "हाँ", conversation_id=r1.conversation_id)
    assert r2.status == "completed"
    assert r2.response_language == "hi-IN"
    assert "३००" in r2.reply_text
    assert len(sale_rows(env)) == 1


# -------------------------------------------------------- 16. backend tool failure
def test_unknown_customer_payment_fails_before_confirmation(env):
    env.fake.queue("record_payment", language="en-IN", customer_name="Rahul", amount="100")
    r = turn(env, "Rahul paid 100 rupees.")
    assert r.status == "failed"
    assert r.error.code == "CUSTOMER_NOT_FOUND"
    assert "could not find a customer named Rahul" in r.reply_text
    state = env.agent.store.get(r.conversation_id)
    assert state.pending is None
    assert db_rows(env, "SELECT * FROM payments") == []


def test_backend_crash_is_reported_and_nothing_is_saved(env):
    seed_customer(env, SHOP, "Rahul")
    env.fake.queue("get_customer_balance", language="en-IN", customer_name="Rahul")

    def boom(*args, **kwargs):
        raise RuntimeError("disk on fire")

    env.backend.execute_tool = boom  # type: ignore[method-assign]
    r = turn(env, "How much does Rahul owe?")
    assert r.status == "failed"
    assert r.error.code == "BACKEND_ERROR"
    assert "Nothing was saved" in r.reply_text
    assert r.tool is not None and r.tool.ok is False


def test_insufficient_stock_blocks_sale_before_confirmation(env):
    seed_product(env, SHOP, "Chini", "kg", "5")
    env.fake.queue(
        "add_sale", language="en-IN", customer_name="Rahul", total_amount="400",
        payment_received="400", payment_status="full",
        items=[{"product_name": "Chini", "quantity": "10", "unit": "kg", "unit_price": "40", "line_total": "400"}],
    )
    r = turn(env, "Sold 10 kg Chini to Rahul for 400 rupees, full payment.")
    assert r.status == "failed"
    assert r.error.code == "INSUFFICIENT_STOCK"
    assert "Only 5 kg of Chini is in stock" in r.reply_text
    assert sale_rows(env) == []


# ----------------------------------------- Example F: ambiguous transaction, full flow
def test_example_f_ambiguous_payment_then_complete(env):
    env.fake.queue(
        "add_sale", language="bn-IN", customer_name="Rahul", total_amount="500",
        payment_received=None, payment_status="unspecified", clarification_needed=True,
    )
    r1 = turn(env, "রাহুলকে ৫০০ টাকার জিনিস দিয়েছি।")
    assert r1.status == "needs_clarification"
    assert r1.reply_text == "Rahul কি পুরো ৫০০ টাকা দিয়েছে, নাকি কিছু টাকা বাকি আছে?"

    env.fake.queue(
        "add_sale", language="bn-IN", customer_name="Rahul", total_amount="500",
        payment_received="200", payment_status="partial",
    )
    r2 = turn(env, "২০০ টাকা দিয়েছে।", conversation_id=r1.conversation_id)
    assert r2.status == "needs_confirmation"
    assert "৩০০" in r2.reply_text
    assert sale_rows(env) == []

    r3 = turn(env, "হ্যাঁ", conversation_id=r1.conversation_id)
    assert r3.status == "completed"
    assert "৩০০" in r3.reply_text
    assert len(sale_rows(env)) == 1


# --------------------------------------------------------------- extra behaviour
def test_cancel_saves_nothing(env):
    env.fake.queue(
        "add_sale", language="bn-IN", customer_name="Rahul", total_amount="500",
        payment_received="500", payment_status="full",
    )
    r1 = turn(env, "রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি, পুরো টাকা দিয়েছে।")
    r2 = turn(env, "না", conversation_id=r1.conversation_id)
    assert r2.status == "cancelled"
    assert "বাতিল" in r2.reply_text
    assert sale_rows(env) == []
    assert env.agent.store.get(r1.conversation_id).pending is None


def test_confirm_endpoint_cancel(env):
    env.fake.queue(
        "add_sale", language="en-IN", customer_name="Rahul", total_amount="500",
        payment_received="500", payment_status="full",
    )
    r1 = turn(env, "Sold goods worth 500 rupees to Rahul, full payment.")
    c = confirm(env, r1.conversation_id, r1.confirmation.id, decision="cancel")
    assert c.status == "cancelled"
    assert sale_rows(env) == []


def test_expired_pending_is_not_executed(env):
    env.fake.queue(
        "add_sale", language="bn-IN", customer_name="Rahul", total_amount="500",
        payment_received="500", payment_status="full",
    )
    r1 = turn(env, "রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি, পুরো টাকা দিয়েছে।")
    state = env.agent.store.get(r1.conversation_id)
    state.pending.expires_at = "2000-01-01T00:00:00+00:00"
    env.agent.store.save(state)

    env.fake.queue("unknown_intent", language="bn-IN", confidence=0.9)
    r2 = turn(env, "হ্যাঁ", conversation_id=r1.conversation_id)
    assert r2.status == "needs_clarification"  # "হ্যাঁ" had nothing to confirm
    assert sale_rows(env) == []

    c = confirm(env, r1.conversation_id, r1.confirmation.id)
    assert c.status == "needs_clarification"
    assert "সময় পেরিয়ে গেছে" in c.reply_text
    assert sale_rows(env) == []


def test_tts_failure_still_returns_text(env):
    env.fake.tts_error = SarvamError("SARVAM_HTTP_ERROR", "TTS down", retryable=True, status_code=503)
    env.fake.queue("help", language="en-IN")
    r = turn(env, "help")
    assert r.status == "completed"
    assert r.reply_text
    assert r.reply_audio_base64 is None
    assert "TTS_FAILED" in r.warnings


def test_audio_turn_uses_stt_transcript(env):
    seed_product(env, SHOP, "Chini", "kg", "20")
    env.fake.stt_result = STTResult(transcript="চিনির স্টক কত?", language_code="bn-IN", language_probability=0.98)
    env.fake.queue("check_inventory", language="bn-IN", product_name="Chini")
    r = turn(env, None, audio=b"fake-audio", audio_filename="clip.webm", audio_content_type="audio/webm")

    assert r.input_mode == "audio"
    assert r.transcript == "চিনির স্টক কত?"
    assert r.status == "completed"
    assert "২০" in r.reply_text
    assert env.fake.stt_calls[0]["filename"] == "clip.webm"
    assert env.fake.stt_calls[0]["content_type"] == "audio/webm"


def test_missing_expense_category_is_asked(env):
    env.fake.queue("record_expense", language="hi-IN", amount="300", category=None)
    r = turn(env, "300 रुपये का खर्च हुआ।")
    assert r.status == "needs_clarification"
    assert r.missing_fields == ["category"]
    assert r.clarification_code == "MISSING_EXPENSE_CATEGORY"
    assert "किस चीज़ का खर्च" in r.reply_text
    assert db_rows(env, "SELECT * FROM expenses") == []


def test_inventory_update_flow(env):
    seed_product(env, SHOP, "Chini", "kg", "20")
    env.fake.queue("update_inventory", language="bn-IN", product_name="Chini", quantity="5", unit="kg", stock_mode="add")
    r1 = turn(env, "চিনির স্টকে ৫ কেজি যোগ করো।")
    assert r1.status == "needs_confirmation"
    assert "৫ কেজি যোগ করব" in r1.reply_text and "২০ কেজি" in r1.reply_text
    assert db_rows(env, "SELECT stock_qty FROM products")[0]["stock_qty"] == "20"

    r2 = turn(env, "হ্যাঁ", conversation_id=r1.conversation_id)
    assert r2.status == "completed"
    assert "২৫" in r2.reply_text
    assert db_rows(env, "SELECT stock_qty FROM products")[0]["stock_qty"] == "25"


def test_clarify_intent_repeats_the_draft_question(env):
    env.fake.queue(
        "add_sale", language="bn-IN", customer_name="Rahul", total_amount="500",
        payment_status="unspecified",
    )
    r1 = turn(env, "রাহুলকে ৫০০ টাকার মাল দিয়েছি।")
    assert r1.status == "needs_clarification"

    env.fake.queue("clarify", language="bn-IN", confidence=0.4)
    r2 = turn(env, "মানে?", conversation_id=r1.conversation_id)
    assert r2.status == "needs_clarification"
    assert r2.reply_text == r1.reply_text
    assert env.agent.store.get(r1.conversation_id).draft.attempts == 2


def test_help_and_unknown_intent(env):
    env.fake.queue("help", language="bn-IN")
    r1 = turn(env, "তুমি কী করতে পারো?")
    assert r1.status == "completed" and r1.intent == "help"
    assert "Rahul" in r1.reply_text and r1.tool is None

    env.fake.queue("unknown_intent", language="en-IN", confidence=0.9)
    r2 = turn(env, "What is the weather in Paris?", conversation_id=r1.conversation_id)
    assert r2.status == "needs_clarification"
    assert r2.intent == "unknown_intent"
    assert "did not understand" in r2.reply_text


def test_overpayment_creates_advance(env):
    env.backend.execute_tool(
        "add_sale", SHOP,
        {"customer_name": "Rahul", "total_amount": "500.00", "payment_received": "200.00", "items": []},
    )
    env.fake.queue("record_payment", language="en-IN", customer_name="Rahul", amount="400")
    r1 = turn(env, "Rahul paid 400 rupees.")
    assert r1.status == "needs_confirmation"
    assert "nothing will remain due" in r1.reply_text

    r2 = turn(env, "yes", conversation_id=r1.conversation_id)
    assert r2.status == "completed"
    assert r2.tool.data["customer_balance_after"] == "-100.00"
    assert r2.tool.data["advance_amount"] == "100.00"
    assert "advance" in r2.reply_text


def test_conversation_cannot_be_reused_for_another_shop(env):
    env.fake.queue("help", language="en-IN")
    r1 = turn(env, "help")
    with pytest.raises(DomainError) as exc:
        turn(env, "help", conversation_id=r1.conversation_id, shop_id="shop2")
    assert exc.value.code == "CONVERSATION_SHOP_MISMATCH"
