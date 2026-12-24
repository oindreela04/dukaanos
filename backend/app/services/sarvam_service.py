"""Thin, explicit Sarvam AI REST client (Saaras STT, sarvam-105b chat, Bulbul TTS).

Every failure raises SarvamError with a machine-readable `kind` so the agent can reply honestly.
Nothing here ever pretends a call succeeded.
"""
import asyncio
import json
import logging
import time
from dataclasses import dataclass, field

import httpx

from ..config import Settings

log = logging.getLogger("dukaanos.sarvam")


class SarvamError(Exception):
    def __init__(self, kind: str, message: str, status: int | None = None, request_id: str | None = None):
        super().__init__(message)
        self.kind = kind  # not_configured|auth|credits|rate_limited|unavailable|network|bad_request|bad_response
        self.status = status
        self.request_id = request_id


@dataclass
class STTResult:
    transcript: str
    language_code: str | None
    language_probability: float | None
    request_id: str | None
    ms: int


@dataclass
class ToolCall:
    name: str
    arguments: dict


@dataclass
class LLMResult:
    tool_call: ToolCall | None
    content: str | None
    usage: dict = field(default_factory=dict)
    ms: int = 0


@dataclass
class TTSResult:
    audio_b64: str
    request_id: str | None
    ms: int


_RETRYABLE = {429, 500, 502, 503, 504}


class SarvamClient:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self.s = settings
        self._client = httpx.AsyncClient(
            base_url=settings.sarvam_base_url,
            timeout=httpx.Timeout(settings.http_timeout_s, connect=10.0),
            transport=transport,
        )

    async def aclose(self):
        await self._client.aclose()

    @property
    def configured(self) -> bool:
        return bool(self.s.sarvam_api_key)

    def _headers(self) -> dict:
        if not self.configured:
            raise SarvamError("not_configured", "SARVAM_API_KEY is not set on the server")
        return {"api-subscription-key": self.s.sarvam_api_key}

    async def _post(self, path: str, *, json_body=None, files=None, data=None, extra_headers=None) -> dict:
        headers = {**self._headers(), **(extra_headers or {})}
        attempt = 0
        while True:
            try:
                r = await self._client.post(path, json=json_body, files=files, data=data, headers=headers)
            except (httpx.TimeoutException, httpx.NetworkError) as e:
                if attempt < self.s.http_max_retries:
                    attempt += 1
                    await asyncio.sleep(0.6 * 2**attempt)
                    continue
                raise SarvamError("network", f"Network error calling Sarvam {path}: {type(e).__name__}") from e

            if r.status_code == 200:
                try:
                    return r.json()
                except ValueError as e:
                    raise SarvamError("bad_response", f"Non-JSON response from {path}", 200) from e

            body = r.text[:500]
            rid = None
            try:
                j = r.json()
                rid = (j.get("error") or {}).get("request_id") if isinstance(j.get("error"), dict) else j.get("request_id")
            except ValueError:
                pass
            if r.status_code in _RETRYABLE and attempt < self.s.http_max_retries:
                attempt += 1
                await asyncio.sleep(0.6 * 2**attempt)
                continue
            kind = {
                400: "bad_request", 422: "bad_request", 401: "auth", 403: "auth",
                402: "credits", 429: "rate_limited",
            }.get(r.status_code, "unavailable")
            log.warning("Sarvam %s -> %s: %s", path, r.status_code, body)
            raise SarvamError(kind, f"Sarvam {path} returned {r.status_code}: {body}", r.status_code, rid)

    # ---------------- Saaras: speech to text ----------------
    async def transcribe(self, audio: bytes, filename: str, content_type: str,
                         language_code: str = "unknown", keyterms: list[str] | None = None) -> STTResult:
        t = time.perf_counter()
        data = {"model": self.s.stt_model, "mode": "transcribe", "language_code": language_code}
        if keyterms:
            data["keyterms"] = json.dumps([k[:64] for k in keyterms[:50]], ensure_ascii=False)
        j = await self._post("/speech-to-text", files={"file": (filename, audio, content_type)}, data=data)
        if "transcript" not in j:
            raise SarvamError("bad_response", "STT response missing 'transcript'")
        return STTResult(
            transcript=(j.get("transcript") or "").strip(),
            language_code=j.get("language_code"),
            language_probability=j.get("language_probability"),
            request_id=j.get("request_id"),
            ms=int((time.perf_counter() - t) * 1000),
        )

    # ---------------- sarvam-105b: reasoning / tool calling ----------------
    async def chat_tools(self, messages: list[dict], tools: list[dict], session_id: str | None = None) -> LLMResult:
        t = time.perf_counter()
        body = {
            "model": self.s.llm_model,
            "messages": messages,
            "tools": tools,
            "tool_choice": "required",
            "parallel_tool_calls": False,
            "temperature": 0.1,
            "max_tokens": self.s.llm_max_tokens,
            "reasoning_effort": self.s.llm_reasoning_effort,
        }
        headers = {"x-session-affinity": session_id} if session_id else None
        j = await self._post("/v2/chat/completions", json_body=body, extra_headers=headers)
        try:
            msg = j["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as e:
            raise SarvamError("bad_response", "Chat response missing choices[0].message") from e
        tc = None
        calls = msg.get("tool_calls") or []
        if calls:
            fn = calls[0].get("function") or {}
            raw = fn.get("arguments") or "{}"
            try:
                args = json.loads(raw) if isinstance(raw, str) else dict(raw)
            except json.JSONDecodeError as e:
                raise SarvamError("bad_response", f"Tool arguments were not valid JSON: {raw[:200]}") from e
            tc = ToolCall(name=fn.get("name", ""), arguments=args)
        return LLMResult(tool_call=tc, content=msg.get("content"), usage=j.get("usage") or {},
                         ms=int((time.perf_counter() - t) * 1000))

    # ---------------- Bulbul: text to speech ----------------
    def speaker_for(self, language_code: str) -> str:
        return {"bn-IN": self.s.tts_speaker_bn, "hi-IN": self.s.tts_speaker_hi}.get(language_code, self.s.tts_speaker_en)

    async def speak(self, text: str, language_code: str) -> TTSResult:
        t = time.perf_counter()
        body = {
            "text": text[:2500],
            "language_code": language_code,
            "model": self.s.tts_model,
            "speaker": self.speaker_for(language_code),
            "enable_preprocessing": True,
            "speech_sample_rate": 22050,
        }
        j = await self._post("/text-to-speech", json_body=body)
        audios = j.get("audios") or []
        if not audios or not audios[0]:
            raise SarvamError("bad_response", "TTS response contained no audio")
        return TTSResult(audio_b64=audios[0], request_id=j.get("request_id"), ms=int((time.perf_counter() - t) * 1000))
