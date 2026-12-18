"""FastAPI application entry point."""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.requests import Request

from app.api.router import api_router
from app.core.config import get_settings
from app.core.security import JWTConfigurationError
from app.db.session import DatabaseConfigurationError, dispose_engine
from app.services.reservation_worker import run_reservation_expiry_worker

logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Run reservation expiry and release pooled connections at shutdown."""
    worker = asyncio.create_task(run_reservation_expiry_worker())
    try:
        yield
    finally:
        worker.cancel()
        try:
            await worker
        except asyncio.CancelledError:
            pass
        dispose_engine()

app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(api_router, prefix=settings.api_v1_prefix)


@app.exception_handler(DatabaseConfigurationError)
async def database_configuration_error_handler(
    _: Request,
    exc: DatabaseConfigurationError,
) -> JSONResponse:
    """Return a sanitized service error while logging the safe configuration reason."""
    logger.error("Database configuration error: %s", exc)
    return JSONResponse(
        status_code=503,
        content={"detail": "Database service is unavailable."},
    )


@app.exception_handler(SQLAlchemyError)
async def database_operation_error_handler(
    _: Request,
    exc: SQLAlchemyError,
) -> JSONResponse:
    """Keep SQL/driver diagnostics out of client responses and logs."""
    logger.error("Database operation failed (%s)", type(exc).__name__)
    return JSONResponse(
        status_code=503,
        content={"detail": "Database service is unavailable."},
    )


@app.exception_handler(JWTConfigurationError)
async def jwt_configuration_error_handler(
    _: Request,
    exc: JWTConfigurationError,
) -> JSONResponse:
    """Report missing signing configuration without exposing a key or token."""
    logger.error("JWT configuration error: %s", exc)
    return JSONResponse(
        status_code=503,
        content={"detail": "Authentication service is not configured."},
    )
