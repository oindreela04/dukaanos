"""Authenticated /api/v1 voice endpoints powered by the embedded DukaanOS Voice Intelligence Engine.

Every endpoint enforces DukaanOS Bearer auth (`get_auth`) and binds `shop_id = str(auth.shop.id)` so
no user can ever read or mutate another shop's conversations or database records.
"""
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from ..auth import AuthContext, get_auth
from voice_engine.core.errors import DomainError
from voice_engine.core.pipeline import TurnInput, VoiceAgent
from voice_engine.schemas import HealthResponse, TurnResponse
from voice_engine.tools.registry import REGISTRY

router = APIRouter(prefix="/v1", tags=["dukaan-voice"])


class AuthedTextTurnRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)
    conversation_id: str | None = Field(default=None, max_length=64)
    request_id: str | None = Field(default=None, max_length=128)
    language_hint: str | None = Field(default=None, max_length=16)
    speak: bool = True


class AuthedConfirmRequest(BaseModel):
    conversation_id: str = Field(..., min_length=1, max_length=64)
    confirmation_id: str = Field(..., min_length=1, max_length=64)
    decision: Literal["confirm", "cancel"]
    speak: bool = True


def get_voice_agent(request: Request) -> VoiceAgent:
    agent = getattr(request.app.state, "voice_agent", None)
    if agent is None:
        raise HTTPException(status_code=503, detail={"code": "VOICE_NOT_INITIALIZED", "message": "Voice engine not ready."})
    return agent


def _domain_http_error(exc: DomainError) -> HTTPException:
    status = 404 if exc.code in {"CONVERSATION_NOT_FOUND"} else 409
    return HTTPException(status_code=status, detail={"code": exc.code, "message": exc.message})


@router.get("/health", response_model=HealthResponse)
async def voice_health(agent: VoiceAgent = Depends(get_voice_agent)) -> HealthResponse:
    s = agent.settings
    return HealthResponse(
        status="ok",
        version=s.version,
        sarvam_configured=s.sarvam_configured,
        models={"stt": s.stt_model, "prism": s.prism_model, "llm": s.llm_model, "tts": s.tts_model},
        timezone=s.timezone,
    )


@router.post("/voice/turn", response_model=TurnResponse)
async def voice_turn(
    audio: UploadFile | None = File(None),
    text: str | None = Form(None),
    conversation_id: str | None = Form(None),
    request_id: str | None = Form(None),
    language_hint: str | None = Form(None),
    speak: bool = Form(True),
    auth: AuthContext = Depends(get_auth),
    agent: VoiceAgent = Depends(get_voice_agent),
) -> TurnResponse:
    audio_bytes: bytes | None = None
    audio_name = "audio.webm"
    audio_type = "audio/webm"
    if audio is not None:
        audio_bytes = await audio.read()
        audio_name = audio.filename or audio_name
        audio_type = audio.content_type or audio_type
        if len(audio_bytes) == 0:
            raise HTTPException(status_code=422, detail={"code": "EMPTY_AUDIO", "message": "The audio file is empty."})
        if len(audio_bytes) > agent.settings.max_audio_bytes:
            raise HTTPException(
                status_code=413,
                detail={
                    "code": "AUDIO_TOO_LARGE",
                    "message": f"Audio exceeds {agent.settings.max_audio_bytes} bytes. Send a clip of 30 seconds or less.",
                },
            )
    if audio_bytes is None and not (text and text.strip()):
        raise HTTPException(
            status_code=422,
            detail={"code": "EMPTY_INPUT", "message": "Send an audio file, a text field, or both."},
        )

    inp = TurnInput(
        shop_id=str(auth.shop.id),
        shop_name=auth.shop.name,
        conversation_id=conversation_id,
        text=text,
        audio=audio_bytes,
        audio_filename=audio_name,
        audio_content_type=audio_type,
        request_id=request_id,
        language_hint=language_hint or auth.shop.preferred_language,
        speak=speak,
    )
    try:
        return await agent.handle_turn(inp)
    except DomainError as exc:
        raise _domain_http_error(exc) from exc


@router.post("/text/turn", response_model=TurnResponse)
async def text_turn(
    body: AuthedTextTurnRequest,
    auth: AuthContext = Depends(get_auth),
    agent: VoiceAgent = Depends(get_voice_agent),
) -> TurnResponse:
    inp = TurnInput(
        shop_id=str(auth.shop.id),
        shop_name=auth.shop.name,
        conversation_id=body.conversation_id,
        text=body.text,
        request_id=body.request_id,
        language_hint=body.language_hint or auth.shop.preferred_language,
        speak=body.speak,
    )
    try:
        return await agent.handle_turn(inp)
    except DomainError as exc:
        raise _domain_http_error(exc) from exc


