"""
FastAPI application factory.

This is an internal API running on localhost only.
It is NOT meant to be exposed to the internet.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from lecture_llm.api.routes import lectures_router, rag_router, system_router, transcripts_router
from lecture_llm.api.schemas import HealthResponse
from lecture_llm.config import get_settings
from lecture_llm.core.domain import LectureStatus
from lecture_llm.core.exceptions import LectureLLMError
from lecture_llm.infrastructure.ollama.client import OllamaLLMClient
from lecture_llm.infrastructure.persistence.database import close_db, get_session, init_db
from lecture_llm.infrastructure.persistence.repositories import SQLiteLectureRepository

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    cfg = get_settings()

    app = FastAPI(
        title=cfg.app.app_name,
        version=cfg.app.version,
        description="Offline AI knowledge engine for students",
        docs_url="/docs" if cfg.app.debug else None,
        redoc_url="/redoc" if cfg.app.debug else None,
    )

    # CORS — only allow localhost origins
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            f"http://localhost:{cfg.app.api_port}",
            f"http://127.0.0.1:{cfg.app.api_port}",
        ],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ---------------------------------------------------------------------------
    # Global exception handler
    # ---------------------------------------------------------------------------

    @app.exception_handler(LectureLLMError)
    async def domain_error_handler(request: Request, exc: LectureLLMError) -> JSONResponse:
        logger.error("Domain error on %s: %s", request.url.path, exc)
        return JSONResponse(
            status_code=500,
            content={"detail": str(exc), "error_type": type(exc).__name__},
        )

    @app.exception_handler(Exception)
    async def generic_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unexpected error on %s", request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "An unexpected internal error occurred."},
        )

    # ---------------------------------------------------------------------------
    # Lifecycle
    # ---------------------------------------------------------------------------

    @app.on_event("startup")
    async def _startup() -> None:
        await init_db()
        await _recover_stuck_lectures()
        logger.info("%s API started (v%s)", cfg.app.app_name, cfg.app.version)

    async def _recover_stuck_lectures() -> None:
        """
        On startup, any lecture left in RECORDING or PROCESSING state from a
        previous crashed session is moved to READY so users can restart them.
        """
        async with get_session() as session:
            repo = SQLiteLectureRepository(session)
            lectures = await repo.list_all(limit=1000)
            stuck = [
                l for l in lectures
                if l.status in (LectureStatus.RECORDING, LectureStatus.PROCESSING)
            ]
            for lecture in stuck:
                lecture.status = LectureStatus.READY
                await repo.update(lecture)
            if stuck:
                logger.warning(
                    "Recovered %d stuck lecture(s) -> set to READY", len(stuck)
                )

    @app.on_event("shutdown")
    async def _shutdown() -> None:
        await close_db()
        logger.info("API shutdown complete")

    # ---------------------------------------------------------------------------
    # Health check
    # ---------------------------------------------------------------------------

    @app.get("/health", response_model=HealthResponse, tags=["system"])
    async def health() -> HealthResponse:
        llm = OllamaLLMClient()
        ollama_ok = await llm.is_available()
        await llm.close()
        return HealthResponse(
            status="ok",
            ollama_available=ollama_ok,
            db_ok=True,
            version=cfg.app.version,
        )

    # ---------------------------------------------------------------------------
    # Routers
    # ---------------------------------------------------------------------------

    app.include_router(lectures_router, prefix="/api/v1")
    app.include_router(transcripts_router, prefix="/api/v1")
    app.include_router(rag_router, prefix="/api/v1")
    app.include_router(system_router, prefix="/api/v1")

    return app
