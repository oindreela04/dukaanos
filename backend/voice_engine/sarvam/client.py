"""Async client for the Sarvam APIs used by DukaanOS.

Endpoints (official docs, checked 2026-12):
  POST /speech-to-text      model "saaras:v4"        multipart/form-data
  POST /v2/systemone        model "sarvam-prism"     JSON, System-1 decision model
  POST /v2/chat/completions model "sarvam-105b"      JSON, OpenAI compatible
  POST /text-to-speech      model "bulbul:v3"        JSON -> base64 audio

Auth header: ``api-subscription-key``.

The client retries only transient failures (429 / 5xx / network / timeout)
with exponential backoff and never retries 4xx validation or auth errors.
"""
from __future__ import annotations

import asyncio
import base64
import json
import random
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

import httpx

from voice_engine.core.errors import SarvamConfigError, SarvamError

RETRYABLE_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}
AUDIO_MIME = {
    "mp3": "audio/mpeg",
    "wav": "audio/wav",
    "linear16": "audio/L16",
    "mulaw": "audio/basic",
    "alaw": "audio/x-alaw-basic",
    "opus": "audio/ogg",
    "flac": "audio/flac",
    "aac": "audio/aac",
}


@dataclass
class STTResult:
    transcript: str
    language_code: str | None = None
    language_probability: float | None = None
    request_id: str | None = None


@dataclass
class ChatResult:
    content: str | None = None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    finish_reason: str | None = None
    request_id: str | None = None
    model: str | None = None
    usage: dict[str, Any] | None = None


@dataclass
class TTSResult:
    audio_bytes: bytes
    content_type: str = "audio/mpeg"
    request_id: str | None = None
    model: str | None = None


@dataclass
class PrismResult:
    answers: dict[str, dict[str, Any]] = field(default_factory=dict)
    model: str | None = None
    usage: dict[str, Any] | None = None