@router.post("/confirm", response_model=TurnResponse)
async def confirm(
    body: AuthedConfirmRequest,
    auth: AuthContext = Depends(get_auth),
    agent: VoiceAgent = Depends(get_voice_agent),
) -> TurnResponse:
    try:
        return await agent.confirm(
            shop_id=str(auth.shop.id),
            conversation_id=body.conversation_id,
            confirmation_id=body.confirmation_id,
            decision=body.decision,
            speak=body.speak,
        )
    except DomainError as exc:
        raise _domain_http_error(exc) from exc


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: str,
    auth: AuthContext = Depends(get_auth),
    agent: VoiceAgent = Depends(get_voice_agent),
) -> dict[str, Any]:
    snapshot = agent.conversation_snapshot(conversation_id)
    if snapshot is None or snapshot.get("shop_id") != str(auth.shop.id):
        raise HTTPException(status_code=404, detail={"code": "CONVERSATION_NOT_FOUND", "message": "Conversation not found."})
    return snapshot


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: str,
    auth: AuthContext = Depends(get_auth),
    agent: VoiceAgent = Depends(get_voice_agent),
) -> dict[str, Any]:
    snapshot = agent.conversation_snapshot(conversation_id)
    if snapshot is None or snapshot.get("shop_id") != str(auth.shop.id):
        raise HTTPException(status_code=404, detail={"code": "CONVERSATION_NOT_FOUND", "message": "Conversation not found."})
    return {"deleted": agent.delete_conversation(conversation_id), "conversation_id": conversation_id}


@router.get("/tools")
async def list_tools(auth: AuthContext = Depends(get_auth)) -> dict[str, Any]:
    return {"count": len(REGISTRY), "tools": [spec.to_public_dict() for spec in REGISTRY.values()]}


transcribe_router = APIRouter(prefix="/voice", tags=["dukaan-voice"])


@transcribe_router.post("/transcribe")
async def transcribe_audio(
    audio: UploadFile = File(...),
    language_code: str = Form("unknown"),
    auth: AuthContext = Depends(get_auth),
    agent: VoiceAgent = Depends(get_voice_agent),
) -> dict[str, Any]:
    """Direct Sarvam Speech-to-Text endpoint (POST https://api.sarvam.ai/speech-to-text, model saaras:v4)."""
    from voice_engine.core.errors import SarvamError

    if not agent.settings.sarvam_configured:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "SARVAM_NOT_CONFIGURED",
                "message": "SARVAM_API_KEY is not configured on the backend server.",
            },
        )
    audio_bytes = await audio.read()
    if len(audio_bytes) == 0:
        raise HTTPException(status_code=422, detail={"code": "EMPTY_AUDIO", "message": "The audio file is empty."})
    if len(audio_bytes) > agent.settings.max_audio_bytes:
        raise HTTPException(status_code=413, detail={"code": "AUDIO_TOO_LARGE", "message": "Audio exceeds maximum size."})

    try:
        res = await agent.sarvam.transcribe(
            audio_bytes,
            filename=audio.filename or "audio.webm",
            content_type=audio.content_type or "audio/webm",
            language_code=language_code or "unknown",
        )
    except SarvamError as exc:
        raise HTTPException(
            status_code=502 if exc.retryable else 400,
            detail={"code": exc.code, "message": exc.message},
        ) from exc

    return {
        "transcript": res.transcript,
        "language_code": res.language_code,
        "language_probability": res.language_probability,
        "model": agent.settings.stt_model,
    }


class VoiceTriageRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)


PRISM_TRIAGE_QUESTIONS: dict[str, dict[str, Any]] = {
    "is_shop_command": {
        "type": "noul",
        "instructions": "Is the shopkeeper issuing a valid kirana shop business command or query (sales, udhaar credit, payment, inventory, expense, or report)?",
    },
    "category": {
        "type": "choice",
        "instructions": "Classify the primary kirana shop operation requested in the utterance.",
        "criteria": {
            "sale_billing": "Recording a sale, bill, or customer purchase",
            "udhaar_payment": "Checking udhaar balance, recording credit, or receiving a payment",
            "inventory": "Checking stock levels, adding products, or restocking inventory",
            "expense": "Recording a shop expense like electricity, rent, or transport",
            "analytics_report": "Asking for daily/monthly sales, profit, or business summary",
            "other": "Greeting, chitchat, or unrelated utterance",
        },
    },
    "requires_confirmation": {
        "type": "noul",
        "instructions": "Does this utterance request a financial write or stock mutation that modifies shop books?",
    },
}


@transcribe_router.post("/triage")
async def triage_utterance(
    body: VoiceTriageRequest,
    auth: AuthContext = Depends(get_auth),
    agent: VoiceAgent = Depends(get_voice_agent),
) -> dict[str, Any]:
    """Fast System-1 triage via Sarvam Prism (POST https://api.sarvam.ai/v2/systemone, model sarvam-prism)."""
    from voice_engine.core.errors import SarvamError

    if not agent.settings.sarvam_configured:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "SARVAM_NOT_CONFIGURED",
                "message": "SARVAM_API_KEY is not configured on the backend server.",
            },
        )
    try:
        res = await agent.sarvam.decide(
            state={
                "shop_name": auth.shop.name,
                "preferred_language": auth.shop.preferred_language,
                "utterance": body.text.strip(),
            },
            questions=PRISM_TRIAGE_QUESTIONS,
        )
    except SarvamError as exc:
        raise HTTPException(
            status_code=502 if exc.retryable else 400,
            detail={"code": exc.code, "message": exc.message},
        ) from exc

    return {
        "model": res.model or agent.settings.prism_model,
        "answers": res.answers,
        "usage": res.usage,
    }

