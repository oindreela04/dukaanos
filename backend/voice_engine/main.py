"""FastAPI application factory.

Run standalone:      uvicorn app.main:app --port 8001
Embed in Antigravity: from voice_engine.api import router as voice_router
                      app.include_router(voice_router)
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from voice_engine.api import router as voice_router
from voice_engine.bootstrap import build_agent
from voice_engine.config import Settings
from voice_engine.core.errors import DomainError

logger = logging.getLogger("dukaanos")


def create_app(
    settings: Settings | None = None,
    *,
    sarvam: Any | None = None,
    backend: Any | None = None,
    store: Any | None = None,
    agent: Any | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if agent is not None:
            app.state.voice_agent = agent
        elif getattr(app.state, "voice_agent", None) is None:
            app.state.voice_agent = build_agent(settings, sarvam=sarvam, backend=backend, store=store)
        yield
        current = getattr(app.state, "voice_agent", None)
        if current is not None:
            await current.aclose()

    app = FastAPI(
        title="DukaanOS Voice Intelligence Engine",
        description="Voice-first business agent for Indian kirana shops: sales, udhaar, inventory, expenses and reports.",
        version=settings.version,
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list(),
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(voice_router)

    @app.exception_handler(DomainError)
    async def _domain_error_handler(request: Request, exc: DomainError) -> JSONResponse:
        status = 404 if exc.code == "CONVERSATION_NOT_FOUND" else 409
        return JSONResponse(status_code=status, content={"detail": {"code": exc.code, "message": exc.message}})

    @app.exception_handler(Exception)
    async def _unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": {"code": "INTERNAL_ERROR", "message": "Unexpected server error."}},
        )

    @app.get("/", include_in_schema=False)
    async def root() -> dict[str, Any]:
        return {
            "name": "DukaanOS Voice Intelligence Engine",
            "version": settings.version,
            "docs": "/docs",
            "health": "/api/v1/health",
        }

    return app


app = create_app()
