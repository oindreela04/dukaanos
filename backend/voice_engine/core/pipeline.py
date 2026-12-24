"""The DukaanOS voice pipeline.

Audio -> STT -> language -> context -> intent extraction -> validation ->
confirmation (writes) -> tool execution -> verification -> reply -> TTS.

The pipeline is the only place that decides whether an action may run.  A
write tool runs only after an explicit confirmation, exactly once per
confirmation id (atomic idempotency in the backend), and the reply is built
from the backend's returned data.
"""
from __future__ import annotations

import base64
import logging
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable
from zoneinfo import ZoneInfo

from pydantic import ValidationError

from voice_engine.config import Settings
from voice_engine.core.context import ConversationState, ConversationStore, Draft, PendingAction
from voice_engine.core.errors import DomainError, LLMInvalidOutput, SarvamConfigError, SarvamError
from voice_engine.core.intent_extractor import IntentExtractor
from voice_engine.core.intent_schema import INTENT_TO_TOOL
from voice_engine.core.language import is_cancel, is_confirm, resolve_language
from voice_engine.core.responses import ResponseComposer
from voice_engine.core.validation import clarify_field, validate_intent
from voice_engine.schemas import (
    ConfirmationInfo,
    ErrorInfo,
    ToolErrorModel,
    ToolExecutionInfo,
    TurnResponse,
)
from voice_engine.tools.executor import ToolExecutor

logger = logging.getLogger(__name__)

TOOL_TO_INTENT = {tool: intent for intent, tool in INTENT_TO_TOOL.items() if tool}


@dataclass
class TurnInput:
    shop_id: str
    shop_name: str | None = None
    conversation_id: str | None = None
    text: str | None = None
    audio: bytes | None = None
    audio_filename: str = "audio.webm"
    audio_content_type: str = "audio/webm"
    request_id: str | None = None
    language_hint: str | None = None
    speak: bool = True


