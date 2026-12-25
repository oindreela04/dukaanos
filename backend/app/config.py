"""Runtime configuration. Secrets come ONLY from environment variables / .env (never hard-coded)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Sarvam AI (https://docs.sarvam.ai) ---
    sarvam_api_key: str = ""
    sarvam_base_url: str = "https://api.sarvam.ai"
    stt_model: str = "saaras:v4"
    prism_model: str = "sarvam-prism"
    llm_model: str = "sarvam-105b"
    llm_reasoning_effort: str = "low"
    llm_max_tokens: int = 1500
    tts_model: str = "bulbul:v4-flash"
    tts_speaker_bn: str = "roopa_bn_conversational"
    tts_speaker_hi: str = "shubh_hi_ecomm"
    tts_speaker_en: str = "simran_en_customer"
    http_timeout_s: float = 30.0
    http_max_retries: int = 2

    # --- App ---
    database_url: str = "sqlite:///./dukaanos.db"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    session_ttl_days: int = 30
    timezone: str = "Asia/Kolkata"

    # --- Business safety ---
    large_amount_confirm: int = 10000  # rupees; voice entries above this need confirmation
    duplicate_window_s: int = 120
    pending_action_ttl_s: int = 300
    max_audio_bytes: int = 5 * 1024 * 1024

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
