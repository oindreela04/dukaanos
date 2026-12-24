"""Pydantic models for the public HTTP API (request and response bodies)."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

TurnStatus = Literal[
    "completed",
    "needs_confirmation",
    "needs_clarification",
    "cancelled",
    "failed",
    "unsupported_language",
]


class ErrorInfo(BaseModel):
    code: str
    message: str
    retryable: bool = False


class ToolErrorModel(BaseModel):
    code: str
    message: str
    retryable: bool = False
    details: dict[str, Any] = Field(default_factory=dict)


class ToolExecutionInfo(BaseModel):
    name: str
    ok: bool
    duplicate: bool = False
    data: dict[str, Any] | None = None
    error: ToolErrorModel | None = None


class ConfirmationInfo(BaseModel):
    id: str
    intent: str
    expires_at: str


class TurnResponse(BaseModel):
    conversation_id: str
    turn_id: str
    shop_id: str
    status: TurnStatus
    transcript: str = ""
    input_mode: Literal["audio", "text"] = "text"
    detected_language: str | None = None
    language_source: str | None = None
    response_language: str = "en-IN"
    intent: str | None = None
    confidence: float | None = None
    missing_fields: list[str] = Field(default_factory=list)
    clarification_code: str | None = None
    requires_confirmation: bool = False
    confirmation: ConfirmationInfo | None = None
    reply_text: str = ""
    reply_audio_base64: str | None = None
    reply_audio_mime: str | None = None
    tool: ToolExecutionInfo | None = None
    duplicate_request: bool = False
    warnings: list[str] = Field(default_factory=list)
    error: ErrorInfo | None = None
    timings_ms: dict[str, float] = Field(default_factory=dict)


class TextTurnRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    shop_id: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=2000)
    conversation_id: str | None = Field(default=None, max_length=64)
    request_id: str | None = Field(default=None, max_length=64)
    language_hint: str | None = Field(default=None, max_length=16)
    speak: bool = True
    shop_name: str | None = Field(default=None, max_length=120)


class ConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    shop_id: str = Field(min_length=1, max_length=64)
    conversation_id: str = Field(min_length=1, max_length=64)
    confirmation_id: str = Field(min_length=1, max_length=64)
    decision: Literal["confirm", "cancel"]
    speak: bool = True
    request_id: str | None = Field(default=None, max_length=64)


class HealthResponse(BaseModel):
    status: str
    version: str
    sarvam_configured: bool
    models: dict[str, str]
    timezone: str
