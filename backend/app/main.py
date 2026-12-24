"""DukaanOS FastAPI application entrypoint."""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import get_settings
from .database import Base, engine
from .routers import auth, customers, expenses, inventory, reminders, reports, sales, voice
from .services.business_tools import BusinessError
from .services.sarvam_service import SarvamClient


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    settings = get_settings()
    app.state.sarvam = SarvamClient(settings)
    try:
        yield
    finally:
        await app.state.sarvam.aclose()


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
        s = get_settings()
        sarvam: SarvamClient = request.app.state.sarvam
        return {
            "sarvam_configured": sarvam.configured,
            "stt_model": s.stt_model,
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
    ):
        app.include_router(router, prefix="/api")

    return app


app = create_app()
