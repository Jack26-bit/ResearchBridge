from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.api.compare import router as compare_router
from app.api.gaps import router as gaps_router
from app.api.health import router as health_router
from app.api.jobs import router as jobs_router
from app.api.library import router as library_router
from app.api.papers import router as papers_router
from app.api.projects import router as projects_router
from app.config import get_settings
from app.envelope import error as error_envelope
from app.envelope import partial as partial_envelope
from app.errors import AppError, IngestionPendingError
from app.models.schemas import IngestPendingData, WarningMessage
from app.services.ingestion import requeue_unfinished_jobs

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        requeued = await requeue_unfinished_jobs()
        if requeued:
            logger.info("Re-queued %d unfinished ingestion job(s) on startup", requeued)
    except Exception:
        logger.exception("Failed to re-queue unfinished ingestion jobs on startup")
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description="ResearchBridge REST API. Every response uses the common envelope.",
        lifespan=lifespan,
    )
    if settings.cors_origins or settings.cors_origin_regex:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_origin_regex=settings.cors_origin_regex or None,
            allow_credentials=False,
            allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type"],
        )

    @app.exception_handler(AppError)
    async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
        payload = error_envelope(exc.code, exc.message).model_dump(mode="json")
        return JSONResponse(status_code=exc.http_status, content=payload)

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        location = ".".join(str(part) for part in first.get("loc", ()))
        message = first.get("msg", "Invalid input")
        if location:
            message = f"{location}: {message}"
        payload = error_envelope("INVALID_INPUT", message).model_dump(mode="json")
        return JSONResponse(status_code=422, content=payload)

    @app.exception_handler(IngestionPendingError)
    async def ingestion_pending_handler(_: Request, exc: IngestionPendingError) -> JSONResponse:
        data = IngestPendingData(
            paper_id=exc.paper_id,
            job_id=exc.job_id,
            retry_after_seconds=exc.retry_after_seconds,
            retry_hint=f"Poll /v1/jobs/{exc.job_id}",
        )
        payload = partial_envelope(
            data,
            warnings=[WarningMessage(code="INGESTION_PENDING", message=exc.message)],
        )
        return JSONResponse(status_code=202, content=payload.model_dump(mode="json"))

    @app.exception_handler(404)
    async def not_found_handler(_: Request, __: Exception) -> JSONResponse:
        payload = error_envelope("NOT_FOUND", "Resource not found").model_dump(mode="json")
        return JSONResponse(status_code=404, content=payload)

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        payload = error_envelope(
            "INTERNAL_ERROR", "An unexpected server error occurred"
        ).model_dump(mode="json")
        return JSONResponse(status_code=500, content=payload)

    app.include_router(health_router)
    app.include_router(papers_router)
    app.include_router(projects_router)
    app.include_router(gaps_router)
    app.include_router(compare_router)
    app.include_router(library_router)
    app.include_router(jobs_router)
    return app


app = create_app()
