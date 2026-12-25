"""Test doubles and environment builder (no network, no Sarvam key)."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from voice_engine.backend.db import Database
from voice_engine.backend.sqlite_backend import SqliteBackend
from voice_engine.config import Settings
from voice_engine.core.context import ConversationStore
from voice_engine.core.pipeline import VoiceAgent
from voice_engine.sarvam.client import ChatResult, PrismResult, STTResult, TTSResult

INTENT_FIELDS = (
    "customer_name customer_phone total_amount amount payment_received payment_status payment_mode "
    "product_name quantity unit unit_price stock_mode low_stock_threshold category description "
    "period date limit notes"
).split()


def intent_payload(intent: str = "unknown_intent", **overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {name: None for name in INTENT_FIELDS}
    base.update(
        {
            "intent": intent,
            "language": "en-IN",
            "confidence": 0.95,
            "items": [],
            "missing_fields": [],
            "clarification_needed": False,
        }
    )
    base.update(overrides)
    return base


class FakeSarvam:
    """Implements the same async methods as SarvamClient with scripted replies."""

    def __init__(self) -> None:
        self.llm_queue: list[Any] = []
        self.stt_result = STTResult(transcript="", language_code="en-IN", language_probability=0.99)
        self.stt_error: Exception | None = None
        self.llm_error: Exception | None = None
        self.tts_error: Exception | None = None
        self.prism_error: Exception | None = None
        self.chat_calls: list[dict[str, Any]] = []
        self.stt_calls: list[dict[str, Any]] = []
        self.tts_calls: list[dict[str, Any]] = []
        self.prism_calls: list[dict[str, Any]] = []
        self.prism_result = PrismResult(
            answers={
                "is_shop_command": {"type": "noul", "noul": 0.97},
                "category": {
                    "type": "choice",
                    "choice": "sale_billing",
                    "confidence": 0.94,
                    "probabilities": {"sale_billing": 0.94, "udhaar_payment": 0.04, "other": 0.02},
                },
                "requires_confirmation": {"type": "noul", "noul": 0.95},
            },
            model="sarvam-prism",
            usage={"input_tokens": 38, "output_tokens": 0},
        )
        self.tts_bytes = b"ID3-FAKE-AUDIO"
        self.closed = False

    def queue(self, intent: str = "unknown_intent", **overrides: Any) -> "FakeSarvam":
        self.llm_queue.append(intent_payload(intent, **overrides))
        return self

    def queue_raw(self, content: Any) -> "FakeSarvam":
        self.llm_queue.append(content)
        return self

    async def transcribe(self, audio: bytes, *, filename: str = "audio.webm", content_type: str = "audio/webm", **_: Any) -> STTResult:
        self.stt_calls.append({"audio": audio, "filename": filename, "content_type": content_type})
        if self.stt_error is not None:
            raise self.stt_error
        return self.stt_result

    async def chat(self, **kwargs: Any) -> ChatResult:
        self.chat_calls.append(kwargs)
        if self.llm_error is not None:
            raise self.llm_error
        if not self.llm_queue:
            raise AssertionError("FakeSarvam: no scripted LLM response left in the queue")
        item = self.llm_queue.pop(0)
        content = item if isinstance(item, str) else json.dumps(item, ensure_ascii=False)
        return ChatResult(content=content, finish_reason="stop", model=kwargs.get("model"))

    async def text_to_speech(self, *, text: str, language_code: str, **kwargs: Any) -> TTSResult:
        self.tts_calls.append({"text": text, "language_code": language_code, **kwargs})
        if self.tts_error is not None:
            raise self.tts_error
        return TTSResult(audio_bytes=self.tts_bytes, content_type="audio/mpeg")

    async def decide(self, *, state: Any, questions: dict[str, Any], model: str | None = None) -> PrismResult:
        self.prism_calls.append({"state": state, "questions": questions, "model": model})
        if self.prism_error is not None:
            raise self.prism_error
        return self.prism_result

    async def aclose(self) -> None:
        self.closed = True


def make_env(tmp_path: Path, **settings_overrides: Any) -> SimpleNamespace:
    settings = Settings(
        db_path=str(tmp_path / "dukaan_test.db"),
        sarvam_api_key="test-key",
        **settings_overrides,
    )
    db = Database(settings.db_path)
    db.init_schema()
    backend = SqliteBackend(
        db,
        timezone=settings.timezone,
        duplicate_window_seconds=settings.duplicate_window_seconds,
    )
    store = ConversationStore(db)
    fake = FakeSarvam()
    agent = VoiceAgent(settings=settings, sarvam=fake, backend=backend, store=store)
    return SimpleNamespace(
        settings=settings,
        db=db,
        backend=backend,
        store=store,
        fake=fake,
        agent=agent,
    )


def db_rows(env: SimpleNamespace, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    conn = env.db.connect()
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()
    return [dict(r) for r in rows]


def seed_product(env: SimpleNamespace, shop_id: str, name: str, unit: str, stock: str, *, sale_price: str | None = "40", purchase_price: str | None = "30", threshold: str = "0") -> None:
    env.backend.execute_tool(
        "add_product",
        shop_id,
        {
            "name": name,
            "unit": unit,
            "sale_price": sale_price,
            "purchase_price": purchase_price,
            "opening_stock": stock,
            "low_stock_threshold": threshold,
        },
    )


def seed_customer(env: SimpleNamespace, shop_id: str, name: str) -> None:
    env.backend.execute_tool("add_customer", shop_id, {"name": name, "phone": None, "note": None})
