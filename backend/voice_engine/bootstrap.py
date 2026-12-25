"""Wire the concrete pieces (SQLite backend, conversation store, Sarvam client) into a VoiceAgent."""
from __future__ import annotations

from typing import Any

from voice_engine.backend.db import Database
from voice_engine.backend.sqlite_backend import SqliteBackend
from voice_engine.config import Settings
from voice_engine.core.context import ConversationStore
from voice_engine.core.pipeline import VoiceAgent
from voice_engine.sarvam.client import SarvamClient


def build_sarvam_client(settings: Settings) -> SarvamClient:
    return SarvamClient(
        api_key=settings.sarvam_api_key,
        base_url=settings.sarvam_base_url,
        timeout=settings.sarvam_timeout_seconds,
        max_retries=settings.sarvam_max_retries,
        stt_model=settings.stt_model,
        stt_mode=settings.stt_mode,
        stt_language_code=settings.stt_language_code,
        llm_model=settings.llm_model,
        llm_reasoning_effort=settings.llm_reasoning_effort,
        prism_model=settings.prism_model,
        tts_model=settings.tts_model,
        tts_speaker=settings.tts_speaker,
        tts_pace=settings.tts_pace,
        tts_output_codec=settings.tts_output_codec,
        tts_sample_rate=settings.tts_sample_rate,
    )


def build_agent(
    settings: Settings,
    *,
    sarvam: Any | None = None,
    backend: Any | None = None,
    store: ConversationStore | None = None,
) -> VoiceAgent:
    db = Database(settings.db_path)
    db.init_schema()
    if backend is None:
        backend = SqliteBackend(
            db,
            timezone=settings.timezone,
            duplicate_window_seconds=settings.duplicate_window_seconds,
        )
    if store is None:
        store = ConversationStore(db)
    if sarvam is None:
        sarvam = build_sarvam_client(settings)
    return VoiceAgent(settings=settings, sarvam=sarvam, backend=backend, store=store)