class VoiceAgent:
    def __init__(
        self,
        *,
        settings: Settings,
        sarvam: Any,
        backend: Any,
        store: ConversationStore,
        composer: ResponseComposer | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.settings = settings
        self.sarvam = sarvam
        self.backend = backend
        self.store = store
        self.composer = composer or ResponseComposer()
        self.extractor = IntentExtractor(sarvam, settings)
        self.executor = ToolExecutor(backend)
        self._clock = clock

    # ------------------------------------------------------------------ time
    def now(self) -> datetime:
        if self._clock is not None:
            return self._clock()
        return datetime.now(ZoneInfo(self.settings.timezone))

    @staticmethod
    def now_iso() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    @staticmethod
    def _iso_after(seconds: int) -> str:
        return (datetime.now(timezone.utc) + timedelta(seconds=max(0, int(seconds)))).isoformat(timespec="seconds")

    # ------------------------------------------------------------ public API
    async def handle_turn(self, inp: TurnInput) -> TurnResponse:
        started = time.perf_counter()
        conversation_id = inp.conversation_id or f"conv_{uuid.uuid4().hex[:16]}"

        # Replay of the same HTTP request (client timeout / double tap).
        if inp.request_id:
            cached = self.store.get_cached_turn(conversation_id, inp.request_id)
            if cached:
                try:
                    cached["duplicate_request"] = True
                    return TurnResponse.model_validate(cached)
                except ValidationError:
                    logger.warning("Cached turn for %s/%s is invalid; reprocessing", conversation_id, inp.request_id)

        self.backend.ensure_shop(inp.shop_id, inp.shop_name)
        state = self.store.get(conversation_id)
        if state is None:
            state = ConversationState(
                conversation_id=conversation_id,
                shop_id=inp.shop_id,
                language="en-IN",
                updated_at=self.now_iso(),
            )
        elif state.shop_id != inp.shop_id:
            raise DomainError("CONVERSATION_SHOP_MISMATCH", "This conversation belongs to a different shop.")
        state.prune(self.now_iso())

        response = await self._process(state, inp, started)

        state.updated_at = self.now_iso()
        self.store.save(state)
        if inp.request_id:
            self.store.cache_turn(
                conversation_id,
                inp.request_id,
                response.model_dump(mode="json"),
                self.now_iso(),
            )
        return response

    async def confirm(
        self,
        *,
        shop_id: str,
        conversation_id: str,
        confirmation_id: str,
        decision: str,
        speak: bool = True,
    ) -> TurnResponse:
        """Explicit confirm/cancel from a UI button (same path as saying yes/no)."""
        started = time.perf_counter()
        state = self.store.get(conversation_id)
        if state is None:
            raise DomainError("CONVERSATION_NOT_FOUND", "Conversation not found.")
        if state.shop_id != shop_id:
            raise DomainError("CONVERSATION_SHOP_MISMATCH", "This conversation belongs to a different shop.")
        state.prune(self.now_iso())
        lang = state.language

        if decision == "cancel":
            if state.pending is not None and state.pending.id == confirmation_id:
                intent = state.pending.intent
                state.pending = None
                response = await self._finish(
                    state, transcript="", mode="text", status="cancelled", intent=intent,
                    reply=self.composer.cancelled(lang), lang=lang, speak=speak, timings={}, started=started,
                )
            else:
                response = await self._finish(
                    state, transcript="", mode="text", status="needs_clarification",
                    reply=self.composer.no_pending(lang), lang=lang, speak=speak, timings={}, started=started,
                )
        elif state.pending is not None and state.pending.id == confirmation_id:
            response = await self._confirm_pending(
                state, lang=lang, transcript="", speak=speak, timings={}, mode="text", started=started
            )
        else:
            record = self.backend.get_tool_execution(confirmation_id)
            if record is not None:
                tool = record["tool_name"]
                data = record["data"]
                reply = self.composer.success(tool, data, lang, duplicate=True)
                response = await self._finish(
                    state, transcript="", mode="text", status="completed",
                    intent=TOOL_TO_INTENT.get(tool), reply=reply, lang=lang, speak=speak, timings={}, started=started,
                    tool=ToolExecutionInfo(name=tool, ok=True, duplicate=True, data=data),
                )
            else:
                response = await self._finish(
                    state, transcript="", mode="text", status="needs_clarification",
                    reply=self.composer.expired(lang), lang=lang, speak=speak, timings={}, started=started,
                )

        state.updated_at = self.now_iso()
        self.store.save(state)
        return response

    def conversation_snapshot(self, conversation_id: str) -> dict[str, Any] | None:
        state = self.store.get(conversation_id)
        return state.snapshot() if state is not None else None

    def delete_conversation(self, conversation_id: str) -> bool:
        return self.store.delete(conversation_id)

    async def aclose(self) -> None:
        close = getattr(self.sarvam, "aclose", None)
        if close is not None:
            await close()

    # -------------------------------------------------------------- pipeline
    async def _process(self, state: ConversationState, inp: TurnInput, started: float) -> TurnResponse:
        timings: dict[str, float] = {}
        mode = "audio" if inp.audio else "text"
        stt_lang: str | None = None

        # 1. Speech to text ---------------------------------------------------
        if inp.audio:
            t = time.perf_counter()
            try:
                stt = await self.sarvam.transcribe(
                    inp.audio,
                    filename=inp.audio_filename,
                    content_type=inp.audio_content_type,
                )
            except SarvamConfigError as exc:
                return await self._finish(
                    state, transcript="", mode=mode, status="failed", lang=state.language, speak=inp.speak,
                    reply=self.composer.llm_failed(state.language), timings=timings, started=started,
                    error=ErrorInfo(code="SARVAM_NOT_CONFIGURED", message=exc.message, retryable=False),
                )
            except SarvamError as exc:
                timings["stt_ms"] = round((time.perf_counter() - t) * 1000, 1)
                return await self._finish(
                    state, transcript="", mode=mode, status="failed", lang=state.language, speak=inp.speak,
                    reply=self.composer.stt_failed(state.language), timings=timings, started=started,
                    error=ErrorInfo(code="STT_FAILED", message=exc.message, retryable=exc.retryable),
                )
            timings["stt_ms"] = round((time.perf_counter() - t) * 1000, 1)
            transcript = (stt.transcript or "").strip()
            stt_lang = stt.language_code
            if not transcript:
                return await self._finish(
                    state, transcript="", mode=mode, status="failed", lang=state.language, speak=inp.speak,
                    reply=self.composer.stt_failed(state.language), timings=timings, started=started,
                    error=ErrorInfo(code="STT_EMPTY", message="No speech was recognised in the audio.", retryable=True),
                )
        else:
            transcript = (inp.text or "").strip()
            if not transcript:
                return await self._finish(
                    state, transcript="", mode=mode, status="failed", lang=state.language, speak=inp.speak,
                    reply=self.composer.unknown(state.language), timings=timings, started=started,
                    error=ErrorInfo(code="EMPTY_INPUT", message="No text or audio was provided.", retryable=False),
                )

        # 2. Language ---------------------------------------------------------
        lang, source, supported = resolve_language(
            stt_language=stt_lang, text=transcript, hint=inp.language_hint, previous=state.language
        )
        if not supported:
            return await self._finish(
                state, transcript=transcript, mode=mode, status="unsupported_language", lang="en-IN",
                detected_language=lang, language_source=source, speak=inp.speak,
                reply=self.composer.unsupported_language(), timings=timings, started=started,
                error=ErrorInfo(code="UNSUPPORTED_LANGUAGE", message=f"Language {lang} is not supported.", retryable=False),
            )
        state.language = lang

        # 3. Pending confirmation --------------------------------------------
        if state.pending is not None:
            if is_confirm(transcript):
                return await self._confirm_pending(
                    state, lang=lang, transcript=transcript, speak=inp.speak, timings=timings, mode=mode,
                    started=started, detected_language=lang, language_source=source,
                )
            if is_cancel(transcript):
                intent = state.pending.intent
                state.pending = None
                return await self._finish(
                    state, transcript=transcript, mode=mode, status="cancelled", intent=intent, lang=lang,
                    detected_language=lang, language_source=source, speak=inp.speak,
                    reply=self.composer.cancelled(lang), timings=timings, started=started,
                )
            # A different request supersedes the pending one.
            state.pending = None

        # 4. Structured intent extraction ------------------------------------
        draft_fields = state.draft.fields if state.draft is not None else None
        t = time.perf_counter()
        try:
            ext = await self.extractor.extract(
                transcript,
                language=lang,
                draft=draft_fields,
                history=state.turns,
                now=self.now(),
                shop_name=self.backend.get_shop_name(state.shop_id),
            )
        except SarvamConfigError as exc:
            return await self._finish(
                state, transcript=transcript, mode=mode, status="failed", lang=lang, detected_language=lang,
                language_source=source, speak=inp.speak, reply=self.composer.llm_failed(lang), timings=timings,
                started=started, error=ErrorInfo(code="SARVAM_NOT_CONFIGURED", message=exc.message, retryable=False),
            )
        except SarvamError as exc:
            timings["llm_ms"] = round((time.perf_counter() - t) * 1000, 1)
            return await self._finish(
                state, transcript=transcript, mode=mode, status="failed", lang=lang, detected_language=lang,
                language_source=source, speak=inp.speak, reply=self.composer.llm_failed(lang), timings=timings,
                started=started, error=ErrorInfo(code="LLM_FAILED", message=exc.message, retryable=exc.retryable),
            )
        except LLMInvalidOutput as exc:
            timings["llm_ms"] = round((time.perf_counter() - t) * 1000, 1)
            return await self._finish(
                state, transcript=transcript, mode=mode, status="failed", lang=lang, detected_language=lang,
                language_source=source, speak=inp.speak, reply=self.composer.llm_failed(lang), timings=timings,
                started=started, error=ErrorInfo(code="LLM_INVALID_OUTPUT", message=exc.message, retryable=True),
            )
        timings["llm_ms"] = round((time.perf_counter() - t) * 1000, 1)
        intent = ext.intent

        # 5. General intents --------------------------------------------------
        if intent == "help":
            state.draft = None
            return await self._finish(
                state, transcript=transcript, mode=mode, status="completed", intent="help", lang=lang,
                detected_language=lang, language_source=source, confidence=ext.confidence, speak=inp.speak,
                reply=self.composer.help(lang), timings=timings, started=started,
            )
        if intent == "unknown_intent":
            state.draft = None
            return await self._finish(
                state, transcript=transcript, mode=mode, status="needs_clarification", intent="unknown_intent",
                lang=lang, detected_language=lang, language_source=source, confidence=ext.confidence,
                speak=inp.speak, reply=self.composer.unknown(lang), timings=timings, started=started,
                missing=["intent"],
            )
        if intent == "clarify" or ext.confidence < self.settings.min_confidence:
            if state.draft is not None and intent == "clarify":
                state.draft.attempts += 1
                if state.draft.attempts <= self.settings.max_clarify_attempts:
                    reply = self.composer.clarification(
                        state.draft.clarify_code or "GENERIC", lang, state.draft.clarify_data
                    )
                    return await self._finish(
                        state, transcript=transcript, mode=mode, status="needs_clarification",
                        intent=state.draft.intent, lang=lang, detected_language=lang, language_source=source,
                        confidence=ext.confidence, speak=inp.speak, reply=reply, timings=timings,
                        started=started, missing=state.draft.missing,
                        clarification_code=state.draft.clarify_code,
                    )
                state.draft = None
                return await self._finish(
                    state, transcript=transcript, mode=mode, status="needs_clarification", intent=intent,
                    lang=lang, detected_language=lang, language_source=source, confidence=ext.confidence,
                    speak=inp.speak, reply=self.composer.restarted(lang), timings=timings, started=started,
                    missing=["intent"], clarification_code="GENERIC",
                )
            state.draft = None
            reply = self.composer.clarification("GENERIC", lang) if intent == "clarify" else self.composer.unknown(lang)
            return await self._finish(
                state, transcript=transcript, mode=mode, status="needs_clarification", intent=intent, lang=lang,
                detected_language=lang, language_source=source, confidence=ext.confidence, speak=inp.speak,
                reply=reply, timings=timings, started=started, missing=["intent"],
                clarification_code="GENERIC" if intent == "clarify" else None,
            )

        # 6. Validation -------------------------------------------------------
        outcome = validate_intent(ext, today=self.now().date())
        if outcome.clarify is not None:
            cl = outcome.clarify
            attempts = (state.draft.attempts + 1) if state.draft is not None else 1
            if attempts > self.settings.max_clarify_attempts:
                state.draft = None
                return await self._finish(
                    state, transcript=transcript, mode=mode, status="needs_clarification", intent=intent,
                    lang=lang, detected_language=lang, language_source=source, confidence=ext.confidence,
                    speak=inp.speak, reply=self.composer.restarted(lang), timings=timings, started=started,
                    missing=[clarify_field(cl.code)], clarification_code=cl.code,
                )
            state.draft = Draft(
                intent=intent,
                fields=ext.model_dump(mode="json"),
                language=lang,
                missing=[clarify_field(cl.code)],
                clarify_code=cl.code,
                attempts=attempts,
                created_at=self.now_iso(),
                expires_at=self._iso_after(self.settings.draft_ttl_seconds),
                clarify_data=cl.data,
            )
            return await self._finish(
                state, transcript=transcript, mode=mode, status="needs_clarification", intent=intent, lang=lang,
                detected_language=lang, language_source=source, confidence=ext.confidence, speak=inp.speak,
                reply=self.composer.clarification(cl.code, lang, cl.data), timings=timings, started=started,
                missing=[clarify_field(cl.code)], clarification_code=cl.code,
            )
        ready = outcome.ready
        state.draft = None
        if ready is None:  # defensive: should not happen for business intents
            return await self._finish(
                state, transcript=transcript, mode=mode, status="needs_clarification", intent=intent, lang=lang,
                detected_language=lang, language_source=source, confidence=ext.confidence, speak=inp.speak,
                reply=self.composer.unknown(lang), timings=timings, started=started,
            )

        # 7. Write tools: preflight -> pending confirmation -------------------
        if ready.requires_confirmation:
            t = time.perf_counter()
            pre = self.executor.preflight(
                ready.tool, ready.arguments, shop_id=state.shop_id,
                context={"conversation_id": state.conversation_id},
            )
            timings["preflight_ms"] = round((time.perf_counter() - t) * 1000, 1)
            if not pre.ok:
                err = pre.error
                return await self._finish(
                    state, transcript=transcript, mode=mode, status="failed", intent=intent, lang=lang,
                    detected_language=lang, language_source=source, confidence=ext.confidence, speak=inp.speak,
                    reply=self.composer.tool_error(ready.tool, err, lang, args=ready.arguments), timings=timings,
                    started=started,
                    error=ErrorInfo(code=err.code, message=err.message, retryable=err.retryable),
                    tool=ToolExecutionInfo(name=ready.tool, ok=False, error=ToolErrorModel(**err.to_dict())),
                )
            pre_data = pre.data or {}
            duplicate_warning = bool(pre_data.get("duplicate")) if ready.tool == "add_sale" else False
            pending = PendingAction(
                id=f"cfm_{uuid.uuid4().hex[:16]}",
                intent=intent,
                tool=ready.tool,
                arguments=ready.arguments,
                language=lang,
                created_at=self.now_iso(),
                expires_at=self._iso_after(self.settings.confirmation_ttl_seconds),
                duplicate_warning=duplicate_warning,
                preview=pre_data,
            )
            state.pending = pending
            reply = self.composer.confirmation(
                ready.tool, ready.arguments, pre_data, lang, duplicate_warning=duplicate_warning
            )
            return await self._finish(
                state, transcript=transcript, mode=mode, status="needs_confirmation", intent=intent, lang=lang,
                detected_language=lang, language_source=source, confidence=ext.confidence, speak=inp.speak,
                reply=reply, timings=timings, started=started, requires_confirmation=True,
                confirmation=ConfirmationInfo(id=pending.id, intent=intent, expires_at=pending.expires_at),
            )

        # 8. Read-only tools: execute now -------------------------------------
        t = time.perf_counter()
        res = self.executor.execute(
            ready.tool, ready.arguments, shop_id=state.shop_id,
            context={"conversation_id": state.conversation_id},
        )
        timings["tool_ms"] = round((time.perf_counter() - t) * 1000, 1)
        if res.ok:
            state.last_tool = {"name": ready.tool, "ok": True, "at": self.now_iso()}
            return await self._finish(
                state, transcript=transcript, mode=mode, status="completed", intent=intent, lang=lang,
                detected_language=lang, language_source=source, confidence=ext.confidence, speak=inp.speak,
                reply=self.composer.success(ready.tool, res.data or {}, lang), timings=timings, started=started,
                tool=ToolExecutionInfo(name=ready.tool, ok=True, data=res.data),
            )
        err = res.error
        state.last_tool = {"name": ready.tool, "ok": False, "at": self.now_iso()}
        return await self._finish(
            state, transcript=transcript, mode=mode, status="failed", intent=intent, lang=lang,
            detected_language=lang, language_source=source, confidence=ext.confidence, speak=inp.speak,
            reply=self.composer.tool_error(ready.tool, err, lang, args=ready.arguments), timings=timings,
            started=started,
            error=ErrorInfo(code=err.code, message=err.message, retryable=err.retryable),
            tool=ToolExecutionInfo(name=ready.tool, ok=False, error=ToolErrorModel(**err.to_dict())),
        )

    async def _confirm_pending(
        self,
        state: ConversationState,
        *,
        lang: str,
        transcript: str,
        speak: bool,
        timings: dict[str, float],
        mode: str,
        started: float,
        detected_language: str | None = None,
        language_source: str | None = None,
    ) -> TurnResponse:
        pending = state.pending
        if pending is None:  # pragma: no cover - guarded by callers
            return await self._finish(
                state, transcript=transcript, mode=mode, status="needs_clarification", lang=lang,
                speak=speak, reply=self.composer.no_pending(lang), timings=timings, started=started,
            )
        t = time.perf_counter()
        res = self.executor.execute(
            pending.tool,
            pending.arguments,
            shop_id=state.shop_id,
            idempotency_key=pending.id,
            context={"conversation_id": state.conversation_id},
        )
        timings["tool_ms"] = round((time.perf_counter() - t) * 1000, 1)
        state.pending = None

        if res.ok:
            state.last_tool = {"name": pending.tool, "ok": True, "at": self.now_iso()}
            return await self._finish(
                state, transcript=transcript, mode=mode, status="completed", intent=pending.intent, lang=lang,
                detected_language=detected_language or lang, language_source=language_source or "confirmation",
                speak=speak,
                reply=self.composer.success(pending.tool, res.data or {}, lang, args=pending.arguments, duplicate=res.duplicate),
                timings=timings, started=started,
                tool=ToolExecutionInfo(name=pending.tool, ok=True, duplicate=res.duplicate, data=res.data),
            )

        err = res.error
        state.last_tool = {"name": pending.tool, "ok": False, "at": self.now_iso()}
        return await self._finish(
            state, transcript=transcript, mode=mode, status="failed", intent=pending.intent, lang=lang,
            detected_language=detected_language or lang, language_source=language_source or "confirmation",
            speak=speak,
            reply=self.composer.tool_error(pending.tool, err, lang, args=pending.arguments), timings=timings,
            started=started,
            error=ErrorInfo(code=err.code, message=err.message, retryable=err.retryable),
            tool=ToolExecutionInfo(name=pending.tool, ok=False, error=ToolErrorModel(**err.to_dict())),
        )

    # ------------------------------------------------------------- response
    async def _finish(
        self,
        state: ConversationState,
        *,
        transcript: str,
        mode: str,
        status: str,
        reply: str,
        lang: str,
        speak: bool,
        timings: dict[str, float],
        started: float,
        detected_language: str | None = None,
        language_source: str | None = None,
        intent: str | None = None,
        confidence: float | None = None,
        missing: list[str] | None = None,
        clarification_code: str | None = None,
        requires_confirmation: bool = False,
        confirmation: ConfirmationInfo | None = None,
        tool: ToolExecutionInfo | None = None,
        error: ErrorInfo | None = None,
        duplicate_request: bool = False,
    ) -> TurnResponse:
        warnings: list[str] = []
        audio_b64: str | None = None
        audio_mime: str | None = None
        if speak and self.settings.tts_enabled:
            t = time.perf_counter()
            audio_b64, audio_mime, tts_warnings = await self._speak(reply, lang)
            warnings.extend(tts_warnings)
            timings["tts_ms"] = round((time.perf_counter() - t) * 1000, 1)
        timings["total_ms"] = round((time.perf_counter() - started) * 1000, 1)

        state.turn_counter += 1
        if transcript:
            state.add_turn(
                "user", transcript, max_turns=self.settings.context_max_turns, ts=self.now_iso(),
                language=lang, intent=intent, status=status,
            )
            state.add_turn(
                "assistant", reply, max_turns=self.settings.context_max_turns, ts=self.now_iso(),
                language=lang, intent=intent, status=status,
            )

        return TurnResponse(
            conversation_id=state.conversation_id,
            turn_id=f"turn_{uuid.uuid4().hex[:16]}",
            shop_id=state.shop_id,
            status=status,  # type: ignore[arg-type]
            transcript=transcript,
            input_mode=mode,  # type: ignore[arg-type]
            detected_language=detected_language or lang,
            language_source=language_source,
            response_language=lang,
            intent=intent,
            confidence=confidence,
            missing_fields=list(missing or []),
            clarification_code=clarification_code,
            requires_confirmation=requires_confirmation,
            confirmation=confirmation,
            reply_text=reply,
            reply_audio_base64=audio_b64,
            reply_audio_mime=audio_mime,
            tool=tool,
            duplicate_request=duplicate_request,
            warnings=warnings,
            error=error,
            timings_ms=timings,
        )

    async def _speak(self, text: str, lang: str) -> tuple[str | None, str | None, list[str]]:
        if not text:
            return None, None, []
        try:
            tts = await self.sarvam.text_to_speech(text=text, language_code=lang)
        except SarvamConfigError as exc:
            logger.warning("TTS not configured: %s", exc.message)
            return None, None, ["TTS_NOT_CONFIGURED"]
        except Exception as exc:  # noqa: BLE001 - TTS failure must never fail the turn
            logger.warning("TTS failed: %s", exc)
            return None, None, ["TTS_FAILED"]
        if not getattr(tts, "audio_bytes", None):
            return None, None, ["TTS_FAILED"]
        return base64.b64encode(tts.audio_bytes).decode("ascii"), tts.content_type, []
