"""Voice assistant routes (audio/text turn, confirmation, conversation history, TTS)."""
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..auth import AuthContext, get_auth
from ..database import get_db
from ..models import Conversation
from ..schemas import TTSRequest, VoiceConfirmRequest, iso
from ..services import voice_service
from ..services.sarvam_service import SarvamClient

router = APIRouter(prefix="/voice", tags=["voice"])


def get_sarvam(request: Request) -> SarvamClient:
    return request.app.state.sarvam


@router.post("/turn")
async def voice_turn(
    client_request_id: str = Form(...),
    conversation_id: int | None = Form(default=None),
    language: str = Form(default="auto"),
    speak: bool = Form(default=True),
    text: str | None = Form(default=None),
    audio: UploadFile | None = File(default=None),
    auth: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
    sarvam: SarvamClient = Depends(get_sarvam),
):
    audio_bytes = None
    filename = "recording.webm"
    content_type = "audio/webm"
    if audio is not None:
        audio_bytes = await audio.read()
        filename = audio.filename or "recording.webm"
        content_type = audio.content_type or "audio/webm"
    return await voice_service.process_turn(
        db,
        sarvam,
        shop=auth.shop,
        user=auth.user,
        client_request_id=client_request_id,
        conversation_id=conversation_id,
        language=language,
        speak=speak,
        text=text,
        audio_bytes=audio_bytes,
        audio_filename=filename,
        audio_content_type=content_type,
    )


@router.post("/confirm")
async def voice_confirm(
    body: VoiceConfirmRequest,
    auth: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
    sarvam: SarvamClient = Depends(get_sarvam),
):
    return await voice_service.confirm_pending(
        db,
        sarvam,
        shop=auth.shop,
        user=auth.user,
        conversation_id=body.conversation_id,
        decision=body.decision,
        client_request_id=body.client_request_id,
        speak=body.speak,
    )


@router.get("/conversations")
def list_conversations(auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    convs = db.scalars(
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .where(Conversation.shop_id == auth.shop.id)
        .order_by(Conversation.updated_at.desc())
        .limit(30)
    ).all()
    return [
        {
            "id": c.id,
            "language": c.language,
            "created_at": iso(c.created_at),
            "updated_at": iso(c.updated_at),
            "last_message": c.messages[-1].text if c.messages else None,
        }
        for c in convs
    ]


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: int, auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    conv = db.scalar(
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .where(Conversation.id == conversation_id, Conversation.shop_id == auth.shop.id)
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    pa = voice_service._check_pending_active(conv)
    return {
        "id": conv.id,
        "language": conv.language,
        "pending_action": (
            {
                "intent": pa["intent"],
                "summary": pa["summary"],
                "reasons": pa["reasons"],
                "expires_at": pa["expires_at"],
            }
            if pa
            else None
        ),
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "text": m.text,
                "language": m.language,
                "intent": m.intent,
                "status": m.status,
                "result": (m.result or {}).get("result") if isinstance(m.result, dict) else None,
                "created_at": iso(m.created_at),
            }
            for m in conv.messages
        ],
    }


@router.post("/tts")
async def tts_endpoint(
    body: TTSRequest,
    auth: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
    sarvam: SarvamClient = Depends(get_sarvam),
):
    audio_b64, _, err = await voice_service.synthesize_with_cache(db, sarvam, body.text, body.language)
    if err or not audio_b64:
        raise HTTPException(status_code=503, detail=err or "TTS unavailable")
    return {"audio_base64": audio_b64, "mime": "audio/wav"}
