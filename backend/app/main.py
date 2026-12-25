"""DukaanOS FastAPI application entrypoint."""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import get_settings
from .database import Base, SessionLocal, engine
from .routers import auth, customers, expenses, inventory, reminders, reports, sales, voice
from .services.business_tools import BusinessError
from .services.voice_backend_adapter import VoiceBackendAdapter
from voice_engine.backend.db import Database as VoiceStateDB
from voice_engine.bootstrap import build_agent
from voice_engine.config import Settings as VoiceSettings
from voice_engine.core.context import ConversationStore


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    if getattr(app.state, "voice_agent", None) is None:
        voice_settings = VoiceSettings.from_env()
        store_db = VoiceStateDB(voice_settings.db_path)
        store_db.init_schema()
        adapter = VoiceBackendAdapter(
            session_factory=SessionLocal,
            timezone_name=voice_settings.timezone,
            duplicate_window_seconds=voice_settings.duplicate_window_seconds,
        )
        app.state.voice_agent = build_agent(
            voice_settings,
            backend=adapter,
            store=ConversationStore(store_db),
        )
    try:
        yield
    finally:
        agent = getattr(app.state, "voice_agent", None)
        if agent is not None and hasattr(agent.sarvam, "aclose"):
            await agent.sarvam.aclose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="DukaanOS API", version="1.0.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(BusinessError)
    async def business_error_handler(_: Request, exc: BusinessError):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.get("/api/system/status")
    def system_status(request: Request):
        agent = getattr(request.app.state, "voice_agent", None)
        if agent is not None:
            vs = agent.settings
            return {
                "sarvam_configured": vs.sarvam_configured,
                "stt_model": vs.stt_model,
                "prism_model": vs.prism_model,
                "llm_model": vs.llm_model,
                "tts_model": vs.tts_model,
                "messaging_configured": False,
            }
        s = get_settings()
        return {
            "sarvam_configured": bool(s.sarvam_api_key),
            "stt_model": s.stt_model,
            "prism_model": s.prism_model,
            "llm_model": s.llm_model,
            "tts_model": s.tts_model,
            "messaging_configured": False,
        }

    for router in (
        auth.router,
        customers.router,
        sales.router,
        inventory.router,
        expenses.router,
        reports.router,
        reminders.router,
        voice.router,
        voice.transcribe_router,
    ):
        app.include_router(router, prefix="/api")

    return app


app = create_app()
