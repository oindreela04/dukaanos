"""HTTP API for the DukaanOS voice intelligence layer (FastAPI router).

Base path: /api/v1.  The router can be included in the Antigravity FastAPI
app as-is (``app.include_router(voice_router)``) or served standalone.
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile

from voice_engine.config import Settings
from voice_engine.core.errors import DomainError
from voice_engine.core.pipeline import TurnInput, VoiceAgent
from voice_engine.schemas import ConfirmRequest, HealthResponse, TextTurnRequest, TurnResponse
from voice_engine.tools.registry import REGISTRY

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["dukaan-voice"])


def get_agent(request: Request) -> VoiceAgent:
    """Return the app's VoiceAgent, creating one lazily for embedded use."""
    agent = getattr(request.app.state, "voice_agent", None)
    if agent is None:
        from voice_engine.bootstrap import build_agent

        agent = build_agent(Settings.from_env())
        request.app.state.voice_agent = agent
    return agent


def _domain_http_error(exc: DomainError) -> HTTPException:
    status = 404 if exc.code in {"CONVERSATION_NOT_FOUND"} else 409
    return HTTPException(status_code=status, detail={"code": exc.code, "message": exc.message})


@router.get("/health", response_model=HealthResponse)
async def health(agent: VoiceAgent = Depends(get_agent)) -> HealthResponse:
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
    shop_id: str = Form(..., min_length=1, max_length=64),
    audio: UploadFile | None = File(None),
    text: str | None = Form(None),
    conversation_id: str | None = Form(None),
    request_id: str | None = Form(None),
    language_hint: str | None = Form(None),
    shop_name: str | None = Form(None),
    speak: bool = Form(True),
    agent: VoiceAgent = Depends(get_agent),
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
        shop_id=shop_id.strip(),
        shop_name=shop_name,
        conversation_id=conversation_id,
        text=text,
        audio=audio_bytes,
        audio_filename=audio_name,
        audio_content_type=audio_type,
        request_id=request_id,
        language_hint=language_hint,
        speak=speak,
    )
    try:
        return await agent.handle_turn(inp)
    except DomainError as exc:
        raise _domain_http_error(exc) from exc


@router.post("/text/turn", response_model=TurnResponse)
async def text_turn(body: TextTurnRequest, agent: VoiceAgent = Depends(get_agent)) -> TurnResponse:
    inp = TurnInput(
        shop_id=body.shop_id,
        shop_name=body.shop_name,
        conversation_id=body.conversation_id,
        text=body.text,
        request_id=body.request_id,
        language_hint=body.language_hint,
        speak=body.speak,
    )
    try:
        return await agent.handle_turn(inp)
    except DomainError as exc:
        raise _domain_http_error(exc) from exc


@router.post("/confirm", response_model=TurnResponse)
async def confirm(body: ConfirmRequest, agent: VoiceAgent = Depends(get_agent)) -> TurnResponse:
    try:
        return await agent.confirm(
            shop_id=body.shop_id,
            conversation_id=body.conversation_id,
            confirmation_id=body.confirmation_id,
            decision=body.decision,
            speak=body.speak,
        )
    except DomainError as exc:
        raise _domain_http_error(exc) from exc


@router.get("/conversations/{conversation_id}")
async def get_conversation(conversation_id: str, agent: VoiceAgent = Depends(get_agent)) -> dict[str, Any]:
    snapshot = agent.conversation_snapshot(conversation_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail={"code": "CONVERSATION_NOT_FOUND", "message": "Conversation not found."})
    return snapshot


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(conversation_id: str, agent: VoiceAgent = Depends(get_agent)) -> dict[str, Any]:
    return {"deleted": agent.delete_conversation(conversation_id), "conversation_id": conversation_id}


@router.get("/tools")
async def list_tools() -> dict[str, Any]:
    return {"count": len(REGISTRY), "tools": [spec.to_public_dict() for spec in REGISTRY.values()]}
