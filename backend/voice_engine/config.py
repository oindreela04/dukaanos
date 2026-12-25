"""Application settings for the DukaanOS voice intelligence layer.

All values come from environment variables (optionally loaded from a local
``.env`` file).  Nothing here is secret except ``SARVAM_API_KEY``.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _load_dotenv(path: str | os.PathLike[str] = ".env") -> None:
    """Minimal .env loader (no dependency). Existing environment wins."""
    p = Path(path)
    if not p.is_file():
        return
    try:
        lines = p.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


def _env_str(name: str, default: str) -> str:
    value = os.environ.get(name)
    return default if value is None or value == "" else value


def _env_bool(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    try:
        return int(str(os.environ.get(name, default)).strip())
    except (TypeError, ValueError):
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(str(os.environ.get(name, default)).strip())
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class Settings:
    # --- Sarvam -----------------------------------------------------------
    sarvam_api_key: str = ""
    sarvam_base_url: str = "https://api.sarvam.ai"
    sarvam_timeout_seconds: float = 20.0
    sarvam_max_retries: int = 2

    # Speech to text (Saaras)
    stt_model: str = "saaras:v4"
    stt_mode: str = "transcribe"          # transcribe | codemix | translit | translate | verbatim
    stt_language_code: str = "unknown"     # "unknown" = auto detect

    # Reasoning / structured extraction (Sarvam 105B)
    llm_model: str = "sarvam-105b"
    llm_reasoning_effort: str = "low"      # low | high | max | "" (omit). Ignored by *-conversations
    llm_temperature: float = 0.1
    llm_max_tokens: int = 1200

    # System-1 fast decision / triage (Sarvam Prism — POST /v2/systemone)
    prism_model: str = "sarvam-prism"

    # Text to speech (Bulbul)
    tts_enabled: bool = True
    tts_model: str = "bulbul:v3"
    tts_speaker: str = "shubh"
    tts_pace: float = 1.0
    tts_output_codec: str = "mp3"          # mp3 | wav | ...
    tts_sample_rate: int = 22050

    # --- Agent behaviour --------------------------------------------------
    db_path: str = "./data/dukaan_os.db"
    timezone: str = "Asia/Kolkata"
    confirmation_ttl_seconds: int = 600
    draft_ttl_seconds: int = 600
    max_clarify_attempts: int = 3
    context_max_turns: int = 12
    duplicate_window_seconds: int = 600
    min_confidence: float = 0.5
    max_audio_bytes: int = 25 * 1024 * 1024
    cors_origins: str = "*"

    # --- Metadata ---------------------------------------------------------
    version: str = "1.0.0"

    @classmethod
    def from_env(cls, env_file: str | os.PathLike[str] | None = ".env") -> "Settings":
        if env_file:
            _load_dotenv(env_file)
        return cls(
            sarvam_api_key=_env_str("SARVAM_API_KEY", ""),
            sarvam_base_url=_env_str("SARVAM_BASE_URL", "https://api.sarvam.ai").rstrip("/"),
            sarvam_timeout_seconds=_env_float("SARVAM_TIMEOUT_SECONDS", 20.0),
            sarvam_max_retries=_env_int("SARVAM_MAX_RETRIES", 2),
            stt_model=_env_str("SARVAM_STT_MODEL", "saaras:v4"),
            stt_mode=_env_str("SARVAM_STT_MODE", "transcribe"),
            stt_language_code=_env_str("SARVAM_STT_LANGUAGE_CODE", "unknown"),
            llm_model=_env_str("SARVAM_LLM_MODEL", "sarvam-105b"),
            llm_reasoning_effort=_env_str("SARVAM_LLM_REASONING_EFFORT", "low"),
            llm_temperature=_env_float("SARVAM_LLM_TEMPERATURE", 0.1),
            llm_max_tokens=_env_int("SARVAM_LLM_MAX_TOKENS", 1200),
            prism_model=_env_str("SARVAM_PRISM_MODEL", "sarvam-prism"),
            tts_enabled=_env_bool("DUKAANOS_TTS_ENABLED", True),
            tts_model=_env_str("SARVAM_TTS_MODEL", "bulbul:v3"),
            tts_speaker=_env_str("SARVAM_TTS_SPEAKER", "shubh"),
            tts_pace=_env_float("SARVAM_TTS_PACE", 1.0),
            tts_output_codec=_env_str("SARVAM_TTS_OUTPUT_CODEC", "mp3"),
            tts_sample_rate=_env_int("SARVAM_TTS_SAMPLE_RATE", 22050),
            db_path=_env_str("DUKAANOS_DB_PATH", "./data/dukaan_os.db"),
            timezone=_env_str("DUKAANOS_TIMEZONE", "Asia/Kolkata"),
            confirmation_ttl_seconds=_env_int("DUKAANOS_CONFIRMATION_TTL_SECONDS", 600),
            draft_ttl_seconds=_env_int("DUKAANOS_DRAFT_TTL_SECONDS", 600),
            max_clarify_attempts=_env_int("DUKAANOS_MAX_CLARIFY_ATTEMPTS", 3),
            context_max_turns=_env_int("DUKAANOS_CONTEXT_MAX_TURNS", 12),
            duplicate_window_seconds=_env_int("DUKAANOS_DUPLICATE_WINDOW_SECONDS", 600),
            min_confidence=_env_float("DUKAANOS_MIN_CONFIDENCE", 0.5),
            max_audio_bytes=_env_int("DUKAANOS_MAX_AUDIO_BYTES", 25 * 1024 * 1024),
            cors_origins=_env_str("DUKAANOS_CORS_ORIGINS", "*"),
            version=_env_str("DUKAANOS_VERSION", "1.0.0"),
        )

    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()] or ["*"]

    @property
    def sarvam_configured(self) -> bool:
        return bool(self.sarvam_api_key.strip())
