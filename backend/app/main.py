"""FastAPI application entrypoint for CricAnalysis."""

import logging
import time
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.security import SecurityHeadersMiddleware
from app.database.session import dispose_engine
from app.schemas.system import HealthResponse
from app.services.system_service import get_health_status

logger = logging.getLogger("cricanalysis.api")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    """Initialize logging/security checks on startup and clean up DB pool on exit."""
    settings = get_settings()
    configure_logging(settings.log_level)

    if settings.secret_key.startswith("dev-only-") or "CHANGE_ME" in settings.secret_key:
        if settings.is_production:
            raise RuntimeError("Refusing to start in production with placeholder SECRET_KEY.")
        logger.warning("Using development placeholder SECRET_KEY; replace in .env before staging.")

    logger.info(
        "CricAnalysis backend started",
        extra={"environment": settings.environment},
    )
    yield
    await dispose_engine()
    logger.info("CricAnalysis backend shut down cleanly")


def create_application() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Evidence-based multi-format Cricket Analytics & Franchise Auction Intelligence API."
        ),
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None if settings.is_production else "/redoc",
        lifespan=lifespan,
    )

    application.add_middleware(SecurityHeadersMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-Organization-Id", "X-CSRF-Token"],
    )

    @application.middleware("http")
    async def request_context_middleware(request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = request_id
        started = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            f"{request.method} {request.url.path} -> {response.status_code} ({elapsed_ms}ms)",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": str(request.url.path),
                "status_code": response.status_code,
            },
        )
        return response

    register_exception_handlers(application, is_production=settings.is_production)
    application.include_router(api_v1_router)

    @application.get(
        "/health",
        response_model=HealthResponse,
        tags=["Health"],
        summary="Root health probe",
    )
    async def root_health() -> HealthResponse:
        return await get_health_status()

    return application


app = create_application()