class SarvamClient:
    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://api.sarvam.ai",
        timeout: float = 20.0,
        max_retries: int = 2,
        stt_model: str = "saaras:v4",
        stt_mode: str = "transcribe",
        stt_language_code: str = "unknown",
        llm_model: str = "sarvam-105b",
        llm_reasoning_effort: str = "low",
        prism_model: str = "sarvam-prism",
        tts_model: str = "bulbul:v3",
        tts_speaker: str = "shubh",
        tts_pace: float = 1.0,
        tts_output_codec: str = "mp3",
        tts_sample_rate: int = 22050,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[Any]] | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self.api_key = (api_key or "").strip()
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max(0, int(max_retries))
        self.stt_model = stt_model
        self.stt_mode = stt_mode
        self.stt_language_code = stt_language_code
        self.llm_model = llm_model
        self.llm_reasoning_effort = llm_reasoning_effort
        self.prism_model = prism_model
        self.tts_model = tts_model
        self.tts_speaker = tts_speaker
        self.tts_pace = tts_pace
        self.tts_output_codec = tts_output_codec
        self.tts_sample_rate = tts_sample_rate
        self._sleep = sleep or asyncio.sleep
        self._rng = rng or random.Random()
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(timeout),
            transport=transport,
            headers={"api-subscription-key": self.api_key} if self.api_key else {},
        )

    # ------------------------------------------------------------------ HTTP
    async def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        if not self.api_key:
            raise SarvamConfigError(
                "SARVAM_NOT_CONFIGURED",
                "SARVAM_API_KEY is not set. Add it to your .env file.",
            )
        attempts = self.max_retries + 1
        last_error: SarvamError | None = None
        for attempt in range(attempts):
            try:
                response = await self._client.request(method, path, **kwargs)
            except httpx.TimeoutException as exc:
                last_error = SarvamError(
                    "SARVAM_TIMEOUT",
                    f"Sarvam request timed out after {self.timeout}s: {exc}",
                    retryable=True,
                )
                if attempt < attempts - 1:
                    await self._sleep(self._backoff(attempt))
                    continue
                raise last_error from exc
            except httpx.TransportError as exc:
                last_error = SarvamError(
                    "SARVAM_NETWORK_ERROR",
                    f"Could not reach Sarvam: {exc}",
                    retryable=True,
                )
                if attempt < attempts - 1:
                    await self._sleep(self._backoff(attempt))
                    continue
                raise last_error from exc

            if response.status_code < 400:
                try:
                    payload = response.json()
                except ValueError as exc:
                    raise SarvamError(
                        "SARVAM_BAD_RESPONSE",
                        "Sarvam returned a non-JSON response.",
                        status_code=response.status_code,
                        retryable=False,
                    ) from exc
                if not isinstance(payload, dict):
                    raise SarvamError(
                        "SARVAM_BAD_RESPONSE",
                        "Sarvam returned an unexpected response shape.",
                        status_code=response.status_code,
                    )
                return payload

            error = self._error_from_response(response)
            if response.status_code in RETRYABLE_STATUS and attempt < attempts - 1:
                last_error = error
                delay = self._backoff(attempt)
                retry_after = response.headers.get("retry-after")
                if retry_after:
                    try:
                        delay = min(float(retry_after), 10.0)
                    except ValueError:
                        pass
                await self._sleep(delay)
                continue
            raise error
        raise last_error or SarvamError("SARVAM_ERROR", "Sarvam request failed", retryable=True)

    def _backoff(self, attempt: int) -> float:
        return min(8.0, 0.5 * (2 ** attempt)) + self._rng.uniform(0.0, 0.25)

    @staticmethod
    def _error_from_response(response: httpx.Response) -> SarvamError:
        code = "SARVAM_HTTP_ERROR"
        message = f"Sarvam returned HTTP {response.status_code}"
        request_id: str | None = response.headers.get("x-request-id")
        try:
            body = response.json()
        except ValueError:
            body = None
        if isinstance(body, dict):
            err = body.get("error")
            if isinstance(err, dict):
                code = str(err.get("code") or code)
                message = str(err.get("message") or message)
                request_id = err.get("request_id") or request_id
            elif isinstance(err, str):
                message = err
            elif body.get("detail"):
                message = str(body["detail"])
        status = response.status_code
        retryable = status in RETRYABLE_STATUS
        if status in (401, 403):
            code = code if code != "SARVAM_HTTP_ERROR" else "SARVAM_AUTH_ERROR"
        return SarvamError(
            code,
            message,
            retryable=retryable,
            status_code=status,
            request_id=str(request_id) if request_id else None,
        )

    # ------------------------------------------------------------------ STT
    async def transcribe(
        self,
        audio: bytes,
        *,
        filename: str = "audio.webm",
        content_type: str = "audio/webm",
        language_code: str | None = None,
        mode: str | None = None,
        keyterms: list[str] | None = None,
    ) -> STTResult:
        data: dict[str, str] = {
            "model": self.stt_model,
            "mode": mode or self.stt_mode,
            "language_code": language_code or self.stt_language_code or "unknown",
        }
        if keyterms:
            data["keyterms"] = json.dumps(keyterms[:50], ensure_ascii=False)
        files = {"file": (filename or "audio.webm", audio, content_type or "application/octet-stream")}
        payload = await self._request("POST", "/speech-to-text", data=data, files=files)
        transcript = payload.get("transcript")
        if not isinstance(transcript, str):
            raise SarvamError("SARVAM_BAD_RESPONSE", "Speech-to-text response has no transcript.")
        prob = payload.get("language_probability")
        return STTResult(
            transcript=transcript,
            language_code=payload.get("language_code"),
            language_probability=float(prob) if isinstance(prob, (int, float)) else None,
            request_id=payload.get("request_id"),
        )

    # ------------------------------------------------------------------ LLM
    async def chat(
        self,
        *,
        messages: list[dict[str, Any]],
        model: str | None = None,
        response_format: dict[str, Any] | None = None,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: Any | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        reasoning_effort: str | None = None,
        session_id: str | None = None,
    ) -> ChatResult:
        model = model or self.llm_model
        body: dict[str, Any] = {"model": model, "messages": messages}
        if temperature is not None:
            body["temperature"] = temperature
        if max_tokens is not None:
            body["max_tokens"] = max_tokens
        if response_format is not None:
            body["response_format"] = response_format
        if tools:
            body["tools"] = tools
            if tool_choice is not None:
                body["tool_choice"] = tool_choice
        # The conversational model ignores reasoning_effort; omit it there.
        if reasoning_effort and not model.endswith("-conversations"):
            body["reasoning_effort"] = reasoning_effort
        headers = {"x-session-affinity": session_id} if session_id else None
        payload = await self._request("POST", "/v2/chat/completions", json=body, headers=headers)
        choices = payload.get("choices") or []
        if not choices or not isinstance(choices[0], dict):
            raise SarvamError("SARVAM_BAD_RESPONSE", "Chat response has no choices.")
        message = choices[0].get("message") or {}
        tool_calls = message.get("tool_calls") or []
        return ChatResult(
            content=message.get("content"),
            tool_calls=tool_calls if isinstance(tool_calls, list) else [],
            finish_reason=choices[0].get("finish_reason"),
            request_id=payload.get("id"),
            model=payload.get("model"),
            usage=payload.get("usage"),
        )

    # ------------------------------------------------------------------ TTS
    async def text_to_speech(
        self,
        *,
        text: str,
        language_code: str,
        speaker: str | None = None,
        pace: float | None = None,
        model: str | None = None,
        output_codec: str | None = None,
    ) -> TTSResult:
        codec = output_codec or self.tts_output_codec
        body = {
            "text": text,
            "language_code": language_code,
            "model": model or self.tts_model,
            "speaker": speaker or self.tts_speaker,
            "pace": pace if pace is not None else self.tts_pace,
            "speech_sample_rate": self.tts_sample_rate,
            "output_audio_codec": codec,
            "enable_preprocessing": True,
        }
        payload = await self._request("POST", "/text-to-speech", json=body)
        audios = payload.get("audios")
        if not isinstance(audios, list) or not audios:
            raise SarvamError("SARVAM_BAD_RESPONSE", "Text-to-speech response has no audio.")
        try:
            audio_bytes = base64.b64decode(audios[0])
        except Exception as exc:  # noqa: BLE001 - malformed base64 from upstream
            raise SarvamError("SARVAM_BAD_RESPONSE", "Text-to-speech audio was not valid base64.") from exc
        return TTSResult(
            audio_bytes=audio_bytes,
            content_type=AUDIO_MIME.get(codec, "application/octet-stream"),
            request_id=payload.get("request_id"),
            model=model or self.tts_model,
        )

    # --------------------------------------------------------- System-1 Prism
    async def decide(
        self,
        *,
        state: str | dict[str, Any],
        questions: dict[str, dict[str, Any]],
        model: str | None = None,
    ) -> PrismResult:
        """Call Sarvam Prism (POST /v2/systemone) for fast calibrated System-1 decisions."""
        body: dict[str, Any] = {
            "model": model or self.prism_model,
            "state": state,
            "questions": questions,
        }
        payload = await self._request("POST", "/v2/systemone", json=body)
        answers = payload.get("answers")
        if not isinstance(answers, dict):
            raise SarvamError("SARVAM_BAD_RESPONSE", "Sarvam Prism response has no answers.")
        return PrismResult(
            answers=answers,
            model=payload.get("model") or body["model"],
            usage=payload.get("usage"),
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> "SarvamClient":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()
