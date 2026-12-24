import asyncio
import json
from datetime import datetime
from pathlib import Path

import pytest

from voice_engine.config import Settings
from voice_engine.core.errors import LLMInvalidOutput
from voice_engine.core.intent_extractor import IntentExtractor
from voice_engine.core.intent_schema import (
    EXTRACTION_JSON_SCHEMA,
    EXTRACTION_RESPONSE_FORMAT,
    INTENTS,
    ExtractedIntent,
)
from tests.voice_engine.fakes import FakeSarvam, intent_payload

NOW = datetime.fromisoformat("2026-12-24T21:47:00+05:30")


def make_extractor(**overrides):
    settings = Settings(sarvam_api_key="test-key", **overrides)
    fake = FakeSarvam()
    return IntentExtractor(fake, settings), fake


def test_schema_is_strict_and_self_contained():
    schema = EXTRACTION_JSON_SCHEMA
    assert EXTRACTION_RESPONSE_FORMAT["type"] == "json_schema"
    assert EXTRACTION_RESPONSE_FORMAT["json_schema"]["strict"] is True
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(schema["properties"])
    assert schema["properties"]["intent"]["enum"] == list(INTENTS)
    assert len(INTENTS) == 20
    item_schema = schema["properties"]["items"]["items"]
    assert set(item_schema["required"]) == set(item_schema["properties"])
    assert item_schema["additionalProperties"] is False
    text = json.dumps(schema, separators=(",", ":"))
    assert "$ref" not in text and "$defs" not in text
    assert len(text) < 16_000


def test_extractor_parses_valid_json_and_sends_schema():
    extractor, fake = make_extractor()
    fake.queue(
        "add_sale", language="bn-IN", customer_name="Rahul", total_amount="500",
        payment_received="200", payment_status="partial", confidence=0.98,
    )
    result = asyncio.run(
        extractor.extract("রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি, ২০০ টাকা দিয়েছে।", language="bn-IN", now=NOW)
    )
    assert result.intent == "add_sale"
    assert result.customer_name == "Rahul"
    assert result.total_amount == "500"
    assert result.payment_received == "200"
    assert result.confidence == 0.98

    call = fake.chat_calls[0]
    assert call["response_format"]["json_schema"]["strict"] is True
    assert call["response_format"]["json_schema"]["schema"]["properties"]["intent"]["enum"] == list(INTENTS)
    assert call["reasoning_effort"] == "low"
    system = call["messages"][0]["content"]
    assert "2026-12-24" in system and "bn-IN" in system
    user = call["messages"][1]["content"]
    assert "SHOPKEEPER_SAID" in user and "রাহুলকে" in user


def test_extractor_uses_conversations_model_without_reasoning():
    extractor, fake = make_extractor(llm_model="sarvam-105b-conversations")
    fake.queue("help", language="en-IN")
    asyncio.run(extractor.extract("help", language="en-IN", now=NOW))
    assert fake.chat_calls[0]["reasoning_effort"] is None
    assert fake.chat_calls[0]["model"] == "sarvam-105b-conversations"


def test_extractor_includes_draft_and_history():
    extractor, fake = make_extractor()
    fake.queue("add_sale", language="bn-IN", customer_name="Rahul", total_amount="500", payment_received="200")
    draft = intent_payload("add_sale", customer_name="Rahul", total_amount="500")
    history = [
        {"role": "user", "text": "রাহুলকে ৫০০ টাকার মাল দিয়েছি।", "language": "bn-IN"},
        {"role": "assistant", "text": "Rahul কি পুরো ৫০০ টাকা দিয়েছে?", "language": "bn-IN"},
    ]
    asyncio.run(extractor.extract("২০০ টাকা দিয়েছে।", language="bn-IN", draft=draft, history=history, now=NOW))
    user = fake.chat_calls[0]["messages"][1]["content"]
    assert "PARTIAL_REQUEST:" in user
    assert '"total_amount":"500"' in user
    assert "রাহুলকে ৫০০ টাকার মাল দিয়েছি।" in user


def test_extractor_retries_once_on_invalid_json():
    extractor, fake = make_extractor()
    fake.queue_raw("this is not json")
    fake.queue("help", language="en-IN")
    result = asyncio.run(extractor.extract("help", language="en-IN", now=NOW))
    assert result.intent == "help"
    assert len(fake.chat_calls) == 2
    retry_messages = fake.chat_calls[1]["messages"]
    assert retry_messages[-2]["role"] == "assistant"
    assert "not a valid JSON" in retry_messages[-1]["content"]


def test_extractor_raises_after_two_invalid_outputs():
    extractor, fake = make_extractor()
    fake.queue_raw("nope")
    fake.queue_raw("still nope")
    with pytest.raises(LLMInvalidOutput):
        asyncio.run(extractor.extract("help", language="en-IN", now=NOW))
    assert len(fake.chat_calls) == 2


def test_extracted_intent_normalises_bad_values():
    model = ExtractedIntent.model_validate(
        {"intent": "do_something_else", "confidence": 7, "items": None, "missing_fields": None, "limit": "5"}
    )
    assert model.intent == "unknown_intent"
    assert model.confidence == 1.0
    assert model.items == [] and model.missing_fields == []
    assert model.limit == 5


def test_prompts_exist_and_cover_key_rules():
    prompt_dir = Path(__file__).resolve().parent.parent.parent / "voice_engine" / "prompts"
    system = (prompt_dir / "agent_system.md").read_text(encoding="utf-8")
    extract = (prompt_dir / "intent_extraction.md").read_text(encoding="utf-8")
    assert "Never assume full payment" in system
    assert "Never invent" in system or "Never invent" in extract
    for phrase in ["Never assume full payment", "Latin transliterations", "PARTIAL_REQUEST", "stock_mode"]:
        assert phrase in extract
    for intent in INTENTS:
        assert intent in extract


def test_extractor_tolerates_markdown_code_fence():
    extractor, fake = make_extractor()
    fake.queue_raw('```json\n{"intent":"help","language":"en-IN","confidence":0.9}\n```')
    result = asyncio.run(extractor.extract("help", language="en-IN", now=NOW))
    assert result.intent == "help"
    assert len(fake.chat_calls) == 1


def test_extracted_intent_filters_null_items():
    model = ExtractedIntent.model_validate({"intent": "add_sale", "items": [None, {"product_name": "Chini", "quantity": "2"}], "missing_fields": [None, "payment_received"]})
    assert len(model.items) == 1 and model.items[0].product_name == "Chini"
    assert model.missing_fields == ["payment_received"]
